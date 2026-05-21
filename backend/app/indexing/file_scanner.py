import hashlib
import mimetypes
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

SUPPORTED_EXTENSIONS = {
    ".pdf",
    ".docx",
    ".xlsx",
    ".pptx",
    ".txt",
    ".md",
    ".csv",
    ".html",
    ".htm",
    ".png",
    ".jpg",
    ".jpeg",
    ".json",
    ".xml",
    ".yaml",
    ".yml",
    ".tiff",
    ".webp",
}


@dataclass(frozen=True)
class ScannedFile:
    path: Path
    file_name: str
    extension: str
    mime_type: str | None
    size_bytes: int
    modified_at: datetime
    content_hash: str


def file_hash(path: Path, block_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(block_size), b""):
            digest.update(block)
    return digest.hexdigest()


def scan_files(root: Path) -> list[ScannedFile]:
    files: list[ScannedFile] = []
    for path in root.rglob("*"):
        if not path.is_file() or path.suffix.lower() not in SUPPORTED_EXTENSIONS:
            continue
        stat = path.stat()
        files.append(
            ScannedFile(
                path=path,
                file_name=path.name,
                extension=path.suffix.lower().lstrip("."),
                mime_type=mimetypes.guess_type(path.name)[0],
                size_bytes=stat.st_size,
                modified_at=datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc),
                content_hash=file_hash(path),
            )
        )
    return files
