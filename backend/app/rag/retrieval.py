from sqlalchemy.orm import Session

from app.rag.llm import LocalLLMClient
from app.search.meili import MeiliSearchService
from app.search.qdrant_store import QdrantStore
from app.schemas.api import Source
from app.settings_store import load_runtime_settings


async def hybrid_retrieve(
    db: Session, question: str, filters: dict | None = None, top_k: int = 8
) -> list[Source]:
    runtime_settings = load_runtime_settings(db)
    keyword_hits = MeiliSearchService().search(question, limit=top_k, filters=filters)
    query_vector = (await LocalLLMClient(runtime_settings).embed([question]))[0]
    try:
        vector_hits = QdrantStore().search(query_vector, limit=top_k, filters=filters)
    except Exception:
        vector_hits = []

    merged: dict[str, Source] = {}
    for rank, hit in enumerate(keyword_hits):
        key = hit["id"]
        merged[key] = Source(
            file_name=hit["file_name"],
            path=hit["path"],
            page=hit.get("page"),
            chunk=hit.get("_formatted", {}).get("text") or hit.get("text", ""),
            score=1.0 - rank * 0.01,
        )
    for hit in vector_hits:
        key = f"{hit.get('file_id')}:{hit.get('chunk_index')}"
        if key in merged:
            continue
        merged[key] = Source(
            file_name=hit.get("file_name", ""),
            path=hit.get("path", ""),
            page=hit.get("page"),
            chunk=hit.get("text", ""),
            score=hit.get("score"),
        )

    return list(merged.values())[:top_k]
