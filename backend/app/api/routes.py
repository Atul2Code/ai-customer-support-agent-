import logging
from typing import List, Optional
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import settings, validate_startup_environment
from app.database.session import get_db
from app.models.models import Conversation
from app.rag.embeddings import EmbeddingError
from app.rag.llm import LLMConfigurationError, LLMServiceError
from app.rag.vector_store import VectorStoreError, vector_store
from app.schemas.schemas import (
    ChatRequest,
    ChatResponse,
    ConversationOut,
    ConversationSummaryOut,
    DocumentOut,
    HealthResponse,
    TicketCreateRequest,
    TicketDetailOut,
    TicketOut,
    TicketStatusUpdateRequest,
)
from app.services.chat_service import handle_chat_turn, message_to_schema
from app.services.knowledge_base import (
    KnowledgeBaseValidationError,
    delete_document,
    ingest_document,
    list_documents,
)
from app.services.ticket_service import (
    TicketConflictError,
    TicketNotFoundError,
    create_ticket_from_request,
    get_ticket_with_messages,
    list_tickets,
    update_ticket_status,
)

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/health", response_model=HealthResponse, tags=["System"])
def health_check() -> HealthResponse:
    warnings = validate_startup_environment()
    return HealthResponse(
        status="ok",
        gemini_configured=settings.is_gemini_configured,
        embedding_model=settings.EMBEDDING_MODEL,
        chroma_documents=vector_store.count(),
        warnings=warnings,
    )


# --- Knowledge Base Endpoints ---


@router.post(
    "/kb/upload",
    response_model=DocumentOut,
    status_code=status.HTTP_200_OK,
    tags=["Knowledge Base"],
)
async def upload_kb_document(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> DocumentOut:
    try:
        content = await file.read()
        doc, is_duplicate = ingest_document(
            db=db,
            filename=file.filename or "",
            content=content,
        )
        return DocumentOut(
            id=doc.id,
            filename=doc.filename,
            file_type=doc.file_type,
            file_size=doc.file_size,
            status=doc.status,
            chunk_count=doc.chunk_count,
            error_message=doc.error_message,
            is_duplicate=is_duplicate,
            created_at=doc.created_at,
            updated_at=doc.updated_at,
        )
    except KnowledgeBaseValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except SQLAlchemyError as exc:
        logger.exception("Database error during document upload")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="A database error occurred while saving the document.",
        ) from exc


@router.get("/kb/documents", response_model=List[DocumentOut], tags=["Knowledge Base"])
def get_kb_documents(db: Session = Depends(get_db)) -> List[DocumentOut]:
    try:
        docs = list_documents(db)
        return [
            DocumentOut(
                id=d.id,
                filename=d.filename,
                file_type=d.file_type,
                file_size=d.file_size,
                status=d.status,
                chunk_count=d.chunk_count,
                error_message=d.error_message,
                is_duplicate=False,
                created_at=d.created_at,
                updated_at=d.updated_at,
            )
            for d in docs
        ]
    except SQLAlchemyError as exc:
        logger.exception("Database error listing KB documents")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to load knowledge-base documents right now.",
        ) from exc


@router.delete(
    "/kb/documents/{document_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["Knowledge Base"],
)
def remove_kb_document(document_id: int, db: Session = Depends(get_db)) -> None:
    deleted = delete_document(db, document_id)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document #{document_id} was not found.",
        )


# --- Chat & Conversation Endpoints ---


@router.post("/chat", response_model=ChatResponse, tags=["Chat"])
def chat_endpoint(payload: ChatRequest, db: Session = Depends(get_db)) -> ChatResponse:
    try:
        return handle_chat_turn(db=db, payload=payload)
    except LLMConfigurationError as exc:
        logger.warning("Chat blocked due to LLM configuration error: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="I'm temporarily unable to generate a response. Please try again shortly.",
        ) from exc
    except LLMServiceError as exc:
        logger.warning("Chat LLM service error: %s", exc)
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    except (EmbeddingError, VectorStoreError) as exc:
        logger.exception("Knowledge base retrieval error during chat: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="I'm temporarily unable to search our knowledge base. Please try again shortly.",
        ) from exc
    except SQLAlchemyError as exc:
        logger.exception("Database error during chat")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="I couldn't save your message right now. Please try again.",
        ) from exc


