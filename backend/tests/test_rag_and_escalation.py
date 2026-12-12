from app.core.config import settings
from app.rag.chunker import chunk_text
from app.rag.llm import LLMServiceError, _call_gemini_json, _looks_like_kb_not_found
from app.services.escalation import build_issue_summary, evaluate_pre_rag_escalation
from app.services.intent import build_contextual_retrieval_query, detect_casual_intent


def test_chunk_text_respects_size_and_preserves_content():
    paragraph = (
        "Customers can return most unopened items within 30 days of delivery for a full refund. "
        "Items must be in original packaging with all tags attached. "
    )
    long_text = "\n\n".join([paragraph * 4 for _ in range(4)])

    chunks = chunk_text(long_text, chunk_size=650, chunk_overlap=80)

    assert len(chunks) >= 3
    for chunk in chunks:
        assert 50 < len(chunk) <= 720
    # Verify words across the whole text appear in chunks
    joined = " ".join(chunks)
    assert "30 days of delivery" in joined
    assert "original packaging" in joined


def test_escalation_triggers_on_explicit_human_request():
    for phrase in (
        "I want to talk to a human.",
        "Connect me with an agent",
        "Your answer didn't help.",
        "I need human support",
    ):
        decision = evaluate_pre_rag_escalation(phrase)
        assert decision.should_escalate is True
        assert "human" in (decision.reason or "").lower()


def test_escalation_triggers_on_billing_and_account_issues():
    billing = evaluate_pre_rag_escalation(
        "I was charged twice for my last order and need a refund now."
    )
    assert billing.should_escalate is True
    assert billing.category == "Billing"

    access = evaluate_pre_rag_escalation("I am locked out and can't log in to my account.")
    assert access.should_escalate is True
    assert access.category == "Account Access"


def test_policy_questions_do_not_trigger_pre_rag_escalation():
    for question in (
        "How long do I have to return an item?",
        "What is your refund policy for defective products?",
        "How long does standard shipping take?",
    ):
        decision = evaluate_pre_rag_escalation(question)
        assert decision.should_escalate is False


def test_build_issue_summary_ignores_generic_human_request():
    summary = build_issue_summary(
        [
            "My package arrived with a cracked screen.",
            "I want to talk to a human.",
        ]
    )
    assert "cracked screen" in summary


def test_casual_intent_detection_and_bypass_guards():
    for msg in ("Hi", "Hello!", "Hey there", "Good morning", "How are you?", "What's up?"):
        res = detect_casual_intent(msg)
        assert res is not None
        assert res.intent == "greeting"
        assert res.direct_reply

    for msg in ("Thanks", "Thank you!", "Okay", "Got it", "That's helpful"):
        res = detect_casual_intent(msg)
        assert res is not None
        assert res.intent == "appreciation"
        assert res.direct_reply

    # Real policy or support messages that start with a greeting must NOT be swallowed
    for msg in (
        "Hi, what is your return policy?",
        "Hello, I was charged twice",
        "Thanks, what about refunds?",
    ):
        assert detect_casual_intent(msg) is None


def test_contextual_followup_query_enrichment():
    enriched = build_contextual_retrieval_query(
        "What about the shipping fee?",
        ["Hi", "How long can I return an item?"],
    )
    assert "return an item" in enriched
    assert "shipping fee" in enriched


def test_not_found_phrase_inference_catches_polite_missing_policy():
    assert _looks_like_kb_not_found(
        "Our return policy doesn't provide information on international customs charges."
    )
    assert not _looks_like_kb_not_found(
        "You can return most items within 30 days of delivery for a full refund."
    )


def test_gemini_billing_403_returns_actionable_message_and_401_stays_generic(monkeypatch):
    import pytest
    from google.genai.errors import APIError

    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-key")

    class BillingModels:
        def generate_content(self, model, contents, config):
            raise APIError(
                403,
                {
                    "error": {
                        "message": "The Gemini API free tier is not available for this project. Please set up billing."
                    }
                },
            )

    class BillingClient:
        def __init__(self, api_key):
            self.models = BillingModels()

    monkeypatch.setattr("app.rag.llm.genai.Client", BillingClient)
    with pytest.raises(LLMServiceError) as exc_info:
        _call_gemini_json("sys", "hello")
    assert str(exc_info.value) == "I'm temporarily unable to generate a response"
    assert exc_info.value.status_code == 502

    class AuthModels:
        def generate_content(self, model, contents, config):
            raise APIError(401, {"error": {"message": "API key not valid"}})

    class AuthClient:
        def __init__(self, api_key):
            self.models = AuthModels()

    monkeypatch.setattr("app.rag.llm.genai.Client", AuthClient)
    with pytest.raises(LLMServiceError) as auth_exc:
        _call_gemini_json("sys", "hello")
    assert "temporarily unable to generate a response" in str(auth_exc.value).lower()
    assert "api key" not in str(auth_exc.value).lower()
