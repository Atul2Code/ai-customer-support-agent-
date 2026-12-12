# SupportPilot AI — Knowledge-Base-Grounded AI Customer Support Agent

A full-stack AI customer support platform built with **React + TypeScript + Tailwind CSS**, **FastAPI + SQLAlchemy + SQLite**, **ChromaDB**, **SentenceTransformers (`all-MiniLM-L6-v2`)**, and the **Google Gemini API**.

The platform enables companies to upload knowledge-base documents (`PDF`, `TXT`, `DOCX`), answer customer questions strictly from retrieved document chunks with source citations, and deterministically escalate out-of-scope, low-confidence, sensitive, or explicit human requests into persisted support tickets linked to the full conversation transcript.

---

## Features

- **Knowledge Base Management**
  - Drag-and-drop and file-browser uploads for `.pdf`, `.txt`, and `.docx` files.
  - Validation for unsupported file types, empty files, oversized files, and encrypted/unreadable PDFs.
  - Overlapping text chunking (~650 characters with ~80 character overlap) preserving paragraph/sentence boundaries.
  - SHA-256 content hashing to prevent duplicate ingestion of identical documents.
  - Persistent document metadata and statuses (`Processing`, `Processed`, `Failed`) in SQLite and vector chunks in ChromaDB.
- **Grounded RAG Question Answering**
  - Local dense embeddings via `sentence-transformers/all-MiniLM-L6-v2` (normalized vectors).
  - Cosine distance converted accurately to bounded similarity scores (`1 - cosine_distance`) in ChromaDB.
  - Configurable `RAG_SIMILARITY_THRESHOLD` that skips LLM calls when no relevant context exists, preventing hallucination.
  - Strict system instruction grounding Gemini responses exclusively in retrieved chunks, returning source document citations and match percentages.
  - Prior conversation turns included as follow-up context.
- **Intelligent Escalation System**
  - Deterministic, explainable escalation rules prioritized before RAG:
    1. Explicit human requests (`"I want to talk to a human"`, `"Your answer didn't help"`, etc.)
    2. Sensitive or account-specific requests (duplicate charges, billing disputes, personal refund requests, account lockouts, formal complaints)
    3. Low retrieval similarity or LLM `not_found` / `conflict` detection
  - Inline ticket creation flow collecting customer name, email, category, and issue summary.
  - Atomic conversation-to-ticket linking with duplicate-ticket prevention (a conversation is never marked escalated without a created and linked ticket).
- **Support Ticketing Dashboard**
  - Live KPI counters (Total, Open, In Progress, Resolved).
  - Searchable and filterable ticket table (`status`, `category`, keyword search).
  - Slide-over ticket detail view with full linked conversation transcript, simulated notification log, and status workflow updates (`Open` → `In Progress` → `Resolved`).
- **Persistent Conversations**
  - Conversations, messages, citations, and ticket links survive page refreshes and server restarts in SQLite.

---

## Architecture Overview

```text
+-------------------------------------------------------------------+
|                     React + TypeScript Frontend                   |
|  [Knowledge Base Tab]    [AI Support Chat Tab]    [Tickets Tab]   |
+---------------------------------+---------------------------------+
                                  | Axios REST API (/api -> :8000)
                                  v
+-------------------------------------------------------------------+
|                        FastAPI Backend                            |
|                                                                   |
|  /kb/upload, /kb/documents  --->  Ingestion Service               |
|                                     |-- PyMuPDF / python-docx/TXT |
|                                     |-- Chunker (~650 / 80 chars) |
|                                     |-- SentenceTransformers      |
|                                     v                             |
|  /chat                      --->  Chat & Escalation Orchestrator  |
|                                     |-- Deterministic Rules       |
|                                     |-- Similarity Threshold Gate |
|                                     |-- Gemini Grounded Prompt    |
|                                     v                             |
|  /tickets, /conversations   --->  Ticket & Conversation Service   |
+-------------------+-------------------------------+---------------+
                    |                               |
                    v                               v
        +-----------------------+       +-----------------------+
        |   SQLite Database     |       |   ChromaDB (Local)    |
        | - knowledge_documents |       | - cosine vector index |
        | - conversations       |       | - chunk text & meta   |
        | - messages            |       +-----------------------+
        | - tickets             |
        +-----------------------+
```

---

## Technology Stack

