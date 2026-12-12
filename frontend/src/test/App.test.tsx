import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { vi, describe, it, expect, beforeEach } from 'vitest';
import App from '../App';
import * as api from '../services/api';

vi.mock('../services/api', async () => {
  const actual = await vi.importActual<typeof import('../services/api')>('../services/api');
  return {
    ...actual,
    getHealth: vi.fn(),
    listDocuments: vi.fn(),
    listTickets: vi.fn(),
    listConversations: vi.fn(),
    sendChatMessage: vi.fn(),
    getConversation: vi.fn(),
    createTicket: vi.fn(),
  };
});

describe('SupportPilot AI Dashboard', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    localStorage.clear();
    vi.mocked(api.getHealth).mockResolvedValue({
      status: 'ok',
      gemini_configured: true,
      embedding_model: 'all-MiniLM-L6-v2',
      chroma_documents: 3,
      warnings: [],
    });
    vi.mocked(api.listDocuments).mockResolvedValue([
      {
        id: 1,
        filename: 'Return_Policy.pdf',
        file_type: 'PDF',
        file_size: 2048,
        status: 'Processed',
        chunk_count: 4,
        error_message: null,
        is_duplicate: false,
        created_at: '2026-12-12T00:00:00Z',
        updated_at: '2026-12-12T00:00:00Z',
      },
    ]);
    vi.mocked(api.listTickets).mockResolvedValue([
      {
        id: 42,
        conversation_id: 'conv-1',
        customer_name: 'Alice Smith',
        customer_email: 'alice@example.com',
        issue_summary: 'Charged twice for order #991',
        category: 'Billing',
        status: 'Open',
        escalation_reason: 'Billing verification required',
        notification_log: '[Simulated Notification] Email sent',
        created_at: '2026-12-12T00:00:00Z',
        updated_at: '2026-12-12T00:00:00Z',
      },
    ]);
    vi.mocked(api.listConversations).mockResolvedValue([]);
  });

  it('renders navigation tabs and switches between Chat, Knowledge Base, and Tickets', async () => {
    render(<App />);

    expect(screen.getByText('SupportPilot')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Knowledge Base/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /AI Support Chat/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Tickets/i })).toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getByText('Assistant Online')).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: /Knowledge Base/i }));
    expect(await screen.findByText('Return_Policy.pdf')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Tickets/i }));
    expect(await screen.findByText('Alice Smith')).toBeInTheDocument();
    expect(screen.getByText('#42')).toBeInTheDocument();
  });

  it('shows validation error when submitting an empty chat message', async () => {
    render(<App />);
    fireEvent.click(screen.getByRole('button', { name: /^Send$/i }));
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Please type a message before sending.'
    );
    expect(api.sendChatMessage).not.toHaveBeenCalled();
  });

  it('offers ticket creation on support problems and lets the user dismiss or submit', async () => {
    vi.mocked(api.sendChatMessage).mockResolvedValue({
      conversation_id: 'conv-esc-1',
      intent: 'support_problem',
      message: {
        id: 10,
        conversation_id: 'conv-esc-1',
        role: 'assistant',
        content: 'Would you like me to create a support ticket?',
        sources: [],
        confidence: null,
        is_escalated: false,
        escalation_reason: 'Billing verification required',
        created_at: '2026-12-12T00:00:00Z',
      },
      sources: [],
      confidence: null,
      escalation_triggered: true,
      is_escalated: false,
      offer_ticket: true,
      show_ticket_form: false,
      requires_customer_details: true,
      escalation_reason: 'Billing verification required',
      suggested_category: 'Billing',
      suggested_summary: 'I was charged twice.',
      ticket_id: null,
      ticket_status: null,
    });
    vi.mocked(api.getConversation).mockResolvedValue({
      id: 'conv-esc-1',
      customer_name: null,
      customer_email: null,
      is_escalated: false,
      escalation_reason: null,
      ticket_id: null,
      ticket_status: null,
      created_at: '2026-12-12T00:00:00Z',
      updated_at: '2026-12-12T00:00:00Z',
      messages: [
        {
          id: 9,
          conversation_id: 'conv-esc-1',
          role: 'customer',
          content: 'I was charged twice.',
          sources: [],
          confidence: null,
          is_escalated: false,
          escalation_reason: null,
          created_at: '2026-12-12T00:00:00Z',
        },
        {
          id: 10,
          conversation_id: 'conv-esc-1',
          role: 'assistant',
          content: 'Would you like me to create a support ticket?',
          sources: [],
          confidence: null,
          is_escalated: false,
          escalation_reason: 'Billing verification required',
          created_at: '2026-12-12T00:00:00Z',
        },
      ],
    });
    vi.mocked(api.createTicket).mockResolvedValue({
      id: 77,
      conversation_id: 'conv-esc-1',
      customer_name: 'Bob Lee',
      customer_email: 'bob@example.com',
      issue_summary: 'I was charged twice.',
      category: 'Billing',
      status: 'Open',
      escalation_reason: 'Billing verification required',
      notification_log: '[Simulated Notification] queued',
      created_at: '2026-12-12T00:00:00Z',
      updated_at: '2026-12-12T00:00:00Z',
    });

    render(<App />);
    const input = screen.getByPlaceholderText(/Ask a question or describe how we can help/i);
    fireEvent.change(input, { target: { value: 'I was charged twice.' } });
    fireEvent.click(screen.getByRole('button', { name: /^Send$/i }));

    // First shows the two-button offer without forcing the form
    expect(
      await screen.findByText('Would you like to create a support ticket?')
    ).toBeInTheDocument();
    expect(screen.queryByLabelText(/Full Name/i)).not.toBeInTheDocument();

    // User chooses Create Support Ticket -> displays integrated form
    fireEvent.click(screen.getByRole('button', { name: /Create Support Ticket/i }));
    expect(await screen.findByLabelText(/Full Name/i)).toBeInTheDocument();

    // Missing contact details triggers validation error
    fireEvent.click(screen.getByRole('button', { name: /Submit Support Ticket/i }));
    expect(
      await screen.findByText('Please enter your name so our team knows how to address you.')
    ).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText(/Full Name/i), { target: { value: 'Bob Lee' } });
    fireEvent.change(screen.getByLabelText(/Email Address/i), {
      target: { value: 'bob@example.com' },
    });
    fireEvent.click(screen.getByRole('button', { name: /Submit Support Ticket/i }));

    expect(await screen.findByText(/Ticket #77 — Open/i)).toBeInTheDocument();
  });
});
