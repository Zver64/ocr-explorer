from pathlib import Path
from uuid import UUID

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.config import settings
from app.db.models import FileChunk, FileRecord
from app.db.session import SessionLocal, get_db
from app.indexing.indexer import indexer
from app.rag.llm import LocalLLMClient
from app.rag.retrieval import hybrid_retrieve
from app.schemas.api import (
    AppSettings,
    ChatRequest,
    ChatResponse,
    IndexStatus,
    LLMModel,
    LLMModelsResponse,
    SearchResult,
)
from app.search.meili import MeiliSearchService
from app.search.qdrant_store import QdrantStore
from app.settings_store import load_runtime_settings, save_runtime_settings, to_api_settings

router = APIRouter()


@router.get("/health")
def health() -> dict:
    services = {"backend": "ok", "postgres": "unknown", "meilisearch": "unknown", "qdrant": "unknown"}
    try:
        with SessionLocal() as db:
            db.execute(text("SELECT 1"))
        services["postgres"] = "ok"
    except Exception as exc:
        services["postgres"] = f"error: {exc}"
    try:
        MeiliSearchService().client.health()
        services["meilisearch"] = "ok"
    except Exception as exc:
        services["meilisearch"] = f"error: {exc}"
    try:
        QdrantStore().client.get_collections()
        services["qdrant"] = "ok"
    except Exception as exc:
        services["qdrant"] = f"error: {exc}"
    return {"status": "ok", "services": services}


@router.get("/settings", response_model=AppSettings)
def get_settings(db: Session = Depends(get_db)) -> AppSettings:
    return to_api_settings(load_runtime_settings(db))


@router.post("/settings", response_model=AppSettings)
def update_settings(payload: AppSettings, db: Session = Depends(get_db)) -> AppSettings:
    runtime = save_runtime_settings(db, payload)
    return to_api_settings(runtime)


@router.post("/settings/check-llm")
async def check_llm(db: Session = Depends(get_db)) -> dict:
    runtime = load_runtime_settings(db)
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.get(f"{runtime.llm_base_url.rstrip('/')}/models")
            response.raise_for_status()
        return {"status": "ok"}
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"LLM endpoint unavailable: {exc}") from exc


@router.get("/llm/models", response_model=LLMModelsResponse)
async def llm_models(
    base_url: str | None = None,
    db: Session = Depends(get_db),
) -> LLMModelsResponse:
    runtime = load_runtime_settings(db)
    url = (base_url or runtime.llm_base_url).rstrip("/")
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.get(f"{url}/models")
            response.raise_for_status()
        payload = response.json()
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Cannot load models from provider: {exc}") from exc

    models = [
        LLMModel(id=item.get("id", ""), owned_by=item.get("owned_by"))
        for item in payload.get("data", [])
        if item.get("id")
    ]
    return LLMModelsResponse(models=models)


@router.post("/index/start")
def start_indexing(db: Session = Depends(get_db)) -> dict:
    runtime = load_runtime_settings(db)
    if not runtime.embedding_model:
        raise HTTPException(status_code=400, detail="Select an embedding model before indexing.")
    try:
        job_id = indexer.start(Path(runtime.knowledge_base_path))
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"job_id": str(job_id), "status": "running"}


@router.post("/index/stop")
def stop_indexing() -> dict:
    indexer.stop()
    return {"status": "stopping"}


@router.get("/index/status", response_model=IndexStatus)
def index_status() -> IndexStatus:
    job = indexer.latest_status()
    if not job:
        return IndexStatus(status="idle")
    return IndexStatus(
        status=job.status,
        total_files=job.total_files,
        processed_files=job.processed_files,
        failed_files=job.failed_files,
        current_file=job.current_file,
        started_at=job.started_at,
        finished_at=job.finished_at,
        error_message=job.error_message,
    )


