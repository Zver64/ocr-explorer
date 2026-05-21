from pathlib import Path

from app.parsers.base import ParsedDocument
from app.parsers.docling_parser import parse_with_docling
from app.parsers.lightweight import parse_lightweight

LIGHTWEIGHT_EXTENSIONS = {".txt", ".md", ".csv", ".html", ".htm", ".json", ".xml", ".yaml", ".yml"}


def parse_document(path: Path) -> ParsedDocument:
    if path.suffix.lower() in LIGHTWEIGHT_EXTENSIONS:
        return parse_lightweight(path)
    return parse_with_docling(path)
