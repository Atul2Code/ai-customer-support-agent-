import React, { useState } from 'react';
import { LifeBuoy, Loader2, Send, X } from 'lucide-react';
import { createTicket, extractErrorMessage } from '../services/api';
import type { Ticket as TicketType } from '../types';

const CATEGORIES = [
  'Billing',
  'Refund',
  'Account Access',
  'Order & Shipping',
  'Technical',
  'Complaint',
  'General Inquiry',
];

interface EscalationTicketFormProps {
  conversationId: string;
  escalationReason: string;
  suggestedCategory: string;
  suggestedSummary: string;
  onTicketCreated: (ticket: TicketType) => void;
  onDismiss: () => void;
}

export function EscalationTicketForm({
  conversationId,
  escalationReason,
  suggestedCategory,
  suggestedSummary,
  onTicketCreated,
  onDismiss,
}: EscalationTicketFormProps) {
  const [customerName, setCustomerName] = useState('');
  const [customerEmail, setCustomerEmail] = useState('');
  const [category, setCategory] = useState(
    CATEGORIES.includes(suggestedCategory) ? suggestedCategory : 'General Inquiry'
  );
  const [issueSummary, setIssueSummary] = useState(suggestedSummary);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (submitting) return;

    const trimmedName = customerName.trim();
    const trimmedEmail = customerEmail.trim();
    const trimmedSummary = issueSummary.trim();

    if (!trimmedName) {
      setError('Please enter your name so our team knows how to address you.');
      return;
    }
    if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(trimmedEmail)) {
      setError('Please enter a valid email address so we can send you an update.');
      return;
    }
    if (trimmedSummary.length < 5) {
      setError('Please enter a brief issue summary (at least 5 characters).');
      return;
    }

    setError(null);
    setSubmitting(true);
    try {
      const ticket = await createTicket({
        conversation_id: conversationId,
        customer_name: trimmedName,
        customer_email: trimmedEmail,
        issue_summary: trimmedSummary,
        category,
        escalation_reason: escalationReason,
      });
      onTicketCreated(ticket);
    } catch (err) {
      setError(extractErrorMessage(err, 'Unable to create your support ticket right now. Please try again.'));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
      <div className="flex items-start justify-between gap-3">
        <div className="flex items-start gap-3">
          <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-indigo-50 text-indigo-600">
            <LifeBuoy className="h-4.5 w-4.5" />
          </div>
          <div>
            <h4 className="text-sm font-semibold text-slate-900">Create Support Ticket</h4>
            <p className="mt-0.5 text-xs leading-relaxed text-slate-500">
              Please provide your name and email so our support team can identify your request and contact you with an update.
            </p>
          </div>
        </div>
        <button
          type="button"
          onClick={onDismiss}
          disabled={submitting}
          aria-label="Dismiss ticket form"
          className="rounded-lg p-1.5 text-slate-400 transition hover:bg-slate-100 hover:text-slate-600"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      <form onSubmit={handleSubmit} className="mt-4 space-y-3.5">
        <div className="grid grid-cols-1 gap-3.5 sm:grid-cols-2">
          <div>
            <label htmlFor="ticket-name" className="block text-xs font-medium text-slate-700">
              Full Name <span className="text-rose-500">*</span>
            </label>
            <input
              id="ticket-name"
              type="text"
              value={customerName}
              onChange={(e) => setCustomerName(e.target.value)}
              placeholder="Jane Doe"
              className="mt-1 w-full rounded-xl border border-slate-200 bg-slate-50/50 px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-indigo-500 focus:bg-white focus:outline-none focus:ring-2 focus:ring-indigo-500/15"
              disabled={submitting}
            />
          </div>

          <div>
            <label htmlFor="ticket-email" className="block text-xs font-medium text-slate-700">
              Email Address <span className="text-rose-500">*</span>
            </label>
            <input
              id="ticket-email"
              type="email"
              value={customerEmail}
              onChange={(e) => setCustomerEmail(e.target.value)}
              placeholder="jane@example.com"
              className="mt-1 w-full rounded-xl border border-slate-200 bg-slate-50/50 px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-indigo-500 focus:bg-white focus:outline-none focus:ring-2 focus:ring-indigo-500/15"
              disabled={submitting}
            />
          </div>
        </div>

        <div className="grid grid-cols-1 gap-3.5 sm:grid-cols-3">
          <div>
            <label htmlFor="ticket-category" className="block text-xs font-medium text-slate-700">
              Category <span className="text-rose-500">*</span>
            </label>
            <select
              id="ticket-category"
              value={category}
              onChange={(e) => setCategory(e.target.value)}
              className="mt-1 w-full rounded-xl border border-slate-200 bg-slate-50/50 px-3 py-2 text-sm text-slate-900 focus:border-indigo-500 focus:bg-white focus:outline-none focus:ring-2 focus:ring-indigo-500/15"
              disabled={submitting}
            >
              {CATEGORIES.map((cat) => (
                <option key={cat} value={cat}>
                  {cat}
                </option>
              ))}
            </select>
          </div>

          <div className="sm:col-span-2">
            <label htmlFor="ticket-summary" className="block text-xs font-medium text-slate-700">
              Issue Summary <span className="text-rose-500">*</span>
            </label>
            <input
              id="ticket-summary"
              type="text"
              value={issueSummary}
              onChange={(e) => setIssueSummary(e.target.value)}
              placeholder="Briefly describe how we can help"
              className="mt-1 w-full rounded-xl border border-slate-200 bg-slate-50/50 px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-indigo-500 focus:bg-white focus:outline-none focus:ring-2 focus:ring-indigo-500/15"
              disabled={submitting}
            />
          </div>
        </div>

        {error && (
          <div role="alert" className="rounded-xl border border-rose-200 bg-rose-50 px-3.5 py-2 text-xs text-rose-700">
            {error}
          </div>
        )}

        <div className="flex flex-wrap items-center justify-end gap-2 pt-1">
          <button
            type="button"
            onClick={onDismiss}
            disabled={submitting}
            className="rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-xs font-medium text-slate-600 transition hover:bg-slate-50 disabled:opacity-50"
          >
            Continue Chatting
          </button>
          <button
            type="submit"
            disabled={submitting}
            className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-4 py-2 text-xs font-semibold text-white shadow-xs transition hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-60 sm:text-sm"
          >
            {submitting ? (
              <>
                <Loader2 className="h-4 w-4 animate-spin" />
                Submitting Ticket...
              </>
            ) : (
              <>
                <Send className="h-3.5 w-3.5" />
                Submit Support Ticket
              </>
            )}
          </button>
        </div>
      </form>
    </div>
  );
}
