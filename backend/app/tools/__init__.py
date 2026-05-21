from app.config import settings
from app.schemas.api import KnowledgeFileListRequest, KnowledgeSearchRequest
from app.tools.contract import ToolDefinition

TOOL_BASE_PATH = settings.tool_base_path

TOOL_DEFINITIONS = [
    ToolDefinition(
        route="/files",
        operation_id="list_local_knowledge_files",
        summary="List local knowledge base files",
        description=(
            "List indexed files from the local knowledge base by metadata. "
            "Use this tool when the user asks for a list of documents or files, for example "
            "'show PDF documents', 'list Word files', or 'what files are available'. "
            "This tool returns files, not text fragments."
        ),
        request_model=KnowledgeFileListRequest,
        response_schema={"$ref": "#/components/schemas/KnowledgeFileListResponse"},
    ),
    ToolDefinition(
        route="/search",
        operation_id="search_local_knowledge_base",
        summary="Search local knowledge base",
        description=(
            "Search indexed local documents by filename, path, extracted text, and OCR text. "
            "Use this tool whenever the user asks about information inside documents, files, "
            "records, IDs, contracts, personal documents, or any information that may live in "
            "the local knowledge base. Generate focused search queries yourself; call multiple "
            "times with alternate names, dates, entities, or document types when needed."
        ),
        request_model=KnowledgeSearchRequest,
        response_schema={"$ref": "#/components/schemas/KnowledgeSearchResponse"},
    ),
]
