export type RiskClass = 'LOW' | 'MEDIUM' | 'HIGH' | 'SAFETY_CRITICAL';
export type ShiftType = 'DAY' | 'SWING' | 'NIGHT';
export type BaselineStatus =
  | 'NOT_ENROLLED'
  | 'PRACTICE'
  | 'BASELINE_PENDING'
  | 'BASELINE_PROVISIONAL'
  | 'BASELINE_VALIDATED'
  | 'ACTIVE'
  | 'SUSPENDED'
  | 'RECALIBRATION_REQUIRED'
  | 'RETIRED';

export type SignalQualityLevel =
  | 'VALID_HIGH_CONFIDENCE'
  | 'VALID_LOW_CONFIDENCE'
  | 'UNCERTAIN'
  | 'UNAVAILABLE'
  | 'INVALID';

export type ReadinessState =
  | 'READY'
  | 'READY_WITH_LIMITATION'
  | 'REASSESSMENT_REQUIRED'
  | 'HUMAN_REVIEW'
  | 'ASSESSMENT_UNRELIABLE'
  | 'MANUAL_FALLBACK'
  | 'CLOSED';

export interface Employee {
  employee_id: string;
  display_alias: string;
  job_category: string;
  risk_class: RiskClass;
  site: string;
  department: string;
  shift_pattern: string;
  device_class: string;
  consent_accepted: boolean;
  consent_version: string;
  baseline_status: BaselineStatus;
  practice_sessions_completed: number;
  created_at: string;
}

export interface ContextInput {
  shift_type: ShiftType;
  hours_awake: number;
  sleep_hours_last_24h: number;
  sleep_quality: number;
  consecutive_shifts: number;
  hours_since_last_break: number;
  extended_duty: boolean;
  task_risk_class: RiskClass;
}

export interface TrialRecord {
  trial_index: number;
  isi_ms: number;
  stimulus_at_ms: number;
  response_at_ms: number | null;
  rt_ms: number | null;
  is_lapse: boolean;
  is_false_start: boolean;
  is_omission: boolean;
}

export interface VisionMetricsInput {
  available: boolean;
  source_mode: 'WEBCAM_LIVE' | 'SIMULATED' | 'UNAVAILABLE';
  observation_seconds: number;
  face_detected_ratio: number;
  landmark_stability: number;
  illumination_score: number;
  occlusion_detected: boolean;
  perclos: number | null;
  blink_rate_per_min: number | null;
  avg_blink_duration_ms: number | null;
  head_nod_events: number;
  yawn_events: number;
  quality_gate?: 'ADEQUATE' | 'UNCERTAIN' | 'UNAVAILABLE';
  calibration_complete?: boolean;
  calibration_progress?: number;
  baseline_ear?: number | null;
  current_ear?: number | null;
  pitch_deg?: number | null;
  overlay?: {
    nose: [number, number];
    left_eye: [number, number][];
    right_eye: [number, number][];
  } | null;
}

export interface SignalQualityReport {
  overall: SignalQualityLevel;
  cognitive_quality: SignalQualityLevel;
  vision_quality: SignalQualityLevel;
  device_quality: SignalQualityLevel;
  context_quality: SignalQualityLevel;
  historical_quality: SignalQualityLevel;
  notes: string[];
}

export interface RuleEvaluationItem {
  rule_id: string;
  rule_version: string;
  rule_class: string;
  triggered: boolean;
  action: string | null;
  explanation: string;
}

export interface AssessmentResult {
  assessment_id: string;
  employee_id: string;
  created_at: string;
  station_id: string;
  protocol_id: string;
  is_practice: boolean;
  is_post_incident: boolean;
  reassessment_number: number;
  readiness_state: ReadinessState;
  confidence: SignalQualityLevel;
  pvt_status: string;
  vision_status: string;
  context_risk: 'LOW' | 'ELEVATED' | 'HIGH';
  context_explanation: string;
  context?: ContextInput;
  pvt_metrics: {
    trial_count: number;
    valid_rt_count?: number;
    median_rt_ms: number;
    mad_rt_ms: number;
    iqr_rt_ms: number;
    p05_rt_ms: number;
    p95_rt_ms: number;
    lapse_count: number;
    lapse_rate: number;
    false_start_count: number;
    false_start_rate: number;
  };
  vision_metrics: VisionMetricsInput;
  quality_report: SignalQualityReport;
  rule_evaluations: RuleEvaluationItem[];
  decision_rationale: string[];
  supervisor_decision: string | null;
  supervisor_actor: string | null;
  supervisor_notes: string | null;
  supervisor_decided_at: string | null;
  audit_hash: string;
}

export interface BaselineRecord {
  id: number;
  employee_id: string;
  baseline_version: number;
  status: BaselineStatus;
  protocol_id: string;
  created_at: string;
  valid_session_count: number;
  distinct_days: number;
  quality_threshold_met: boolean;
  metrics: {
    median_rt_ms: { value: number; mad: number; iqr?: number; p05: number; p95: number };
    lapse_rate: { value: number; ci95: [number, number] };
    false_start_rate: { value: number; ci95: [number, number] };
    perclos: { value: number; mad: number; usable_sessions: number };
  };
  context: Record<string, string>;
  governance: Record<string, string>;
}

export interface RuleRecord {
  rule_id: string;
  rule_version: string;
  rule_class: string;
  name: string;
  description: string;
  input_signal: string;
  condition_expr: string;
  threshold_value: number | null;
  threshold_unit: string | null;
  baseline_required: boolean;
  action: string;
  severity: string;
  owner: string;
  effective_date: string;
  enabled: boolean;
}

export interface AuditEntry {
  id: number;
  created_at: string;
  event_type: string;
  actor: string;
  employee_id: string | null;
  assessment_id: string | null;
  summary: string;
  details: Record<string, unknown>;
  audit_hash: string;
}

export interface AnalyticsSummary {
  total_operational_assessments: number;
  valid_high_confidence_rate: number;
  reassessment_rate: number;
  pending_human_review: number;
  supervisor_override_cleared: number;
  median_fleet_rt_ms: number;
  state_distribution: Record<string, number>;
  confidence_distribution: Record<string, number>;
  baseline_lifecycle_distribution: Record<string, number>;
  open_hazards: number;
  hazards: Array<{
    hazard_id: string;
    created_at: string;
    employee_id: string | null;
    station_id: string;
    category: string;
    severity: string;
    description: string;
    status: string;
    reported_by: string;
  }>;
}
