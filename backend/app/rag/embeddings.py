import httpx

from app.db.session import SessionLocal
from app.settings_store import RuntimeSettings, load_runtime_settings


class LocalEmbeddingClient:
    def __init__(self, runtime_settings: RuntimeSettings | None = None) -> None:
        if runtime_settings is None:
            with SessionLocal() as db:
                runtime_settings = load_runtime_settings(db)
        self.settings = runtime_settings
        self.base_url = runtime_settings.embedding_base_url.rstrip("/")

    async def embed(self, texts: list[str], timeout: float = 120) -> list[list[float]]:
        if not self.settings.embedding_model:
            raise RuntimeError("Embedding model is not selected")
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.post(
                f"{self.base_url}/embeddings",
                json={"model": self.settings.embedding_model, "input": texts},
            )
            response.raise_for_status()
            data = response.json()["data"]
            return [item["embedding"] for item in data]
