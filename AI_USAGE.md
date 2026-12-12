# AI Coding Tool Usage (`AI_USAGE.md`)

## AI Tools Used
- **Antigravity AI Coding Assistant** (powered by Gemini)

## How AI Tools Were Used
- **Architecture & Scaffolding:** Generated the modular FastAPI project layout (`api/`, `core/`, `database/`, `models/`, `schemas/`, `services/`, `rag/`, `utils/`) and React + TypeScript + Vite + Tailwind CSS frontend structure.
- **Document Ingestion & RAG Implementation:** Assisted in writing PyMuPDF / `python-docx` extraction logic, boundary-aware text chunking, SentenceTransformers embedding generation, and ChromaDB cosine distance-to-similarity conversion.
- **Escalation & Ticketing Logic:** Helped structure deterministic regex/keyword escalation rules, duplicate-ticket prevention guards, and atomic conversation-to-ticket SQLite linking.
- **Testing & Documentation:** Helped write `pytest` integration/unit tests, Vitest component tests, sample knowledge-base files, and setup documentation.

## Review & Ownership
- Every module, API contract, prompt instruction, escalation rule, and UI component was reviewed, wired end-to-end, and verified with automated tests and live API checks.
- All design choices (such as cosine-distance normalization, similarity threshold gating before Gemini calls, and deterministic pre-RAG escalation priority) are understood and can be explained and modified directly.
