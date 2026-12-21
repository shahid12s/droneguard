export default function StatCard({ label, value, hint, tone = 'default' }) {
  const valueClass = tone === 'default' ? 'stat-value' : `stat-value stat-value--${tone}`;
  return (
    <div className="stat-card">
      <div className="stat-label">{label}</div>
      <div className={valueClass}>{value}</div>
      {hint ? <div className="stat-hint">{hint}</div> : null}
    </div>
  );
}
