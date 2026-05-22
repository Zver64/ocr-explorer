from functools import lru_cache
from pathlib import Path

from pydantic import AliasChoices
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_port: int = 8000
    knowledge_base_path: str = ""
    synced_knowledge_path: Path = Path("/app/data/synced-knowledge")

    postgres_host: str = "postgres"
    postgres_port: int = 5432
    postgres_db: str = "knowledge_assistant"
    postgres_user: str = "app"
    postgres_password: str = "app"

    meilisearch_host: str = "http://meilisearch:7700"
    meili_master_key: str = "local_dev_key"

    qdrant_host: str = "http://qdrant:6333"
    qdrant_collection: str = "knowledge_chunks"
    vector_score_threshold: float = 0.34

    embedding_base_url: str = Field(
        default="http://host.docker.internal:1234/v1",
        validation_alias=AliasChoices("EMBEDDING_BASE_URL", "LLM_BASE_URL"),
    )
    embedding_model: str = ""

    chunk_size: int = 1000
    chunk_overlap: int = 150
    ocr_backend: str = "docling"
    docling_do_ocr: bool = True
    docling_do_table_structure: bool = False
    docling_artifacts_path: Path | None = None

    tool_base_path: str = "/tools"

    cors_origins: list[str] = Field(
        default_factory=lambda: [
            "http://localhost:3000",
            "http://127.0.0.1:3000",
            "http://localhost:3001",
            "http://127.0.0.1:3001",
            "http://localhost:3002",
            "http://127.0.0.1:3002",
            "http://localhost:8080",
            "http://127.0.0.1:8080",
        ]
    )

    @property
    def database_url(self) -> str:
        return (
            f"postgresql+psycopg2://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
