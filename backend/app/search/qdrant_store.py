from uuid import UUID

from qdrant_client import QdrantClient
from qdrant_client.http import models

from app.config import settings
from app.db.models import FileChunk, FileRecord


class QdrantStore:
    def __init__(self) -> None:
        self.client = QdrantClient(url=settings.qdrant_host)
        self.collection = settings.qdrant_collection

    def ensure_collection(self, vector_size: int) -> None:
        if self.collection_exists():
            return
        self.client.create_collection(
            collection_name=self.collection,
            vectors_config=models.VectorParams(size=vector_size, distance=models.Distance.COSINE),
        )

    def collection_exists(self) -> bool:
        collections = self.client.get_collections().collections
        return any(collection.name == self.collection for collection in collections)

    def upsert_chunks(
        self, file: FileRecord, chunks: list[FileChunk], vectors: list[list[float]]
    ) -> None:
        if not chunks or not vectors:
            return
        self.ensure_collection(len(vectors[0]))
        points = [
            models.PointStruct(
                id=str(chunk.id),
                vector=vector,
                payload={
                    "file_id": str(file.id),
                    "path": file.path,
                    "file_name": file.file_name,
                    "extension": file.extension,
                    "page": chunk.page_number,
                    "section": chunk.section_title,
                    "chunk_index": chunk.chunk_index,
                    "text_hash": chunk.text_hash,
                    "text": chunk.text,
                },
            )
            for chunk, vector in zip(chunks, vectors, strict=True)
        ]
        self.client.upsert(collection_name=self.collection, points=points)

    def delete_file(self, file_id: UUID) -> None:
        if not self.collection_exists():
            return
        self.client.delete(
            collection_name=self.collection,
            points_selector=models.FilterSelector(
                filter=models.Filter(
                    must=[
                        models.FieldCondition(
                            key="file_id", match=models.MatchValue(value=str(file_id))
                        )
                    ]
                )
            ),
            wait=True,
        )

    def search(self, vector: list[float], limit: int = 10, filters: dict | None = None) -> list[dict]:
        must = []
        if filters:
            if file_types := filters.get("file_type"):
                values = file_types if isinstance(file_types, list) else [file_types]
                must.append(
                    models.FieldCondition(key="extension", match=models.MatchAny(any=values))
                )
            if folder := filters.get("folder"):
                must.append(models.FieldCondition(key="path", match=models.MatchText(text=folder)))
        query_filter = models.Filter(must=must) if must else None
        hits = self.client.search(
            collection_name=self.collection,
            query_vector=vector,
            query_filter=query_filter,
            limit=limit,
            with_payload=True,
        )
        return [{"id": str(hit.id), "score": hit.score, **(hit.payload or {})} for hit in hits]
