import React, { useEffect, useState } from 'react';
import { BarChart3, FileCheck2, GitBranch, ShieldAlert, Sliders } from 'lucide-react';
import { api } from '../api';
import type {
  AnalyticsSummary,
  AssessmentResult,
  AuditEntry,
  BaselineRecord,
  BaselineStatus,
  Employee,
  RuleRecord,
} from '../types';
import { StatusBadge } from './StatusBadge';

type SubTab = 'queue' | 'baselines' | 'rules' | 'analytics';

export const SupervisorDashboard: React.FC = () => {
  const [subTab, setSubTab] = useState<SubTab>('queue');
  const [assessments, setAssessments] = useState<AssessmentResult[]>([]);
  const [selectedAsm, setSelectedAsm] = useState<AssessmentResult | null>(null);
  const [supForm, setSupForm] = useState({
    actor: 'supervisor_budi',
    decision: 'REST_AND_RECOVER',
    reason_code: 'FATIGUE_CONFIRMED',
    notes: '',
  });

  const [employees, setEmployees] = useState<Employee[]>([]);
  const [selectedEmpId, setSelectedEmpId] = useState<string>('');
  const [baselineData, setBaselineData] = useState<{
    employee: Employee;
    current_baseline: BaselineRecord | null;
    recent_sessions: Array<{
      assessment_id: string;
      created_at: string;
      is_practice: boolean;
      readiness_state: string;
      confidence: string;
      pvt_metrics: AssessmentResult['pvt_metrics'];
    }>;
  } | null>(null);

  const [rules, setRules] = useState<RuleRecord[]>([]);
  const [analytics, setAnalytics] = useState<AnalyticsSummary | null>(null);
  const [audits, setAudits] = useState<AuditEntry[]>([]);
  const [hazardForm, setHazardForm] = useState({
    employee_id: '',
    station_id: 'STATION-01',
    category: 'Consecutive Night Shifts',
    severity: 'MEDIUM',
    description: '',
    reported_by: 'supervisor_budi',
  });

  const loadAll = async () => {
    const [asmList, empList, ruleList, ana, aud] = await Promise.all([
      api.listAssessments(50),
      api.listEmployees(),
      api.listRules(),
      api.getAnalytics(),
      api.listAuditLogs(50),
    ]);
    setAssessments(asmList);
    setEmployees(empList);
    setRules(ruleList);
    setAnalytics(ana);
    setAudits(aud);
    if (empList.length > 0 && !selectedEmpId) {
      setSelectedEmpId(empList[0].employee_id);
    }
  };

  useEffect(() => {
    loadAll();
  }, []);

  useEffect(() => {
    if (!selectedEmpId) return;
    api.getEmployeeBaseline(selectedEmpId).then(setBaselineData).catch(() => {});
  }, [selectedEmpId]);

  const submitSupervisorDecision = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedAsm) return;
    await api.recordSupervisorDecision(selectedAsm.assessment_id, supForm);
    setSelectedAsm(null);
    setSupForm({ ...supForm, notes: '' });
    await loadAll();
  };

  const handleRuleToggle = async (r: RuleRecord) => {
    await api.updateRule(r.rule_id, { enabled: !r.enabled, updated_by: 'safety_committee' });
    await loadAll();
  };

  const handleRuleThreshold = async (r: RuleRecord, val: number) => {
    if (Number.isNaN(val)) return;
    await api.updateRule(r.rule_id, { threshold_value: val, updated_by: 'safety_committee' });
    await loadAll();
  };

  const handleBaselineTransition = async (target: BaselineStatus) => {
    if (!selectedEmpId) return;
    await api.transitionBaseline(selectedEmpId, target, 'safety_committee', `Governance transition to ${target}`);
    await loadAll();
    const updated = await api.getEmployeeBaseline(selectedEmpId);
    setBaselineData(updated);
  };

  const submitHazard = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!hazardForm.description.trim()) return;
    await api.createHazard(hazardForm);
    setHazardForm({ ...hazardForm, description: '' });
    await loadAll();
  };

  return (
    <div>
      <div style={{ display: 'flex', gap: 8, marginBottom: 16, flexWrap: 'wrap' }}>
        <button type="button" className={`btn ${subTab === 'queue' ? 'btn-primary' : 'btn-secondary'}`} onClick={() => setSubTab('queue')}>
          <ShieldAlert size={15} /> Supervisor Review Queue ({assessments.filter((a) => a.readiness_state === 'HUMAN_REVIEW' || a.readiness_state === 'ASSESSMENT_UNRELIABLE').length})
        </button>
        <button type="button" className={`btn ${subTab === 'baselines' ? 'btn-primary' : 'btn-secondary'}`} onClick={() => setSubTab('baselines')}>
          <GitBranch size={15} /> Baselines &amp; Lifecycle
        </button>
        <button type="button" className={`btn ${subTab === 'rules' ? 'btn-primary' : 'btn-secondary'}`} onClick={() => setSubTab('rules')}>
          <Sliders size={15} /> Governed Rule Registry
        </button>
        <button type="button" className={`btn ${subTab === 'analytics' ? 'btn-primary' : 'btn-secondary'}`} onClick={() => setSubTab('analytics')}>
          <BarChart3 size={15} /> Analytics, FRMS &amp; Audit Log
        </button>
      </div>

      {subTab === 'queue' && (
        <div className="grid-2" style={{ gridTemplateColumns: selectedAsm ? '1.3fr 1fr' : '1fr' }}>
          <div className="card">
            <h2 className="card-title">Assessment Queue &amp; Operational Decisions</h2>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Assessment</th>
                    <th>Employee</th>
                    <th>PVT / Vision</th>
                    <th>State</th>
                    <th>Action</th>
                  </tr>
                </thead>
                <tbody>
                  {assessments.map((a) => (
                    <tr key={a.assessment_id}>
                      <td>
                        <div className="mono" style={{ fontWeight: 600 }}>{a.assessment_id}</div>
                        <div style={{ fontSize: 11, color: 'var(--text-muted)' }}>{a.created_at.replace('T', ' ').slice(0, 19)}</div>
                      </td>
                      <td>
                        <div className="mono">{a.employee_id}</div>
                        <div style={{ fontSize: 11, color: 'var(--text-muted)' }}>Context: {a.context_risk}</div>
                      </td>
                      <td className="mono" style={{ fontSize: 12 }}>
                        {a.pvt_metrics.median_rt_ms} ms ({(a.pvt_metrics.lapse_rate * 100).toFixed(0)}% lapse)
                        <div style={{ color: 'var(--text-muted)' }}>Vision: {a.vision_status}</div>
                      </td>
                      <td>
                        <StatusBadge value={a.readiness_state} />
                        {a.supervisor_decision && (
                          <div style={{ fontSize: 11, marginTop: 4, color: 'var(--emerald)' }}>
                            {a.supervisor_decision}
                          </div>
                        )}
                      </td>
                      <td>
                        <button type="button" className="btn btn-secondary" style={{ padding: '5px 10px', fontSize: 12 }} onClick={() => setSelectedAsm(a)}>
                          Inspect / Decide
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          {selectedAsm && (
            <div className="card">
              <h2 className="card-title">
                <FileCheck2 size={17} /> Supervisor Decision: {selectedAsm.assessment_id}
              </h2>
              <div style={{ fontSize: 13, marginBottom: 12 }}>
                <div><strong>Employee:</strong> <span className="mono">{selectedAsm.employee_id}</span></div>
                <div><strong>State:</strong> <StatusBadge value={selectedAsm.readiness_state} /> · Confidence: <StatusBadge value={selectedAsm.confidence} /></div>
                <div style={{ marginTop: 6, color: 'var(--text-muted)' }}>{selectedAsm.context_explanation}</div>
              </div>

              <div style={{ background: 'var(--surface-alt)', padding: 10, borderRadius: 6, marginBottom: 14, fontSize: 12 }}>
                <strong>Rationale:</strong>
                <ul style={{ margin: '4px 0 0 0', paddingLeft: 16 }}>
                  {selectedAsm.decision_rationale.map((r, i) => (
                    <li key={i}>{r}</li>
                  ))}
                </ul>
              </div>

              <form onSubmit={submitSupervisorDecision} style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                <div>
                  <label className="field-label">Supervisor Actor</label>
                  <input className="input" required value={supForm.actor} onChange={(e) => setSupForm({ ...supForm, actor: e.target.value })} />
                </div>
                <div>
                  <label className="field-label">Human Decision (Required Authority)</label>
                  <select className="select" value={supForm.decision} onChange={(e) => setSupForm({ ...supForm, decision: e.target.value })}>
                    <option value="CLEARED_FOR_DUTY">CLEARED_FOR_DUTY (Override / Confirmed Ready)</option>
                    <option value="MANUAL_FALLBACK_READY">MANUAL_FALLBACK_READY (Tech Unavailable Fallback)</option>
                    <option value="REASSIGN_LOW_RISK">REASSIGN_LOW_RISK (Non-Safety-Critical Task)</option>
                    <option value="REST_AND_RECOVER">REST_AND_RECOVER (Stand-Down / Rest Break)</option>
                    <option value="OCCUPATIONAL_HEALTH_REFERRAL">OCCUPATIONAL_HEALTH_REFERRAL</option>
                  </select>
                </div>
                <div>
                  <label className="field-label">Reason Code</label>
                  <input className="input" required value={supForm.reason_code} onChange={(e) => setSupForm({ ...supForm, reason_code: e.target.value })} />
                </div>
                <div>
                  <label className="field-label">Supervisor Notes</label>
                  <textarea className="textarea" rows={2} value={supForm.notes} onChange={(e) => setSupForm({ ...supForm, notes: e.target.value })} placeholder="Documented observation or mitigation..." />
                </div>
                <div style={{ display: 'flex', gap: 8, justifyContent: 'flex-end' }}>
                  <button type="button" className="btn btn-secondary" onClick={() => setSelectedAsm(null)}>Close</button>
                  <button type="submit" className="btn btn-primary">Record Audited Decision</button>
                </div>
              </form>
            </div>
          )}
        </div>
      )}

      {subTab === 'baselines' && (
        <div className="card">
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 12, marginBottom: 16 }}>
            <h2 className="card-title" style={{ margin: 0 }}>Individual Baseline Lifecycle &amp; Robust Statistics</h2>
            <select className="select" style={{ width: 320 }} value={selectedEmpId} onChange={(e) => setSelectedEmpId(e.target.value)}>
              {employees.map((e) => (
                <option key={e.employee_id} value={e.employee_id}>
                  {e.employee_id} — {e.display_alias} ({e.baseline_status})
                </option>
              ))}
            </select>
          </div>

          {baselineData && (
            <div>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10, padding: 14, background: 'var(--surface-alt)', borderRadius: 8, border: '1px solid var(--border)', marginBottom: 16 }}>
                <div>
                  <strong>{baselineData.employee.display_alias}</strong> · Lifecycle Status:{' '}
                  <StatusBadge value={baselineData.employee.baseline_status} />
                  <div style={{ fontSize: 12, color: 'var(--text-muted)', marginTop: 4 }}>
                    Practice sessions: {baselineData.employee.practice_sessions_completed} ·{' '}
                    {baselineData.current_baseline
                      ? `Baseline v${baselineData.current_baseline.baseline_version} (${baselineData.current_baseline.valid_session_count} valid sessions across ${baselineData.current_baseline.distinct_days} days)`
                      : 'No operational baseline established yet'}
                  </div>
                </div>
                <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                  <button type="button" className="btn btn-primary" onClick={() => handleBaselineTransition('ACTIVE')}>
                    Approve ACTIVE
                  </button>
                  <button type="button" className="btn btn-secondary" onClick={() => handleBaselineTransition('RECALIBRATION_REQUIRED')}>
                    Trigger Recalibration
                  </button>
                  <button type="button" className="btn btn-secondary" onClick={() => handleBaselineTransition('SUSPENDED')}>
                    Suspend
                  </button>
                </div>
              </div>

              {baselineData.current_baseline && (
                <div className="grid-4" style={{ marginBottom: 16 }}>
                  <div className="card" style={{ padding: 14 }}>
                    <div className="kpi-value">{baselineData.current_baseline.metrics.median_rt_ms.value} ms</div>
                    <div className="kpi-label">
                      Median RT ± MAD {baselineData.current_baseline.metrics.median_rt_ms.mad} ms (P05–P95: {baselineData.current_baseline.metrics.median_rt_ms.p05}–{baselineData.current_baseline.metrics.median_rt_ms.p95})
                    </div>
                  </div>
                  <div className="card" style={{ padding: 14 }}>
                    <div className="kpi-value">{(baselineData.current_baseline.metrics.lapse_rate.value * 100).toFixed(1)}%</div>
                    <div className="kpi-label">
                      Lapse Rate (95% CI: {(baselineData.current_baseline.metrics.lapse_rate.ci95[0] * 100).toFixed(1)}–{(baselineData.current_baseline.metrics.lapse_rate.ci95[1] * 100).toFixed(1)}%)
                    </div>
                  </div>
                  <div className="card" style={{ padding: 14 }}>
                    <div className="kpi-value">{(baselineData.current_baseline.metrics.false_start_rate.value * 100).toFixed(1)}%</div>
                    <div className="kpi-label">False-Start Rate</div>
                  </div>
                  <div className="card" style={{ padding: 14 }}>
                    <div className="kpi-value">{(baselineData.current_baseline.metrics.perclos.value * 100).toFixed(1)}%</div>
                    <div className="kpi-label">
                      PERCLOS Baseline (MAD ±{(baselineData.current_baseline.metrics.perclos.mad * 100).toFixed(1)}%)
                    </div>
                  </div>
                </div>
              )}

              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Session ID</th>
                      <th>Timestamp</th>
                      <th>Type</th>
                      <th>Median RT</th>
                      <th>MAD</th>
                      <th>Lapse Rate</th>
                      <th>State</th>
                    </tr>
                  </thead>
                  <tbody>
                    {baselineData.recent_sessions.map((s) => (
                      <tr key={s.assessment_id}>
                        <td className="mono">{s.assessment_id}</td>
                        <td className="mono">{s.created_at.slice(0, 19).replace('T', ' ')}</td>
                        <td>{s.is_practice ? <StatusBadge value="PRACTICE" /> : 'Operational'}</td>
                        <td className="mono">{s.pvt_metrics.median_rt_ms} ms</td>
                        <td className="mono">{s.pvt_metrics.mad_rt_ms} ms</td>
                        <td className="mono">{(s.pvt_metrics.lapse_rate * 100).toFixed(1)}%</td>
                        <td><StatusBadge value={s.readiness_state} /></td>
                      </tr>
                    ))}
                    {baselineData.recent_sessions.length === 0 && (
                      <tr><td colSpan={7} style={{ color: 'var(--text-muted)' }}>No sessions recorded yet for this employee.</td></tr>
                    )}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      )}

      {subTab === 'rules' && (
        <div className="card">
          <h2 className="card-title">Versioned &amp; Governed Rule Registry</h2>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Rule ID</th>
                  <th>Version</th>
                  <th>Class</th>
                  <th>Name &amp; Condition</th>
                  <th>Threshold</th>
                  <th>Action</th>
                  <th>Enabled</th>
                </tr>
              </thead>
              <tbody>
                {rules.map((r) => (
                  <tr key={r.rule_id}>
                    <td className="mono" style={{ fontWeight: 700 }}>{r.rule_id}</td>
                    <td className="mono">{r.rule_version}</td>
                    <td>{r.rule_class}</td>
                    <td>
                      <div style={{ fontWeight: 600 }}>{r.name}</div>
                      <div style={{ fontSize: 12, color: 'var(--text-muted)' }}>{r.description}</div>
                    </td>
                    <td>
                      {r.threshold_value !== null ? (
                        <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                          <input
                            type="number"
                            step="0.01"
                            className="input mono"
                            style={{ width: 84, padding: '4px 6px' }}
                            defaultValue={r.threshold_value}
                            onBlur={(e) => handleRuleThreshold(r, Number(e.target.value))}
                          />
                          <span style={{ fontSize: 11, color: 'var(--text-muted)' }}>{r.threshold_unit}</span>
                        </div>
                      ) : '—'}
                    </td>
                    <td className="mono" style={{ fontSize: 12 }}>{r.action}</td>
                    <td>
                      <button
                        type="button"
                        className={`btn ${r.enabled ? 'btn-primary' : 'btn-secondary'}`}
                        style={{ padding: '4px 10px', fontSize: 12 }}
                        onClick={() => handleRuleToggle(r)}
                      >
                        {r.enabled ? 'Enabled' : 'Disabled'}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {subTab === 'analytics' && analytics && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          <div className="grid-4">
            <div className="card">
              <div className="kpi-value">{analytics.total_operational_assessments}</div>
              <div className="kpi-label">Operational Assessments</div>
            </div>
            <div className="card">
              <div className="kpi-value">{(analytics.valid_high_confidence_rate * 100).toFixed(0)}%</div>
              <div className="kpi-label">Valid High-Confidence Rate</div>
            </div>
            <div className="card">
              <div className="kpi-value">{(analytics.reassessment_rate * 100).toFixed(0)}%</div>
              <div className="kpi-label">Reassessment Trigger Rate</div>
            </div>
            <div className="card">
              <div className="kpi-value">{analytics.median_fleet_rt_ms} ms</div>
              <div className="kpi-label">Fleet Median PVT RT</div>
            </div>
          </div>

          <div className="grid-2">
            <div className="card">
              <h2 className="card-title">FRMS Fatigue Hazard &amp; Near-Miss Log</h2>
              <form onSubmit={submitHazard} style={{ display: 'flex', flexDirection: 'column', gap: 8, marginBottom: 14 }}>
                <div className="grid-2">
                  <input className="input" placeholder="Category (e.g. Extended Duty)" value={hazardForm.category} onChange={(e) => setHazardForm({ ...hazardForm, category: e.target.value })} />
                  <select className="select" value={hazardForm.severity} onChange={(e) => setHazardForm({ ...hazardForm, severity: e.target.value })}>
                    <option value="LOW">LOW</option>
                    <option value="MEDIUM">MEDIUM</option>
                    <option value="HIGH">HIGH</option>
                    <option value="CRITICAL">CRITICAL</option>
                  </select>
                </div>
                <textarea className="textarea" rows={2} placeholder="Describe fatigue hazard or corrective action..." value={hazardForm.description} onChange={(e) => setHazardForm({ ...hazardForm, description: e.target.value })} />
                <button type="submit" className="btn btn-primary" style={{ alignSelf: 'flex-end' }}>Log FRMS Hazard</button>
              </form>
              <div className="table-wrap">
                <table>
                  <thead><tr><th>ID</th><th>Severity</th><th>Category</th><th>Description</th></tr></thead>
                  <tbody>
                    {analytics.hazards.map((h) => (
                      <tr key={h.hazard_id}>
                        <td className="mono">{h.hazard_id}</td>
                        <td><StatusBadge value={h.severity} /></td>
                        <td>{h.category}</td>
                        <td>{h.description}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            <div className="card">
              <h2 className="card-title">Immutable Hash-Chained Audit Log</h2>
              <div className="table-wrap" style={{ maxHeight: 380, overflowY: 'auto' }}>
                <table>
                  <thead><tr><th>Time</th><th>Event</th><th>Actor</th><th>Hash</th></tr></thead>
                  <tbody>
                    {audits.map((a) => (
                      <tr key={a.id}>
                        <td className="mono" style={{ fontSize: 11 }}>{a.created_at.slice(11, 19)}</td>
                        <td>
                          <div style={{ fontWeight: 600, fontSize: 12 }}>{a.event_type}</div>
                          <div style={{ fontSize: 12, color: 'var(--text-muted)' }}>{a.summary}</div>
                        </td>
                        <td className="mono" style={{ fontSize: 11 }}>{a.actor}</td>
                        <td className="mono" style={{ fontSize: 11 }}>{a.audit_hash}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
