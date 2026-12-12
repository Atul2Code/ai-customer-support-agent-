import json
from pathlib import Path
from types import SimpleNamespace
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.database.session import Base, get_db
from app.main import app
from app.rag import vector_store as vs_module
from app.services import chat_service as chat_service_module
from app.services import knowledge_base as kb_module


@pytest.fixture()
def test_client(tmp_path, monkeypatch):
    """Create an isolated SQLite DB, upload dir, and ChromaDB directory per test case."""
    db_path = tmp_path / "test_support.db"
    chroma_dir = tmp_path / "chroma_db"
    upload_dir = tmp_path / "uploads"
    chroma_dir.mkdir()
    upload_dir.mkdir()

    test_engine = create_engine(
        f"sqlite:///{db_path}",
        connect_args={"check_same_thread": False},
        future=True,
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)
    Base.metadata.create_all(bind=test_engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    test_store = vs_module.ChromaVectorStore(
        persist_dir=str(chroma_dir),
        collection_name="test_kb",
    )

    monkeypatch.setattr(settings, "UPLOAD_DIR", str(upload_dir))
    monkeypatch.setattr(settings, "CHROMA_PERSIST_DIR", str(chroma_dir))
    monkeypatch.setattr(vs_module, "vector_store", test_store)
    monkeypatch.setattr(kb_module, "vector_store", test_store)
    monkeypatch.setattr(chat_service_module, "vector_store", test_store)
    monkeypatch.setattr("app.api.routes.vector_store", test_store)

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        yield client, TestingSessionLocal, chroma_dir
    app.dependency_overrides.clear()


def _install_smart_fake_gemini(monkeypatch, captured_prompts):
    """Install a deterministic fake Gemini client handling both Step-2 intent and Step-5 response calls."""
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-key-for-mocked-gemini")

    class SmartFakeModels:
        def generate_content(self, model, contents, config):
            captured_prompts.append(contents)
            # Step 2: Intent classification call
            if "Latest customer message:" in contents:
                msg = contents.split("Latest customer message:\n", 1)[1].strip().lower()
                if msg in ("hi", "hello", "hey"):
                    payload = {
                        "intent": "greeting",
                        "needs_knowledge_base": False,
                        "search_query": "",
                        "needs_escalation": False,
                        "suggested_category": "General Inquiry",
                    }
                elif "how are you" in msg or "thanks" in msg or "help me with" in msg:
                    payload = {
                        "intent": "casual_conversation",
                        "needs_knowledge_base": False,
                        "search_query": "",
                        "needs_escalation": False,
                        "suggested_category": "General Inquiry",
                    }
                elif "terrible" in msg:
                    payload = {
                        "intent": "complaint",
                        "needs_knowledge_base": False,
                        "search_query": "",
                        "needs_escalation": False,
                        "suggested_category": "Complaint",
                    }
                elif "helicopter" in msg:
                    payload = {
                        "intent": "unsupported",
                        "needs_knowledge_base": True,
                        "search_query": "helicopter delivery shipping",
                        "needs_escalation": False,
                        "suggested_category": "Order & Shipping",
                    }
                elif msg in ("what?", "why?"):
                    payload = {
                        "intent": "ambiguous",
                        "needs_knowledge_base": False,
                        "search_query": "",
                        "needs_escalation": False,
                        "suggested_category": "General Inquiry",
                    }
                elif "shipping" in msg:
                    payload = {
                        "intent": "follow_up",
                        "needs_knowledge_base": True,
                        "search_query": "return shipping fee charges",
                        "needs_escalation": False,
                        "suggested_category": "Refund",
                    }
                elif "charged twice" in msg:
                    payload = {
                        "intent": "billing_issue",
                        "needs_knowledge_base": False,
                        "search_query": "",
                        "needs_escalation": True,
                        "suggested_category": "Billing",
                    }
                elif "human" in msg:
                    payload = {
                        "intent": "human_support_request",
                        "needs_knowledge_base": False,
                        "search_query": "",
                        "needs_escalation": True,
                        "suggested_category": "General Inquiry",
                    }
                else:
                    payload = {
                        "intent": "company_information",
                        "needs_knowledge_base": True,
                        "search_query": msg,
                        "needs_escalation": False,
                        "suggested_category": "Refund",
                    }
                return SimpleNamespace(text=json.dumps(payload))

            # Step 5: Conversational response generation call
            if "Detected customer intent: greeting" in contents:
                return SimpleNamespace(
                    text=json.dumps({"status": "answered", "answer": "Hey! Welcome to our support team. How can I help you today?"})
                )
            if "Detected customer intent: casual_conversation" in contents:
                return SimpleNamespace(
                    text=json.dumps({"status": "answered", "answer": "I'm doing well, thank you! I can help with returns, refunds, and shipping questions."})
                )
            if "Detected customer intent: complaint" in contents:
                return SimpleNamespace(
                    text=json.dumps({"status": "answered", "answer": "I'm sorry your experience hasn't been good. Could you tell me a little more about what went wrong?"})
                )
            if "Detected customer intent: unsupported" in contents:
                return SimpleNamespace(
                    text=json.dumps({"status": "not_found", "answer": "Haha, not by helicopter! I don't have confirmed details on specialty delivery methods, though. Is there something about your delivery I can check?"})
                )
            if "Detected customer intent: ambiguous" in contents:
                return SimpleNamespace(
                    text=json.dumps({"status": "answered", "answer": "Could you share a little more detail about what you'd like help with?"})
                )
            if "Detected customer intent: billing_issue" in contents:
                return SimpleNamespace(
                    text=json.dumps({"status": "answered", "answer": "I'm sorry about the duplicate charge. Our team needs to review this—would you like me to create a support ticket?"})
                )
            if "Detected customer intent: human_support_request" in contents:
                return SimpleNamespace(
                    text=json.dumps({"status": "answered", "answer": "Of course! I can connect you with our support team. Would you like to create a support ticket?"})
                )
            return SimpleNamespace(
                text=json.dumps(
                    {
                        "status": "answered",
                        "answer": "You can return most items within 30 days of delivery for a full refund.",
                    }
                )
            )

    class SmartFakeClient:
        def __init__(self, api_key):
            self.models = SmartFakeModels()

    monkeypatch.setattr("app.rag.llm.genai.Client", SmartFakeClient)


def test_end_to_end_kb_rag_escalation_ticketing_and_persistence(test_client, monkeypatch):
    client, _, chroma_dir = test_client
    sample_pdf = Path(__file__).resolve().parents[2] / "sample_documents" / "Return_Policy.pdf"
    assert sample_pdf.exists()

    # TEST 1: Upload real PDF, verify extraction/chunking/embedding/Chroma storage & duplicate protection
    with sample_pdf.open("rb") as f:
        upload_res = client.post(
            "/kb/upload",
            files={"file": ("Return_Policy.pdf", f, "application/pdf")},
        )
    assert upload_res.status_code == 200
    doc_data = upload_res.json()
    assert doc_data["status"] == "Processed"
    assert doc_data["chunk_count"] >= 2
    assert doc_data["is_duplicate"] is False

    # Duplicate upload should not create duplicate chunks
    with sample_pdf.open("rb") as f:
        dup_res = client.post(
            "/kb/upload",
            files={"file": ("Return_Policy.pdf", f, "application/pdf")},
        )
    assert dup_res.status_code == 200
    assert dup_res.json()["is_duplicate"] is True
    assert dup_res.json()["id"] == doc_data["id"]

    captured_prompts = []
    _install_smart_fake_gemini(monkeypatch, captured_prompts)

    # Casual greeting & small talk bypass RAG and escalation completely
    hi_res = client.post("/chat", json={"message": "Hi"})
    assert hi_res.status_code == 200
    hi_data = hi_res.json()
    assert hi_data["intent"] == "greeting"
    assert hi_data["sources"] == []
    assert hi_data["confidence"] is None
    assert hi_data["escalation_triggered"] is False
    assert hi_data["offer_ticket"] is False

    conv_id = hi_data["conversation_id"]
    how_res = client.post("/chat", json={"conversation_id": conv_id, "message": "How are you?"})
    assert how_res.status_code == 200
    assert how_res.json()["offer_ticket"] is False

    # Initial complaint without specifics acknowledges frustration & asks clarifying question (no forced ticket)
    comp_res = client.post("/chat", json={"conversation_id": conv_id, "message": "You guys are terrible."})
    assert comp_res.status_code == 200
    assert comp_res.json()["intent"] == "complaint"
    assert comp_res.json()["offer_ticket"] is False

    # Ambiguous one-word query asks politely without ticket prompt
    what_res = client.post("/chat", json={"conversation_id": conv_id, "message": "What?"})
    assert what_res.status_code == 200
    assert what_res.json()["intent"] == "ambiguous"
    assert what_res.json()["offer_ticket"] is False

    # Grounded KB question with real Chroma retrieval + source citations
    rag_res = client.post(
        "/chat",
        json={"conversation_id": conv_id, "message": "How long do I have to return an item?"},
    )
    assert rag_res.status_code == 200
    rag_data = rag_res.json()
    assert rag_data["intent"] == "company_information"
    assert rag_data["escalation_triggered"] is False
    assert "30 days" in rag_data["message"]["content"]
    assert len(rag_data["sources"]) >= 1
    assert rag_data["sources"][0]["filename"] == "Return_Policy.pdf"

    # Follow-up question uses conversation history in prompt
    followup_res = client.post(
        "/chat",
        json={"conversation_id": conv_id, "message": "What about shipping charges?"},
    )
    assert followup_res.status_code == 200
    assert "How long do I have to return an item?" in captured_prompts[-1]

    # Unsupported playful question: no hallucination, no unnecessary ticket prompt
    unrelated_res = client.post(
        "/chat",
        json={"conversation_id": conv_id, "message": "Do you deliver by helicopter?"},
    )
    assert unrelated_res.status_code == 200
    unrelated_data = unrelated_res.json()
    assert unrelated_data["intent"] == "unsupported"
    assert unrelated_data["sources"] == []
    assert unrelated_data["offer_ticket"] is False
    assert unrelated_data["is_escalated"] is False

    # Explicit human request offers ticket creation without auto-forcing form before click
    human_res = client.post(
        "/chat",
        json={"conversation_id": conv_id, "message": "I want to talk to a human."},
    )
    assert human_res.status_code == 200
    human_data = human_res.json()
    assert human_data["intent"] == "human_support_request"
    assert human_data["escalation_triggered"] is True
    assert human_data["offer_ticket"] is True
    assert human_data["show_ticket_form"] is False
    assert human_data["is_escalated"] is False

    ticket_res = client.post(
        "/tickets",
        json={
            "conversation_id": conv_id,
            "customer_name": "Rahul Tester",
            "customer_email": "rahul@example.com",
            "issue_summary": "Need help with return inquiry",
            "category": "Refund",
            "escalation_reason": human_data["escalation_reason"],
        },
    )
    assert ticket_res.status_code == 201
    ticket = ticket_res.json()
    assert ticket["status"] == "Open"
    assert ticket["conversation_id"] == conv_id

    # Duplicate ticket submission for same conversation must be blocked (409)
    dup_ticket = client.post(
        "/tickets",
        json={
            "conversation_id": conv_id,
            "customer_name": "Rahul Tester",
            "customer_email": "rahul@example.com",
            "issue_summary": "Duplicate submit",
            "category": "Refund",
        },
    )
    assert dup_ticket.status_code == 409

    # Account-specific billing dispute in a new conversation offers ticket creation
    billing_res = client.post(
        "/chat",
        json={"message": "I was charged twice for my last order and need a refund now."},
    )
    assert billing_res.status_code == 200
    billing_data = billing_res.json()
    assert billing_data["intent"] == "billing_issue"
    assert billing_data["escalation_triggered"] is True
    assert billing_data["offer_ticket"] is True
    assert billing_data["suggested_category"] == "Billing"

    # Persistence & Ticket Status Workflow
    patch_res = client.patch(
        f"/tickets/{ticket['id']}/status",
        json={"status": "Resolved"},
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["status"] == "Resolved"

    detail_res = client.get(f"/tickets/{ticket['id']}")
    assert detail_res.status_code == 200
    assert detail_res.json()["status"] == "Resolved"
    assert len(detail_res.json()["messages"]) >= 10

    conv_res = client.get(f"/conversations/{conv_id}")
    assert conv_res.status_code == 200
    assert conv_res.json()["is_escalated"] is True
    assert conv_res.json()["ticket_id"] == ticket["id"]
    assert conv_res.json()["ticket_status"] == "Resolved"

    reopened_store = vs_module.ChromaVectorStore(
        persist_dir=str(chroma_dir),
        collection_name="test_kb",
    )
    assert reopened_store.count() == doc_data["chunk_count"]

    # Delete document removes both SQLite metadata AND ChromaDB vector chunks
    del_res = client.delete(f"/kb/documents/{doc_data['id']}")
    assert del_res.status_code == 204
    assert reopened_store.count() == 0
    assert client.get("/kb/documents").json() == []


def test_txt_docx_ingestion_and_didn_not_help_escalation(test_client, monkeypatch, tmp_path):
    client, _, _ = test_client
    from docx import Document as DocxDocument

    # 1. Upload TXT
    faq_txt = Path(__file__).resolve().parents[2] / "sample_documents" / "Shipping_and_Support_FAQ.txt"
    with faq_txt.open("rb") as f:
        txt_res = client.post("/kb/upload", files={"file": ("Shipping_FAQ.txt", f, "text/plain")})
    assert txt_res.status_code == 200
    assert txt_res.json()["status"] == "Processed"
    assert txt_res.json()["file_type"] == "TXT"
    assert txt_res.json()["chunk_count"] >= 1

    # 2. Upload real DOCX (bonus)
    docx_path = tmp_path / "Warranty_Guide.docx"
    docx = DocxDocument()
    docx.add_paragraph("Electronics include a 2-year extended warranty for registered members.")
    docx.save(str(docx_path))
    with docx_path.open("rb") as f:
        docx_res = client.post(
            "/kb/upload",
            files={
                "file": (
                    "Warranty_Guide.docx",
                    f,
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                )
            },
        )
    assert docx_res.status_code == 200
    assert docx_res.json()["status"] == "Processed"
    assert docx_res.json()["file_type"] == "DOCX"
    assert docx_res.json()["chunk_count"] >= 1

    # 3. Verify "Your answer didn't help" triggers human escalation
    _install_smart_fake_gemini(monkeypatch, [])
    not_helpful_res = client.post("/chat", json={"message": "Your answer didn't help."})
    assert not_helpful_res.status_code == 200
    assert not_helpful_res.json()["escalation_triggered"] is True
    assert not_helpful_res.json()["offer_ticket"] is True
    assert not_helpful_res.json()["intent"] == "human_support_request"


def test_error_handling_cases(test_client, monkeypatch):
    client, _, _ = test_client

    # 1. Unsupported file type
    bad_ext = client.post(
        "/kb/upload",
        files={"file": ("malware.exe", b"MZ...", "application/octet-stream")},
    )
    assert bad_ext.status_code == 400
    assert "Unsupported file type" in bad_ext.json()["detail"]

    # 1b. Unsupported PNG file type
    bad_png = client.post(
        "/kb/upload",
        files={"file": ("screenshot.png", b"\x89PNG\r\n\x1a\n", "image/png")},
    )
    assert bad_png.status_code == 400
    assert "Unsupported file type" in bad_png.json()["detail"]

    # 2. Empty file
    empty_txt = client.post(
        "/kb/upload",
        files={"file": ("empty.txt", b"", "text/plain")},
    )
    assert empty_txt.status_code == 400
    assert "empty" in empty_txt.json()["detail"].lower()

    # 3. Corrupted / unreadable PDF creates Failed record
    bad_pdf = client.post(
        "/kb/upload",
        files={"file": ("broken.pdf", b"%PDF-1.4-corrupted-bytes", "application/pdf")},
    )
    assert bad_pdf.status_code == 200
    assert bad_pdf.json()["status"] == "Failed"
    assert bad_pdf.json()["error_message"]

    # 4. Empty chat message
    empty_chat = client.post("/chat", json={"message": "   "})
    assert empty_chat.status_code == 422

    # 5. Missing/invalid ticket contact details
    bad_ticket = client.post(
        "/tickets",
        json={
            "customer_name": "Alice",
            "customer_email": "not-an-email",
            "issue_summary": "Need assistance",
            "category": "Billing",
        },
    )
    assert bad_ticket.status_code == 422

    # 6. Missing GEMINI_API_KEY returns customer-friendly 503 with zero leaked key names or orphan DB msgs
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "")
    no_key_res = client.post("/chat", json={"message": "How long do I have to return an item?"})
    assert no_key_res.status_code == 503
    assert "temporarily unable to generate a response" in no_key_res.json()["detail"].lower()
    assert "GEMINI_API_KEY" not in no_key_res.json()["detail"]
    assert client.get("/conversations").json() == []

    # 7. Invalid Gemini API key returns customer-friendly error without stack trace or key exposure
    from google.genai.errors import APIError

    class InvalidKeyModels:
        def generate_content(self, model, contents, config):
            raise APIError(401, {"error": {"message": "API key not valid"}})

    class InvalidKeyClient:
        def __init__(self, api_key):
            self.models = InvalidKeyModels()

    monkeypatch.setattr(settings, "GEMINI_API_KEY", "bad-key-123")
    monkeypatch.setattr("app.rag.llm.genai.Client", InvalidKeyClient)
    bad_key_res = client.post("/chat", json={"message": "How long do I have to return an item?"})
    assert bad_key_res.status_code == 502
    assert "temporarily unable to generate a response" in bad_key_res.json()["detail"].lower()
    assert "Traceback" not in bad_key_res.text
    assert "API key" not in bad_key_res.json()["detail"]

    # 8. Oversized file validation
    monkeypatch.setattr(settings, "MAX_UPLOAD_SIZE_MB", 1)
    big_res = client.post(
        "/kb/upload",
        files={"file": ("huge.txt", b"x" * (1024 * 1024 + 10), "text/plain")},
    )
    assert big_res.status_code == 400
    assert "maximum allowed size" in big_res.json()["detail"].lower()

    # 9. Rate limit (429), timeout (504), invalid ticket ID (404/422), malformed request (422)
    class RateLimitModels:
        def generate_content(self, model, contents, config):
            raise APIError(429, {"error": {"message": "RESOURCE_EXHAUSTED"}})

    class RateLimitClient:
        def __init__(self, api_key):
            self.models = RateLimitModels()

    monkeypatch.setattr("app.rag.llm.genai.Client", RateLimitClient)
    res_429 = client.post("/chat", json={"message": "Hi"})
    assert res_429.status_code == 429
    assert "high demand" in res_429.json()["detail"].lower()

    class TimeoutModels:
        def generate_content(self, model, contents, config):
            raise TimeoutError("Deadline exceeded")

    class TimeoutClient:
        def __init__(self, api_key):
            self.models = TimeoutModels()

    monkeypatch.setattr("app.rag.llm.genai.Client", TimeoutClient)
    res_504 = client.post("/chat", json={"message": "Hi"})
    assert res_504.status_code == 504
    assert "longer than expected" in res_504.json()["detail"].lower()

    assert client.get("/tickets/99999").status_code == 404
    assert client.get("/tickets/not-an-int").status_code == 422
    assert client.post("/chat", json={}).status_code == 422


def test_multiple_conversations_stay_isolated(test_client, monkeypatch):
    client, _, _ = test_client
    _install_smart_fake_gemini(monkeypatch, [])

    r1 = client.post("/chat", json={"message": "I was charged twice on invoice 1."})
    r2 = client.post("/chat", json={"message": "Hi"})
    assert r1.status_code == 200 and r2.status_code == 200
    c1 = r1.json()["conversation_id"]
    c2 = r2.json()["conversation_id"]
    assert c1 != c2

    conv1 = client.get(f"/conversations/{c1}").json()
    conv2 = client.get(f"/conversations/{c2}").json()
    assert len(conv1["messages"]) == 2
    assert len(conv2["messages"]) == 2
    assert "charged twice" in conv1["messages"][0]["content"]
    assert conv2["messages"][0]["content"] == "Hi"
