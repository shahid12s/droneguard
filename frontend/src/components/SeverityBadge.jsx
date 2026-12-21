export default function SeverityBadge({ value, fallback = 'unanalyzed' }) {
  const normalized = (value || fallback).toLowerCase();
  const allowed = new Set(['high', 'medium', 'low', 'open', 'acknowledged', 'resolved', 'unanalyzed', 'info']);
  const modifier = allowed.has(normalized) ? normalized : 'neutral';

  return <span className={`badge badge--${modifier}`}>{normalized}</span>;
}