@router.get(
    "/conversations",
    response_model=List[ConversationSummaryOut],
    tags=["Conversations"],
)
def get_conversations(db: Session = Depends(get_db)) -> List[ConversationSummaryOut]:
    conversations = (
        db.query(Conversation)
        .order_by(Conversation.updated_at.desc())
        .limit(50)
        .all()
    )
    summaries: List[ConversationSummaryOut] = []
    for conv in conversations:
        last_msg = conv.messages[-1].content if conv.messages else None
        preview = (last_msg[:90] + "...") if last_msg and len(last_msg) > 90 else last_msg
        summaries.append(
            ConversationSummaryOut(
                id=conv.id,
                customer_name=conv.customer_name,
                customer_email=conv.customer_email,
                is_escalated=conv.is_escalated,
                ticket_id=conv.ticket_id,
                last_message_preview=preview,
                message_count=len(conv.messages),
                created_at=conv.created_at,
                updated_at=conv.updated_at,
            )
        )
    return summaries


@router.get(
    "/conversations/{conversation_id}",
    response_model=ConversationOut,
    tags=["Conversations"],
)
def get_conversation(conversation_id: str, db: Session = Depends(get_db)) -> ConversationOut:
    conv = db.query(Conversation).filter(Conversation.id == conversation_id).first()
    if not conv:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found.",
        )
    return ConversationOut(
        id=conv.id,
        customer_name=conv.customer_name,
        customer_email=conv.customer_email,
        is_escalated=conv.is_escalated,
        escalation_reason=conv.escalation_reason,
        ticket_id=conv.ticket_id,
        ticket_status=conv.ticket.status if conv.ticket else None,
        created_at=conv.created_at,
        updated_at=conv.updated_at,
        messages=[message_to_schema(m) for m in conv.messages],
    )


# --- Support Ticket Endpoints ---


@router.post(
    "/tickets",
    response_model=TicketOut,
    status_code=status.HTTP_201_CREATED,
    tags=["Tickets"],
)
def create_ticket_endpoint(
    payload: TicketCreateRequest,
    db: Session = Depends(get_db),
) -> TicketOut:
    try:
        ticket = create_ticket_from_request(db=db, payload=payload)
        return TicketOut.model_validate(ticket)
    except TicketNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except TicketConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except SQLAlchemyError as exc:
        logger.exception("Database error creating ticket")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create support ticket due to a database error.",
        ) from exc


@router.get("/tickets", response_model=List[TicketOut], tags=["Tickets"])
def get_tickets_endpoint(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    category: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
) -> List[TicketOut]:
    try:
        tickets = list_tickets(db=db, status=status_filter, category=category, search=search)
        return [TicketOut.model_validate(t) for t in tickets]
    except SQLAlchemyError as exc:
        logger.exception("Database error listing tickets")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to load support tickets right now.",
        ) from exc


@router.get("/tickets/{ticket_id}", response_model=TicketDetailOut, tags=["Tickets"])
def get_ticket_detail_endpoint(
    ticket_id: int,
    db: Session = Depends(get_db),
) -> TicketDetailOut:
    try:
        ticket, messages = get_ticket_with_messages(db=db, ticket_id=ticket_id)
        return TicketDetailOut(
            id=ticket.id,
            conversation_id=ticket.conversation_id,
            customer_name=ticket.customer_name,
            customer_email=ticket.customer_email,
            issue_summary=ticket.issue_summary,
            category=ticket.category,
            status=ticket.status,
            escalation_reason=ticket.escalation_reason,
            notification_log=ticket.notification_log,
            created_at=ticket.created_at,
            updated_at=ticket.updated_at,
            messages=[message_to_schema(m) for m in messages],
        )
    except TicketNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.patch(
    "/tickets/{ticket_id}/status",
    response_model=TicketOut,
    tags=["Tickets"],
)
def patch_ticket_status_endpoint(
    ticket_id: int,
    payload: TicketStatusUpdateRequest,
    db: Session = Depends(get_db),
) -> TicketOut:
    try:
        ticket = update_ticket_status(db=db, ticket_id=ticket_id, new_status=payload.status)
        return TicketOut.model_validate(ticket)
    except TicketNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