@router.get("/index/files")
def indexed_files(
    status: str | None = None, limit: int = Query(default=100, ge=1, le=500), db: Session = Depends(get_db)
) -> list[dict]:
    stmt = select(FileRecord).order_by(FileRecord.updated_at.desc()).limit(limit)
    if status:
        stmt = select(FileRecord).where(FileRecord.status == status).order_by(FileRecord.updated_at.desc()).limit(limit)
    rows = db.scalars(stmt).all()
    return [
        {
            "id": str(row.id),
            "path": row.path,
            "file_name": row.file_name,
            "extension": row.extension,
            "status": row.status,
            "error_message": row.error_message,
            "updated_at": row.updated_at,
        }
        for row in rows
    ]


@router.get("/search", response_model=list[SearchResult])
def search(
    q: str,
    type: str | None = None,
    folder: str | None = None,
    limit: int = Query(default=20, ge=1, le=100),
) -> list[SearchResult]:
    filters: dict = {}
    if type:
        filters["file_type"] = type
    if folder:
        filters["folder"] = folder
    hits = MeiliSearchService().search(q, limit=limit, filters=filters)
    results = []
    for hit in hits:
        if folder and folder not in hit.get("path", ""):
            continue
        results.append(
            SearchResult(
                file_id=UUID(hit["file_id"]),
                chunk_id=UUID(hit["id"]),
                file_name=hit["file_name"],
                path=hit["path"],
                extension=hit["extension"],
                page=hit.get("page"),
                section=hit.get("section"),
                snippet=hit.get("_formatted", {}).get("text") or hit.get("text", ""),
                score=hit.get("_rankingScore"),
            )
        )
    return results


@router.post("/chat", response_model=ChatResponse)
async def chat(payload: ChatRequest, db: Session = Depends(get_db)) -> ChatResponse:
    runtime_settings = load_runtime_settings(db)
    if not runtime_settings.llm_model:
        raise HTTPException(status_code=400, detail="Select an LLM model before using chat.")
    try:
        sources = await hybrid_retrieve(db, payload.message, payload.filters, payload.top_k)
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=503, detail=f"Embedding endpoint unavailable: {exc}") from exc
    if not sources:
        return ChatResponse(answer="В базе знаний не найдено релевантных фрагментов.", sources=[])
    contexts = [
        f"[{index + 1}] {source.path}"
        f"{f' page {source.page}' if source.page else ''}\n{source.chunk}"
        for index, source in enumerate(sources)
    ]
    try:
        answer = await LocalLLMClient(runtime_settings).chat(payload.message, contexts)
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=503, detail=f"LLM endpoint unavailable: {exc}") from exc
    return ChatResponse(answer=answer, sources=sources)


@router.get("/files/{file_id}")
def get_file(file_id: UUID, db: Session = Depends(get_db)) -> dict:
    file = db.get(FileRecord, file_id)
    if not file:
        raise HTTPException(status_code=404, detail="File not found")
    return {
        "id": str(file.id),
        "path": file.path,
        "file_name": file.file_name,
        "extension": file.extension,
        "mime_type": file.mime_type,
        "size_bytes": file.size_bytes,
        "modified_at": file.modified_at,
        "status": file.status,
        "error_message": file.error_message,
    }


@router.get("/files/{file_id}/chunks")
def get_file_chunks(file_id: UUID, db: Session = Depends(get_db)) -> list[dict]:
    chunks = db.scalars(
        select(FileChunk).where(FileChunk.file_id == file_id).order_by(FileChunk.chunk_index)
    ).all()
    return [
        {
            "id": str(chunk.id),
            "chunk_index": chunk.chunk_index,
            "text": chunk.text,
            "page_number": chunk.page_number,
            "section_title": chunk.section_title,
            "metadata": chunk.metadata_json,
        }
        for chunk in chunks
    ]


@router.get("/files/{file_id}/preview")
def get_file_preview(file_id: UUID, db: Session = Depends(get_db)) -> dict:
    file = db.get(FileRecord, file_id)
    if not file:
        raise HTTPException(status_code=404, detail="File not found")
    chunks = db.scalars(
        select(FileChunk).where(FileChunk.file_id == file_id).order_by(FileChunk.chunk_index).limit(5)
    ).all()
    return {
        "file": {"id": str(file.id), "file_name": file.file_name, "path": file.path},
        "preview": "\n\n".join(chunk.text for chunk in chunks),
    }
