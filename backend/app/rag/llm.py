import json
import logging
from dataclasses import dataclass
from typing import List, Literal, Optional, Sequence
from google import genai
from google.genai import types
from google.genai.errors import APIError

from app.core.config import settings
from app.core.prompts import (
    INTENT_CLASSIFIER_SYSTEM_PROMPT,
    SUPPORT_ASSISTANT_SYSTEM_PROMPT,
)
from app.rag.vector_store import RetrievedChunk

logger = logging.getLogger(__name__)

VALID_INTENTS = (
    "greeting",
    "casual_conversation",
    "company_information",
    "order_support",
    "refund_support",
    "billing_issue",
    "complaint",
    "human_support_request",
    "follow_up",
    "ambiguous",
    "unsupported",
)

VALID_CATEGORIES = (
    "Billing",
    "Refund",
    "Account Access",
    "Order & Shipping",
    "Technical",
    "Complaint",
    "General Inquiry",
)


class LLMConfigurationError(Exception):
    """Raised when the Gemini API key is missing or unconfigured."""


class LLMServiceError(Exception):
    """Raised when the Gemini API request fails."""

    def __init__(self, message: str, status_code: int = 502):
        super().__init__(message)
        self.status_code = status_code


@dataclass
class IntentUnderstanding:
    intent: str
    needs_knowledge_base: bool
    search_query: str
    needs_escalation: bool
    suggested_category: str


@dataclass
class LLMGenerationResult:
    status: Literal["answered", "not_found", "conflict"]
    answer: str


def _format_context(chunks: Sequence[RetrievedChunk]) -> str:
    if not chunks:
        return "None retrieved."
    sections: List[str] = []
    for idx, chunk in enumerate(chunks, start=1):
        sections.append(
            f"[Document {idx}: {chunk.filename}]\n{chunk.text}"
        )
    return "\n\n---\n\n".join(sections)


def _format_history(history: Sequence[tuple[str, str]], limit: int = 8) -> str:
    if not history:
        return "None"
    lines = []
    for role, content in history[-limit:]:
        label = "Customer" if role == "customer" else "Assistant"
        lines.append(f"{label}: {content}")
    return "\n".join(lines)


def _call_gemini_json(system_instruction: str, contents: str, temperature: float = 0.2) -> str:
    if not settings.is_gemini_configured:
        logger.warning("Gemini request attempted while GEMINI_API_KEY is unconfigured.")
        raise LLMConfigurationError(
            "I'm temporarily unable to generate a response. Please try again shortly."
        )

    try:
        client = genai.Client(api_key=settings.GEMINI_API_KEY.strip())
        response = client.models.generate_content(
            model=settings.GEMINI_MODEL,
            contents=contents,
            config=types.GenerateContentConfig(
                system_instruction=system_instruction,
                temperature=temperature,
                response_mime_type="application/json",
            ),
        )
    except APIError as exc:
        code = getattr(exc, "code", None)
        msg = str(exc).lower()
        logger.warning("Gemini APIError (code=%s): %s", code, exc)
        if "free tier is not available" in msg or "set up billing" in msg or "billing" in msg or "credit" in msg:
            raise LLMServiceError(
                "I'm temporarily unable to generate a response",
                status_code=502,
            ) from exc
        if code in (401, 403) or "api key" in msg or "permission" in msg or "unauthenticated" in msg:
            raise LLMServiceError(
                "I'm temporarily unable to generate a response. Please try again shortly.",
                status_code=502,
            ) from exc
        if code == 429 or "rate" in msg or "quota" in msg or "resource_exhausted" in msg:
            raise LLMServiceError(
                "Our assistant is handling high demand right now. Please wait a moment and try again.",
                status_code=429,
            ) from exc
        if code in (408, 504) or "timeout" in msg or "deadline" in msg:
            raise LLMServiceError(
                "The response took longer than expected. Please try again.",
                status_code=504,
            ) from exc
        raise LLMServiceError(
            "I'm temporarily unable to generate a response. Please try again shortly.",
            status_code=502,
        ) from exc
    except TimeoutError as exc:
        logger.warning("Gemini request timed out")
        raise LLMServiceError(
            "The response took longer than expected. Please try again.",
            status_code=504,
        ) from exc
    except Exception as exc:
        logger.exception("Unexpected Gemini client failure: %s", exc)
        raise LLMServiceError(
            "I'm temporarily unable to generate a response. Please try again shortly.",
            status_code=502,
        ) from exc

    raw_text = (response.text or "").strip()
    if not raw_text:
        logger.warning("Gemini returned empty response text")
        raise LLMServiceError(
            "I'm temporarily unable to generate a response. Please try again shortly.",
            status_code=502,
        )
    return raw_text


