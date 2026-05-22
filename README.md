# ocr-explorer

Локальная утилита для OCR, индексации и поиска по пользовательским документам без SaaS API.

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

The document folder path is configured only in `.env` / Docker Compose:

```env
KNOWLEDGE_BASE_PATH=/absolute/path/to/your/knowledge
```

The backend mounts that host directory read-only at `/data/knowledge` inside the container. The UI does not choose or display the host folder path.

## External Tool Integration

This app does not ship or manage a chat UI. It only indexes local documents and exposes search APIs.

Any external client that supports OpenAPI tools can connect to:

```txt
http://localhost:8000/tools
```

If the external client runs in Docker, use a host-reachable URL instead, for example `http://host.docker.internal:8000/tools` or the LAN IP of this machine.

The tool base path is configured once through `TOOL_BASE_PATH` and defaults to `/tools`. The HTTP routes, tool discovery response, and generated OpenAPI tool schema all use that same value.

The exposed tool endpoint is:

```txt
POST /tools/files
POST /tools/search
```

`list_local_knowledge_files` returns file metadata lists. `search_local_knowledge_base` performs hybrid retrieval over filenames, paths, extracted text, OCR text, and vectors, then returns matching fragments with sources.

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
- OpenAPI tool endpoint for external integrations;
- React UI for settings, indexing status, and search.

Heavy document parsing, OCR quality, reranking, and previews are intentionally adapter-based so the underlying open-source components can be swapped without changing API contracts.
