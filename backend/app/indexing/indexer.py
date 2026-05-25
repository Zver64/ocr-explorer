import asyncio
import logging
from time import perf_counter
from datetime import datetime, timezone
from multiprocessing import Event, Process
from pathlib import Path
from threading import Lock
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import FileChunk, FileRecord, IndexingJob
from app.db.session import SessionLocal, reset_engine_after_fork
from app.indexing.chunking import chunk_text
from app.indexing.events import publish_index_event
from app.indexing.file_scanner import ScannedFile, file_hash, scan_files
from app.parsers.dispatcher import parse_document
from app.rag.embeddings import LocalEmbeddingClient
from app.search.meili import MeiliSearchService
from app.search.qdrant_store import QdrantStore
from app.settings_store import RuntimeSettings, load_runtime_settings

logger = logging.getLogger(__name__)


class Indexer:
    def __init__(self) -> None:
        self._process: Process | None = None
        self._stop = Event()
        self._lock = Lock()
        self._job_id: UUID | None = None

    def start(self, root: Path) -> UUID:
        with self._lock:
            if self._process and self._process.is_alive():
                if self._stop.is_set():
                    raise RuntimeError("Indexing is stopping. Restart the backend container if it does not stop.")
                raise RuntimeError("Indexing is already running")
            self._stop.clear()
            db = SessionLocal()
            try:
                job = IndexingJob(status="running", started_at=datetime.now(timezone.utc))
                db.add(job)
                db.commit()
                db.refresh(job)
                self._job_id = job.id
                publish_index_event(db)
            finally:
                db.close()
            self._process = Process(target=self._run, args=(self._job_id, root), daemon=True)
            self._process.start()
            return self._job_id

    def stop(self) -> None:
        self._stop.set()
        if self._job_id is None:
            return
        db = SessionLocal()
        try:
            self._update_job(
                db,
                self._job_id,
                status="stopping",
                error_message="Stop requested. The current file may finish before indexing stops.",
            )
        finally:
            db.close()

    def is_active(self) -> bool:
        return bool(self._process and self._process.is_alive())

    def latest_status(self) -> IndexingJob | None:
        db = SessionLocal()
        try:
            self._sync_process_status(db)
            return db.scalars(select(IndexingJob).order_by(IndexingJob.started_at.desc())).first()
        finally:
            db.close()

    def recover_interrupted_jobs(self) -> None:
        db = SessionLocal()
        try:
            interrupted_jobs = db.scalars(
                select(IndexingJob).where(IndexingJob.status.in_(["running", "stopping"]))
            ).all()
            for job in interrupted_jobs:
                job.status = "stopped"
                job.current_file = None
                job.finished_at = datetime.now(timezone.utc)
                job.error_message = "Indexing was interrupted because the backend restarted."
            db.commit()
            publish_index_event(db)
        finally:
            db.close()

    def _run(self, job_id: UUID, root: Path) -> None:
        reset_engine_after_fork()
        db = SessionLocal()
        try:
            meili = MeiliSearchService()
            meili.ensure_index()
            runtime_settings = load_runtime_settings(db)
            qdrant = QdrantStore()
            self._update_job(db, job_id, current_file="Preparing embedding model")
            vector_size = self._embedding_vector_size(runtime_settings)
            qdrant.ensure_collection(vector_size)
            self._update_job(db, job_id, current_file="Scanning knowledge folder")
            files = scan_files(root)
            self._update_job(db, job_id, total_files=len(files))
            seen_paths = {str(item.path) for item in files}
            self._mark_deleted(db, meili, qdrant, job_id, seen_paths)

            for scanned in files:
                if self._stop.is_set():
                    self._update_job(
                        db,
                        job_id,
                        status="stopped",
                        current_file=None,
                        finished_at=datetime.now(timezone.utc),
                    )
                    return
                self._update_job(db, job_id, current_file=str(scanned.path))
                try:
                    self._process_file(db, meili, qdrant, scanned, runtime_settings, vector_size, job_id)
                    self._increment_job(db, job_id, processed=1)
                except Exception as exc:
                    self._record_failure(db, scanned, str(exc))
                    self._increment_job(db, job_id, failed=1)
            self._update_job(
                db,
                job_id,
                status="completed",
                current_file=None,
                finished_at=datetime.now(timezone.utc),
            )
        except Exception as exc:
            self._update_job(
                db,
                job_id,
                status="failed",
                error_message=str(exc),
                finished_at=datetime.now(timezone.utc),
            )
        finally:
            db.close()

    def _sync_process_status(self, db: Session) -> None:
        if not self._process or self._process.is_alive():
            return
        job = db.scalars(select(IndexingJob).order_by(IndexingJob.started_at.desc())).first()
        if not job or job.status not in {"running", "stopping"}:
            return
        job.status = "failed" if self._process.exitcode else "stopped"
        job.current_file = None
        job.finished_at = datetime.now(timezone.utc)
        if self._process.exitcode:
            job.error_message = f"Indexing worker exited unexpectedly with code {self._process.exitcode}."
        else:
            job.error_message = job.error_message or "Indexing worker stopped."
        db.commit()
        publish_index_event(db)

    def _process_file(
        self,
        db: Session,
        meili: MeiliSearchService,
        qdrant: QdrantStore,
        scanned: ScannedFile,
        runtime_settings: RuntimeSettings,
        vector_size: int,
        job_id: UUID,
    ) -> None:
        file_started_at = perf_counter()
        timings: dict[str, float] = {}

        existing = db.scalar(select(FileRecord).where(FileRecord.path == str(scanned.path)))
        qdrant_index_is_current = (
            existing is not None and qdrant.has_file(existing.id, existing.content_hash, vector_size)
        )
        if (
            existing
            and existing.size_bytes == scanned.size_bytes
            and existing.modified_at == scanned.modified_at
            and existing.status == "indexed"
            and qdrant_index_is_current
        ):
            return

        content_hash = file_hash(scanned.path)
        if (
            existing
            and existing.content_hash == content_hash
            and existing.status == "indexed"
        ):
            existing.file_name = scanned.file_name
            existing.extension = scanned.extension
            existing.mime_type = scanned.mime_type
            existing.size_bytes = scanned.size_bytes
            existing.modified_at = scanned.modified_at
            existing.deleted_at = None
            db.commit()
            if not qdrant_index_is_current:
                self._upsert_existing_vectors(db, qdrant, existing, runtime_settings)
            return

        file_record = existing or FileRecord(path=str(scanned.path))
        file_record.file_name = scanned.file_name
        file_record.extension = scanned.extension
        file_record.mime_type = scanned.mime_type
        file_record.size_bytes = scanned.size_bytes
        file_record.modified_at = scanned.modified_at
        file_record.content_hash = content_hash
        file_record.status = "processing"
        file_record.error_message = None
        file_record.deleted_at = None
        db.add(file_record)
        db.commit()
        publish_index_event(db)
        db.refresh(file_record)

        if existing:
            try:
                self._clear_file_indexes(db, meili, qdrant, file_record.id)
            except Exception as exc:
                db.rollback()
                message = f"Failed to clear previous index entries: {exc}"
                file_record.status = "failed"
                file_record.error_message = message[:4000]
                db.commit()
                raise RuntimeError(message) from exc
            db.commit()

        self._update_job(db, job_id, current_file=f"Parsing: {scanned.path}")
        stage_started_at = perf_counter()
        parsed = parse_document(scanned.path)
        timings["parse"] = perf_counter() - stage_started_at

        self._update_job(db, job_id, current_file=f"Chunking: {scanned.path}")
        stage_started_at = perf_counter()
        chunks = [
            FileChunk(
                file_id=file_record.id,
                chunk_index=chunk.chunk_index,
                text=chunk.text,
                text_hash=chunk.text_hash,
                page_number=chunk.page_number,
                section_title=chunk.section_title,
                metadata_json={**(chunk.metadata or {}), **parsed.metadata},
            )
            for chunk in chunk_text(
                parsed.text, runtime_settings.chunk_size, runtime_settings.chunk_overlap
            )
        ]
        timings["chunk"] = perf_counter() - stage_started_at

        self._update_job(db, job_id, current_file=f"Saving chunks: {scanned.path}")
        stage_started_at = perf_counter()
        db.add_all(chunks)
        file_record.status = "indexed"
        db.commit()
        for chunk in chunks:
            db.refresh(chunk)
        timings["db"] = perf_counter() - stage_started_at

        self._update_job(db, job_id, current_file=f"Updating keyword index: {scanned.path}")
        stage_started_at = perf_counter()
        meili.upsert_chunks(file_record, chunks)
        timings["meili"] = perf_counter() - stage_started_at
        try:
            self._update_job(db, job_id, current_file=f"Embedding and updating vector index: {scanned.path}")
            stage_started_at = perf_counter()
            self._upsert_vectors(qdrant, file_record, chunks, runtime_settings, ensure_collection=False)
            timings["vector"] = perf_counter() - stage_started_at
        except Exception as exc:
            message = f"Vector indexing failed: {exc}"[:4000]
            file_record.status = "failed"
            file_record.error_message = message
            db.commit()
            raise RuntimeError(message) from exc
        logger.info(
            "Indexed %s in %.2fs parse=%.2fs chunk=%.2fs db=%.2fs meili=%.2fs vector=%.2fs chunks=%s",
            scanned.path,
            perf_counter() - file_started_at,
            timings.get("parse", 0),
            timings.get("chunk", 0),
            timings.get("db", 0),
            timings.get("meili", 0),
            timings.get("vector", 0),
            len(chunks),
        )

    def _upsert_existing_vectors(
        self,
        db: Session,
        qdrant: QdrantStore,
        file_record: FileRecord,
        runtime_settings: RuntimeSettings,
    ) -> None:
        chunks = db.scalars(
            select(FileChunk)
            .where(FileChunk.file_id == file_record.id)
            .order_by(FileChunk.chunk_index)
        ).all()
        self._upsert_vectors(qdrant, file_record, list(chunks), runtime_settings)
        file_record.status = "indexed"
        file_record.error_message = None
        db.commit()

    def _upsert_vectors(
        self,
        qdrant: QdrantStore,
        file_record: FileRecord,
        chunks: list[FileChunk],
        runtime_settings: RuntimeSettings,
        ensure_collection: bool = True,
    ) -> None:
        if not chunks:
            return
        texts = [chunk.text for chunk in chunks]
        vectors = asyncio.run(LocalEmbeddingClient(runtime_settings).embed(texts))
        qdrant.upsert_chunks(file_record, chunks, vectors, ensure_collection=ensure_collection)

    def _embedding_vector_size(self, runtime_settings: RuntimeSettings) -> int:
        vector = asyncio.run(LocalEmbeddingClient(runtime_settings).embed(["dimension check"]))[0]
        return len(vector)

    def _record_failure(self, db: Session, scanned: ScannedFile, message: str) -> None:
        file_record = db.scalar(select(FileRecord).where(FileRecord.path == str(scanned.path)))
        if not file_record:
            file_record = FileRecord(path=str(scanned.path))
        file_record.file_name = scanned.file_name
        file_record.extension = scanned.extension
        file_record.mime_type = scanned.mime_type
        file_record.size_bytes = scanned.size_bytes
        file_record.modified_at = scanned.modified_at
        file_record.content_hash = file_record.content_hash or self._safe_content_hash(scanned.path)
        file_record.status = "failed"
        file_record.error_message = message[:4000]
        db.add(file_record)
        db.commit()

    def _safe_content_hash(self, path: Path) -> str:
        try:
            return file_hash(path)
        except Exception:
            return ""

    def _mark_deleted(
        self,
        db: Session,
        meili: MeiliSearchService,
        qdrant: QdrantStore,
        job_id: UUID,
        seen_paths: set[str],
    ) -> None:
        records = db.scalars(select(FileRecord).where(FileRecord.deleted_at.is_(None))).all()
        for record in records:
            if record.path not in seen_paths:
                record_id = record.id
                path = record.path
                try:
                    self._clear_file_indexes(db, meili, qdrant, record_id)
                    record.status = "deleted"
                    record.deleted_at = datetime.now(timezone.utc)
                    record.error_message = None
                    db.commit()
                except Exception as exc:
                    db.rollback()
                    failed_record = db.get(FileRecord, record_id)
                    if failed_record:
                        failed_record.status = "failed"
                        failed_record.error_message = (
                            f"Deleted file cleanup failed for {path}: {exc}"
                        )[:4000]
                        db.commit()
                    self._increment_job(db, job_id, failed=1)
                    self._update_job(
                        db,
                        job_id,
                        error_message="Some deleted files could not be removed from indexes. Check failed files.",
                    )

    def _clear_file_indexes(
        self,
        db: Session,
        meili: MeiliSearchService,
        qdrant: QdrantStore,
        file_id: UUID,
    ) -> None:
        db.query(FileChunk).filter(FileChunk.file_id == file_id).delete(synchronize_session=False)
        meili.delete_file(file_id)
        qdrant.delete_file(file_id)

    def _update_job(self, db: Session, job_id: UUID, **values: object) -> None:
        job = db.get(IndexingJob, job_id)
        if not job:
            return
        for key, value in values.items():
            setattr(job, key, value)
        db.commit()
        publish_index_event(db)

    def _increment_job(self, db: Session, job_id: UUID, processed: int = 0, failed: int = 0) -> None:
        job = db.get(IndexingJob, job_id)
        if not job:
            return
        job.processed_files += processed
        job.failed_files += failed
        db.commit()
        publish_index_event(db)


indexer = Indexer()
