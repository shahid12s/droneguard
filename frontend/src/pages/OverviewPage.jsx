import { useEffect, useState } from 'react';
import DashboardCharts from '../components/DashboardCharts';
import SeverityBadge from '../components/SeverityBadge';
import StatCard from '../components/StatCard';
import {
  analyzeAll,
  evaluateAlerts,
  getAlerts,
  getApiErrorMessage,
  getDetections,
  getFrames,
  getStats,
  indexFrames,
} from '../services/api';
import { formatUtcTimestamp, groupDetectionsByFrame } from '../utils/formatters';

export default function OverviewPage({ onSelectFrame, onNavigate, refreshKey, onDataChanged }) {
  const [stats, setStats] = useState(null);
  const [frames, setFrames] = useState([]);
  const [detections, setDetections] = useState([]);
  const [alerts, setAlerts] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [busyAction, setBusyAction] = useState('');
  const [actionBanner, setActionBanner] = useState(null);

  const loadOverview = async () => {
    setLoading(true);
    setError('');
    try {
      const [statsRes, framesRes, detsRes, alertsRes] = await Promise.all([
        getStats(),
        getFrames({ limit: 200 }),
        getDetections({ limit: 500 }),
        getAlerts({ limit: 200 }),
      ]);
      setStats(statsRes);
      setFrames(framesRes);
      setDetections(detsRes);
      setAlerts(alertsRes);
    } catch (err) {
      setError(getApiErrorMessage(err, 'Unable to load dashboard data from backend.'));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadOverview();
  }, [refreshKey]);

  const runAction = async (key, fn, buildBanner) => {
    setBusyAction(key);
    setActionBanner(null);
    try {
      const result = await fn();
      setActionBanner(buildBanner(result));
      if (onDataChanged) {
        onDataChanged();
      } else {
        await loadOverview();
      }
    } catch (err) {
      setActionBanner({ type: 'error', text: getApiErrorMessage(err) });
    } finally {
      setBusyAction('');
    }
  };

  const totalObjects = detections.filter(
    (d) => d.object_type && d.object_type.toLowerCase() !== 'none'
  ).length;
  const activeAlerts = alerts.filter((a) => a.status !== 'resolved');
  const highPriorityAlerts = activeAlerts.filter((a) => a.severity === 'high');
  const detectionsByFrame = groupDetectionsByFrame(detections);
  const latestFrames = [...frames].reverse().slice(0, 5);
  const recentAlerts = alerts.slice(0, 4);

  return (
    <div>
      <header className="page-header">
        <div>
          <h1 className="page-title">Security Overview</h1>
          <p className="page-subtitle">
            Live status from SQLite observations, Gemini detections, and deterministic alert rules.
          </p>
        </div>

        <div className="action-bar">
          <button
            type="button"
            className="btn"
            disabled={Boolean(busyAction)}
            onClick={() =>
              runAction('index', indexFrames, (r) => ({
                type: 'success',
                text: `Indexed frames: ${r.inserted_count} new, ${r.existing_count} already present (${r.total_frames_in_db} total).`,
              }))
            }
          >
            {busyAction === 'index' ? 'Indexing...' : 'Index Frames'}
          </button>

          <button
            type="button"
            className="btn btn-primary"
            disabled={Boolean(busyAction)}
            onClick={() =>
              runAction(
                'analyze',
                () => analyzeAll(false),
                (r) => {
                  const base = `Gemini analysis: ${r.analyzed_count} analyzed, ${r.cached_count} reused from SQLite, ${r.failed_count} failed (${r.model_used}).`;
                  if (r.failed_count > 0) {
                    const firstErr = r.errors?.[0]?.error || 'Check API key or model availability.';
                    return {
                      type: r.analyzed_count === 0 && r.cached_count === 0 ? 'error' : 'warning',
                      text: `${base} First error: ${firstErr}`,
                    };
                  }
                  return { type: 'success', text: base };
                }
              )
            }
          >
            {busyAction === 'analyze' ? 'Analyzing with Gemini...' : 'Analyze All'}
          </button>

          <button
            type="button"
            className="btn"
            disabled={Boolean(busyAction)}
            onClick={() =>
              runAction('alerts', evaluateAlerts, (r) => ({
                type: 'success',
                text: `Alert rules evaluated: ${r.new_alerts_count} new, ${r.updated_alerts_count} updated (${r.total_alerts_in_db} total in DB).`,
              }))
            }
          >
            {busyAction === 'alerts' ? 'Evaluating...' : 'Evaluate Alerts'}
          </button>

          <button
            type="button"
            className="btn"
            disabled={loading || Boolean(busyAction)}
            onClick={loadOverview}
          >
            Refresh
          </button>
        </div>
      </header>

      {actionBanner ? (
        <div className={`banner banner--${actionBanner.type}`}>
          <span>{actionBanner.text}</span>
          <button type="button" className="btn-link" onClick={() => setActionBanner(null)}>
            Dismiss
          </button>
        </div>
      ) : null}

      {error ? (
        <div className="banner banner--error">
          <span>{error}</span>
          <button type="button" className="btn btn-sm" onClick={loadOverview}>
            Retry
          </button>
        </div>
      ) : null}

      {loading && !stats ? (
        <div className="panel state-box">Loading dashboard metrics...</div>
      ) : (
        <>
          <section className="stats-grid">
            <StatCard
              label="Total Frames Indexed"
              value={stats?.total_frames ?? 0}
              hint={
                stats?.unique_locations
                  ? `${stats.unique_locations} monitored zones · ${stats.total_duration_display}`
                  : 'Click Index Frames to import dataset'
              }
              tone="accent"
            />
            <StatCard
              label="Total Objects Detected"
              value={totalObjects}
              hint={
                detections.length > 0
                  ? `${detectionsByFrame.size} frame(s) analyzed in SQLite`
                  : 'Run Analyze All to detect objects'
              }
            />
            <StatCard
              label="Active Security Alerts"
              value={activeAlerts.length}
              hint={`${alerts.length} total stored alert(s)`}
              tone={activeAlerts.length > 0 ? 'warning' : 'success'}
            />
            <StatCard
              label="High Priority Alerts"
              value={highPriorityAlerts.length}
              hint={highPriorityAlerts.length > 0 ? 'Requires analyst review' : 'No active high-severity alerts'}
              tone={highPriorityAlerts.length > 0 ? 'danger' : 'success'}
            />
          </section>

          <DashboardCharts frames={frames} detections={detections} alerts={alerts} />

          <section className="two-col-grid">
            <div className="panel">
              <div className="panel-header">
                <h3 className="panel-title">Recent Security Alerts</h3>
                <button type="button" className="btn-link" onClick={() => onNavigate('alerts')}>
                  View all
                </button>
              </div>
              {recentAlerts.length === 0 ? (
                <div className="state-box">No security alerts recorded yet.</div>
              ) : (
                <div className="compact-list">
                  {recentAlerts.map((alert) => (
                    <div key={alert.id} className="compact-item">
                      <div className="compact-item-top">
                        <span className="compact-item-title">{alert.title}</span>
                        <div className="chip-list">
                          <SeverityBadge value={alert.severity} />
                          <SeverityBadge value={alert.status} />
                        </div>
                      </div>
                      <div className="compact-item-meta">
                        {alert.location} · {formatUtcTimestamp(alert.triggered_at)}
                      </div>
                      {alert.evidence_frame_ids?.length ? (
                        <div className="chip-list" style={{ marginTop: '0.4rem' }}>
                          {alert.evidence_frame_ids.map((fid) => (
                            <button
                              key={fid}
                              type="button"
                              className="chip chip-btn mono"
                              onClick={() => onSelectFrame(fid)}
                            >
                              {fid}
                            </button>
                          ))}
                        </div>
                      ) : null}
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div className="panel">
              <div className="panel-header">
                <h3 className="panel-title">Latest Frame Observations</h3>
                <button type="button" className="btn-link" onClick={() => onNavigate('frames')}>
                  Open explorer
                </button>
              </div>
              {latestFrames.length === 0 ? (
                <div className="state-box">
                  No frames indexed. Click <strong>Index Frames</strong> to load the simulated dataset.
                </div>
              ) : (
                <div className="compact-list">
                  {latestFrames.map((frame) => {
                    const summary = detectionsByFrame.get(frame.frame_id);
                    return (
                      <div
                        key={frame.frame_id}
                        className="compact-item"
                        style={{ cursor: 'pointer' }}
                        onClick={() => onSelectFrame(frame.frame_id)}
                      >
                        <div className="compact-item-top">
                          <span className="compact-item-title">
                            <span className="mono">{frame.frame_id}</span> · {frame.location}
                          </span>
                          <SeverityBadge value={summary?.risk_level} />
                        </div>
                        <div
                          style={{
                            fontSize: '0.81rem',
                            color: 'var(--text-secondary)',
                            marginBottom: '0.2rem',
                          }}
                        >
                          {frame.frame_description}
                        </div>
                        <div className="compact-item-meta">{formatUtcTimestamp(frame.timestamp)}</div>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          </section>
        </>
      )}
    </div>
  );
}
