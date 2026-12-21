import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Cell,
  AreaChart,
  Area,
} from 'recharts';

const TOOLTIP_STYLE = {
  backgroundColor: '#0e1522',
  border: '1px solid #2b3e5e',
  borderRadius: '6px',
  fontSize: '12px',
  color: '#e6edf7',
};

const SEVERITY_COLORS = {
  High: '#ef4444',
  Medium: '#f59e0b',
  Low: '#22c55e',
};

export default function DashboardCharts({ frames, detections, alerts }) {
  // Object detection distribution (strictly from real stored Gemini detections)
  const objectCounts = {};
  for (const det of detections) {
    const type = (det.object_type || '').toLowerCase();
    if (!type || type === 'none') continue;
    objectCounts[type] = (objectCounts[type] || 0) + 1;
  }
  const objectData = Object.entries(objectCounts)
    .map(([name, count]) => ({ name, count }))
    .sort((a, b) => b.count - a.count)
    .slice(0, 7);

  // Alerts by severity
  const sevCounts = { High: 0, Medium: 0, Low: 0 };
  for (const alert of alerts) {
    if (alert.severity === 'high') sevCounts.High += 1;
    else if (alert.severity === 'medium') sevCounts.Medium += 1;
    else if (alert.severity === 'low') sevCounts.Low += 1;
  }
  const severityData = Object.entries(sevCounts).map(([name, count]) => ({ name, count }));

  // Observations over time (grouped by UTC hour)
  const hourBuckets = {};
  for (const frame of frames) {
    const date = new Date(frame.timestamp);
    if (Number.isNaN(date.getTime())) continue;
    const hourLabel = `${String(date.getUTCHours()).padStart(2, '0')}:00`;
    hourBuckets[hourLabel] = (hourBuckets[hourLabel] || 0) + 1;
  }
  const timelineData = Object.entries(hourBuckets)
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([hour, observations]) => ({ hour, observations }));

  return (
    <div className="charts-grid">
      <div className="panel">
        <div className="panel-header">
          <h3 className="panel-title">Object Detection Distribution</h3>
          <span className="panel-meta">Stored detections</span>
        </div>
        {objectData.length === 0 ? (
          <div className="state-box">
            No analyzed object detections yet. Run <strong>Analyze All</strong> to populate.
          </div>
        ) : (
          <div className="chart-container">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={objectData} margin={{ top: 8, right: 8, left: -18, bottom: 4 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1f2d45" vertical={false} />
                <XAxis dataKey="name" stroke="#7f91ad" fontSize={11} tickLine={false} />
                <YAxis stroke="#7f91ad" fontSize={11} tickLine={false} allowDecimals={false} />
                <Tooltip contentStyle={TOOLTIP_STYLE} />
                <Bar dataKey="count" fill="#3b82f6" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}
      </div>

      <div className="panel">
        <div className="panel-header">
          <h3 className="panel-title">Alerts by Severity</h3>
          <span className="panel-meta">{alerts.length} total</span>
        </div>
        {alerts.length === 0 ? (
          <div className="state-box">
            No alerts stored yet. Click <strong>Evaluate Alerts</strong> to run rules.
          </div>
        ) : (
          <div className="chart-container">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={severityData} margin={{ top: 8, right: 8, left: -18, bottom: 4 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1f2d45" vertical={false} />
                <XAxis dataKey="name" stroke="#7f91ad" fontSize={11} tickLine={false} />
                <YAxis stroke="#7f91ad" fontSize={11} tickLine={false} allowDecimals={false} />
                <Tooltip contentStyle={TOOLTIP_STYLE} />
                <Bar dataKey="count" radius={[4, 4, 0, 0]}>
                  {severityData.map((entry) => (
                    <Cell key={entry.name} fill={SEVERITY_COLORS[entry.name]} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}
      </div>

      <div className="panel">
        <div className="panel-header">
          <h3 className="panel-title">Observations Over Time</h3>
          <span className="panel-meta">UTC hours</span>
        </div>
        {timelineData.length === 0 ? (
          <div className="state-box">No indexed observations yet.</div>
        ) : (
          <div className="chart-container">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={timelineData} margin={{ top: 8, right: 10, left: -18, bottom: 4 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1f2d45" vertical={false} />
                <XAxis dataKey="hour" stroke="#7f91ad" fontSize={11} tickLine={false} />
                <YAxis stroke="#7f91ad" fontSize={11} tickLine={false} allowDecimals={false} />
                <Tooltip contentStyle={TOOLTIP_STYLE} />
                <Area
                  type="monotone"
                  dataKey="observations"
                  stroke="#38bdf8"
                  strokeWidth={2}
                  fill="rgba(56, 189, 248, 0.16)"
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        )}
      </div>
    </div>
  );
}
