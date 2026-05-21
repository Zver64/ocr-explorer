# Local Knowledge Assistant

Локальный индексатор и поисковый API для пользовательской базы знаний без SaaS API.

## Stack

- Backend: FastAPI
- Frontend: React + Vite
- Metadata: Postgres
- Keyword search: Meilisearch
- Vector search: Qdrant
- Parsing/OCR: Docling adapter first, lightweight parsers for simple text files
- Embeddings: OpenAI-compatible local endpoint, for example Ollama or LM Studio

## Quick start

```bash
cp .env.example .env
# edit KNOWLEDGE_BASE_PATH, FRONTEND_PORT, and embedding settings
docker compose up -d
```

Open:

- UI: `http://localhost:${FRONTEND_PORT}` (currently `http://localhost:3001` in local `.env`)
- Backend health: http://localhost:8000/health
- Tool server: http://localhost:8000/tools
- Tool spec: http://localhost:8000/tools/openapi.json

The knowledge base path is configured only in `.env` / Docker Compose:

```env
KNOWLEDGE_BASE_PATH=/absolute/path/to/your/knowledge
```

The backend mounts that host directory read-only at `/data/knowledge` inside the container. The UI does not choose or display the host folder path.

## External OpenWebUI Integration

This app does not ship or manage OpenWebUI. It only indexes the local knowledge base and exposes search APIs.

Install and run OpenWebUI separately if you want a chat UI. Then connect this app as an OpenAPI Tool Server:

```txt
http://localhost:8000/tools
```

In OpenWebUI: Settings -> Tools -> add the URL above. If OpenWebUI itself runs in Docker as a global tool server, use a host-reachable URL instead, for example `http://host.docker.internal:8000/tools` or the LAN IP of this machine.

For best behavior, use a model with tool/function calling and enable Native function calling in Chat Controls when your model supports it.

The tool base path is configured once through `TOOL_BASE_PATH` and defaults to `/tools`. The HTTP routes, tool discovery response, and generated OpenAPI tool schema all use that same value.

The exposed tool endpoint is:

```txt
POST /tools/files
POST /tools/search
```

OpenWebUI remains responsible for the chat model and tool-calling behavior. The model should call `list_local_knowledge_files` when the user asks for file lists, such as PDF documents. It should call `search_local_knowledge_base` whenever it needs information inside local documents. Search performs hybrid retrieval over filenames, paths, extracted text, OCR text, and vectors, then returns matching fragments with sources.

This is intentionally different from the removed Pipelines integration: the AI model can now decide which search queries to run, call the search tool multiple times with names/dates/entities, and then answer from the returned fragments.

## Docker commands

Run all commands from this directory:

```bash
cd /Users/geminis/Develop/ai_library
```

Start containers:

```bash
docker compose up -d
```

Start containers and rebuild images after code or `.env` changes:

```bash
docker compose up -d --build
```

Stop and remove this project's containers and network:

```bash
docker compose down
```

Check status:

```bash
docker compose ps
```

Follow logs:

```bash
docker compose logs -f
```

## MVP status

Implemented skeleton includes:

- health/settings/index/search/files API routes;
- Postgres schema bootstrap with SQLAlchemy;
- incremental file scanner using content hashes;
- deleted-file cleanup across Postgres chunks, Meilisearch, and Qdrant during the next indexing run;
- lightweight text extraction for TXT/MD/CSV/HTML/JSON/XML/YAML;
- Docling parser adapter for PDF, Word, Excel, PowerPoint, OpenDocument, RTF, and images when Docling is installed;
- chunking, Meilisearch indexing, Qdrant vector upsert;
- OpenAI-compatible embedding client;
- OpenAPI tool endpoint for external OpenWebUI integration;
- React UI for settings, indexing status, and search.

Heavy document parsing, OCR quality, reranking, and previews are intentionally adapter-based so the underlying open-source components can be swapped without changing API contracts.
