export function StatusBadge({ value }: { value: string }) {
  const v = value.toUpperCase();
  let cls = 'badge-neutral';
  if (['READY', 'NORMAL', 'ACTIVE', 'VALID_HIGH_CONFIDENCE', 'LOW'].includes(v)) {
    cls = 'badge-ready';
  } else if (
    ['READY_WITH_LIMITATION', 'REASSESSMENT_REQUIRED', 'ELEVATED', 'VALID_LOW_CONFIDENCE', 'BASELINE_PROVISIONAL', 'BASELINE_VALIDATED', 'MEDIUM'].includes(v)
  ) {
    cls = 'badge-warn';
  } else if (['HUMAN_REVIEW', 'ABNORMAL', 'HIGH', 'SAFETY_CRITICAL', 'CRITICAL', 'RECALIBRATION_REQUIRED'].includes(v)) {
    cls = 'badge-danger';
  } else if (['ASSESSMENT_UNRELIABLE', 'INVALID', 'MANUAL_FALLBACK', 'UNCERTAIN'].includes(v)) {
    cls = 'badge-violet';
  }
  return <span className={`badge ${cls}`}>{value.replace(/_/g, ' ')}</span>;
}