| Layer | Technology | Rationale |
|---|---|---|
| **Frontend** | React 18, TypeScript, Vite, Tailwind CSS v4, Lucide Icons, Axios | Fast, strongly typed SaaS UI with clean state management and API error handling. |
| **Backend** | Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2, SQLite | Clean async-ready REST framework with automatic OpenAPI docs at `/docs` and zero-setup relational persistence. |
| **LLM** | Google Gemini API (`google-genai`, default `gemini-2.5-flash`) | Fast, cost-effective free-tier-capable LLM for strict context-grounded generation. |
| **Embeddings** | `sentence-transformers` (`all-MiniLM-L6-v2`) | Fast local CPU/MPS inference with zero external embedding API latency or cost. |
| **Vector Store** | ChromaDB (`PersistentClient`, cosine space) | Embedded local persistent vector database storing chunk text, embeddings, and metadata. |
| **Document Parsing** | PyMuPDF (`pymupdf`), `python-docx`, built-in UTF-8/Latin-1 TXT | Reliable text extraction across PDF, TXT, and DOCX documents. |
| **Testing** | `pytest`, Vitest + React Testing Library | Automated verification of chunking, ingestion, escalation, persistence, and UI behavior. |

---

## Prerequisites

- **Python 3.11 or 3.12** (Python 3.12 recommended on macOS Apple Silicon for prebuilt `torch` / `chromadb` wheels)
- **Node.js 20+** and **npm**
- **Google Gemini API Key** (free tier available via Google AI Studio)

---

## Obtaining & Configuring a Gemini API Key

