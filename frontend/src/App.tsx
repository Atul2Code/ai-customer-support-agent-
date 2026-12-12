import { useCallback, useEffect, useState } from 'react';
import { DashboardLayout } from './layouts/DashboardLayout';
import { ChatPage } from './pages/ChatPage';
import { KnowledgeBasePage } from './pages/KnowledgeBasePage';
import { TicketsPage } from './pages/TicketsPage';
import { getHealth, listDocuments, listTickets } from './services/api';
import type { HealthStatus, KnowledgeDocument, TabId, Ticket } from './types';

export function App() {
  const [activeTab, setActiveTab] = useState<TabId>('chat');
  const [documents, setDocuments] = useState<KnowledgeDocument[]>([]);
  const [tickets, setTickets] = useState<Ticket[]>([]);
  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [loadingDocs, setLoadingDocs] = useState(false);
  const [loadingTickets, setLoadingTickets] = useState(false);

  const refreshDocuments = useCallback(async () => {
    setLoadingDocs(true);
    try {
      const docs = await listDocuments();
      setDocuments(docs);
    } catch {
      // Errors handled inside pages if needed
    } finally {
      setLoadingDocs(false);
    }
  }, []);

  const refreshTickets = useCallback(async () => {
    setLoadingTickets(true);
    try {
      const data = await listTickets();
      setTickets(data);
    } catch {
      // Errors handled inside pages if needed
    } finally {
      setLoadingTickets(false);
    }
  }, []);

  const refreshHealth = useCallback(async () => {
    try {
      const status = await getHealth();
      setHealth(status);
    } catch {
      setHealth(null);
    }
  }, []);

  useEffect(() => {
    void refreshHealth();
    void refreshDocuments();
    void refreshTickets();
  }, [refreshHealth, refreshDocuments, refreshTickets]);

  const openTicketCount = tickets.filter((t) => t.status === 'Open').length;

  return (
    <DashboardLayout
      activeTab={activeTab}
      onSelectTab={setActiveTab}
      documentCount={documents.length}
      openTicketCount={openTicketCount}
      health={health}
    >
      {activeTab === 'knowledge-base' && (
        <KnowledgeBasePage
          documents={documents}
          loading={loadingDocs}
          onRefresh={async () => {
            await refreshDocuments();
            await refreshHealth();
          }}
        />
      )}

      {activeTab === 'chat' && (
        <ChatPage
          onTicketCreated={refreshTickets}
          onNavigateToTickets={() => {
            void refreshTickets();
            setActiveTab('tickets');
          }}
        />
      )}

      {activeTab === 'tickets' && (
        <TicketsPage
          tickets={tickets}
          loading={loadingTickets}
          onRefresh={refreshTickets}
        />
      )}
    </DashboardLayout>
  );
}

export default App;
