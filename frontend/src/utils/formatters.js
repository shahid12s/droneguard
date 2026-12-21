export function formatUtcTimestamp(isoString) {
  if (!isoString) return '—';
  const date = new Date(isoString);
  if (Number.isNaN(date.getTime())) return isoString;
  return date.toISOString().replace('T', ' ').slice(0, 19) + ' UTC';
}

export function formatUtcTimeShort(isoString) {
  if (!isoString) return '—';
  const date = new Date(isoString);
  if (Number.isNaN(date.getTime())) return isoString;
  return date.toISOString().slice(11, 16) + 'Z';
}

export function formatRuleLabel(ruleName) {
  if (!ruleName) return 'Unknown Rule';
  return ruleName.replace(/_/g, ' ');
}

export function formatAlertType(alertType) {
  if (!alertType) return 'alert';
  return alertType.replace(/_/g, ' ');
}

export function getRiskRank(level) {
  if (level === 'high') return 3;
  if (level === 'medium') return 2;
  if (level === 'low') return 1;
  return 0;
}

export function groupDetectionsByFrame(detections = []) {
  const map = new Map();
  for (const det of detections) {
    if (!map.has(det.frame_id)) {
      map.set(det.frame_id, {
        objects: [],
        activities: det.activity ? det.activity.split(' | ').filter(Boolean) : [],
        risk_level: det.risk_level,
        summary: det.summary,
      });
    }
    const entry = map.get(det.frame_id);
    if (det.object_type && det.object_type.toLowerCase() !== 'none') {
      entry.objects.push(det);
    }
    if (getRiskRank(det.risk_level) > getRiskRank(entry.risk_level)) {
      entry.risk_level = det.risk_level;
    }
  }
  return map;
}