def understand_intent_with_gemini(
    message: str,
    history: Sequence[tuple[str, str]] = (),
) -> IntentUnderstanding:
    """Step 2: Use Gemini with conversation history to classify intent and resolve follow-up queries."""
    history_block = _format_history(history, limit=6)
    prompt = (
        f"Conversation history:\n{history_block}\n\n"
        f"Latest customer message:\n{message}"
    )

    raw = _call_gemini_json(
        system_instruction=INTENT_CLASSIFIER_SYSTEM_PROMPT,
        contents=prompt,
        temperature=0.0,
    )

    try:
        parsed = json.loads(raw)
        intent = str(parsed.get("intent", "company_information"))
        if intent not in VALID_INTENTS:
            intent = "company_information"

        needs_kb = bool(parsed.get("needs_knowledge_base", intent in ("company_information", "follow_up", "refund_support")))
        search_query = str(parsed.get("search_query") or "").strip() or message.strip()
        needs_escalation = bool(parsed.get("needs_escalation", False))
        category = str(parsed.get("suggested_category", "General Inquiry"))
        if category not in VALID_CATEGORIES:
            category = "General Inquiry"

        return IntentUnderstanding(
            intent=intent,
            needs_knowledge_base=needs_kb,
            search_query=search_query,
            needs_escalation=needs_escalation,
            suggested_category=category,
        )
    except json.JSONDecodeError:
        logger.warning("Intent classifier returned non-JSON; defaulting to company_information.")
        return IntentUnderstanding(
            intent="company_information",
            needs_knowledge_base=True,
            search_query=message.strip(),
            needs_escalation=False,
            suggested_category="General Inquiry",
        )


def generate_conversational_response(
    message: str,
    intent: str,
    chunks: Sequence[RetrievedChunk],
    history: Sequence[tuple[str, str]] = (),
    kb_checked: bool = False,
    escalation_needed: bool = False,
) -> LLMGenerationResult:
    """Steps 5-6: Generate a natural, customer-friendly Gemini response grounded in supplied context."""
    history_block = _format_history(history, limit=8)
    context_block = _format_context(chunks) if kb_checked else "Not required for this message."

    if kb_checked and not chunks:
        grounding_note = (
            "Knowledge-base search status: No matching company documents were found for this topic. "
            "Do NOT claim the company definitively offers or does not offer a specific service, carrier, or delivery method (for example, do not invent 'delivery trucks' or 'postal services' unless stated in the knowledge base). "
            "Respond warmly and naturally — for playful queries like helicopter delivery, respond lightly (e.g. 'Haha, not by helicopter! I don't have confirmed details on our delivery methods in our company info, though...') and ask if there's something specific about their delivery you can help with."
        )
    elif kb_checked and chunks:
        grounding_note = (
            "Knowledge-base search status: Relevant excerpts are provided below. "
            "Answer strictly using these excerpts without inventing unstated policies."
        )
    else:
        grounding_note = (
            "Knowledge-base search status: Not needed for this conversational turn."
        )

    escalation_note = (
        "Escalation guidance: This issue requires human support review. Acknowledge warmly, explain briefly why human assistance helps, and ask if the customer would like to create a support ticket."
        if escalation_needed
        else "Escalation guidance: Do NOT push or offer a support ticket unless the customer asks for one."
    )

    prompt = (
        f"Detected customer intent: {intent}\n"
        f"{grounding_note}\n"
        f"{escalation_note}\n\n"
        f"Conversation history:\n{history_block}\n\n"
        f"Supplied company knowledge base:\n{context_block}\n\n"
        f"Current customer message:\n{message}\n\n"
        "Respond with a JSON object having exactly two fields:\n"
        '- "status": "answered" (when answered or handled naturally), "not_found" (if company policy info was needed but missing/insufficient in the supplied knowledge base), or "conflict" (if supplied documents contradict each other)\n'
        '- "answer": your concise, natural, customer-friendly reply.'
    )

    raw = _call_gemini_json(
        system_instruction=SUPPORT_ASSISTANT_SYSTEM_PROMPT,
        contents=prompt,
        temperature=0.3,
    )

    try:
        parsed = json.loads(raw)
        status = parsed.get("status", "answered")
        answer = str(parsed.get("answer", "")).strip()
        if status not in ("answered", "not_found", "conflict"):
            status = "answered"
        if not answer:
            answer = "Could you share a little more detail so I can help you properly?"
        if kb_checked and status == "answered" and _looks_like_kb_not_found(answer):
            status = "not_found"
        return LLMGenerationResult(status=status, answer=answer)
    except json.JSONDecodeError:
        status = "not_found" if (kb_checked and _looks_like_kb_not_found(raw)) else "answered"
        return LLMGenerationResult(status=status, answer=raw)


def _looks_like_kb_not_found(answer: str) -> bool:
    lowered = answer.lower()
    markers = (
        "doesn't provide information",
        "does not provide information",
        "doesn't specify",
        "does not specify",
        "doesn't cover",
        "does not cover",
        "don't have information",
        "do not have information",
        "don't have any information",
        "do not have any information",
        "don't have confirmed",
        "do not have confirmed",
        "cannot confirm",
        "can't confirm",
        "cannot find",
        "could not find",
        "couldn't find",
        "not mentioned in",
        "not specified in",
        "not included in",
    )
    return any(marker in lowered for marker in markers)


def generate_grounded_answer(
    question: str,
    chunks: Sequence[RetrievedChunk],
    history: Sequence[tuple[str, str]] = (),
) -> LLMGenerationResult:
    """Backward-compatible wrapper for direct grounded generation calls."""
    return generate_conversational_response(
        message=question,
        intent="company_information",
        chunks=chunks,
        history=history,
        kb_checked=True,
        escalation_needed=False,
    )
