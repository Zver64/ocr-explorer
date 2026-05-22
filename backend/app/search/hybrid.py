import logging
from uuid import UUID

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import FileRecord
from app.rag.embeddings import LocalEmbeddingClient
from app.schemas.api import SearchResult
from app.search.meili import MeiliSearchService
from app.search.qdrant_store import QdrantStore
from app.settings_store import load_runtime_settings

logger = logging.getLogger(__name__)


def exact_search(
    db: Session, query: str, filters: dict | None = None, limit: int = 8
) -> list[SearchResult]:
    keyword_hits = MeiliSearchService().search(query, limit=limit, filters=filters)
    active_file_ids = _active_file_ids(db, keyword_hits)
    results: list[SearchResult] = []

    for rank, hit in enumerate(keyword_hits):
        file_id = _parse_uuid(hit.get("file_id"))
        chunk_id = _parse_uuid(hit.get("id"))
        if file_id not in active_file_ids or chunk_id is None:
            continue
        results.append(
            SearchResult(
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
        )

    return results[:limit]


async def semantic_search(
    db: Session, query: str, filters: dict | None = None, limit: int = 8
) -> list[SearchResult]:
    runtime_settings = load_runtime_settings(db)
    search_filters = {**(filters or {}), "score_threshold": runtime_settings.vector_score_threshold}
    vector_hits: list[dict] = []
    if runtime_settings.embedding_model:
        try:
            query_vector = (await LocalEmbeddingClient(runtime_settings).embed([query]))[0]
            vector_hits = QdrantStore().search(query_vector, limit=limit, filters=search_filters)
        except (RuntimeError, httpx.HTTPError) as exc:
            logger.warning("Vector search unavailable: %s", exc)

    active_file_ids = _active_file_ids(db, vector_hits)
    results: list[SearchResult] = []
    for hit in vector_hits:
        file_id = _parse_uuid(hit.get("file_id"))
        chunk_id = _parse_uuid(hit.get("id"))
        if file_id not in active_file_ids or chunk_id is None:
            continue
        results.append(
            SearchResult(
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
        )

    return results[:limit]


def _active_file_ids(db: Session, hits: list[dict]) -> set[UUID]:
    file_ids = {
        file_id
        for hit in hits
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
