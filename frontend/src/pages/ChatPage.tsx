import React, { useEffect, useRef, useState } from 'react';
import {
  AlertCircle,
  Bot,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  FileText,
  LifeBuoy,
  MessageSquarePlus,
  Send,
  Sparkles,
  Ticket as TicketIcon,
  User,
} from 'lucide-react';
import { EscalationTicketForm } from '../components/EscalationTicketForm';
import {
  extractErrorMessage,
  getConversation,
  listConversations,
  sendChatMessage,
} from '../services/api';
import type {
  ChatMessage,
  ConversationSummary,
  Ticket,
  TicketStatus,
} from '../types';
import { formatTime } from '../utils/formatters';

const ACTIVE_CONV_STORAGE_KEY = 'supportpilot_active_conversation_id';
const DISMISSED_OFFERS_KEY = 'supportpilot_dismissed_ticket_offers';

interface PendingSupportOffer {
  conversationId: string;
  reason: string;
  suggestedCategory: string;
  suggestedSummary: string;
  showForm: boolean;
}

interface ChatPageProps {
  onTicketCreated: () => Promise<void>;
  onNavigateToTickets: () => void;
}

function getDismissedSet(): Set<string> {
  try {
    const raw = localStorage.getItem(DISMISSED_OFFERS_KEY);
    return new Set(raw ? (JSON.parse(raw) as string[]) : []);
  } catch {
    return new Set();
  }
}

function markOfferDismissed(conversationId: string): void {
  try {
    const set = getDismissedSet();
    set.add(conversationId);
    localStorage.setItem(DISMISSED_OFFERS_KEY, JSON.stringify(Array.from(set)));
  } catch {
    // Ignore storage quota errors
  }
}

