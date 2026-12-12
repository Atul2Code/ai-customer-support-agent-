import json
import logging
import uuid
from typing import List, Optional, Tuple
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.models import Conversation, Message, Ticket, utc_now
from app.rag.embeddings import embed_query
from app.rag.llm import (
    generate_conversational_response,
    understand_intent_with_gemini,
)
from app.rag.vector_store import RetrievedChunk, vector_store
from app.schemas.schemas import ChatRequest, ChatResponse, MessageOut, SourceCitation
from app.services.escalation import (
    build_issue_summary,
    evaluate_pre_rag_escalation,
)
from app.services.intent import detect_casual_intent
from app.services.ticket_service import create_ticket_for_escalation

logger = logging.getLogger(__name__)


def serialize_sources(chunks: List[RetrievedChunk]) -> str:
    payload = [
        {
            "document_id": c.document_id,
            "filename": c.filename,
            "chunk_index": c.chunk_index,
            "similarity_score": c.similarity_score,
            "excerpt": c.text[:220] + ("..." if len(c.text) > 220 else ""),
        }
        for c in chunks
    ]
    return json.dumps(payload)


def deserialize_sources(sources_json: Optional[str]) -> List[SourceCitation]:
    if not sources_json:
        return []
    try:
        items = json.loads(sources_json)
        return [SourceCitation(**item) for item in items]
    except Exception:
        return []


def message_to_schema(msg: Message) -> MessageOut:
    return MessageOut(
        id=msg.id,
        conversation_id=msg.conversation_id,
        role=msg.role,
        content=msg.content,
        sources=deserialize_sources(msg.sources_json),
        confidence=msg.confidence,
        is_escalated=msg.is_escalated,
        escalation_reason=msg.escalation_reason,
        created_at=msg.created_at,
    )


def _get_or_create_conversation(
    db: Session,
    conversation_id: Optional[str],
    customer_name: Optional[str],
    customer_email: Optional[str],
) -> Conversation:
    if conversation_id:
        conv = db.query(Conversation).filter(Conversation.id == conversation_id).first()
        if conv:
            if customer_name and not conv.customer_name:
                conv.customer_name = customer_name.strip()
            if customer_email and not conv.customer_email:
                conv.customer_email = customer_email.strip()
            db.commit()
            db.refresh(conv)
            return conv

    new_id = conversation_id.strip() if conversation_id and conversation_id.strip() else str(uuid.uuid4())
    conv = Conversation(
        id=new_id,
        customer_name=customer_name.strip() if customer_name else None,
        customer_email=customer_email.strip() if customer_email else None,
    )
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return conv


def _finalize_escalation_turn(
    db: Session,
    conv: Conversation,
    intent: str,
    customer_msg_text: str,
    assistant_text: str,
    escalation_reason: str,
    category: str,
    confidence: Optional[float] = None,
    cited_chunks: Optional[List[RetrievedChunk]] = None,
) -> ChatResponse:
    """
    Persist an escalation-eligible assistant message and offer ticket creation
    (or link automatically if contact details are already present).
    """
    customer_msgs = [
        m.content
        for m in conv.messages
        if m.role == "customer" and detect_casual_intent(m.content) is None
    ]
    summary = build_issue_summary(customer_msgs, fallback=customer_msg_text)
    sources_json = serialize_sources(cited_chunks or [])

    existing_ticket: Optional[Ticket] = None
    if conv.ticket_id:
        existing_ticket = db.query(Ticket).filter(Ticket.id == conv.ticket_id).first()

    ticket_id: Optional[int] = existing_ticket.id if existing_ticket else None
    ticket_status: Optional[str] = existing_ticket.status if existing_ticket else None
    requires_details = False
    offer_ticket = False

    if existing_ticket:
        final_text = (
            f"This conversation is already linked to Ticket #{existing_ticket.id} ({existing_ticket.status}). "
            "Our support team has your details and will follow up with you shortly."
        )
    elif conv.customer_name and conv.customer_email:
        ticket, _ = create_ticket_for_escalation(
            db=db,
            conversation=conv,
            customer_name=conv.customer_name,
            customer_email=conv.customer_email,
            issue_summary=summary,
            category=category,
            escalation_reason=escalation_reason,
            append_confirmation_message=False,
        )
        ticket_id = ticket.id
        ticket_status = ticket.status
        final_text = (
            f"{assistant_text}\n\n"
            f"Ticket #{ticket.id} — {ticket.status} has been created and linked to this conversation."
        )
    else:
        requires_details = True
        offer_ticket = True
        final_text = assistant_text

    assistant_msg = Message(
        conversation_id=conv.id,
        role="assistant",
        content=final_text,
        sources_json=sources_json,
        confidence=confidence,
        is_escalated=bool(ticket_id),
        escalation_reason=escalation_reason,
    )
    conv.updated_at = utc_now()
    db.add(assistant_msg)
    db.commit()
    db.refresh(assistant_msg)
    db.refresh(conv)

    return ChatResponse(
        conversation_id=conv.id,
        message=message_to_schema(assistant_msg),
        intent=intent,
        sources=deserialize_sources(assistant_msg.sources_json),
        confidence=confidence,
        escalation_triggered=True,
        is_escalated=conv.is_escalated,
        offer_ticket=offer_ticket,
        show_ticket_form=False,
        requires_customer_details=requires_details,
        escalation_reason=escalation_reason,
        suggested_category=category,
        suggested_summary=summary,
        ticket_id=ticket_id,
        ticket_status=ticket_status,
    )


