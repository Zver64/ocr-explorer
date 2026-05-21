from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class ParsedDocument:
    text: str
    metadata: dict


class ParserError(RuntimeError):
    pass


class DocumentParser:
    def parse(self, path: Path) -> ParsedDocument:
        raise NotImplementedError
