import { useMemo, useState } from 'react';
import {
  AlertCircle,
  Bot,
  CheckCircle2,
  Clock,
  Inbox,
  Loader2,
  RefreshCw,
  Search,
  Ticket as TicketIcon,
  User,
  X,
} from 'lucide-react';
import { StatusBadge } from '../components/StatusBadge';
import {
  extractErrorMessage,
  getTicketDetail,
  updateTicketStatus,
} from '../services/api';
import type { Ticket, TicketDetail, TicketStatus } from '../types';
import { formatDateTime, formatTime } from '../utils/formatters';

interface TicketsPageProps {
  tickets: Ticket[];
  loading: boolean;
  onRefresh: () => Promise<void>;
}

const STATUS_OPTIONS: TicketStatus[] = ['Open', 'In Progress', 'Resolved'];

export function TicketsPage({ tickets, loading, onRefresh }: TicketsPageProps) {
  const [searchTerm, setSearchTerm] = useState('');
  const [statusFilter, setStatusFilter] = useState<string>('All');
  const [categoryFilter, setCategoryFilter] = useState<string>('All');
  const [selectedDetail, setSelectedDetail] = useState<TicketDetail | null>(null);
  const [loadingDetail, setLoadingDetail] = useState(false);
  const [updatingStatus, setUpdatingStatus] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const categories = useMemo(() => {
    const set = new Set(tickets.map((t) => t.category));
    return ['All', ...Array.from(set).sort()];
  }, [tickets]);

  const filteredTickets = useMemo(() => {
    return tickets.filter((ticket) => {
      if (statusFilter !== 'All' && ticket.status !== statusFilter) return false;
      if (categoryFilter !== 'All' && ticket.category !== categoryFilter) return false;
      if (searchTerm.trim()) {
        const q = searchTerm.toLowerCase();
        const matches =
          String(ticket.id).includes(q) ||
          ticket.customer_name.toLowerCase().includes(q) ||
          ticket.customer_email.toLowerCase().includes(q) ||
          ticket.issue_summary.toLowerCase().includes(q) ||
          ticket.category.toLowerCase().includes(q);
        if (!matches) return false;
      }
      return true;
    });
  }, [tickets, statusFilter, categoryFilter, searchTerm]);

  const stats = useMemo(
    () => ({
      total: tickets.length,
      open: tickets.filter((t) => t.status === 'Open').length,
      inProgress: tickets.filter((t) => t.status === 'In Progress').length,
      resolved: tickets.filter((t) => t.status === 'Resolved').length,
    }),
    [tickets]
  );

  const openTicketDetail = async (ticketId: number) => {
    setLoadingDetail(true);
    setError(null);
    try {
      const detail = await getTicketDetail(ticketId);
      setSelectedDetail(detail);
    } catch (err) {
      setError(extractErrorMessage(err, `Unable to load Ticket #${ticketId} right now.`));
    } finally {
      setLoadingDetail(false);
    }
  };

  const handleStatusChange = async (ticketId: number, newStatus: TicketStatus) => {
    setUpdatingStatus(true);
    setError(null);
    try {
      const updated = await updateTicketStatus(ticketId, newStatus);
      setSelectedDetail((prev) => (prev && prev.id === ticketId ? { ...prev, ...updated } : prev));
      await onRefresh();
    } catch (err) {
      setError(extractErrorMessage(err, 'Unable to update ticket status. Please try again.'));
    } finally {
      setUpdatingStatus(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-semibold tracking-tight text-slate-900">Support Tickets</h2>
          <p className="mt-1 text-sm text-slate-500">
            Review escalated customer inquiries, inspect linked conversations, and update resolution status.
          </p>
        </div>

        <button
          type="button"
          onClick={() => void onRefresh()}
          disabled={loading}
          className="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-xs font-medium text-slate-700 shadow-2xs transition hover:bg-slate-50 disabled:opacity-60 sm:text-sm"
        >
          <RefreshCw className={`h-4 w-4 ${loading ? 'animate-spin' : ''}`} />
          Refresh
        </button>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
        <div className="rounded-2xl border border-slate-200/80 bg-white p-4 shadow-2xs">
          <div className="flex items-center justify-between text-xs font-medium text-slate-500">
            <span>Total Tickets</span>
            <Inbox className="h-4 w-4 text-slate-400" />
          </div>
          <p className="mt-2 text-2xl font-semibold text-slate-900">{stats.total}</p>
        </div>

        <div className="rounded-2xl border border-slate-200/80 bg-white p-4 shadow-2xs">
          <div className="flex items-center justify-between text-xs font-medium text-indigo-600">
            <span>Open</span>
            <Clock className="h-4 w-4 text-indigo-400" />
          </div>
          <p className="mt-2 text-2xl font-semibold text-slate-900">{stats.open}</p>
        </div>

        <div className="rounded-2xl border border-slate-200/80 bg-white p-4 shadow-2xs">
          <div className="flex items-center justify-between text-xs font-medium text-amber-600">
            <span>In Progress</span>
            <Loader2 className="h-4 w-4 text-amber-400" />
          </div>
          <p className="mt-2 text-2xl font-semibold text-slate-900">{stats.inProgress}</p>
        </div>

        <div className="rounded-2xl border border-slate-200/80 bg-white p-4 shadow-2xs">
          <div className="flex items-center justify-between text-xs font-medium text-emerald-600">
            <span>Resolved</span>
            <CheckCircle2 className="h-4 w-4 text-emerald-500" />
          </div>
          <p className="mt-2 text-2xl font-semibold text-slate-900">{stats.resolved}</p>
        </div>
      </div>

      {error && (
        <div
          role="alert"
          className="flex items-center gap-2 rounded-2xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800"
        >
          <AlertCircle className="h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {/* Search & Filters */}
      <div className="flex flex-wrap items-center gap-3 rounded-2xl border border-slate-200/80 bg-white p-4 shadow-2xs">
        <div className="relative min-w-[220px] flex-1">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <input
            type="text"
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
            placeholder="Search by ticket ID, customer, email, or summary..."
            className="w-full rounded-xl border border-slate-200 bg-slate-50/50 py-2 pl-9 pr-3 text-sm text-slate-900 placeholder:text-slate-400 focus:border-indigo-500 focus:bg-white focus:outline-none focus:ring-2 focus:ring-indigo-500/15"
          />
        </div>

        <select
          aria-label="Filter by status"
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="rounded-xl border border-slate-200 bg-slate-50/50 px-3 py-2 text-sm text-slate-700 focus:border-indigo-500 focus:bg-white focus:outline-none"
        >
          <option value="All">All Statuses</option>
          {STATUS_OPTIONS.map((st) => (
            <option key={st} value={st}>
              {st}
            </option>
          ))}
        </select>

        <select
          aria-label="Filter by category"
          value={categoryFilter}
          onChange={(e) => setCategoryFilter(e.target.value)}
          className="rounded-xl border border-slate-200 bg-slate-50/50 px-3 py-2 text-sm text-slate-700 focus:border-indigo-500 focus:bg-white focus:outline-none"
        >
          {categories.map((cat) => (
            <option key={cat} value={cat}>
              {cat === 'All' ? 'All Categories' : cat}
            </option>
          ))}
        </select>
      </div>

      {/* Table + Detail Split */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <div
          className={`overflow-hidden rounded-2xl border border-slate-200/80 bg-white shadow-xs ${
            selectedDetail || loadingDetail ? 'lg:col-span-7' : 'lg:col-span-12'
          }`}
        >
          {loading && tickets.length === 0 ? (
            <div className="flex items-center justify-center gap-2 py-12 text-sm text-slate-500">
              <Loader2 className="h-4 w-4 animate-spin" />
              Loading tickets...
            </div>
          ) : filteredTickets.length === 0 ? (
            <div className="px-6 py-14 text-center">
              <div className="mx-auto flex h-11 w-11 items-center justify-center rounded-2xl bg-slate-100 text-slate-400">
                <TicketIcon className="h-5 w-5" />
              </div>
              <p className="mt-3 text-sm font-semibold text-slate-800">No tickets match your view</p>
              <p className="mt-1 text-xs text-slate-500">
                Support tickets created from customer escalations will appear here.
              </p>
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-slate-100 text-left text-sm">
                <thead className="bg-slate-50/70 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                  <tr>
                    <th className="px-4 py-3">ID</th>
                    <th className="px-4 py-3">Customer</th>
                    <th className="px-4 py-3">Issue Summary</th>
                    <th className="px-4 py-3">Category</th>
                    <th className="px-4 py-3">Status</th>
                    <th className="px-4 py-3">Created</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 bg-white">
                  {filteredTickets.map((ticket) => {
                    const isSelected = selectedDetail?.id === ticket.id;
                    return (
                      <tr
                        key={ticket.id}
                        onClick={() => void openTicketDetail(ticket.id)}
                        className={`cursor-pointer transition ${
                          isSelected ? 'bg-indigo-50/60' : 'hover:bg-slate-50/80'
                        }`}
                      >
                        <td className="px-4 py-3.5 font-semibold text-indigo-600">#{ticket.id}</td>
                        <td className="px-4 py-3.5">
                          <div className="font-medium text-slate-900">{ticket.customer_name}</div>
                          <div className="text-xs text-slate-500">{ticket.customer_email}</div>
                        </td>
                        <td className="max-w-xs px-4 py-3.5 text-slate-700">
                          <p className="line-clamp-2 text-xs leading-relaxed">{ticket.issue_summary}</p>
                        </td>
                        <td className="px-4 py-3.5">
                          <span className="inline-flex rounded-lg bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-700">
                            {ticket.category}
                          </span>
                        </td>
                        <td className="px-4 py-3.5">
                          <StatusBadge status={ticket.status} />
                        </td>
                        <td className="whitespace-nowrap px-4 py-3.5 text-xs text-slate-500">
                          {formatDateTime(ticket.created_at)}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </div>

        {/* Ticket Detail Panel */}
        {(selectedDetail || loadingDetail) && (
          <div className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-xs lg:col-span-5">
            {loadingDetail ? (
              <div className="flex items-center justify-center gap-2 py-12 text-sm text-slate-500">
                <Loader2 className="h-4 w-4 animate-spin" />
                Loading ticket details...
              </div>
            ) : (
              selectedDetail && (
                <div className="space-y-4">
                  <div className="flex items-start justify-between gap-3 border-b border-slate-100 pb-3.5">
                    <div>
                      <div className="flex items-center gap-2.5">
                        <h3 className="text-base font-semibold text-slate-900">
                          Ticket #{selectedDetail.id}
                        </h3>
                        <StatusBadge status={selectedDetail.status} />
                      </div>
                      <p className="mt-1 text-xs text-slate-500">
                        Created {formatDateTime(selectedDetail.created_at)}
                      </p>
                    </div>
                    <button
                      type="button"
                      onClick={() => setSelectedDetail(null)}
                      aria-label="Close ticket details"
                      className="rounded-lg p-1.5 text-slate-400 transition hover:bg-slate-100 hover:text-slate-600"
                    >
                      <X className="h-4 w-4" />
                    </button>
                  </div>

                  <div className="space-y-2.5 rounded-xl border border-slate-100 bg-slate-50/70 p-3.5 text-xs">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <span className="text-slate-500">Customer:</span>{' '}
                        <span className="font-semibold text-slate-900">
                          {selectedDetail.customer_name}
                        </span>
                      </div>
                      <span className="text-slate-600">{selectedDetail.customer_email}</span>
                    </div>
                    <div>
                      <span className="text-slate-500">Category:</span>{' '}
                      <span className="font-medium text-slate-900">{selectedDetail.category}</span>
                    </div>
                    {selectedDetail.escalation_reason && (
                      <div>
                        <span className="text-slate-500">Reason:</span>{' '}
                        <span className="text-slate-800">{selectedDetail.escalation_reason}</span>
                      </div>
                    )}
                    <div className="border-t border-slate-200/70 pt-2">
                      <span className="font-medium text-slate-600">Issue Summary</span>
                      <p className="mt-1 leading-relaxed text-slate-800">
                        {selectedDetail.issue_summary}
                      </p>
                    </div>
                  </div>

                  {/* Status Controls */}
                  <div>
                    <p className="text-xs font-semibold text-slate-700">Status</p>
                    <div className="mt-2 flex flex-wrap gap-2">
                      {STATUS_OPTIONS.map((statusOpt) => (
                        <button
                          key={statusOpt}
                          type="button"
                          disabled={updatingStatus || selectedDetail.status === statusOpt}
                          onClick={() => void handleStatusChange(selectedDetail.id, statusOpt)}
                          className={`rounded-xl px-3 py-1.5 text-xs font-medium transition ${
                            selectedDetail.status === statusOpt
                              ? 'bg-indigo-600 text-white shadow-2xs'
                              : 'border border-slate-200 bg-white text-slate-700 hover:bg-slate-50'
                          } disabled:opacity-60`}
                        >
                          {statusOpt}
                        </button>
                      ))}
                    </div>
                  </div>

                  {/* Linked Conversation Transcript */}
                  <div>
                    <p className="text-xs font-semibold text-slate-700">
                      Linked Conversation History
                    </p>
                    {selectedDetail.messages.length === 0 ? (
                      <p className="mt-2 text-xs text-slate-400">
                        No conversation messages attached to this ticket.
                      </p>
                    ) : (
                      <div className="mt-2 max-h-72 space-y-2.5 overflow-y-auto rounded-xl border border-slate-200/80 bg-slate-50/50 p-3">
                        {selectedDetail.messages.map((msg) => (
                          <div key={msg.id} className="flex items-start gap-2.5 text-xs">
                            <div
                              className={`mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-lg ${
                                msg.role === 'customer'
                                  ? 'bg-slate-200 text-slate-700'
                                  : 'bg-indigo-100 text-indigo-700'
                              }`}
                            >
                              {msg.role === 'customer' ? (
                                <User className="h-3.5 w-3.5" />
                              ) : (
                                <Bot className="h-3.5 w-3.5" />
                              )}
                            </div>
                            <div className="flex-1">
                              <div className="flex items-center justify-between">
                                <span className="font-semibold text-slate-800">
                                  {msg.role === 'customer' ? 'Customer' : 'SupportPilot AI'}
                                </span>
                                <span className="text-[10px] text-slate-400">
                                  {formatTime(msg.created_at)}
                                </span>
                              </div>
                              <p className="mt-0.5 whitespace-pre-wrap leading-relaxed text-slate-700">
                                {msg.content}
                              </p>
                            </div>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                </div>
              )
            )}
          </div>
        )}
      </div>
    </div>
  );
}
