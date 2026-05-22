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
        route="/search/exact",
        operation_id="exact_search_local_knowledge_base",
        summary="Exact search local knowledge base",
        description=(
            "Exact Meilisearch keyword search over indexed local documents by filename, path, "
            "extracted text, and OCR text. Use for literal words, names, numbers, document titles, "
            "IDs, and phrases the user expects to appear in the source text."
        ),
        request_model=KnowledgeSearchRequest,
        response_schema={"$ref": "#/components/schemas/KnowledgeSearchResponse"},
    ),
    ToolDefinition(
        route="/search/semantic",
        operation_id="semantic_search_local_knowledge_base",
        summary="Semantic search local knowledge base",
        description=(
            "Semantic Qdrant vector search over indexed local documents. Use for meaning-based "
            "questions where the user's wording may differ from the source text. Do not use for "
            "literal identifiers, exact names, exact numbers, or when the user is checking whether "
            "a specific word exists."
        ),
        request_model=KnowledgeSearchRequest,
        response_schema={"$ref": "#/components/schemas/KnowledgeSearchResponse"},
    ),
]
