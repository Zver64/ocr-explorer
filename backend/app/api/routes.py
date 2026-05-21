from pathlib import Path
from uuid import UUID

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.config import settings
from app.db.models import FileChunk, FileRecord
from app.db.session import SessionLocal, get_db
from app.indexing.indexer import indexer
from app.schemas.api import (
    AppSettings,
    IndexStatus,
    KnowledgeFileListRequest,
    KnowledgeFileListResponse,
    KnowledgeSearchRequest,
    KnowledgeSearchResponse,
    ProviderModel,
    ProviderModelsResponse,
    SearchResult,
)
from app.search.files import list_indexed_files
from app.search.hybrid import hybrid_search
from app.search.meili import MeiliSearchService
from app.search.qdrant_store import QdrantStore
from app.settings_store import load_runtime_settings, save_runtime_settings, to_api_settings
from app.tools import TOOL_BASE_PATH, TOOL_DEFINITIONS
from app.tools.contract import build_tool_openapi, build_tool_server_info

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


@router.post("/settings/check-embeddings")
async def check_embeddings(db: Session = Depends(get_db)) -> dict:
    runtime = load_runtime_settings(db)
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.get(f"{runtime.embedding_base_url.rstrip('/')}/models")
            response.raise_for_status()
        return {"status": "ok"}
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Embedding endpoint unavailable: {exc}") from exc


@router.get("/embedding/models", response_model=ProviderModelsResponse)
async def embedding_models(
    base_url: str | None = None,
    db: Session = Depends(get_db),
) -> ProviderModelsResponse:
    runtime = load_runtime_settings(db)
    url = (base_url or runtime.embedding_base_url).rstrip("/")
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.get(f"{url}/models")
            response.raise_for_status()
        payload = response.json()
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Cannot load models from provider: {exc}") from exc

    models = [
        ProviderModel(id=item.get("id", ""), owned_by=item.get("owned_by"))
        for item in payload.get("data", [])
        if item.get("id")
    ]
    return ProviderModelsResponse(models=models)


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
    db: Session = Depends(get_db),
) -> list[SearchResult]:
    filters: dict = {}
    if type:
        filters["file_type"] = type
    if folder:
        filters["folder"] = folder
    hits = MeiliSearchService().search(q, limit=limit, filters=filters)
    file_ids = [UUID(hit["file_id"]) for hit in hits if hit.get("file_id")]
    active_file_ids = set()
    if file_ids:
        active_file_ids = set(
            db.scalars(
                select(FileRecord.id).where(
                    FileRecord.id.in_(file_ids),
                    FileRecord.status == "indexed",
                    FileRecord.deleted_at.is_(None),
                )
            ).all()
        )
    results = []
    for hit in hits:
        file_id = UUID(hit["file_id"])
        if file_id not in active_file_ids:
            continue
        if folder and folder not in hit.get("path", ""):
            continue
        results.append(
            SearchResult(
                file_id=file_id,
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


@router.post(f"{TOOL_BASE_PATH}/search", response_model=KnowledgeSearchResponse)
async def tool_search(
    payload: KnowledgeSearchRequest,
    db: Session = Depends(get_db),
) -> KnowledgeSearchResponse:
    filters = {"file_type": payload.file_type} if payload.file_type else {}
    try:
        results = await hybrid_search(db, payload.query, filters, payload.limit)
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=503, detail=f"Embedding endpoint unavailable: {exc}") from exc
    return KnowledgeSearchResponse(results=results)


@router.post(f"{TOOL_BASE_PATH}/files", response_model=KnowledgeFileListResponse)
def tool_files(payload: KnowledgeFileListRequest, db: Session = Depends(get_db)) -> KnowledgeFileListResponse:
    files = list_indexed_files(db, payload.file_type, payload.limit)
    return KnowledgeFileListResponse(files=files)


@router.get(TOOL_BASE_PATH)
def tool_server_root() -> dict:
    return build_tool_server_info(TOOL_BASE_PATH, TOOL_DEFINITIONS)


@router.get(f"{TOOL_BASE_PATH}/openapi.json", include_in_schema=False)
def tool_openapi(request: Request) -> dict:
    base_url = str(request.base_url).rstrip("/")
    return build_tool_openapi(
        base_url,
        TOOL_BASE_PATH,
        TOOL_DEFINITIONS,
        [
            KnowledgeFileListRequest,
            KnowledgeFileListResponse,
            KnowledgeSearchRequest,
            KnowledgeSearchResponse,
        ],
    )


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
