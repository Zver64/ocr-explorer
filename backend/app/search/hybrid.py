from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import FileRecord
from app.rag.embeddings import LocalEmbeddingClient
from app.schemas.api import SearchResult
from app.search.meili import MeiliSearchService
from app.search.qdrant_store import QdrantStore
from app.settings_store import load_runtime_settings


async def hybrid_search(
    db: Session, query: str, filters: dict | None = None, limit: int = 8
) -> list[SearchResult]:
    runtime_settings = load_runtime_settings(db)
    keyword_hits = MeiliSearchService().search(query, limit=limit, filters=filters)
    vector_hits = []
    if runtime_settings.embedding_model:
        query_vector = (await LocalEmbeddingClient(runtime_settings).embed([query]))[0]
        try:
            vector_hits = QdrantStore().search(query_vector, limit=limit, filters=filters)
        except Exception:
            vector_hits = []

    active_file_ids = _active_file_ids(db, keyword_hits, vector_hits)
    merged: dict[str, SearchResult] = {}

    for rank, hit in enumerate(keyword_hits):
        file_id = _parse_uuid(hit.get("file_id"))
        chunk_id = _parse_uuid(hit.get("id"))
        if file_id not in active_file_ids or chunk_id is None:
            continue
        merged[str(chunk_id)] = SearchResult(
            file_id=file_id,
            chunk_id=chunk_id,
            file_name=hit["file_name"],
            path=hit["path"],
            extension=hit["extension"],
            page=hit.get("page"),
            section=hit.get("section"),
            snippet=hit.get("_formatted", {}).get("text") or hit.get("text", ""),
            score=1.0 - rank * 0.01,
        )

    for hit in vector_hits:
        file_id = _parse_uuid(hit.get("file_id"))
        chunk_id = _parse_uuid(hit.get("id"))
        if file_id not in active_file_ids or chunk_id is None:
            continue
        key = str(chunk_id)
        if key in merged:
            continue
        merged[key] = SearchResult(
            file_id=file_id,
            chunk_id=chunk_id,
            file_name=hit.get("file_name", ""),
            path=hit.get("path", ""),
            extension=hit.get("extension", ""),
            page=hit.get("page"),
            section=hit.get("section"),
            snippet=hit.get("text", ""),
            score=hit.get("score"),
        )

    return list(merged.values())[:limit]


def _active_file_ids(db: Session, keyword_hits: list[dict], vector_hits: list[dict]) -> set[UUID]:
    file_ids = {
        file_id
        for hit in [*keyword_hits, *vector_hits]
        if (file_id := _parse_uuid(hit.get("file_id"))) is not None
    }
    if not file_ids:
        return set()
    return set(
        db.scalars(
            select(FileRecord.id).where(
                FileRecord.id.in_(file_ids),
                FileRecord.status == "indexed",
                FileRecord.deleted_at.is_(None),
            )
        ).all()
    )


def _parse_uuid(value: object) -> UUID | None:
    if not isinstance(value, str):
        return None
    try:
        return UUID(value)
    except ValueError:
        return None
