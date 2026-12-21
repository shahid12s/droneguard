import { useEffect, useState } from 'react';
import FrameDetailModal from './components/FrameDetailModal';
import Sidebar from './components/Sidebar';
import AssistantPage from './pages/AssistantPage';
import FrameExplorerPage from './pages/FrameExplorerPage';
import OverviewPage from './pages/OverviewPage';
import SecurityAlertsPage from './pages/SecurityAlertsPage';
import { API_BASE_URL, checkBackendHealth, getAlerts } from './services/api';
import './App.css';

function App() {
  const [activePage, setActivePage] = useState('overview');
  const [selectedFrameId, setSelectedFrameId] = useState(null);
  const [refreshKey, setRefreshKey] = useState(0);
  const [activeAlertCount, setActiveAlertCount] = useState(0);
  const [backendHealth, setBackendHealth] = useState({ state: 'checking', version: null });

  const bumpRefresh = () => setRefreshKey((k) => k + 1);

  const checkStatus = async () => {
    try {
      const data = await checkBackendHealth();
      setBackendHealth({ state: 'online', version: data.version || null });
    } catch {
      setBackendHealth({ state: 'offline', version: null });
    }
  };

  const loadAlertBadge = async () => {
    try {
      const alerts = await getAlerts({ limit: 200 });
      setActiveAlertCount(alerts.filter((a) => a.status !== 'resolved').length);
    } catch {
      setActiveAlertCount(0);
    }
  };

  useEffect(() => {
    checkStatus();
  }, []);

  useEffect(() => {
    loadAlertBadge();
  }, [refreshKey]);

  return (
    <div className="app-shell">
      <Sidebar
        activePage={activePage}
        onNavigate={setActivePage}
        backendHealth={backendHealth}
        activeAlertCount={activeAlertCount}
      />

      <main className="main-area">
        {backendHealth.state === 'offline' ? (
          <div className="banner banner--error">
            <span>
              {API_BASE_URL ? (
                <>
                  Cannot reach FastAPI backend at <code className="mono">{API_BASE_URL}</code>.
                  Check that the service is running and CORS allows this origin.
                </>
              ) : (
                <>
                  Backend URL is not configured. Set <code className="mono">VITE_API_BASE_URL</code>{' '}
                  in your deployment environment variables and rebuild.
                </>
              )}
            </span>
            <button
              type="button"
              className="btn btn-sm"
              onClick={() => {
                checkStatus();
                bumpRefresh();
              }}
            >
              Reconnect
            </button>
          </div>
        ) : null}

        {activePage === 'overview' ? (
          <OverviewPage
            onSelectFrame={setSelectedFrameId}
            onNavigate={setActivePage}
            refreshKey={refreshKey}
            onDataChanged={bumpRefresh}
          />
        ) : null}

        {activePage === 'frames' ? (
          <FrameExplorerPage onSelectFrame={setSelectedFrameId} refreshKey={refreshKey} />
        ) : null}

        {activePage === 'alerts' ? (
          <SecurityAlertsPage
            onSelectFrame={setSelectedFrameId}
            refreshKey={refreshKey}
            onDataChanged={bumpRefresh}
          />
        ) : null}

        {activePage === 'assistant' ? (
          <AssistantPage onSelectFrame={setSelectedFrameId} />
        ) : null}
      </main>

      <FrameDetailModal
        frameId={selectedFrameId}
        onClose={() => setSelectedFrameId(null)}
        onDataChanged={bumpRefresh}
      />
    </div>
  );
}

export default App;
