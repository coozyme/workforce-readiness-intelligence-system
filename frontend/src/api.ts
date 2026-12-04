import type {
  AnalyticsSummary,
  AssessmentResult,
  AuditEntry,
  BaselineRecord,
  BaselineStatus,
  ContextInput,
  Employee,
  RuleRecord,
  TrialRecord,
  VisionMetricsInput,
} from './types';

const API_BASE = import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000/api';

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { 'Content-Type': 'application/json', ...(init?.headers || {}) },
    ...init,
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(text || `HTTP ${res.status}`);
  }
  return res.json() as Promise<T>;
}

export const api = {
  health: () => req<{ status: string; mode: string; architecture: string }>('/health'),
  listEmployees: () => req<Employee[]>('/employees'),
  createEmployee: (payload: {
    employee_id: string;
    display_alias: string;
    job_category: string;
    risk_class: string;
    site: string;
    department: string;
    shift_pattern: string;
    consent_accepted: boolean;
  }) => req('/employees', { method: 'POST', body: JSON.stringify(payload) }),
  getEmployeeBaseline: (employeeId: string) =>
    req<{
      employee: Employee;
      current_baseline: BaselineRecord | null;
      baseline_history: BaselineRecord[];
      recent_sessions: Array<{
        assessment_id: string;
        created_at: string;
        is_practice: boolean;
        readiness_state: string;
        confidence: string;
        pvt_metrics: AssessmentResult['pvt_metrics'];
        vision_metrics: VisionMetricsInput;
      }>;
    }>(`/employees/${employeeId}/baseline`),
  transitionBaseline: (employeeId: string, target_status: BaselineStatus, actor: string, reason: string) =>
    req(`/employees/${employeeId}/baseline/transition`, {
      method: 'POST',
      body: JSON.stringify({ target_status, actor, reason }),
    }),
  submitAssessment: (payload: {
    employee_id: string;
    station_id: string;
    protocol_id: string;
    is_practice: boolean;
    is_post_incident: boolean;
    duration_target_sec: number;
    actual_duration_sec: number;
    completed: boolean;
    browser_focus_loss_count: number;
    max_input_latency_ms: number;
    trials: TrialRecord[];
    context: ContextInput;
    vision: VisionMetricsInput;
  }) => req<AssessmentResult>('/assessments/submit', { method: 'POST', body: JSON.stringify(payload) }),
  listAssessments: (limit = 50) => req<AssessmentResult[]>(`/assessments?limit=${limit}`),
  recordSupervisorDecision: (
    assessmentId: string,
    payload: { actor: string; decision: string; reason_code: string; notes: string },
  ) =>
    req<AssessmentResult>(`/assessments/${assessmentId}/supervisor-decision`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  listRules: () => req<RuleRecord[]>('/rules'),
  updateRule: (ruleId: string, payload: { enabled?: boolean; threshold_value?: number; updated_by: string }) =>
    req<RuleRecord>(`/rules/${ruleId}`, { method: 'PATCH', body: JSON.stringify(payload) }),
  getAnalytics: () => req<AnalyticsSummary>('/analytics'),
  listAuditLogs: (limit = 80) => req<AuditEntry[]>(`/audit-logs?limit=${limit}`),
  createHazard: (payload: {
    employee_id?: string;
    station_id: string;
    category: string;
    severity: string;
    description: string;
    reported_by: string;
  }) => req('/hazards', { method: 'POST', body: JSON.stringify(payload) }),
};
