import httpx

from app.config import settings
from app.db.session import SessionLocal
from app.settings_store import RuntimeSettings, load_runtime_settings


class LocalLLMClient:
    def __init__(self, runtime_settings: RuntimeSettings | None = None) -> None:
        if runtime_settings is None:
            with SessionLocal() as db:
                runtime_settings = load_runtime_settings(db)
        self.settings = runtime_settings
        self.base_url = runtime_settings.llm_base_url.rstrip("/")

    async def embed(self, texts: list[str]) -> list[list[float]]:
        if not self.settings.embedding_model:
            raise RuntimeError("Embedding model is not selected")
        async with httpx.AsyncClient(timeout=120) as client:
            response = await client.post(
                f"{self.base_url}/embeddings",
                json={"model": self.settings.embedding_model, "input": texts},
            )
            response.raise_for_status()
            data = response.json()["data"]
            return [item["embedding"] for item in data]

    async def chat(self, question: str, contexts: list[str]) -> str:
        context_text = "\n\n".join(contexts)
        system = (
            "You answer only from the provided local knowledge base fragments. "
            "If the answer is not present, say that the data was not found. "
            "Keep answers concise and cite sources by the source numbers."
        )
        user = f"Question:\n{question}\n\nSources:\n{context_text}"
        async with httpx.AsyncClient(timeout=180) as client:
            response = await client.post(
                f"{self.base_url}/chat/completions",
                json={
                    "model": self.settings.llm_model,
                    "messages": [
                        {"role": "system", "content": system},
                        {"role": "user", "content": user},
                    ],
                    "temperature": 0.1,
                },
            )
            response.raise_for_status()
            return response.json()["choices"][0]["message"]["content"]
