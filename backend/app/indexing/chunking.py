import hashlib
import re
from dataclasses import dataclass


@dataclass(frozen=True)
class TextChunk:
    chunk_index: int
    text: str
    text_hash: str
    page_number: int | None = None
    section_title: str | None = None
    metadata: dict | None = None


def hash_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def is_searchable_text(text: str) -> bool:
    cleaned = re.sub(r"<!--\s*image\s*-->", " ", text, flags=re.IGNORECASE)
    cleaned = re.sub(r"\W+", "", cleaned, flags=re.UNICODE)
    return len(cleaned) >= 3


def chunk_text(text: str, chunk_size: int, chunk_overlap: int) -> list[TextChunk]:
    normalized = re.sub(r"<!--\s*image\s*-->", " ", text, flags=re.IGNORECASE)
    normalized = re.sub(r"\n{3,}", "\n\n", normalized).strip()
    if not normalized:
        return []

    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", normalized) if p.strip()]
    chunks: list[str] = []
    current = ""

    for paragraph in paragraphs:
        candidate = f"{current}\n\n{paragraph}".strip() if current else paragraph
        if len(candidate) <= chunk_size:
            current = candidate
            continue
        if current:
            chunks.append(current)
        if len(paragraph) <= chunk_size:
            current = paragraph
            continue
        start = 0
        while start < len(paragraph):
            end = start + chunk_size
            chunks.append(paragraph[start:end].strip())
            start = max(end - chunk_overlap, end)
        current = ""

    if current:
        chunks.append(current)

    if chunk_overlap > 0 and len(chunks) > 1:
        overlapped = []
        previous_tail = ""
        for chunk in chunks:
            combined = f"{previous_tail}\n{chunk}".strip() if previous_tail else chunk
            overlapped.append(combined)
            previous_tail = chunk[-chunk_overlap:]
        chunks = overlapped

    return [
        TextChunk(chunk_index=index, text=chunk, text_hash=hash_text(chunk), metadata={})
        for index, chunk in enumerate(chunks)
        if is_searchable_text(chunk)
    ]
