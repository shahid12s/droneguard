import { useEffect, useState } from 'react';
import SeverityBadge from '../components/SeverityBadge';
import { getApiErrorMessage, getDetections, getFrames, getStats } from '../services/api';
import { formatUtcTimestamp, groupDetectionsByFrame } from '../utils/formatters';

const INITIAL_FILTERS = {
  object_type: '',
  location: '',
  start_time: '',
  end_time: '',
};

function toIsoUtcOrEmpty(localValue) {
  if (!localValue) return '';
  let normalized = localValue.trim();
  if (!normalized.endsWith('Z') && !/[+-]\d{2}:\d{2}$/.test(normalized)) {
    normalized = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/.test(normalized)
      ? `${normalized}:00Z`
      : `${normalized}Z`;
  }
  const parsed = new Date(normalized);
  if (Number.isNaN(parsed.getTime())) return localValue;
  return parsed.toISOString();
}

export default function FrameExplorerPage({ onSelectFrame, refreshKey }) {
  const [frames, setFrames] = useState([]);
  const [detections, setDetections] = useState([]);
  const [locations, setLocations] = useState([]);
  const [filters, setFilters] = useState(INITIAL_FILTERS);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const fetchData = async (activeFilters = filters) => {
    setLoading(true);
    setError('');
    try {
      const params = {
        object_type: activeFilters.object_type.trim(),
        location: activeFilters.location,
        start_time: toIsoUtcOrEmpty(activeFilters.start_time),
        end_time: toIsoUtcOrEmpty(activeFilters.end_time),
        limit: 200,
      };
      const [framesRes, detsRes, statsRes] = await Promise.all([
        getFrames(params),
        getDetections({ limit: 500 }),
        getStats(),
      ]);
      setFrames(framesRes);
      setDetections(detsRes);
      setLocations(statsRes.locations || []);
    } catch (err) {
      setError(getApiErrorMessage(err, 'Failed to load frames from backend.'));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchData(filters);
  }, [refreshKey]);

  const handleSubmit = (event) => {
    event.preventDefault();
    fetchData(filters);
  };

  const handleClear = () => {
    setFilters(INITIAL_FILTERS);
    fetchData(INITIAL_FILTERS);
  };

  const detectionsByFrame = groupDetectionsByFrame(detections);

  return (
    <div>
      <header className="page-header">
        <div>
          <h1 className="page-title">Frame Explorer</h1>
          <p className="page-subtitle">
            Search indexed simulated drone observations (text-based records — no fake image thumbnails).
          </p>
        </div>
        <span className="badge badge--info">{frames.length} result(s)</span>
      </header>

      <div className="panel" style={{ marginBottom: '1rem' }}>
        <form className="filter-bar" onSubmit={handleSubmit} style={{ marginBottom: 0 }}>
          <div className="field">
            <label htmlFor="filter-object">Object / Keyword</label>
            <input
              id="filter-object"
              type="text"
              placeholder="e.g. truck, person, gate"
              value={filters.object_type}
              onChange={(e) => setFilters({ ...filters, object_type: e.target.value })}
            />
          </div>

          <div className="field">
            <label htmlFor="filter-location">Location</label>
            <select
              id="filter-location"
              value={filters.location}
              onChange={(e) => setFilters({ ...filters, location: e.target.value })}
            >
              <option value="">All locations</option>
              {locations.map((loc) => (
                <option key={loc} value={loc}>
                  {loc}
                </option>
              ))}
            </select>
          </div>

          <div className="field">
            <label htmlFor="filter-start">Start Time (UTC)</label>
            <input
              id="filter-start"
              type="datetime-local"
              value={filters.start_time}
              onChange={(e) => setFilters({ ...filters, start_time: e.target.value })}
            />
          </div>

          <div className="field">
            <label htmlFor="filter-end">End Time (UTC)</label>
            <input
              id="filter-end"
              type="datetime-local"
              value={filters.end_time}
              onChange={(e) => setFilters({ ...filters, end_time: e.target.value })}
            />
          </div>

          <div className="action-bar">
            <button type="submit" className="btn btn-primary" disabled={loading}>
              Apply Filters
            </button>
            <button type="button" className="btn" onClick={handleClear} disabled={loading}>
              Clear
            </button>
          </div>
        </form>
      </div>

      {error ? <div className="banner banner--error">{error}</div> : null}

      <div className="panel">
        {loading ? (
          <div className="state-box">Loading indexed frames...</div>
        ) : frames.length === 0 ? (
          <div className="state-box">
            No frames match the current filters. Try clearing filters or indexing frames on Overview.
          </div>
        ) : (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Frame ID</th>
                  <th>Timestamp</th>
                  <th>Location</th>
                  <th>Description</th>
                  <th>Detected Objects &amp; Activities</th>
                  <th>Risk</th>
                </tr>
              </thead>
              <tbody>
                {frames.map((frame) => {
                  const info = detectionsByFrame.get(frame.frame_id);
                  return (
                    <tr
                      key={frame.frame_id}
                      className="clickable-row"
                      onClick={() => onSelectFrame(frame.frame_id)}
                    >
                      <td className="mono" style={{ fontWeight: 600, whiteSpace: 'nowrap' }}>
                        {frame.frame_id}
                      </td>
                      <td style={{ whiteSpace: 'nowrap', color: 'var(--muted)' }}>
                        {formatUtcTimestamp(frame.timestamp)}
                      </td>
                      <td style={{ whiteSpace: 'nowrap' }}>
                        <div>{frame.location}</div>
                        <div style={{ fontSize: '0.73rem', color: 'var(--muted)' }}>
                          {frame.metadata?.zone_access} · {frame.metadata?.lighting}
                        </div>
                      </td>
                      <td className="desc-cell">{frame.frame_description}</td>
                      <td style={{ maxWidth: '250px' }}>
                        {info ? (
                          <>
                            <div className="chip-list">
                              {info.objects.length > 0 ? (
                                info.objects.map((obj) => (
                                  <span key={obj.id} className="chip">
                                    {obj.object_type}
                                  </span>
                                ))
                              ) : (
                                <span className="chip">none</span>
                              )}
                            </div>
                            {info.activities?.length ? (
                              <div
                                style={{
                                  fontSize: '0.74rem',
                                  color: 'var(--muted)',
                                  marginTop: '0.3rem',
                                }}
                              >
                                {info.activities.join('; ')}
                              </div>
                            ) : null}
                          </>
                        ) : (
                          <span style={{ fontSize: '0.76rem', color: 'var(--muted)' }}>
                            Not yet analyzed
                          </span>
                        )}
                      </td>
                      <td>
                        <SeverityBadge value={info?.risk_level} />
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
