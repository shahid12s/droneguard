import { useEffect, useState } from 'react';
import SeverityBadge from '../components/SeverityBadge';
import {
  evaluateAlerts,
  getAlerts,
  getApiErrorMessage,
  updateAlertStatus,
} from '../services/api';
import { formatAlertType, formatRuleLabel, formatUtcTimestamp } from '../utils/formatters';

export default function SecurityAlertsPage({ onSelectFrame, refreshKey, onDataChanged }) {
  const [alerts, setAlerts] = useState([]);
  const [severityFilter, setSeverityFilter] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [loading, setLoading] = useState(true);
  const [evaluating, setEvaluating] = useState(false);
  const [updatingId, setUpdatingId] = useState(null);
  const [error, setError] = useState('');
  const [feedback, setFeedback] = useState('');

  const loadAlerts = async (sev = severityFilter, st = statusFilter) => {
    setLoading(true);
    setError('');
    try {
      const data = await getAlerts({ severity: sev, status: st, limit: 200 });
      setAlerts(data);
    } catch (err) {
      setError(getApiErrorMessage(err, 'Failed to load alerts.'));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAlerts(severityFilter, statusFilter);
  }, [severityFilter, statusFilter, refreshKey]);

  const handleStatusChange = async (alertId, nextStatus) => {
    setUpdatingId(alertId);
    setError('');
    setFeedback('');
    try {
      await updateAlertStatus(alertId, nextStatus);
      setFeedback(`Alert #${alertId} marked as ${nextStatus}.`);
      if (onDataChanged) {
        onDataChanged();
      } else {
        await loadAlerts(severityFilter, statusFilter);
      }
    } catch (err) {
      setError(getApiErrorMessage(err, `Failed to update alert #${alertId}.`));
    } finally {
      setUpdatingId(null);
    }
  };

  const handleEvaluate = async () => {
    setEvaluating(true);
    setError('');
    setFeedback('');
    try {
      const res = await evaluateAlerts();
      setFeedback(
        `Evaluated ${res.evaluated_frames_count} frame(s): ${res.new_alerts_count} new, ${res.updated_alerts_count} updated.`
      );
      if (onDataChanged) {
        onDataChanged();
      } else {
        await loadAlerts(severityFilter, statusFilter);
      }
    } catch (err) {
      setError(getApiErrorMessage(err, 'Failed to evaluate alerts.'));
    } finally {
      setEvaluating(false);
    }
  };

  return (
    <div>
      <header className="page-header">
        <div>
          <h1 className="page-title">Security Alerts</h1>
          <p className="page-subtitle">
            Deterministic Python rule alerts backed by SQLite evidence and historical context.
          </p>
        </div>

        <button
          type="button"
          className="btn btn-primary"
          onClick={handleEvaluate}
          disabled={evaluating}
        >
          {evaluating ? 'Evaluating...' : 'Evaluate Alert Rules'}
        </button>
      </header>

      <div className="panel" style={{ marginBottom: '1rem' }}>
        <div className="filter-bar" style={{ marginBottom: 0 }}>
          <div className="field">
            <label htmlFor="alert-sev">Severity</label>
            <select
              id="alert-sev"
              value={severityFilter}
              onChange={(e) => setSeverityFilter(e.target.value)}
            >
              <option value="">All severities</option>
              <option value="high">High</option>
              <option value="medium">Medium</option>
              <option value="low">Low</option>
            </select>
          </div>

          <div className="field">
            <label htmlFor="alert-status">Status</label>
            <select
              id="alert-status"
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
            >
              <option value="">All statuses</option>
              <option value="open">Open</option>
              <option value="acknowledged">Acknowledged</option>
              <option value="resolved">Resolved</option>
            </select>
          </div>

          <button
            type="button"
            className="btn"
            onClick={() => {
              setSeverityFilter('');
              setStatusFilter('');
            }}
          >
            Reset
          </button>
        </div>
      </div>

      {error ? <div className="banner banner--error">{error}</div> : null}
      {feedback ? (
        <div className="banner banner--success">
          <span>{feedback}</span>
          <button type="button" className="btn-link" onClick={() => setFeedback('')}>
            Dismiss
          </button>
        </div>
      ) : null}

      {loading ? (
        <div className="panel state-box">Loading security alerts...</div>
      ) : alerts.length === 0 ? (
        <div className="panel state-box">
          No alerts match these filters. Run <strong>Evaluate Alert Rules</strong> or adjust filters.
        </div>
      ) : (
        <div className="alerts-list">
          {alerts.map((alert) => {
            const isUpdating = updatingId === alert.id;
            return (
              <article key={alert.id} className={`alert-card alert-card--${alert.severity}`}>
                <div className="alert-card-top">
                  <div>
                    <div className="alert-card-title">{alert.title}</div>
                  </div>
                  <div className="chip-list">
                    <SeverityBadge value={alert.severity} />
                    <SeverityBadge value={alert.status} />
                  </div>
                </div>

                <div className="alert-card-meta">
                  <span>
                    <strong>Location:</strong> {alert.location}
                  </span>
                  <span>
                    <strong>Triggered:</strong> {formatUtcTimestamp(alert.triggered_at)}
                  </span>
                  <span>
                    <strong>Rule:</strong> <span className="mono">{formatRuleLabel(alert.rule_name)}</span>
                  </span>
                  <span>
                    <strong>Type:</strong> {formatAlertType(alert.alert_type)}
                  </span>
                </div>

                <p className="alert-card-desc">{alert.description}</p>

                <div className="alert-card-footer">
                  <div className="chip-list" style={{ alignItems: 'center' }}>
                    <span className="panel-meta">Evidence:</span>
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

                  <div className="action-bar">
                    {alert.status !== 'acknowledged' && alert.status !== 'resolved' ? (
                      <button
                        type="button"
                        className="btn btn-warning btn-sm"
                        disabled={isUpdating}
                        onClick={() => handleStatusChange(alert.id, 'acknowledged')}
                      >
                        {isUpdating ? 'Saving...' : 'Acknowledge'}
                      </button>
                    ) : null}

                    {alert.status !== 'resolved' ? (
                      <button
                        type="button"
                        className="btn btn-success btn-sm"
                        disabled={isUpdating}
                        onClick={() => handleStatusChange(alert.id, 'resolved')}
                      >
                        {isUpdating ? 'Saving...' : 'Resolve'}
                      </button>
                    ) : (
                      <button
                        type="button"
                        className="btn btn-sm"
                        disabled={isUpdating}
                        onClick={() => handleStatusChange(alert.id, 'open')}
                      >
                        Reopen
                      </button>
                    )}
                  </div>
                </div>
              </article>
            );
          })}
        </div>
      )}
    </div>
  );
}
