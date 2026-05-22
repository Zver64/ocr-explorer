from uuid import UUID

import meilisearch
from meilisearch.errors import MeilisearchApiError

from app.config import settings
from app.db.models import FileChunk, FileRecord

INDEX_NAME = "knowledge_chunks"


class MeiliSearchService:
    def __init__(self) -> None:
        self.client = meilisearch.Client(settings.meilisearch_host, settings.meili_master_key)
        self.index = self.client.index(INDEX_NAME)

    def ensure_index(self) -> None:
        try:
            task = self.client.create_index(INDEX_NAME, {"primaryKey": "id"})
            self.client.wait_for_task(task.task_uid)
        except MeilisearchApiError:
            pass
        filterable_task = self.index.update_filterable_attributes(["extension", "path", "file_id"])
        searchable_task = self.index.update_searchable_attributes(["file_name", "path", "text", "section"])
        self.client.wait_for_task(filterable_task.task_uid)
        self.client.wait_for_task(searchable_task.task_uid)

    def reset_index(self) -> None:
        try:
            task = self.client.delete_index(INDEX_NAME)
            self.client.wait_for_task(task.task_uid)
        except MeilisearchApiError:
            pass
        self.index = self.client.index(INDEX_NAME)
        self.ensure_index()

    def upsert_chunks(self, file: FileRecord, chunks: list[FileChunk]) -> None:
        docs = [
            {
                "id": str(chunk.id),
                "file_id": str(file.id),
                "file_name": file.file_name,
                "path": file.path,
                "extension": file.extension,
                "mime_type": file.mime_type,
                "text": chunk.text,
                "page": chunk.page_number,
                "section": chunk.section_title,
                "chunk_index": chunk.chunk_index,
                "content_hash": file.content_hash,
                "text_hash": chunk.text_hash,
                "modified_at": file.modified_at.isoformat(),
            }
            for chunk in chunks
        ]
        if docs:
            task = self.index.add_documents(docs)
            self.client.wait_for_task(task.task_uid)

    def delete_file(self, file_id: UUID) -> None:
        task = self.index.delete_documents(filter=f'file_id = "{file_id}"')
        self.client.wait_for_task(task.task_uid)

    def search(self, query: str, limit: int = 20, filters: dict | None = None) -> list[dict]:
        filter_parts = []
        if filters:
            if extension := filters.get("file_type"):
                values = extension if isinstance(extension, list) else [extension]
                filter_parts.append(" OR ".join([f'extension = "{value}"' for value in values]))
        result = self.index.search(
            query,
            {
                "limit": limit,
                "filter": " AND ".join(filter_parts) if filter_parts else None,
                "attributesToCrop": ["text"],
                "cropLength": 220,
            },
        )
        return result["hits"]
