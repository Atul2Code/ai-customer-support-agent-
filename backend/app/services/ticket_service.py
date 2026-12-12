import logging
from typing import List, Optional, Tuple
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.models.models import Conversation, Message, Ticket
from app.schemas.schemas import TicketCreateRequest

logger = logging.getLogger(__name__)


class TicketConflictError(Exception):
    """Raised when attempting to create a duplicate ticket for an already-ticketed conversation."""


class TicketNotFoundError(Exception):
    """Raised when a requested ticket or linked conversation does not exist."""


def _build_notification_log(ticket_id: int, customer_email: str, category: str) -> str:
    return (
        f"[Simulated Notification] Confirmation email queued for {customer_email}; "
        f"#support-escalations alerted for Ticket #{ticket_id} ({category})."
    )


def create_ticket_for_escalation(
    db: Session,
    conversation: Optional[Conversation],
    customer_name: str,
    customer_email: str,
    issue_summary: str,
    category: str,
    escalation_reason: Optional[str] = None,
    append_confirmation_message: bool = True,
) -> Tuple[Ticket, bool]:
    """
    Create a support ticket and atomically link it to the conversation.

    Returns (ticket, already_existed). Prevents duplicate tickets per conversation.
    """
    if conversation and conversation.ticket_id:
        existing = db.query(Ticket).filter(Ticket.id == conversation.ticket_id).first()
        if existing:
            return existing, True

    ticket = Ticket(
        conversation_id=conversation.id if conversation else None,
        customer_name=customer_name.strip(),
        customer_email=customer_email.strip(),
        issue_summary=issue_summary.strip(),
        category=category.strip() or "General Inquiry",
        status="Open",
        escalation_reason=escalation_reason,
    )
    db.add(ticket)
    db.flush()  # Obtain ticket.id before linking conversation and notification log

    ticket.notification_log = _build_notification_log(
        ticket_id=ticket.id,
        customer_email=ticket.customer_email,
        category=ticket.category,
    )
    logger.info(ticket.notification_log)

    if conversation:
        conversation.ticket_id = ticket.id
        conversation.is_escalated = True
        conversation.escalation_reason = escalation_reason or conversation.escalation_reason or "Escalated to human support"
        conversation.customer_name = ticket.customer_name
        conversation.customer_email = ticket.customer_email

        if append_confirmation_message:
            confirm_msg = Message(
                conversation_id=conversation.id,
                role="assistant",
                content=(
                    f"I've created a support ticket so our human team can assist you.\n\n"
                    f"Ticket #{ticket.id} — {ticket.status} ({ticket.category})"
                ),
                is_escalated=True,
                escalation_reason=conversation.escalation_reason,
            )
            db.add(confirm_msg)

    db.commit()
    db.refresh(ticket)
    if conversation:
        db.refresh(conversation)
    return ticket, False


def create_ticket_from_request(db: Session, payload: TicketCreateRequest) -> Ticket:
    conversation: Optional[Conversation] = None
    if payload.conversation_id:
        conversation = (
            db.query(Conversation)
            .filter(Conversation.id == payload.conversation_id)
            .first()
        )
        if not conversation:
            raise TicketNotFoundError("Linked conversation could not be found.")
        if conversation.ticket_id:
            raise TicketConflictError(
                f"A support ticket (#{conversation.ticket_id}) already exists for this conversation."
            )

    ticket, _ = create_ticket_for_escalation(
        db=db,
        conversation=conversation,
        customer_name=payload.customer_name,
        customer_email=payload.customer_email,
        issue_summary=payload.issue_summary,
        category=payload.category,
        escalation_reason=payload.escalation_reason,
        append_confirmation_message=True,
    )
    return ticket


def list_tickets(
    db: Session,
    status: Optional[str] = None,
    category: Optional[str] = None,
    search: Optional[str] = None,
) -> List[Ticket]:
    query = db.query(Ticket)
    if status and status != "All":
        query = query.filter(Ticket.status == status)
    if category and category != "All":
        query = query.filter(Ticket.category == category)
    if search and search.strip():
        term = f"%{search.strip()}%"
        query = query.filter(
            or_(
                Ticket.customer_name.ilike(term),
                Ticket.customer_email.ilike(term),
                Ticket.issue_summary.ilike(term),
                Ticket.category.ilike(term),
            )
        )
    return query.order_by(Ticket.created_at.desc(), Ticket.id.desc()).all()


def get_ticket_with_messages(db: Session, ticket_id: int) -> Tuple[Ticket, List[Message]]:
    ticket = db.query(Ticket).filter(Ticket.id == ticket_id).first()
    if not ticket:
        raise TicketNotFoundError(f"Ticket #{ticket_id} was not found.")

    messages: List[Message] = []
    if ticket.conversation_id:
        messages = (
            db.query(Message)
            .filter(Message.conversation_id == ticket.conversation_id)
            .order_by(Message.id.asc())
            .all()
        )
    return ticket, messages


def update_ticket_status(db: Session, ticket_id: int, new_status: str) -> Ticket:
    ticket = db.query(Ticket).filter(Ticket.id == ticket_id).first()
    if not ticket:
        raise TicketNotFoundError(f"Ticket #{ticket_id} was not found.")
    ticket.status = new_status
    db.commit()
    db.refresh(ticket)
    return ticket