export function ChatPage({ onTicketCreated, onNavigateToTickets }: ChatPageProps) {
  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [conversationId, setConversationId] = useState<string | null>(() =>
    localStorage.getItem(ACTIVE_CONV_STORAGE_KEY)
  );
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState('');
  const [sending, setSending] = useState(false);
  const [loadingConv, setLoadingConv] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [lastFailedMessage, setLastFailedMessage] = useState<string | null>(null);
  const [pendingOffer, setPendingOffer] = useState<PendingSupportOffer | null>(null);
  const [linkedTicket, setLinkedTicket] = useState<{ id: number; status: TicketStatus } | null>(null);
  const [expandedSourcesMsgIds, setExpandedSourcesMsgIds] = useState<Record<number, boolean>>({});

  const messagesContainerRef = useRef<HTMLDivElement | null>(null);

  const loadConversations = async () => {
    try {
      const list = await listConversations();
      setConversations(list);
    } catch {
      // Non-blocking sidebar refresh
    }
  };

  const loadConversationById = async (id: string) => {
    setLoadingConv(true);
    setError(null);
    try {
      const conv = await getConversation(id);
      setConversationId(conv.id);
      localStorage.setItem(ACTIVE_CONV_STORAGE_KEY, conv.id);
      setMessages(conv.messages);
      setExpandedSourcesMsgIds({});
      if (conv.ticket_id) {
        setLinkedTicket({ id: conv.ticket_id, status: conv.ticket_status || 'Open' });
        setPendingOffer(null);
      } else {
        setLinkedTicket(null);
        const lastAssistant = [...conv.messages]
          .reverse()
          .find((m) => m.role === 'assistant' && m.escalation_reason);
        const lastCustomer = [...conv.messages].reverse().find((m) => m.role === 'customer');
        const wasDismissed = getDismissedSet().has(conv.id);
        if (lastAssistant?.escalation_reason && !wasDismissed) {
          setPendingOffer({
            conversationId: conv.id,
            reason: lastAssistant.escalation_reason,
            suggestedCategory: 'General Inquiry',
            suggestedSummary: lastCustomer?.content.slice(0, 180) || 'Customer support inquiry',
            showForm: false,
          });
        } else {
          setPendingOffer(null);
        }
      }
    } catch {
      localStorage.removeItem(ACTIVE_CONV_STORAGE_KEY);
      setConversationId(null);
      setMessages([]);
      setLinkedTicket(null);
      setPendingOffer(null);
    } finally {
      setLoadingConv(false);
    }
  };

  useEffect(() => {
    void loadConversations();
    const savedId = localStorage.getItem(ACTIVE_CONV_STORAGE_KEY);
    if (savedId) {
      void loadConversationById(savedId);
    }
  }, []);

  useEffect(() => {
    const el = messagesContainerRef.current;
    if (el) {
      el.scrollTop = el.scrollHeight;
    }
  }, [messages, sending, pendingOffer, linkedTicket, error]);

  const startNewConversation = () => {
    localStorage.removeItem(ACTIVE_CONV_STORAGE_KEY);
    setConversationId(null);
    setMessages([]);
    setPendingOffer(null);
    setLinkedTicket(null);
    setError(null);
    setLastFailedMessage(null);
    setExpandedSourcesMsgIds({});
  };

  const toggleSources = (msgId: number) => {
    setExpandedSourcesMsgIds((prev) => ({
      ...prev,
      [msgId]: !prev[msgId],
    }));
  };

  const handleDismissOffer = () => {
    if (pendingOffer) {
      markOfferDismissed(pendingOffer.conversationId);
    }
    setPendingOffer(null);
  };

  const submitMessage = async (textToSend: string) => {
    const trimmed = textToSend.trim();
    if (!trimmed) {
      setError('Please type a message before sending.');
      return;
    }

    setError(null);
    setLastFailedMessage(null);

    const optimisticMsg: ChatMessage = {
      id: Date.now(),
      conversation_id: conversationId || 'pending',
      role: 'customer',
      content: trimmed,
      sources: [],
      confidence: null,
      is_escalated: false,
      escalation_reason: null,
      created_at: new Date().toISOString(),
    };
    setMessages((prev) => [...prev, optimisticMsg]);
    setInput('');
    setSending(true);

    try {
      const res = await sendChatMessage({
        message: trimmed,
        conversation_id: conversationId,
      });

      setConversationId(res.conversation_id);
      localStorage.setItem(ACTIVE_CONV_STORAGE_KEY, res.conversation_id);

      const fullConv = await getConversation(res.conversation_id);
      setMessages(fullConv.messages);

      if (res.ticket_id) {
        setLinkedTicket({
          id: res.ticket_id,
          status: res.ticket_status || 'Open',
        });
        setPendingOffer(null);
      } else if (res.offer_ticket || res.show_ticket_form) {
        const isMandatoryOrExplicit =
          res.escalation_triggered || res.intent === 'human_support_request';
        const alreadyDismissed = getDismissedSet().has(res.conversation_id);
        if (isMandatoryOrExplicit || !alreadyDismissed) {
          setPendingOffer({
            conversationId: res.conversation_id,
            reason: res.escalation_reason || 'Human support recommended',
            suggestedCategory: res.suggested_category || 'General Inquiry',
            suggestedSummary: res.suggested_summary || trimmed,
            showForm: Boolean(res.show_ticket_form),
          });
        }
      } else {
        setPendingOffer(null);
      }

      await loadConversations();
    } catch (err) {
      setMessages((prev) => prev.filter((m) => m.id !== optimisticMsg.id));
      setLastFailedMessage(trimmed);
      setError(
        extractErrorMessage(
          err,
          "I'm temporarily unable to generate a response. Please try again shortly."
        )
      );
    } finally {
      setSending(false);
    }
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (sending) return;
    void submitMessage(input);
  };

  const handleTicketCreated = async (ticket: Ticket) => {
    setPendingOffer(null);
    setLinkedTicket({ id: ticket.id, status: ticket.status });
    if (ticket.conversation_id) {
      const fullConv = await getConversation(ticket.conversation_id);
      setMessages(fullConv.messages);
    }
    await loadConversations();
    await onTicketCreated();
  };

  const starterPrompts = [
    'What can you help me with?',
    'What is your return policy?',
    'Can I return a digital product?',
    'My refund is delayed.',
  ];

  return (
    <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
      {/* Conversation Sidebar */}
      <aside className="rounded-2xl border border-slate-200/80 bg-white p-4 shadow-xs lg:col-span-3">
        <div className="flex items-center justify-between gap-2">
          <h3 className="text-sm font-semibold text-slate-900">Conversations</h3>
          <button
            type="button"
            onClick={startNewConversation}
            className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-50 px-3 py-1.5 text-xs font-medium text-indigo-700 transition hover:bg-indigo-100"
          >
            <MessageSquarePlus className="h-3.5 w-3.5" />
            New Chat
          </button>
        </div>

        <div className="mt-3 max-h-[58vh] space-y-1.5 overflow-y-auto pr-0.5">
          {conversations.length === 0 ? (
            <div className="rounded-xl border border-dashed border-slate-200 px-3 py-8 text-center">
              <p className="text-xs font-medium text-slate-500">No conversations yet</p>
              <p className="mt-1 text-[11px] text-slate-400">
                Start a chat on the right to see your history here.
              </p>
            </div>
          ) : (
            conversations.map((conv) => {
              const isSelected = conv.id === conversationId;
              const title = conv.customer_name || conv.last_message_preview || 'New conversation';
              return (
                <button
                  key={conv.id}
                  type="button"
                  onClick={() => void loadConversationById(conv.id)}
                  className={`w-full rounded-xl border px-3 py-2.5 text-left transition ${
                    isSelected
                      ? 'border-indigo-200 bg-indigo-50/70'
                      : 'border-transparent hover:bg-slate-50'
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="truncate text-xs font-semibold text-slate-800">{title}</span>
                    {conv.ticket_id && (
                      <span className="shrink-0 rounded-full bg-indigo-100 px-2 py-0.5 text-[10px] font-semibold text-indigo-700">
                        #{conv.ticket_id}
                      </span>
                    )}
                  </div>
                  <div className="mt-1 flex items-center justify-between gap-2 text-[11px] text-slate-400">
                    <span className="truncate">
                      {conv.last_message_preview || 'No messages yet'}
                    </span>
                    <span className="shrink-0">{conv.message_count}</span>
                  </div>
                </button>
              );
            })
          )}
        </div>
      </aside>

      {/* Main Chat Window */}
      <section className="flex h-[75vh] min-h-[560px] flex-col overflow-hidden rounded-2xl border border-slate-200/80 bg-white shadow-xs lg:col-span-9">
        {/* Chat Header */}
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 bg-white px-5 py-3.5">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-indigo-600 text-white shadow-xs">
              <Sparkles className="h-4 w-4" />
            </div>
            <div>
              <h2 className="text-sm font-semibold text-slate-900">SupportPilot Assistant</h2>
              <p className="text-xs text-slate-500">
                Answers grounded in your company knowledge base
              </p>
            </div>
          </div>

          {linkedTicket && (
            <button
              type="button"
              onClick={onNavigateToTickets}
              className="inline-flex items-center gap-1.5 rounded-full border border-emerald-200 bg-emerald-50 px-3 py-1 text-xs font-medium text-emerald-700 transition hover:bg-emerald-100"
            >
              <TicketIcon className="h-3.5 w-3.5" />
              Ticket #{linkedTicket.id} · {linkedTicket.status}
            </button>
          )}
        </div>

        {/* Messages Stream */}
        <div
          ref={messagesContainerRef}
          className="flex-1 space-y-5 overflow-y-auto bg-slate-50/40 px-5 py-5"
        >
          {loadingConv ? (
            <div className="flex h-full items-center justify-center gap-2 text-sm text-slate-500">
              <span className="h-2 w-2 animate-bounce rounded-full bg-indigo-500" />
              Loading conversation...
            </div>
          ) : messages.length === 0 ? (
            <div className="flex h-full flex-col items-center justify-center px-4 text-center">
              <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-indigo-50 text-indigo-600">
                <Bot className="h-6 w-6" />
              </div>
              <h3 className="mt-4 text-base font-semibold text-slate-900">
                Welcome to SupportPilot
              </h3>
              <p className="mt-1.5 max-w-md text-xs leading-relaxed text-slate-500">
                Ask about company policies, returns, or shipping, or let me know if you need human support with an order or billing issue.
              </p>

              <div className="mt-6 flex flex-wrap justify-center gap-2">
                {starterPrompts.map((prompt) => (
                  <button
                    key={prompt}
                    type="button"
                    onClick={() => void submitMessage(prompt)}
                    className="rounded-full border border-slate-200 bg-white px-3.5 py-1.5 text-xs font-medium text-slate-700 shadow-2xs transition hover:border-indigo-300 hover:bg-indigo-50/60 hover:text-indigo-700"
                  >
                    {prompt}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            messages.map((msg) => {
              const isCustomer = msg.role === 'customer';
              const hasSources = !isCustomer && msg.sources && msg.sources.length > 0;
              const isSourcesOpen = Boolean(expandedSourcesMsgIds[msg.id]);

              return (
                <div
                  key={msg.id}
                  className={`animate-message-in flex items-end gap-2.5 ${isCustomer ? 'justify-end' : 'justify-start'}`}
                >
                  {!isCustomer && (
                    <div className="mb-5 flex h-8 w-8 shrink-0 items-center justify-center rounded-xl border border-indigo-100 bg-indigo-50 text-indigo-600">
                      <Bot className="h-4 w-4" />
                    </div>
                  )}

                  <div className={`max-w-[82%] space-y-1.5 ${isCustomer ? 'items-end' : 'items-start'}`}>
                    <div
                      className={`rounded-2xl px-4 py-3 text-sm leading-relaxed whitespace-pre-wrap ${
                        isCustomer
                          ? 'rounded-br-sm bg-indigo-600 text-white shadow-xs'
                          : msg.is_escalated
                            ? 'rounded-bl-sm border border-indigo-200/80 bg-white text-slate-800 shadow-xs'
                            : 'rounded-bl-sm border border-slate-200/80 bg-white text-slate-800 shadow-xs'
                      }`}
                    >
                      {msg.content}
                    </div>

                    {/* Compact Expandable Sources (only shown for grounded KB replies) */}
                    {hasSources && (
                      <div className="rounded-xl border border-slate-200/80 bg-white px-3 py-2 shadow-2xs">
                        <button
                          type="button"
                          onClick={() => toggleSources(msg.id)}
                          className="flex w-full items-center justify-between gap-3 text-left text-xs font-medium text-slate-600 transition hover:text-indigo-600"
                        >
                          <span className="inline-flex items-center gap-1.5">
                            <FileText className="h-3.5 w-3.5 text-indigo-500" />
                            <span>
                              Sources ({msg.sources.length}):{' '}
                              <span className="font-semibold text-slate-800">
                                {msg.sources.map((s) => s.filename).join(', ')}
                              </span>
                            </span>
                          </span>
                          {isSourcesOpen ? (
                            <ChevronUp className="h-3.5 w-3.5 shrink-0 text-slate-400" />
                          ) : (
                            <ChevronDown className="h-3.5 w-3.5 shrink-0 text-slate-400" />
                          )}
                        </button>

                        {isSourcesOpen && (
                          <div className="mt-2 space-y-2 border-t border-slate-100 pt-2">
                            {msg.sources.map((src, idx) => (
                              <div
                                key={`${src.document_id}-${src.chunk_index}-${idx}`}
                                className="rounded-lg bg-slate-50 p-2.5 text-xs"
                              >
                                <div className="font-semibold text-slate-800">{src.filename}</div>
                                <p className="mt-1 leading-relaxed text-slate-600">{src.excerpt}</p>
                              </div>
                            ))}
                          </div>
                        )}
                      </div>
                    )}

                    <div
                      className={`px-1 text-[11px] text-slate-400 ${
                        isCustomer ? 'text-right' : 'text-left'
                      }`}
                    >
                      {formatTime(msg.created_at)}
                    </div>
                  </div>

                  {isCustomer && (
                    <div className="mb-5 flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-slate-200/80 text-slate-600">
                      <User className="h-4 w-4" />
                    </div>
                  )}
                </div>
              );
            })
          )}

          {sending && (
            <div className="flex items-end gap-2.5">
              <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-xl border border-indigo-100 bg-indigo-50 text-indigo-600">
                <Bot className="h-4 w-4" />
              </div>
              <div className="inline-flex items-center gap-1.5 rounded-2xl rounded-bl-sm border border-slate-200/80 bg-white px-4 py-3 shadow-xs">
                <span className="h-2 w-2 animate-bounce rounded-full bg-indigo-400 [animation-delay:-0.3s]" />
                <span className="h-2 w-2 animate-bounce rounded-full bg-indigo-400 [animation-delay:-0.15s]" />
                <span className="h-2 w-2 animate-bounce rounded-full bg-indigo-400" />
              </div>
            </div>
          )}

          {/* Optional Support Ticket Offer (Two Clean Actions) */}
          {pendingOffer && !linkedTicket && !pendingOffer.showForm && (
            <div className="rounded-2xl border border-indigo-100 bg-white p-4 shadow-xs">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex items-center gap-3">
                  <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-indigo-50 text-indigo-600">
                    <LifeBuoy className="h-4.5 w-4.5" />
                  </div>
                  <div>
                    <p className="text-sm font-semibold text-slate-900">
                      Would you like to create a support ticket?
                    </p>
                    <p className="text-xs text-slate-500">
                      Our team can review this conversation and follow up by email.
                    </p>
                  </div>
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    onClick={handleDismissOffer}
                    className="rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-xs font-medium text-slate-600 transition hover:bg-slate-50"
                  >
                    Continue Chatting
                  </button>
                  <button
                    type="button"
                    onClick={() =>
                      setPendingOffer((prev) => (prev ? { ...prev, showForm: true } : null))
                    }
                    className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 px-3.5 py-2 text-xs font-semibold text-white shadow-xs transition hover:bg-indigo-700"
                  >
                    <TicketIcon className="h-3.5 w-3.5" />
                    Create Support Ticket
                  </button>
                </div>
              </div>
            </div>
          )}

          {/* Integrated Ticket Form */}
          {pendingOffer && !linkedTicket && pendingOffer.showForm && (
            <EscalationTicketForm
              conversationId={pendingOffer.conversationId}
              escalationReason={pendingOffer.reason}
              suggestedCategory={pendingOffer.suggestedCategory}
              suggestedSummary={pendingOffer.suggestedSummary}
              onTicketCreated={(t) => void handleTicketCreated(t)}
              onDismiss={handleDismissOffer}
            />
          )}

          {/* Ticket Confirmation Card */}
          {linkedTicket && (
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-emerald-200/80 bg-emerald-50/70 px-4 py-3 text-sm text-emerald-950">
              <div className="flex items-center gap-2.5">
                <CheckCircle2 className="h-5 w-5 shrink-0 text-emerald-600" />
                <div>
                  <span className="font-semibold">
                    Ticket #{linkedTicket.id} — {linkedTicket.status}
                  </span>
                  <p className="text-xs text-emerald-800">
                    Your support ticket is created and linked to this conversation.
                  </p>
                </div>
              </div>
              <button
                type="button"
                onClick={onNavigateToTickets}
                className="rounded-xl bg-emerald-600 px-3.5 py-1.5 text-xs font-semibold text-white transition hover:bg-emerald-700"
              >
                View Ticket
              </button>
            </div>
          )}

          {/* Customer-Friendly Error Alert */}
          {error && (
            <div
              role="alert"
              className="flex items-center justify-between gap-3 rounded-2xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-800 sm:text-sm"
            >
              <div className="flex items-center gap-2">
                <AlertCircle className="h-4 w-4 shrink-0 text-rose-600" />
                <span>{error}</span>
              </div>
              {lastFailedMessage && (
                <button
                  type="button"
                  onClick={() => void submitMessage(lastFailedMessage)}
                  className="shrink-0 rounded-xl bg-rose-600 px-3 py-1.5 text-xs font-semibold text-white transition hover:bg-rose-700"
                >
                  Retry
                </button>
              )}
            </div>
          )}
        </div>

        {/* Input Composer */}
        <form onSubmit={handleSubmit} className="border-t border-slate-100 bg-white p-4">
          <div className="flex items-center gap-2.5">
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask a question or describe how we can help..."
              disabled={sending}
              className="flex-1 rounded-xl border border-slate-200 bg-slate-50/60 px-4 py-2.5 text-sm text-slate-900 placeholder:text-slate-400 transition focus:border-indigo-500 focus:bg-white focus:outline-none focus:ring-2 focus:ring-indigo-500/15 disabled:opacity-60"
            />
            <button
              type="submit"
              disabled={sending}
              className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white shadow-xs transition hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-60"
            >
              <Send className="h-4 w-4" />
              <span className="hidden sm:inline">Send</span>
            </button>
          </div>
        </form>
      </section>
    </div>
  );
}
