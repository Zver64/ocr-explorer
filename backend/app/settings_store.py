from dataclasses import dataclass
from pathlib import Path

from sqlalchemy.orm import Session

from app.config import settings
from app.db.models import AppSetting
from app.schemas.api import AppSettings


@dataclass(frozen=True)
class RuntimeSettings:
    knowledge_base_path: Path
    llm_base_url: str
    llm_model: str
    embedding_model: str
    chunk_size: int
    chunk_overlap: int
    ocr_backend: str


def default_runtime_settings() -> RuntimeSettings:
    return RuntimeSettings(
        knowledge_base_path=settings.knowledge_base_path,
        llm_base_url=settings.llm_base_url,
        llm_model=settings.llm_model,
        embedding_model=settings.embedding_model,
        chunk_size=settings.chunk_size,
        chunk_overlap=settings.chunk_overlap,
        ocr_backend=settings.ocr_backend,
    )


def load_runtime_settings(db: Session) -> RuntimeSettings:
    defaults = default_runtime_settings()
    rows = {row.key: row.value for row in db.query(AppSetting).all()}
    return RuntimeSettings(
        knowledge_base_path=Path(rows.get("knowledge_base_path", str(defaults.knowledge_base_path))),
        llm_base_url=rows.get("llm_base_url", defaults.llm_base_url),
        llm_model=rows.get("llm_model", defaults.llm_model),
        embedding_model=rows.get("embedding_model", defaults.embedding_model),
        chunk_size=int(rows.get("chunk_size", str(defaults.chunk_size))),
        chunk_overlap=int(rows.get("chunk_overlap", str(defaults.chunk_overlap))),
        ocr_backend=rows.get("ocr_backend", defaults.ocr_backend),
    )


def save_runtime_settings(db: Session, payload: AppSettings) -> RuntimeSettings:
    values = {
        "knowledge_base_path": payload.knowledge_base_path,
        "llm_base_url": payload.llm_base_url,
        "llm_model": payload.llm_model,
        "embedding_model": payload.embedding_model,
        "chunk_size": str(payload.chunk_size),
        "chunk_overlap": str(payload.chunk_overlap),
        "ocr_backend": payload.ocr_backend,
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
        knowledge_base_path=str(runtime.knowledge_base_path),
        llm_base_url=runtime.llm_base_url,
        llm_model=runtime.llm_model,
        embedding_model=runtime.embedding_model,
        chunk_size=runtime.chunk_size,
        chunk_overlap=runtime.chunk_overlap,
        ocr_backend=runtime.ocr_backend,
    )
