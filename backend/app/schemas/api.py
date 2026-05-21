from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class AppSettings(BaseModel):
    knowledge_base_path: str
    llm_base_url: str
    llm_model: str
    embedding_model: str
    chunk_size: int
    chunk_overlap: int
    ocr_backend: str


class LLMModel(BaseModel):
    id: str
    owned_by: str | None = None


class LLMModelsResponse(BaseModel):
    models: list[LLMModel]


class IndexStatus(BaseModel):
    status: str
    total_files: int = 0
    processed_files: int = 0
    failed_files: int = 0
    current_file: str | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None
    error_message: str | None = None


class SearchResult(BaseModel):
    file_id: UUID
    chunk_id: UUID | None = None
    file_name: str
    path: str
    extension: str
    page: int | None = None
    section: str | None = None
    snippet: str
    score: float | None = None


class ChatRequest(BaseModel):
    message: str
    filters: dict = Field(default_factory=dict)
    top_k: int = 8


class Source(BaseModel):
    file_name: str
    path: str
    page: int | None = None
    chunk: str
    score: float | None = None


class ChatResponse(BaseModel):
    answer: str
    sources: list[Source]
