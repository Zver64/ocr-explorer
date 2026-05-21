import csv
import json
from pathlib import Path

from bs4 import BeautifulSoup

from app.parsers.base import ParsedDocument


TEXT_EXTENSIONS = {".txt", ".md", ".xml", ".yaml", ".yml"}


def parse_lightweight(path: Path) -> ParsedDocument:
    suffix = path.suffix.lower()
    if suffix in TEXT_EXTENSIONS:
        return ParsedDocument(path.read_text(encoding="utf-8", errors="ignore"), {"parser": "text"})
    if suffix == ".json":
        data = json.loads(path.read_text(encoding="utf-8", errors="ignore"))
        return ParsedDocument(json.dumps(data, ensure_ascii=False, indent=2), {"parser": "json"})
    if suffix == ".csv":
        rows = []
        with path.open("r", encoding="utf-8", errors="ignore", newline="") as handle:
            for row in csv.reader(handle):
                rows.append(" | ".join(row))
        return ParsedDocument("\n".join(rows), {"parser": "csv"})
    if suffix in {".html", ".htm"}:
        soup = BeautifulSoup(path.read_text(encoding="utf-8", errors="ignore"), "html.parser")
        return ParsedDocument(soup.get_text("\n", strip=True), {"parser": "html"})
    raise ValueError(f"Unsupported lightweight file type: {suffix}")
