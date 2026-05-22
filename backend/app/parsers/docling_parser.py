from functools import lru_cache
from pathlib import Path

from app.config import settings
from app.parsers.base import ParsedDocument, ParserError


def parse_with_docling(path: Path) -> ParsedDocument:
    try:
        converter = _get_converter()
    except Exception as exc:  # pragma: no cover - depends on optional runtime wheels
        raise ParserError("Docling is not available in this runtime") from exc

    try:
        result = converter.convert(str(path))
        document = result.document
        text = document.export_to_markdown()
        return ParsedDocument(text=text, metadata={"parser": "docling"})
    except Exception as exc:
        raise ParserError(f"Docling failed for {path.name}: {exc}") from exc


@lru_cache(maxsize=1)
def _get_converter():
    try:
        from docling.datamodel.base_models import InputFormat
        from docling.datamodel.pipeline_options import PdfPipelineOptions, TesseractOcrOptions
        from docling.document_converter import DocumentConverter, PdfFormatOption
    except Exception as exc:  # pragma: no cover - depends on optional runtime wheels
        raise ParserError("Docling is not available in this runtime") from exc

    pipeline_options = PdfPipelineOptions()
    pipeline_options.do_ocr = settings.docling_do_ocr
    pipeline_options.do_table_structure = settings.docling_do_table_structure
    pipeline_options.artifacts_path = settings.docling_artifacts_path
    pipeline_options.ocr_options = TesseractOcrOptions(lang=["eng", "rus"])
    return DocumentConverter(
        format_options={
            InputFormat.PDF: PdfFormatOption(pipeline_options=pipeline_options),
            InputFormat.IMAGE: PdfFormatOption(pipeline_options=pipeline_options),
        }
    )
