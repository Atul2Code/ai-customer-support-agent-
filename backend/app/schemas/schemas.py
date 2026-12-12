import re
from datetime import datetime
from typing import List, Literal, Optional
from pydantic import BaseModel, Field, field_validator


EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class DocumentOut(BaseModel):
    id: int
    filename: str
    file_type: str
    file_size: int
    status: str
    chunk_count: int
    error_message: Optional[str] = None
    is_duplicate: bool = False
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class SourceCitation(BaseModel):
    document_id: int
    filename: str
    chunk_index: int
    similarity_score: float
    excerpt: str


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=4000)
    conversation_id: Optional[str] = None
    customer_name: Optional[str] = Field(default=None, max_length=120)
    customer_email: Optional[str] = Field(default=None, max_length=255)

    @field_validator("message")
    @classmethod
    def validate_message_not_blank(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Message cannot be empty.")
        return cleaned


class MessageOut(BaseModel):
    id: int
    conversation_id: str
    role: str
    content: str
    sources: List[SourceCitation] = Field(default_factory=list)
    confidence: Optional[float] = None
    is_escalated: bool = False
    escalation_reason: Optional[str] = None
    created_at: datetime


class ChatResponse(BaseModel):
    conversation_id: str
    message: MessageOut
    intent: str = "knowledge_base"
    sources: List[SourceCitation] = Field(default_factory=list)
    confidence: Optional[float] = None
    escalation_triggered: bool = False
    is_escalated: bool = False
    offer_ticket: bool = False
    show_ticket_form: bool = False
    requires_customer_details: bool = False
    escalation_reason: Optional[str] = None
    suggested_category: Optional[str] = None
    suggested_summary: Optional[str] = None
    ticket_id: Optional[int] = None
    ticket_status: Optional[str] = None


class ConversationOut(BaseModel):
    id: str
    customer_name: Optional[str] = None
    customer_email: Optional[str] = None
    is_escalated: bool
    escalation_reason: Optional[str] = None
    ticket_id: Optional[int] = None
    ticket_status: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    messages: List[MessageOut] = Field(default_factory=list)


class ConversationSummaryOut(BaseModel):
    id: str
    customer_name: Optional[str] = None
    customer_email: Optional[str] = None
    is_escalated: bool
    ticket_id: Optional[int] = None
    last_message_preview: Optional[str] = None
    message_count: int = 0
    created_at: datetime
    updated_at: datetime


class TicketCreateRequest(BaseModel):
    conversation_id: Optional[str] = None
    customer_name: str = Field(..., min_length=1, max_length=120)
    customer_email: str = Field(..., min_length=3, max_length=255)
    issue_summary: str = Field(..., min_length=5, max_length=500)
    category: str = Field(default="General Inquiry", min_length=2, max_length=64)
    escalation_reason: Optional[str] = Field(default=None, max_length=255)

    @field_validator("customer_name", "issue_summary", "category")
    @classmethod
    def strip_required_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("This field cannot be blank.")
        return cleaned

    @field_validator("customer_email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        cleaned = value.strip()
        if not EMAIL_REGEX.match(cleaned):
            raise ValueError("Please provide a valid customer email address.")
        return cleaned


class TicketStatusUpdateRequest(BaseModel):
    status: Literal["Open", "In Progress", "Resolved"]


class TicketOut(BaseModel):
    id: int
    conversation_id: Optional[str] = None
    customer_name: str
    customer_email: str
    issue_summary: str
    category: str
    status: str
    escalation_reason: Optional[str] = None
    notification_log: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class TicketDetailOut(TicketOut):
    messages: List[MessageOut] = Field(default_factory=list)


class HealthResponse(BaseModel):
    status: str
    gemini_configured: bool
    embedding_model: str
    chroma_documents: int
    warnings: List[str] = Field(default_factory=list)
