import { useRef, useState } from 'react';
import {
  AlertCircle,
  CheckCircle2,
  FileText,
  Info,
  Loader2,
  RefreshCw,
  Trash2,
  UploadCloud,
} from 'lucide-react';
import { StatusBadge } from '../components/StatusBadge';
import { deleteDocument, extractErrorMessage, uploadDocument } from '../services/api';
import type { KnowledgeDocument } from '../types';
import { formatDateTime, formatFileSize } from '../utils/formatters';

interface KnowledgeBasePageProps {
  documents: KnowledgeDocument[];
  loading: boolean;
  onRefresh: () => Promise<void>;
}

const ACCEPTED_EXTENSIONS = ['.pdf', '.txt', '.docx'];

export function KnowledgeBasePage({ documents, loading, onRefresh }: KnowledgeBasePageProps) {
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const [isDragging, setIsDragging] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [confirmDeleteId, setConfirmDeleteId] = useState<number | null>(null);
  const [deletingId, setDeletingId] = useState<number | null>(null);
  const [feedback, setFeedback] = useState<{
    type: 'success' | 'info' | 'error';
    message: string;
  } | null>(null);

  const handleFiles = async (fileList: FileList | null) => {
    if (!fileList || fileList.length === 0) return;
    const file = fileList[0];

    setFeedback(null);
    const lowerName = file.name.toLowerCase();
    if (!ACCEPTED_EXTENSIONS.some((ext) => lowerName.endsWith(ext))) {
      setFeedback({
        type: 'error',
        message: `Unsupported file type for "${file.name}". Please upload a PDF, TXT, or DOCX file.`,
      });
      return;
    }

    setUploading(true);
    try {
      const result = await uploadDocument(file);
      if (result.status === 'Failed') {
        setFeedback({
          type: 'error',
          message: result.error_message || `We couldn't extract readable text from "${result.filename}".`,
        });
      } else if (result.is_duplicate) {
        setFeedback({
          type: 'info',
          message: `"${result.filename}" is already in your knowledge base (${result.chunk_count} chunks indexed). Duplicate upload skipped.`,
        });
      } else {
        setFeedback({
          type: 'success',
          message: `"${result.filename}" was processed and indexed (${result.chunk_count} searchable chunks).`,
        });
      }
      await onRefresh();
    } catch (err) {
      setFeedback({
        type: 'error',
        message: extractErrorMessage(err, `Failed to upload "${file.name}". Please try again.`),
      });
    } finally {
      setUploading(false);
      if (fileInputRef.current) {
        fileInputRef.current.value = '';
      }
    }
  };

  const handleConfirmDelete = async (doc: KnowledgeDocument) => {
    setDeletingId(doc.id);
    setFeedback(null);
    try {
      await deleteDocument(doc.id);
      setConfirmDeleteId(null);
      setFeedback({
        type: 'info',
        message: `"${doc.filename}" was removed from the knowledge base.`,
      });
      await onRefresh();
    } catch (err) {
      setFeedback({
        type: 'error',
        message: extractErrorMessage(err, `Could not remove "${doc.filename}". Please try again.`),
      });
    } finally {
      setDeletingId(null);
    }
  };

  const processedCount = documents.filter((d) => d.status === 'Processed').length;
  const totalChunks = documents.reduce((sum, d) => sum + (d.chunk_count || 0), 0);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-semibold tracking-tight text-slate-900">Knowledge Base</h2>
          <p className="mt-1 text-sm text-slate-500">
            Upload company policies, FAQs, and product guides to power grounded support answers.
          </p>
        </div>

        <div className="flex items-center gap-3">
          <div className="rounded-xl border border-slate-200/80 bg-white px-3.5 py-2 text-xs text-slate-600 shadow-2xs">
            <span className="font-semibold text-slate-900">{processedCount}</span> ready ·{' '}
            <span className="font-semibold text-slate-900">{totalChunks}</span> chunks indexed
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
      </div>

      {/* Upload Dropzone */}
      <div
        onDragOver={(e) => {
          e.preventDefault();
          setIsDragging(true);
        }}
        onDragLeave={() => setIsDragging(false)}
        onDrop={(e) => {
          e.preventDefault();
          setIsDragging(false);
          void handleFiles(e.dataTransfer.files);
        }}
        className={`rounded-2xl border-2 border-dashed bg-white p-8 text-center transition ${
          isDragging
            ? 'border-indigo-500 bg-indigo-50/40'
            : 'border-slate-200 hover:border-slate-300'
        }`}
      >
        <input
          ref={fileInputRef}
          type="file"
          accept=".pdf,.txt,.docx"
          onChange={(e) => void handleFiles(e.target.files)}
          className="hidden"
        />

        <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-indigo-50 text-indigo-600">
          {uploading ? (
            <Loader2 className="h-6 w-6 animate-spin" />
          ) : (
            <UploadCloud className="h-6 w-6" />
          )}
        </div>

        <h3 className="mt-4 text-sm font-semibold text-slate-900">
          {uploading ? 'Processing and indexing document...' : 'Drag and drop a knowledge-base document'}
        </h3>
        <p className="mt-1 text-xs text-slate-500">
          Supports <span className="font-medium text-slate-700">PDF, TXT, and DOCX</span> up to 20 MB
        </p>

        {uploading && (
          <div className="mx-auto mt-4 h-1.5 w-48 overflow-hidden rounded-full bg-slate-100">
            <div className="h-full w-2/3 animate-pulse rounded-full bg-indigo-600" />
          </div>
        )}

        <div className="mt-4">
          <button
            type="button"
            disabled={uploading}
            onClick={() => fileInputRef.current?.click()}
            className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-4 py-2 text-sm font-semibold text-white shadow-xs transition hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-60"
          >
            <UploadCloud className="h-4 w-4" />
            Browse Files
          </button>
        </div>
      </div>

      {/* Feedback Banner */}
      {feedback && (
        <div
          role="alert"
          className={`flex items-start gap-3 rounded-2xl border px-4 py-3 text-sm ${
            feedback.type === 'success'
              ? 'border-emerald-200 bg-emerald-50 text-emerald-800'
              : feedback.type === 'info'
                ? 'border-indigo-200 bg-indigo-50 text-indigo-800'
                : 'border-rose-200 bg-rose-50 text-rose-800'
          }`}
        >
          {feedback.type === 'success' ? (
            <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" />
          ) : feedback.type === 'info' ? (
            <Info className="mt-0.5 h-4 w-4 shrink-0" />
          ) : (
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
          )}
          <span className="flex-1">{feedback.message}</span>
        </div>
      )}

      {/* Documents Table */}
      <div className="overflow-hidden rounded-2xl border border-slate-200/80 bg-white shadow-xs">
        <div className="flex items-center justify-between border-b border-slate-100 px-5 py-4">
          <h3 className="text-sm font-semibold text-slate-900">Uploaded Documents</h3>
          <span className="text-xs text-slate-500">{documents.length} total</span>
        </div>

        {loading && documents.length === 0 ? (
          <div className="flex items-center justify-center gap-2 py-12 text-sm text-slate-500">
            <Loader2 className="h-4 w-4 animate-spin" />
            Loading documents...
          </div>
        ) : documents.length === 0 ? (
          <div className="px-6 py-14 text-center">
            <div className="mx-auto flex h-11 w-11 items-center justify-center rounded-2xl bg-slate-100 text-slate-400">
              <FileText className="h-5 w-5" />
            </div>
            <p className="mt-3 text-sm font-semibold text-slate-800">No documents uploaded yet</p>
            <p className="mt-1 text-xs text-slate-500">
              Upload a return policy, shipping guide, or FAQ above so the assistant can answer customer questions.
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-100 text-left text-sm">
              <thead className="bg-slate-50/70 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                <tr>
                  <th className="px-5 py-3">Document</th>
                  <th className="px-5 py-3">Upload Date</th>
                  <th className="px-5 py-3">Status</th>
                  <th className="px-5 py-3">Chunks</th>
                  <th className="px-5 py-3">Details</th>
                  <th className="px-5 py-3 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 bg-white">
                {documents.map((doc) => {
                  const isConfirming = confirmDeleteId === doc.id;
                  return (
                    <tr key={doc.id} className="transition hover:bg-slate-50/70">
                      <td className="px-5 py-3.5">
                        <div className="flex items-center gap-3">
                          <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-slate-100 text-slate-600">
                            <FileText className="h-4 w-4" />
                          </div>
                          <div>
                            <div className="font-medium text-slate-900">{doc.filename}</div>
                            <div className="text-xs text-slate-500">
                              {doc.file_type} · {formatFileSize(doc.file_size)}
                            </div>
                          </div>
                        </div>
                      </td>
                      <td className="whitespace-nowrap px-5 py-3.5 text-xs text-slate-600">
                        {formatDateTime(doc.created_at)}
                      </td>
                      <td className="px-5 py-3.5">
                        <StatusBadge status={doc.status} />
                      </td>
                      <td className="px-5 py-3.5 text-sm font-medium text-slate-700">
                        {doc.chunk_count}
                      </td>
                      <td className="max-w-xs px-5 py-3.5 text-xs">
                        {doc.error_message ? (
                          <span className="text-rose-600">{doc.error_message}</span>
                        ) : (
                          <span className="text-slate-500">Ready for search</span>
                        )}
                      </td>
                      <td className="whitespace-nowrap px-5 py-3.5 text-right">
                        {isConfirming ? (
                          <div className="inline-flex items-center gap-1.5">
                            <button
                              type="button"
                              onClick={() => void handleConfirmDelete(doc)}
                              disabled={deletingId === doc.id}
                              className="rounded-lg bg-rose-600 px-2.5 py-1 text-xs font-semibold text-white transition hover:bg-rose-700 disabled:opacity-50"
                            >
                              {deletingId === doc.id ? 'Removing...' : 'Confirm'}
                            </button>
                            <button
                              type="button"
                              onClick={() => setConfirmDeleteId(null)}
                              disabled={deletingId === doc.id}
                              className="rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-slate-600 hover:bg-slate-50"
                            >
                              Cancel
                            </button>
                          </div>
                        ) : (
                          <button
                            type="button"
                            onClick={() => setConfirmDeleteId(doc.id)}
                            className="inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-medium text-slate-500 transition hover:bg-rose-50 hover:text-rose-600"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                            Delete
                          </button>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
