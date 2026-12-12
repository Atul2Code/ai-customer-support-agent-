import axios from 'axios';
import type {
  ChatResponse,
  Conversation,
  ConversationSummary,
  HealthStatus,
  KnowledgeDocument,
  Ticket,
  TicketCreatePayload,
  TicketDetail,
  TicketStatus,
} from '../types';

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || '/api';

export const apiClient = axios.create({
  baseURL: API_BASE_URL,
  timeout: 45000,
});

export function extractErrorMessage(error: unknown, fallback = 'Something went wrong. Please try again.'): string {
  if (axios.isAxiosError(error)) {
    const detail = error.response?.data?.detail;
    if (typeof detail === 'string' && detail.trim()) {
      return detail;
    }
    if (error.code === 'ECONNABORTED') {
      return 'The request timed out. Please try again.';
    }
    if (!error.response) {
      return 'Unable to reach the backend server. Please verify the API server is running.';
    }
  }
  if (error instanceof Error && error.message) {
    return error.message;
  }
  return fallback;
}

export async function getHealth(): Promise<HealthStatus> {
  const { data } = await apiClient.get<HealthStatus>('/health');
  return data;
}

export async function listDocuments(): Promise<KnowledgeDocument[]> {
  const { data } = await apiClient.get<KnowledgeDocument[]>('/kb/documents');
  return data;
}

export async function uploadDocument(file: File): Promise<KnowledgeDocument> {
  const formData = new FormData();
  formData.append('file', file);
  const { data } = await apiClient.post<KnowledgeDocument>('/kb/upload', formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
    timeout: 120000,
  });
  return data;
}

export async function deleteDocument(documentId: number): Promise<void> {
  await apiClient.delete(`/kb/documents/${documentId}`);
}

export async function sendChatMessage(payload: {
  message: string;
  conversation_id?: string | null;
  customer_name?: string | null;
  customer_email?: string | null;
}): Promise<ChatResponse> {
  const { data } = await apiClient.post<ChatResponse>('/chat', payload);
  return data;
}

export async function listConversations(): Promise<ConversationSummary[]> {
  const { data } = await apiClient.get<ConversationSummary[]>('/conversations');
  return data;
}

export async function getConversation(conversationId: string): Promise<Conversation> {
  const { data } = await apiClient.get<Conversation>(`/conversations/${conversationId}`);
  return data;
}

export async function createTicket(payload: TicketCreatePayload): Promise<Ticket> {
  const { data } = await apiClient.post<Ticket>('/tickets', payload);
  return data;
}

export async function listTickets(params?: {
  status?: string;
  category?: string;
  search?: string;
}): Promise<Ticket[]> {
  const { data } = await apiClient.get<Ticket[]>('/tickets', { params });
  return data;
}

export async function getTicketDetail(ticketId: number): Promise<TicketDetail> {
  const { data } = await apiClient.get<TicketDetail>(`/tickets/${ticketId}`);
  return data;
}

export async function updateTicketStatus(ticketId: number, status: TicketStatus): Promise<Ticket> {
  const { data } = await apiClient.patch<Ticket>(`/tickets/${ticketId}/status`, { status });
  return data;
}
