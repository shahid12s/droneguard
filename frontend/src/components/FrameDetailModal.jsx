import { useEffect, useState } from 'react';
import { analyzeFrame, getApiErrorMessage, getFrameDetail } from '../services/api';
import { formatUtcTimestamp } from '../utils/formatters';
import SeverityBadge from './SeverityBadge';

export default function FrameDetailModal({ frameId, onClose, onDataChanged }) {
  const [detail, setDetail] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [analyzing, setAnalyzing] = useState(false);
  const [actionMsg, setActionMsg] = useState('');

  const loadDetail = async () => {
    setLoading(true);
    setError('');
    try {
      const data = await getFrameDetail(frameId);
      setDetail(data);
    } catch (err) {
      setError(getApiErrorMessage(err, `Failed to load frame ${frameId}.`));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (frameId) {
      setActionMsg('');
      loadDetail();
    }
  }, [frameId]);

  const handleAnalyze = async (forceRefresh = false) => {
    setAnalyzing(true);
    setError('');
    setActionMsg('');
    try {
      const res = await analyzeFrame(frameId, forceRefresh);
      const alertCount = res.alerts_triggered?.length || 0;
      setActionMsg(
        `Analysis saved with ${res.model_used}.` +
          (alertCount > 0 ? ` ${alertCount} alert(s) triggered/updated.` : '')
      );
      await loadDetail();
      if (onDataChanged) onDataChanged();
    } catch (err) {
      setError(getApiErrorMessage(err, 'Gemini analysis failed.'));
    } finally {
      setAnalyzing(false);
    }
  };

  if (!frameId) return null;

  return (
    <div className="modal-backdrop" onClick={onClose} role="dialog" aria-modal="true">
      <div className="modal-card" onClick={(e) => e.stopPropagation()}>
        <div className="panel-header" style={{ marginBottom: '0.5rem' }}>
          <div>
            <h3 className="page-title" style={{ fontSize: '1.18rem' }}>
              Frame <span className="mono">{frameId}</span>
            </h3>
            {detail ? (
              <div className="panel-meta">
                {detail.location} · {formatUtcTimestamp(detail.timestamp)}
              </div>
            ) : null}
          </div>
          <div className="action-bar">
            {detail ? (
              <button
                type="button"
                className="btn btn-primary btn-sm"
                onClick={() => handleAnalyze(detail.is_analyzed)}
                disabled={analyzing}
              >
                {analyzing ? 'Analyzing...' : detail.is_analyzed ? 'Re-analyze Frame' : 'Analyze with Gemini'}
              </button>
            ) : null}
            <button type="button" className="btn btn-sm" onClick={onClose}>
              Close
            </button>
          </div>
        </div>

        {error ? <div className="banner banner--error">{error}</div> : null}
        {actionMsg ? <div className="banner banner--success">{actionMsg}</div> : null}

        {loading ? (
          <div className="state-box">Loading frame details...</div>
        ) : detail ? (
          <>
            <div className="modal-section">
              <h4>Simulated Observation Description (Text Input — No Video Frame)</h4>
              <p style={{ fontSize: '0.88rem', color: 'var(--text)' }}>{detail.frame_description}</p>
            </div>

            <div className="modal-section">
              <h4>Telemetry &amp; Simulation Metadata</h4>
              <div className="telemetry-grid">
                <div className="telemetry-item">
                  <span>Coordinates</span>
                  <strong className="mono">
                    {detail.latitude.toFixed(5)}, {detail.longitude.toFixed(5)}
                  </strong>
                </div>
                <div className="telemetry-item">
                  <span>Altitude</span>
                  <strong>{detail.altitude} m</strong>
                </div>
                <div className="telemetry-item">
                  <span>Drone / Battery</span>
                  <strong>
                    {detail.metadata?.drone_id} · {detail.metadata?.battery_pct}%
                  </strong>
                </div>
                <div className="telemetry-item">
                  <span>Lighting</span>
                  <strong>{detail.metadata?.lighting}</strong>
                </div>
                <div className="telemetry-item">
                  <span>Weather</span>
                  <strong>{detail.metadata?.weather}</strong>
                </div>
                <div className="telemetry-item">
                  <span>Zone Access</span>
                  <strong>{detail.metadata?.zone_access}</strong>
                </div>
              </div>
            </div>

            <div className="modal-section">
              <div className="panel-header" style={{ marginBottom: '0.55rem' }}>
                <h4 style={{ margin: 0 }}>Stored Analysis &amp; Detections</h4>
                <SeverityBadge value={detail.analysis?.risk_level} />
              </div>

              {!detail.is_analyzed ? (
                <div className="banner banner--info" style={{ marginBottom: 0 }}>
                  This frame has not been analyzed by Gemini yet. Click &ldquo;Analyze with Gemini&rdquo; above to extract structured objects and risk classification.
                </div>
              ) : (
                <>
                  {detail.analysis?.summary ? (
                    <p style={{ fontSize: '0.85rem', marginBottom: '0.65rem' }}>
                      <strong>Summary:</strong> {detail.analysis.summary}
                    </p>
                  ) : null}
                  {detail.analysis?.explanation ? (
                    <p style={{ fontSize: '0.84rem', color: 'var(--text-secondary)', marginBottom: '0.75rem' }}>
                      <strong>Reasoning:</strong> {detail.analysis.explanation}
                    </p>
                  ) : null}

                  {detail.analysis?.activities?.length ? (
                    <div style={{ marginBottom: '0.75rem' }}>
                      <span className="panel-meta" style={{ display: 'block', marginBottom: '0.3rem' }}>
                        Activities
                      </span>
                      <div className="chip-list">
                        {detail.analysis.activities.map((act, idx) => (
                          <span key={idx} className="chip">
                            {act}
                          </span>
                        ))}
                      </div>
                    </div>
                  ) : null}

                  {detail.detections.map((det) => (
                    <div key={det.id} className="detection-box">
                      <div className="compact-item-top">
                        <strong style={{ textTransform: 'capitalize', fontSize: '0.84rem' }}>
                          {det.object_type}
                        </strong>
                        <SeverityBadge value={det.risk_level} />
                      </div>
                      <div style={{ fontSize: '0.82rem', color: 'var(--text-secondary)' }}>
                        {det.description}
                      </div>
                      {det.attributes && Object.keys(det.attributes).length > 0 ? (
                        <div className="chip-list" style={{ marginTop: '0.4rem' }}>
                          {Object.entries(det.attributes).map(([k, v]) => (
                            <span key={k} className="chip mono">
                              {k}: {String(v)}
                            </span>
                          ))}
                        </div>
                      ) : null}
                    </div>
                  ))}
                  {detail.analysis?.model_used ? (
                    <div className="panel-meta" style={{ marginTop: '0.4rem' }}>
                      Model: <span className="mono">{detail.analysis.model_used}</span>
                    </div>
                  ) : null}
                </>
              )}
            </div>
          </>
        ) : null}
      </div>
    </div>
  );
}
