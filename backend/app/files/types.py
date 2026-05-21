SIMPLE_TEXT_EXTENSIONS = frozenset(
    {
        ".csv",
        ".htm",
        ".html",
        ".json",
        ".md",
        ".txt",
        ".xml",
        ".yaml",
        ".yml",
    }
)

DOCLING_EXTENSIONS = frozenset(
    {
        ".doc",
        ".docx",
        ".jpeg",
        ".jpg",
        ".ods",
        ".odt",
        ".pdf",
        ".png",
        ".ppt",
        ".pptx",
        ".rtf",
        ".tif",
        ".tiff",
        ".webp",
        ".xls",
        ".xlsx",
    }
)

SUPPORTED_EXTENSIONS = SIMPLE_TEXT_EXTENSIONS | DOCLING_EXTENSIONS


def normalize_extension(value: str) -> str:
    return value.lower() if value.startswith(".") else f".{value.lower()}"
