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
        from docling.datamodel.accelerator_options import AcceleratorOptions
        from docling.datamodel.base_models import InputFormat
        from docling.datamodel.pipeline_options import ThreadedPdfPipelineOptions, TesseractOcrOptions
        from docling.document_converter import DocumentConverter, PdfFormatOption
        from docling.pipeline.threaded_standard_pdf_pipeline import ThreadedStandardPdfPipeline
    except Exception as exc:  # pragma: no cover - depends on optional runtime wheels
        raise ParserError("Docling is not available in this runtime") from exc

    accelerator_kwargs = {"device": settings.docling_accelerator_device}
    if settings.docling_accelerator_num_threads > 0:
        accelerator_kwargs["num_threads"] = settings.docling_accelerator_num_threads
    pipeline_options = ThreadedPdfPipelineOptions(
        accelerator_options=AcceleratorOptions(**accelerator_kwargs),
        ocr_batch_size=settings.docling_ocr_batch_size,
        layout_batch_size=settings.docling_layout_batch_size,
        table_batch_size=settings.docling_table_batch_size,
    )
    pipeline_options.do_ocr = settings.docling_do_ocr
    pipeline_options.do_table_structure = settings.docling_do_table_structure
    pipeline_options.artifacts_path = settings.docling_artifacts_path
    pipeline_options.ocr_options = TesseractOcrOptions(lang=["eng", "rus"])
    return DocumentConverter(
        format_options={
            InputFormat.PDF: PdfFormatOption(
                pipeline_cls=ThreadedStandardPdfPipeline,
                pipeline_options=pipeline_options,
            ),
            InputFormat.IMAGE: PdfFormatOption(pipeline_options=pipeline_options),
        }
    )
