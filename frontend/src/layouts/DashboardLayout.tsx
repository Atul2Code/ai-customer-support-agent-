import React from 'react';
import {
  BookOpen,
  Headphones,
  MessageSquare,
  Ticket,
} from 'lucide-react';
import type { HealthStatus, TabId } from '../types';

interface DashboardLayoutProps {
  activeTab: TabId;
  onSelectTab: (tab: TabId) => void;
  documentCount: number;
  openTicketCount: number;
  health: HealthStatus | null;
  children: React.ReactNode;
}

export function DashboardLayout({
  activeTab,
  onSelectTab,
  documentCount,
  openTicketCount,
  health,
  children,
}: DashboardLayoutProps) {
  const navItems: Array<{
    id: TabId;
    label: string;
    icon: React.ComponentType<{ className?: string }>;
    badge?: number;
  }> = [
    {
      id: 'chat',
      label: 'AI Support Chat',
      icon: MessageSquare,
    },
    {
      id: 'knowledge-base',
      label: 'Knowledge Base',
      icon: BookOpen,
      badge: documentCount,
    },
    {
      id: 'tickets',
      label: 'Tickets',
      icon: Ticket,
      badge: openTicketCount,
    },
  ];

  return (
    <div className="min-h-screen bg-slate-50/90 text-slate-900">
      <header className="border-b border-slate-200/80 bg-white/95 backdrop-blur md:sticky md:top-0 md:z-30">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-6 lg:px-8">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-indigo-600 text-white shadow-xs">
              <Headphones className="h-4.5 w-4.5" />
            </div>
            <div>
              <h1 className="text-sm font-semibold tracking-tight text-slate-900 sm:text-base">
                SupportPilot
              </h1>
              <p className="text-[11px] text-slate-500">
                AI Customer Support Workspace
              </p>
            </div>
          </div>

          <nav
            aria-label="Primary Navigation"
            className="flex w-full flex-wrap items-center justify-center gap-1 rounded-xl bg-slate-100/90 p-1 sm:w-auto sm:gap-1"
          >
            {navItems.map((item) => {
              const Icon = item.icon;
              const isActive = activeTab === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => onSelectTab(item.id)}
                  className={`inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-medium transition sm:gap-2 sm:px-3.5 sm:py-2 sm:text-sm ${
                    isActive
                      ? 'bg-white text-indigo-600 shadow-xs'
                      : 'text-slate-600 hover:text-slate-900'
                  }`}
                >
                  <Icon className="h-4 w-4 shrink-0" />
                  <span>{item.label}</span>
                  {typeof item.badge === 'number' && (
                    <span
                      className={`rounded-full px-1.5 py-0.5 text-[11px] font-semibold sm:px-2 ${
                        isActive
                          ? 'bg-indigo-50 text-indigo-700'
                          : 'bg-slate-200/80 text-slate-600'
                      }`}
                    >
                      {item.badge}
                    </span>
                  )}
                </button>
              );
            })}
          </nav>

          <div className="flex items-center">
            {health ? (
              health.gemini_configured ? (
                <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-200/80 bg-emerald-50/70 px-2.5 py-1 text-xs font-medium text-emerald-700">
                  <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" />
                  Assistant Online
                </span>
              ) : (
                <span className="inline-flex items-center gap-1.5 rounded-full border border-slate-200 bg-slate-100 px-2.5 py-1 text-xs font-medium text-slate-600">
                  <span className="h-1.5 w-1.5 rounded-full bg-amber-400" />
                  Assistant Setup Needed
                </span>
              )
            ) : (
              <span className="inline-flex items-center gap-1.5 rounded-full border border-slate-200 bg-slate-100 px-2.5 py-1 text-xs font-medium text-slate-500">
                <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-slate-400" />
                Connecting
              </span>
            )}
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl px-4 py-6 sm:px-6 lg:px-8">{children}</main>
    </div>
  );
}
