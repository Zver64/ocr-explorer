from dataclasses import dataclass
from pathlib import Path

from sqlalchemy.orm import Session

from app.config import settings
from app.db.models import AppSetting
from app.schemas.api import AppSettings


LEGACY_CONTAINER_KNOWLEDGE_PATH = str(Path("/data") / "knowledge")


@dataclass(frozen=True)
class RuntimeSettings:
    knowledge_base_path: str
    embedding_base_url: str
    embedding_model: str
    chunk_size: int
    chunk_overlap: int
    vector_score_threshold: float


def default_runtime_settings() -> RuntimeSettings:
    return RuntimeSettings(
        knowledge_base_path=settings.knowledge_base_path,
        embedding_base_url=settings.embedding_base_url,
        embedding_model=settings.embedding_model,
        chunk_size=settings.chunk_size,
        chunk_overlap=settings.chunk_overlap,
        vector_score_threshold=settings.vector_score_threshold,
    )


def load_runtime_settings(db: Session) -> RuntimeSettings:
    defaults = default_runtime_settings()
    rows = {row.key: row.value for row in db.query(AppSetting).all()}
    return RuntimeSettings(
        knowledge_base_path=normalize_knowledge_base_path(
            rows.get("knowledge_base_path", defaults.knowledge_base_path)
        ),
        embedding_base_url=rows.get(
            "embedding_base_url",
            rows.get("llm_base_url", defaults.embedding_base_url),
        ),
        embedding_model=rows.get("embedding_model", defaults.embedding_model),
        chunk_size=int(rows.get("chunk_size", str(defaults.chunk_size))),
        chunk_overlap=int(rows.get("chunk_overlap", str(defaults.chunk_overlap))),
        vector_score_threshold=float(
            rows.get("vector_score_threshold", str(defaults.vector_score_threshold))
        ),
    )


def save_runtime_settings(db: Session, payload: AppSettings) -> RuntimeSettings:
    values = {
        "knowledge_base_path": normalize_knowledge_base_path(payload.knowledge_base_path),
        "embedding_base_url": payload.embedding_base_url,
        "embedding_model": payload.embedding_model,
        "chunk_size": str(payload.chunk_size),
        "chunk_overlap": str(payload.chunk_overlap),
        "vector_score_threshold": str(payload.vector_score_threshold),
    }
    for key, value in values.items():
        row = db.get(AppSetting, key)
        if row is None:
            row = AppSetting(key=key, value=value)
            db.add(row)
        else:
            row.value = value
    db.commit()
    return load_runtime_settings(db)


def to_api_settings(runtime: RuntimeSettings) -> AppSettings:
    return AppSettings(
        knowledge_base_path=runtime.knowledge_base_path,
        embedding_base_url=runtime.embedding_base_url,
        embedding_model=runtime.embedding_model,
        chunk_size=runtime.chunk_size,
        chunk_overlap=runtime.chunk_overlap,
        vector_score_threshold=runtime.vector_score_threshold,
    )


def normalize_knowledge_base_path(value: str | Path) -> str:
    path = str(value).strip()
    if path == LEGACY_CONTAINER_KNOWLEDGE_PATH:
        return ""
    return path
