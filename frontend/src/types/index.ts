export type TabId = 'knowledge-base' | 'chat' | 'tickets';

export type DocumentStatus = 'Processing' | 'Processed' | 'Failed';
export type TicketStatus = 'Open' | 'In Progress' | 'Resolved';

export interface KnowledgeDocument {
  id: number;
  filename: string;
  file_type: string;
  file_size: number;
  status: DocumentStatus;
  chunk_count: number;
  error_message: string | null;
  is_duplicate: boolean;
  created_at: string;
  updated_at: string;
}

export interface SourceCitation {
  document_id: number;
  filename: string;
  chunk_index: number;
  similarity_score: number;
  excerpt: string;
}

export interface ChatMessage {
  id: number;
  conversation_id: string;
  role: 'customer' | 'assistant' | 'system';
  content: string;
  sources: SourceCitation[];
  confidence: number | null;
  is_escalated: boolean;
  escalation_reason: string | null;
  created_at: string;
}

export interface ChatResponse {
  conversation_id: string;
  message: ChatMessage;
  intent?: string;
  sources: SourceCitation[];
  confidence: number | null;
  escalation_triggered: boolean;
  is_escalated: boolean;
  offer_ticket?: boolean;
  show_ticket_form?: boolean;
  requires_customer_details: boolean;
  escalation_reason: string | null;
  suggested_category: string | null;
  suggested_summary: string | null;
  ticket_id: number | null;
  ticket_status: TicketStatus | null;
}

export interface Conversation {
  id: string;
  customer_name: string | null;
  customer_email: string | null;
  is_escalated: boolean;
  escalation_reason: string | null;
  ticket_id: number | null;
  ticket_status: TicketStatus | null;
  created_at: string;
  updated_at: string;
  messages: ChatMessage[];
}

export interface ConversationSummary {
  id: string;
  customer_name: string | null;
  customer_email: string | null;
  is_escalated: boolean;
  ticket_id: number | null;
  last_message_preview: string | null;
  message_count: number;
  created_at: string;
  updated_at: string;
}

export interface Ticket {
  id: number;
  conversation_id: string | null;
  customer_name: string;
  customer_email: string;
  issue_summary: string;
  category: string;
  status: TicketStatus;
  escalation_reason: string | null;
  notification_log: string | null;
  created_at: string;
  updated_at: string;
}

export interface TicketDetail extends Ticket {
  messages: ChatMessage[];
}

export interface TicketCreatePayload {
  conversation_id?: string | null;
  customer_name: string;
  customer_email: string;
  issue_summary: string;
  category: string;
  escalation_reason?: string | null;
}

export interface HealthStatus {
  status: string;
  gemini_configured: boolean;
  embedding_model: string;
  chroma_documents: number;
  warnings: string[];
}
