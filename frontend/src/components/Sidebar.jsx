const NAV_ITEMS = [
  { id: 'overview', label: 'Overview', icon: 'grid' },
  { id: 'frames', label: 'Frame Explorer', icon: 'layers' },
  { id: 'alerts', label: 'Security Alerts', icon: 'shield' },
  { id: 'assistant', label: 'AI Assistant', icon: 'chat' },
];

function NavIcon({ name }) {
  const props = {
    width: 17,
    height: 17,
    viewBox: '0 0 24 24',
    fill: 'none',
    stroke: 'currentColor',
    strokeWidth: 1.8,
    strokeLinecap: 'round',
    strokeLinejoin: 'round',
  };

  if (name === 'grid') {
    return (
      <svg {...props}>
        <rect x="3" y="3" width="7" height="7" rx="1" />
        <rect x="14" y="3" width="7" height="7" rx="1" />
        <rect x="3" y="14" width="7" height="7" rx="1" />
        <rect x="14" y="14" width="7" height="7" rx="1" />
      </svg>
    );
  }
  if (name === 'layers') {
    return (
      <svg {...props}>
        <polygon points="12 2 2 7 12 12 22 7 12 2" />
        <polyline points="2 12 12 17 22 12" />
        <polyline points="2 17 12 22 22 17" />
      </svg>
    );
  }
  if (name === 'shield') {
    return (
      <svg {...props}>
        <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" />
        <line x1="12" y1="8" x2="12" y2="12" />
        <line x1="12" y1="16" x2="12.01" y2="16" />
      </svg>
    );
  }
  return (
    <svg {...props}>
      <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />
    </svg>
  );
}

export default function Sidebar({ activePage, onNavigate, backendHealth, activeAlertCount }) {
  return (
    <aside className="sidebar">
      <div className="brand">
        <div className="brand-mark" aria-hidden="true">
          <svg
            width="18"
            height="18"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
            strokeLinecap="round"
            strokeLinejoin="round"
          >
            <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" />
            <circle cx="12" cy="11" r="2.5" />
          </svg>
        </div>
        <div>
          <div className="brand-name">DroneGuard AI</div>
          <div className="brand-sub">Security Analyst Agent</div>
        </div>
      </div>

      <nav className="nav-list" aria-label="Primary navigation">
        {NAV_ITEMS.map((item) => (
          <button
            key={item.id}
            type="button"
            className={`nav-item ${activePage === item.id ? 'active' : ''}`}
            onClick={() => onNavigate(item.id)}
          >
            <span className="nav-item-left">
              <NavIcon name={item.icon} />
              <span>{item.label}</span>
            </span>
            {item.id === 'alerts' && activeAlertCount > 0 ? (
              <span className="nav-badge">{activeAlertCount}</span>
            ) : null}
          </button>
        ))}
      </nav>

      <div className="sidebar-footer">
        <div className="sim-pill">
          <span className="status-dot status-dot--checking" />
          <span>Simulated Monitoring Mode</span>
        </div>
        <div className="sim-pill">
          <span className={`status-dot status-dot--${backendHealth.state}`} />
          <span>
            {backendHealth.state === 'online'
              ? `API Online${backendHealth.version ? ` (v${backendHealth.version})` : ''}`
              : backendHealth.state === 'checking'
                ? 'Checking API...'
                : 'API Offline'}
          </span>
        </div>
      </div>
    </aside>
  );
}
