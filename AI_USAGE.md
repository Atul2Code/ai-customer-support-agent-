# AI Coding Tool Usage (`AI_USAGE.md`)

## AI Tools Used
- **Antigravity AI Coding Assistant** (powered by Gemini)
- **ChatGPT**
- **DeepSeek**

## How AI Tools Were Used

- **Project Architecture & Setup:** Antigravity assisted in creating the modular FastAPI backend and React + TypeScript + Vite frontend structure, with separate modules for APIs, database operations, services, schemas and RAG functionality.

- **Document Processing & Knowledge Base:** Assisted with PDF, TXT and DOCX text extraction, text chunking with overlap, document validation, duplicate detection using SHA-256 hashes and metadata storage.

- **RAG Pipeline:** Assisted with integrating SentenceTransformers (`all-MiniLM-L6-v2`) for embeddings, ChromaDB for vector storage and cosine similarity-based retrieval, including context retrieval and source citations.

- **Gemini Integration & Chat:** Assisted with Gemini API integration for intent understanding, follow-up queries and response generation, along with prompts to keep answers grounded in the uploaded knowledge base.

- **Escalation & Ticket Management:** Assisted with implementing escalation conditions for human requests, complaints, billing disputes, refunds and account-related issues, along with ticket creation, duplicate prevention, conversation linking and status management.

- **Frontend Development:** Assisted with building the Knowledge Base, Chat and Tickets sections, including document uploads, conversation history, source references, ticket forms and ticket management.

- **Testing & Documentation:** Assisted with writing backend pytest tests, frontend Vitest tests, sample knowledge-base documents and project documentation. I also manually tested the application by uploading documents, asking questions, checking responses and source references, triggering escalation scenarios, creating tickets and verifying ticket status updates.

## Review & Understanding

The application was tested through automated tests and manual end-to-end workflows. I reviewed the implementation and focused on understanding how document ingestion, retrieval, response generation, escalation and ticket management work together.