1. Visit [Google AI Studio](https://aistudio.google.com/apikey) and sign in with a Google account.
2. Click **Create API Key** and copy the generated key.
3. Copy `.env.example` to `.env` in the project root (or `backend/.env`):
   ```bash
   cp .env.example .env
   ```
4. Set `GEMINI_API_KEY` in `.env`:
   ```env
   GEMINI_API_KEY=your_actual_gemini_api_key
   ```

> **Note:** If `GEMINI_API_KEY` is missing or invalid, the backend starts with an explicit startup warning, reports `gemini_configured: false` on `GET /health`, and returns a clear user-readable HTTP `503`/`502` error in the chat UI whenever Gemini generation is invoked—without crashing the server.

---

## Installation & Local Setup (IDE Guide)

Follow these steps to set up and start the project inside your IDE (VS Code, Cursor, Antigravity IDE, etc.).

### 1. Open the Project in Your IDE
1. Open the repository root folder (`ai-customer-agent-main`) in your IDE (`File → Open Folder...`).
2. Open the IDE's integrated terminal (**Ctrl + \`** on Windows/Linux, **Cmd + \`** on macOS).
3. Ensure `.env` exists in the project root with a valid `GEMINI_API_KEY` (see [Obtaining & Configuring a Gemini API Key](#obtaining--configuring-a-gemini-api-key)).

### 2. Backend Setup

#### Windows (PowerShell)
Using `uv` (recommended):
```powershell
cd backend
uv venv --python 3.12 .venv
uv pip install --python .venv\Scripts\python.exe -r requirements.txt
```

Or using standard `venv` + `pip`:
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

> **IDE Python Interpreter:** Open the Command Palette (`Ctrl+Shift+P`), run **Python: Select Interpreter**, and choose `backend\.venv\Scripts\python.exe` (Windows) or `backend/.venv/bin/python` (macOS/Linux).

#### macOS / Linux
Using `uv` (recommended on macOS Apple Silicon):
```bash
cd backend
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements.txt
```

Or using standard `venv` + `pip`:
```bash
cd backend
python3.12 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```

### 3. Frontend Setup
In a new IDE terminal (from the repository root):
```bash
cd frontend
npm install
```

### 4. Start the Application in the IDE
Split or open **two integrated terminals** in your IDE from the repository root:

*(Optional, if ports `8000` or `5173` are already occupied by an earlier session)* — free both ports first:
- **Windows (PowerShell):**
  ```powershell
  Get-NetTCPConnection -LocalPort 8000,5173 -State Listen -ErrorAction SilentlyContinue | ForEach-Object { Stop-Process -Id $_.OwningProcess -Force }
  ```
- **macOS / Linux:**
  ```bash
  lsof -ti:8000,5173 | xargs -r kill
  ```

**Terminal 1 — Backend (FastAPI on port 8000):**

- **Windows (PowerShell):**
  ```powershell
  cd backend
  $env:HF_HUB_OFFLINE = "1"
  .\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
  ```
- **macOS / Linux:**
  ```bash
  cd backend
  HF_HUB_OFFLINE=1 .venv/bin/uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
  ```

*(Omit `HF_HUB_OFFLINE=1` on your very first run if `all-MiniLM-L6-v2` has not been downloaded to your local HuggingFace cache yet.)*

Wait until you see `Application startup complete.` in Terminal 1.

**Terminal 2 — Frontend (Vite dev server on port 5173):**
```bash
cd frontend
npm run dev -- --host 127.0.0.1 --port 5173
```

### 5. Open in Browser
- **App UI:** http://127.0.0.1:5173 (or http://localhost:5173)
- **FastAPI Swagger Docs:** http://127.0.0.1:8000/docs
- **Health Check:** http://127.0.0.1:8000/health

### Troubleshooting IDE Startup
- **Port 8000 or 5173 already in use (`WinError 10048`, `WinError 10013` with `--reload`, or `Address already in use`):** Another server process is still listening on that port (and on Windows may also lock `.venv\Scripts\python.exe`). Stop it with the port-cleanup command in Step 4 before restarting or rebuilding `.venv`.
- **`.venv/bin/uvicorn` not recognized in Windows PowerShell:** Windows virtual environments use `.venv\Scripts\python.exe -m uvicorn ...`, not `.venv/bin/uvicorn`.
- **Broken or missing packages in `.venv` (`No module named uvicorn` / `No module named fastapi` / `No module named pytest`):** Stop any process locking `.venv` (using the port-cleanup command in Step 4), then rebuild `.venv`:
  ```powershell
  cd backend
  Remove-Item -Recurse -Force .venv
  uv venv --python 3.12 .venv
  uv pip install --python .venv\Scripts\python.exe -r requirements.txt
  ```
  *(On macOS/Linux: `rm -rf .venv && uv venv --python 3.12 .venv && uv pip install --python .venv/bin/python -r requirements.txt`.)*
- **Embedding model load hangs on startup/upload:** Once `all-MiniLM-L6-v2` is cached locally, set `$env:HF_HUB_OFFLINE="1"` (PowerShell) or `export HF_HUB_OFFLINE=1` (macOS/Linux) before running `uvicorn` or `pytest`.

---

## Environment Variables

See `.env.example` for all configurable settings:

| Variable | Default | Description |
|---|---|---|
| `GEMINI_API_KEY` | *(required for LLM)* | Google Gemini API key. |
| `GEMINI_MODEL` | `gemini-2.5-flash` | Gemini model ID used for grounded answer generation. |
| `DATABASE_URL` | `sqlite:///./support_agent.db` | SQLAlchemy database connection string. |
| `CHROMA_PERSIST_DIR` | `./chroma_db` | Local directory where ChromaDB persists vector data. |
| `CHROMA_COLLECTION_NAME` | `knowledge_base` | ChromaDB collection name. |
| `UPLOAD_DIR` | `./uploads` | Local directory storing uploaded raw files. |
| `EMBEDDING_MODEL` | `all-MiniLM-L6-v2` | SentenceTransformers model name. |
| `CHUNK_SIZE` | `650` | Target chunk size in characters. |
| `CHUNK_OVERLAP` | `80` | Overlap between consecutive chunks in characters. |
| `RAG_TOP_K` | `4` | Number of chunks retrieved per query. |
| `RAG_SIMILARITY_THRESHOLD` | `0.25` | Minimum cosine similarity (`0.0–1.0`) required to pass chunks to Gemini. |
| `CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | Allowed frontend origins. |
| `MAX_UPLOAD_SIZE_MB` | `20` | Maximum allowed file upload size. |

---

## How Core Workflows Work

### 1. Document Ingestion (`POST /kb/upload`)
1. Validates file extension (`.pdf`, `.txt`, `.docx`), non-empty bytes, and size limit.
2. Computes SHA-256 hash; if an identical `Processed` document already exists, returns it with `is_duplicate: true` without re-indexing chunks.
3. Extracts plain text (`pymupdf` for PDF, UTF-8/Latin-1 for TXT, `python-docx` for DOCX).
4. Splits text into ~650-character chunks with ~80-character overlap (`app/rag/chunker.py`).
5. Encodes chunks with `all-MiniLM-L6-v2` (`normalize_embeddings=True`) and stores them in ChromaDB (`hnsw:space: cosine`) alongside `document_id`, `filename`, `chunk_index`, and `source` metadata.
6. Updates SQLite status to `Processed` (or `Failed` with a readable `error_message`).

### 2. Conversational & RAG Pipeline (`POST /chat`)
1. Loads recent conversation history (up to 8 turns) from SQLite.
2. Uses Gemini (`understand_intent_with_gemini`) to classify intent across 11 categories (`greeting`, `casual_conversation`, `company_information`, `follow_up`, `refund_support`, `order_support`, `billing_issue`, `complaint`, `human_support_request`, `ambiguous`, `unsupported`) and rewrite context-dependent follow-ups into standalone search queries.
3. Enforces mandatory deterministic escalation safety rails (`app/services/escalation.py`) for explicit human requests, duplicate charges/billing disputes, and account lockouts.
4. For greetings, casual chat, and non-KB turns, skips vector search and responds naturally.
5. When company knowledge is required, embeds the resolved query with `all-MiniLM-L6-v2`, retrieves top `k=4` chunks from ChromaDB, converts cosine distance (`d`) to similarity (`max(0, min(1, 1 - d))`), and filters by `RAG_SIMILARITY_THRESHOLD`.
6. Sends the central system prompt, conversation history, current message, and qualifying KB excerpts to Gemini to generate a grounded, conversational reply with source citations (without fabricating ungrounded policies).
7. Persists both turns atomically in SQLite after generation succeeds so failed API calls never create orphan or duplicate messages.

### 3. Escalation & Ticket Creation (`POST /tickets`)
- **Triggers:**
  - Explicit human request (e.g., `"I want to talk to a human"`, `"Your answer didn't help"`)
  - Sensitive or account-specific requests (duplicate charges, billing disputes, personal/delayed refunds, account lockouts, formal complaints)
  - Missing or conflicting KB coverage on company policy questions (offers optional ticket creation)
- **Two-Step Workflow:** Explains why human review helps and presents **Create Support Ticket** and **Continue Chatting** actions; opens the ticket form only after **Create Support Ticket** is chosen.
- **Invariant:** A conversation is marked `is_escalated = True` only when a support ticket is created and linked (`conversation.ticket_id = ticket.id`). Duplicate ticket creation for an already-ticketed conversation returns HTTP `409 Conflict`.
- **Simulated Notification:** Records a simulated email/Slack dispatch log entry on the ticket (`notification_log`).

---

## API Endpoints

Full request/response schemas are documented interactively at `http://127.0.0.1:8000/docs`.

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/health` | System health, Gemini key status, and indexed chunk count |
| `POST` | `/kb/upload` | Upload and ingest a PDF, TXT, or DOCX document |
| `GET` | `/kb/documents` | List all uploaded knowledge-base documents and statuses |
| `DELETE` | `/kb/documents/{id}` | Remove a document and its ChromaDB chunks |
| `POST` | `/chat` | Submit a message, run escalation + RAG, and persist turn |
| `GET` | `/conversations` | List saved conversation sessions |
| `GET` | `/conversations/{id}` | Retrieve full conversation history and ticket link |
| `POST` | `/tickets` | Create a support ticket and atomically link conversation |
| `GET` | `/tickets` | List tickets (supports `status`, `category`, `search` filters) |
| `GET` | `/tickets/{id}` | Retrieve ticket details and linked conversation messages |
| `PATCH` | `/tickets/{id}/status` | Update ticket status (`Open`, `In Progress`, `Resolved`) |

---

## Running Tests

### Backend Tests (`pytest`)
- **Windows (PowerShell):**
  ```powershell
  cd backend
  $env:HF_HUB_OFFLINE = "1"
  .\.venv\Scripts\python.exe -m pytest -v
  ```
- **macOS / Linux:**
  ```bash
  cd backend
  HF_HUB_OFFLINE=1 .venv/bin/pytest -v
  ```

### Frontend Tests & Build (`Vitest` + `Vite`)
```bash
cd frontend
npm test -- --run
npm run build
```

### Sample Documents
Sample files for immediate testing are included in `sample_documents/`:
- `sample_documents/Return_Policy.pdf`
- `sample_documents/Return_Policy.txt`
- `sample_documents/Shipping_and_Support_FAQ.txt`

---

## Design Decisions & Trade-Offs

- **Local embeddings (`all-MiniLM-L6-v2`) + embedded ChromaDB:** Avoids external vector DB setup and extra embedding API calls while keeping local semantic retrieval fast and reproducible.
- **Deterministic pre-RAG escalation rules:** Checking explicit human requests and sensitive billing/account keywords in Python before calling Gemini makes escalation explainable, testable, and instantaneous—and prevents the bot from ever pretending to inspect private customer accounts.
- **Deferred `is_escalated` flag until ticket creation:** When escalation or human support is offered, `/chat` keeps `conversation.is_escalated = False` until the customer clicks **Create Support Ticket** and `POST /tickets` succeeds, guaranteeing no orphaned escalated conversations without linked tickets.

## Known Limitations

- **Scanned image-only PDFs:** PyMuPDF extracts embedded text; image-only scanned PDFs without an OCR text layer return a readable error rather than running OCR.
- **Single-tenant SQLite:** Ideal for local development and evaluation; production multi-user deployments would migrate to PostgreSQL and add authentication/rate limiting.
- **Simulated notifications:** Ticket creation records a simulated email/Slack notification in `notification_log` and application logs instead of integrating with an external SMTP or Slack webhook.
