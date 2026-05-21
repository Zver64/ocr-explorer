# Local Knowledge Assistant

Локальный AI-помощник для индексации пользовательской базы знаний и RAG-чата без SaaS API.

## Stack

- Backend: FastAPI
- Frontend: React + Vite
- Metadata: Postgres
- Keyword search: Meilisearch
- Vector search: Qdrant
- Parsing/OCR: Docling adapter first, lightweight parsers for simple text files
- LLM/embeddings: OpenAI-compatible local endpoint, for example Ollama or LM Studio

## Quick start

```bash
cp .env.example .env
# edit KNOWLEDGE_BASE_PATH, FRONTEND_PORT, and local LLM settings
docker compose up -d
```

Open:

- UI: `http://localhost:${FRONTEND_PORT}` (currently `http://localhost:3001` in local `.env`)
- Chat UI: `http://localhost:${OPEN_WEBUI_PORT}` (Open WebUI, currently `http://localhost:3002`)
- Pipelines API: `http://localhost:${PIPELINES_PORT}` (currently `http://localhost:9099`)
- Backend health: http://localhost:8000/health

The knowledge base path is configured only in `.env` / Docker Compose:

```env
KNOWLEDGE_BASE_PATH=/absolute/path/to/your/knowledge
```

The backend mounts that host directory read-only at `/data/knowledge` inside the container. The UI does not choose or display the host folder path.

## Chat via Open WebUI Pipelines

The React app does not implement its own chat surface. The `Chat` navigation item opens Open WebUI.

Open WebUI is connected to the local `pipelines` service. The pipeline file is:

```txt
pipelines/knowledge_assistant_pipeline.py
```

That pipeline sends user messages to the FastAPI backend `/chat` endpoint, so documents still flow through the local indexing/RAG stack:

```txt
Open WebUI -> Pipelines -> FastAPI /chat -> hybrid retrieval -> local LLM endpoint
```

Open WebUI should not be used for document ingestion in this project. Indexing remains owned by the FastAPI backend with Docling/OCR, Postgres, Meilisearch, and Qdrant.

Open WebUI is configured in `docker-compose.yml`, not manually through the Open WebUI settings UI. Persistent UI config is disabled with `ENABLE_PERSISTENT_CONFIG=false` so Compose remains the source of truth.

The Open WebUI interface is intentionally reduced for this app:

- only the `Knowledge RAG` pipeline model is pinned/default;
- default locale is set to Russian with `DEFAULT_LOCALE=ru-RU`;
- the built-in evaluation arena is disabled with `ENABLE_EVALUATION_ARENA_MODELS=false`;
- document upload, web upload, web search, image generation, code interpreter, notes, folders, channels, calendar, automations, voice input/output, calls, ratings, sharing, export, model params, and multi-model chat are disabled.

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

- health/settings/index/search/chat/files API routes;
- Postgres schema bootstrap with SQLAlchemy;
- incremental file scanner using content hashes;
- lightweight text extraction for TXT/MD/CSV/HTML/JSON/XML/YAML;
- Docling parser adapter for PDF/DOCX/XLSX/PPTX/images when Docling is installed;
- chunking, Meilisearch indexing, Qdrant vector upsert;
- OpenAI-compatible embedding and chat clients;
- React UI for settings, indexing status, search, and chat.

Heavy document parsing, OCR quality, reranking, and previews are intentionally adapter-based so the underlying open-source components can be swapped without changing API contracts.
