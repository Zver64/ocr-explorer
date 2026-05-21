from pathlib import Path

from app.parsers.base import ParsedDocument, ParserError


def parse_with_docling(path: Path) -> ParsedDocument:
    try:
        from docling.datamodel.base_models import InputFormat
        from docling.datamodel.pipeline_options import PdfPipelineOptions, TesseractOcrOptions
        from docling.document_converter import DocumentConverter, PdfFormatOption
    except Exception as exc:  # pragma: no cover - depends on optional runtime wheels
        raise ParserError("Docling is not available in this runtime") from exc

    try:
        pipeline_options = PdfPipelineOptions()
        pipeline_options.do_ocr = True
        pipeline_options.ocr_options = TesseractOcrOptions(lang=["eng", "rus"])
        converter = DocumentConverter(
            format_options={
                InputFormat.PDF: PdfFormatOption(pipeline_options=pipeline_options),
                InputFormat.IMAGE: PdfFormatOption(pipeline_options=pipeline_options),
            }
        )
        result = converter.convert(str(path))
        document = result.document
        text = document.export_to_markdown()
        return ParsedDocument(text=text, metadata={"parser": "docling"})
    except Exception as exc:
        raise ParserError(f"Docling failed for {path.name}: {exc}") from exc
