import asyncio
from datetime import datetime, timezone
from multiprocessing import Event, Process
from pathlib import Path
from threading import Lock
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.db.models import FileChunk, FileRecord, IndexingJob
from app.db.session import SessionLocal, reset_engine_after_fork
from app.indexing.chunking import chunk_text
from app.indexing.file_scanner import ScannedFile, scan_files
from app.parsers.dispatcher import parse_document
from app.rag.llm import LocalLLMClient
from app.search.meili import MeiliSearchService
from app.search.qdrant_store import QdrantStore
from app.settings_store import RuntimeSettings, load_runtime_settings


class Indexer:
    def __init__(self) -> None:
        self._process: Process | None = None
        self._stop = Event()
        self._lock = Lock()
        self._job_id: UUID | None = None

    def start(self, root: Path | None = None) -> UUID:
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
            finally:
                db.close()
            self._process = Process(
                target=self._run, args=(self._job_id, root or settings.knowledge_base_path), daemon=True
            )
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
        finally:
            db.close()

    def _run(self, job_id: UUID, root: Path) -> None:
        reset_engine_after_fork()
        db = SessionLocal()
        try:
            meili = MeiliSearchService()
            meili.ensure_index()
            runtime_settings = load_runtime_settings(db)
            files = scan_files(root)
            self._update_job(db, job_id, total_files=len(files))
            seen_paths = {str(item.path) for item in files}
            self._mark_deleted(db, seen_paths)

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
                    self._process_file(db, meili, scanned, runtime_settings)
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

    def _process_file(
        self,
        db: Session,
        meili: MeiliSearchService,
        scanned: ScannedFile,
        runtime_settings: RuntimeSettings,
    ) -> None:
        existing = db.scalar(select(FileRecord).where(FileRecord.path == str(scanned.path)))
        if existing and existing.content_hash == scanned.content_hash and existing.status == "indexed":
            return

        file_record = existing or FileRecord(path=str(scanned.path))
        file_record.file_name = scanned.file_name
        file_record.extension = scanned.extension
        file_record.mime_type = scanned.mime_type
        file_record.size_bytes = scanned.size_bytes
        file_record.modified_at = scanned.modified_at
        file_record.content_hash = scanned.content_hash
        file_record.status = "processing"
        file_record.error_message = None
        file_record.deleted_at = None
        db.add(file_record)
        db.commit()
        db.refresh(file_record)

        if existing:
            db.query(FileChunk).filter(FileChunk.file_id == file_record.id).delete()
            try:
                meili.delete_file(file_record.id)
                QdrantStore().delete_file(file_record.id)
            except Exception:
                pass
            db.commit()

        parsed = parse_document(scanned.path)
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
        db.add_all(chunks)
        file_record.status = "indexed"
        db.commit()
        for chunk in chunks:
            db.refresh(chunk)

        meili.upsert_chunks(file_record, chunks)
        try:
            self._upsert_vectors(file_record, chunks, runtime_settings)
        except Exception as exc:
            message = f"Vector indexing failed; keyword index is available: {exc}"[:4000]
            file_record.status = "failed"
            file_record.error_message = message
            db.commit()
            raise RuntimeError(message) from exc

    def _upsert_vectors(
        self,
        file_record: FileRecord,
        chunks: list[FileChunk],
        runtime_settings: RuntimeSettings,
    ) -> None:
        if not chunks:
            return
        texts = [chunk.text for chunk in chunks]
        vectors = asyncio.run(LocalLLMClient(runtime_settings).embed(texts))
        QdrantStore().upsert_chunks(file_record, chunks, vectors)

    def _record_failure(self, db: Session, scanned: ScannedFile, message: str) -> None:
        file_record = db.scalar(select(FileRecord).where(FileRecord.path == str(scanned.path)))
        if not file_record:
            file_record = FileRecord(path=str(scanned.path))
        file_record.file_name = scanned.file_name
        file_record.extension = scanned.extension
        file_record.mime_type = scanned.mime_type
        file_record.size_bytes = scanned.size_bytes
        file_record.modified_at = scanned.modified_at
        file_record.content_hash = scanned.content_hash
        file_record.status = "failed"
        file_record.error_message = message[:4000]
        db.add(file_record)
        db.commit()

    def _mark_deleted(self, db: Session, seen_paths: set[str]) -> None:
        records = db.scalars(select(FileRecord).where(FileRecord.deleted_at.is_(None))).all()
        for record in records:
            if record.path not in seen_paths:
                record.status = "deleted"
                record.deleted_at = datetime.now(timezone.utc)
        db.commit()

    def _update_job(self, db: Session, job_id: UUID, **values: object) -> None:
        job = db.get(IndexingJob, job_id)
        if not job:
            return
        for key, value in values.items():
            setattr(job, key, value)
        db.commit()

    def _increment_job(self, db: Session, job_id: UUID, processed: int = 0, failed: int = 0) -> None:
        job = db.get(IndexingJob, job_id)
        if not job:
            return
        job.processed_files += processed
        job.failed_files += failed
        db.commit()


indexer = Indexer()