def handle_chat_turn(db: Session, payload: ChatRequest) -> ChatResponse:
    """
    7-step Gemini-powered customer support pipeline:
    1. Retrieve relevant conversation history.
    2. Understand intent & context via Gemini (with mandatory escalation safety rails).
    3. Decide whether company knowledge is required.
    4. Retrieve relevant chunks from ChromaDB if needed.
    5. Send system prompt + history + current message + KB context to Gemini.
    6. Generate natural, helpful response.
    7. Persist conversation & return response.
    """
    # Step 1: Retrieve relevant conversation history
    existing_conv: Optional[Conversation] = None
    if payload.conversation_id:
        existing_conv = (
            db.query(Conversation)
            .filter(Conversation.id == payload.conversation_id)
            .first()
        )

    prior_history: List[Tuple[str, str]] = (
        [
            (m.role, m.content)
            for m in existing_conv.messages
            if m.role in ("customer", "assistant")
        ]
        if existing_conv
        else []
    )

    # Step 2: Gemini intent understanding + mandatory deterministic safety rails
    understanding = understand_intent_with_gemini(payload.message, prior_history)
    intent = understanding.intent
    needs_kb = understanding.needs_knowledge_base
    search_query = understanding.search_query
    needs_escalation = understanding.needs_escalation
    suggested_category = understanding.suggested_category
    escalation_reason: Optional[str] = None

    mandatory_rule = evaluate_pre_rag_escalation(payload.message)
    if mandatory_rule.should_escalate:
        needs_escalation = True
        escalation_reason = mandatory_rule.reason
        suggested_category = mandatory_rule.category
        if mandatory_rule.trigger_type == "explicit_human_request":
            intent = "human_support_request"
            needs_kb = False
        elif mandatory_rule.trigger_type == "sensitive_billing":
            intent = "billing_issue"
            needs_kb = False
        elif mandatory_rule.trigger_type == "account_access":
            intent = "order_support"
            needs_kb = False
        elif mandatory_rule.trigger_type == "sensitive_refund":
            intent = "refund_support"
        elif mandatory_rule.trigger_type == "complaint_sentiment":
            intent = "complaint"
            needs_kb = False

    # Never escalate greetings, casual conversation, or simple ambiguous clarifications
    if intent in ("greeting", "casual_conversation", "ambiguous"):
        needs_escalation = False
        if intent in ("greeting", "casual_conversation"):
            needs_kb = False

    # Step 3 & 4: Conditional knowledge-base retrieval from ChromaDB
    relevant_chunks: List[RetrievedChunk] = []
    best_score: Optional[float] = None
    kb_checked = False

    if needs_kb:
        kb_checked = True
        if vector_store.count() > 0:
            query_embedding = embed_query(search_query)
            retrieved_chunks = vector_store.query(
                query_embedding=query_embedding,
                top_k=settings.RAG_TOP_K,
            )
            best_score = retrieved_chunks[0].similarity_score if retrieved_chunks else 0.0
            relevant_chunks = [
                c
                for c in retrieved_chunks
                if c.similarity_score >= settings.RAG_SIMILARITY_THRESHOLD
            ]
        else:
            best_score = 0.0

    # Steps 5 & 6: Natural Gemini response generation
    llm_result = generate_conversational_response(
        message=payload.message,
        intent=intent,
        chunks=relevant_chunks,
        history=prior_history,
        kb_checked=kb_checked,
        escalation_needed=needs_escalation,
    )

    if llm_result.status == "conflict":
        needs_escalation = True
        escalation_reason = "Multiple policies require specialist clarification."

    # Step 7: Persist conversation and messages atomically
    conv = _get_or_create_conversation(
        db=db,
        conversation_id=payload.conversation_id,
        customer_name=payload.customer_name,
        customer_email=payload.customer_email,
    )
    user_msg = Message(
        conversation_id=conv.id,
        role="customer",
        content=payload.message,
    )
    conv.updated_at = utc_now()
    db.add(user_msg)
    db.commit()
    db.refresh(conv)

    # Cite sources ONLY when KB chunks were actually used to answer
    cited_chunks: List[RetrievedChunk] = []
    if kb_checked and relevant_chunks and llm_result.status == "answered":
        seen_docs = set()
        for chunk in relevant_chunks:
            key = (chunk.document_id, chunk.filename)
            if key not in seen_docs:
                seen_docs.add(key)
                cited_chunks.append(chunk)

    if needs_escalation:
        reason = escalation_reason or _default_reason_for_intent(intent)
        return _finalize_escalation_turn(
            db=db,
            conv=conv,
            intent=intent,
            customer_msg_text=payload.message,
            assistant_text=llm_result.answer,
            escalation_reason=reason,
            category=suggested_category,
            confidence=best_score,
            cited_chunks=cited_chunks,
        )

    # For genuine company/policy inquiries where KB lacks relevant info, offer optional ticket
    # without forcing escalation or showing a form automatically.
    should_offer_optional_ticket = (
        kb_checked
        and (not relevant_chunks or llm_result.status == "not_found")
        and intent in ("company_information", "follow_up", "refund_support", "order_support")
        and not conv.ticket_id
    )
    optional_reason = (
        "Requested information is not available in the knowledge base"
        if should_offer_optional_ticket
        else None
    )

    assistant_msg = Message(
        conversation_id=conv.id,
        role="assistant",
        content=llm_result.answer,
        sources_json=serialize_sources(cited_chunks),
        confidence=best_score,
        is_escalated=False,
        escalation_reason=optional_reason,
    )
    conv.updated_at = utc_now()
    db.add(assistant_msg)
    db.commit()
    db.refresh(assistant_msg)
    db.refresh(conv)

    return ChatResponse(
        conversation_id=conv.id,
        message=message_to_schema(assistant_msg),
        intent=intent,
        sources=deserialize_sources(assistant_msg.sources_json),
        confidence=best_score,
        escalation_triggered=False,
        is_escalated=conv.is_escalated,
        offer_ticket=should_offer_optional_ticket,
        show_ticket_form=False,
        requires_customer_details=should_offer_optional_ticket,
        escalation_reason=optional_reason,
        suggested_category=suggested_category if should_offer_optional_ticket else None,
        suggested_summary=build_issue_summary([payload.message]) if should_offer_optional_ticket else None,
        ticket_id=conv.ticket_id,
        ticket_status=conv.ticket.status if conv.ticket else None,
    )


def _default_reason_for_intent(intent: str) -> str:
    mapping = {
        "human_support_request": "Human support requested",
        "billing_issue": "Billing and payment verification required",
        "refund_support": "Order or refund verification required",
        "order_support": "Order or account verification required",
        "complaint": "Specialist follow-up requested",
    }
    return mapping.get(intent, "Support specialist review recommended")
