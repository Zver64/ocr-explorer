from sqlalchemy.orm import Session

from app.db.models import FileChunk, FileRecord, IndexingJob
from app.search.meili import MeiliSearchService
from app.search.qdrant_store import QdrantStore
from app.indexing.events import publish_index_event
from app.settings_store import RuntimeSettings


INDEX_SETTING_KEYS = (
    "knowledge_base_path",
    "embedding_base_url",
    "embedding_model",
    "chunk_size",
    "chunk_overlap",
)


def index_settings_changed(before: RuntimeSettings, after: object) -> bool:
    return any(_setting_value(before, key) != _setting_value(after, key) for key in INDEX_SETTING_KEYS)


def _setting_value(settings: object, key: str) -> str:
    return str(getattr(settings, key))


def reset_indexes(db: Session) -> None:
    db.query(FileChunk).delete(synchronize_session=False)
    db.query(FileRecord).delete(synchronize_session=False)
    db.query(IndexingJob).delete(synchronize_session=False)
    db.commit()
    publish_index_event(db)

    MeiliSearchService().reset_index()
    QdrantStore().reset_collection()
