import React, { useEffect, useState } from 'react';
import { CheckCircle2, ClipboardList, Shield, UserCheck, UserPlus, AlertTriangle } from 'lucide-react';
import { api } from '../api';
import { usePersistentVision } from '../hooks/usePersistentVision';
import type {
  AssessmentResult,
  ContextInput,
  Employee,
  RiskClass,
  TrialRecord,
} from '../types';
import { CameraQualityGate } from './CameraQualityGate';
import { PvtRunner } from './PvtRunner';
import { StatusBadge } from './StatusBadge';

export const KioskWorkflow: React.FC = () => {
  const [employees, setEmployees] = useState<Employee[]>([]);
  const [selectedEmpId, setSelectedEmpId] = useState<string>('');
  const [step, setStep] = useState<1 | 2 | 3 | 4 | 5>(1);
  const [isPractice, setIsPractice] = useState(false);
  const [isPostIncident, setIsPostIncident] = useState(false);
  const [consentChecked, setConsentChecked] = useState(true);
  const [showEnroll, setShowEnroll] = useState(false);
  const [newEmp, setNewEmp] = useState({
    employee_id: 'EMP-00601',
    display_alias: 'Operator F (Excavator)',
    job_category: 'excavator_operator',
    risk_class: 'HIGH' as RiskClass,
    site: 'Site Alpha - Jakarta',
    department: 'Earthworks',
    shift_pattern: 'ROTATING_3_SHIFT',
  });

  const [context, setContext] = useState<ContextInput>({
    shift_type: 'DAY',
    hours_awake: 3.0,
    sleep_hours_last_24h: 7.5,
    sleep_quality: 4,
    consecutive_shifts: 2,
    hours_since_last_break: 0.5,
    extended_duty: false,
    task_risk_class: 'HIGH',
  });

  const {
    vision,
    stream,
    cameraActive,
    cameraError,
    wsConnected,
    startLiveCamera,
    stopCamera,
    applyPreset,
  } = usePersistentVision();

  const [submitting, setSubmitting] = useState(false);
  const [result, setResult] = useState<AssessmentResult | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadEmployees = async () => {
    try {
      const list = await api.listEmployees();
      setEmployees(list);
      if (list.length > 0 && !selectedEmpId) {
        setSelectedEmpId(list[0].employee_id);
        setContext((c) => ({ ...c, task_risk_class: list[0].risk_class }));
      }
    } catch (e) {
      setError((e as Error).message);
    }
  };

  useEffect(() => {
    loadEmployees();
  }, []);

  const selectedEmp = employees.find((e) => e.employee_id === selectedEmpId);

  const handleEnroll = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      await api.createEmployee({ ...newEmp, consent_accepted: true });
      await loadEmployees();
      setSelectedEmpId(newEmp.employee_id);
      setShowEnroll(false);
    } catch (err) {
      setError((err as Error).message);
    }
  };

  const handlePvtComplete = async (pvtData: {
    protocol_id: string;
    duration_target_sec: number;
    actual_duration_sec: number;
    completed: boolean;
    browser_focus_loss_count: number;
    max_input_latency_ms: number;
    trials: TrialRecord[];
  }) => {
    setSubmitting(true);
    setError(null);
    // Snapshot latest derived vision metrics, then stop camera stream on Step 5 entry
    const visionSnapshot = { ...vision };
    stopCamera();
    try {
      const res = await api.submitAssessment({
        employee_id: selectedEmpId,
        station_id: 'STATION-01',
        ...pvtData,
        is_practice: isPractice,
        is_post_incident: isPostIncident,
        context,
        vision: visionSnapshot,
      });
      setResult(res);
      setStep(5);
      loadEmployees();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setSubmitting(false);
    }
  };

  const resetKiosk = () => {
    stopCamera();
    setResult(null);
    setStep(1);
    setIsPractice(false);
    setIsPostIncident(false);
  };

  return (
    <div>
      <div className="stepper">
        {[
          { n: 1, label: '1. Identity & Consent' },
          { n: 2, label: '2. Fatigue Context' },
          { n: 3, label: '3. Camera Quality Gate' },
          { n: 4, label: '4. PVT Assessment' },
          { n: 5, label: '5. Readiness Decision' },
        ].map((s) => (
          <div key={s.n} className={`step-pill ${step === s.n ? 'active' : step > s.n ? 'done' : ''}`}>
            {s.label}
          </div>
        ))}
      </div>

      {error && (
        <div className="warning-box" style={{ marginBottom: 16 }}>
          <AlertTriangle size={15} style={{ verticalAlign: 'middle', marginRight: 6 }} />
          {error}
        </div>
      )}

      {step === 1 && (
        <div className="card">
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 12 }}>
            <h2 className="card-title" style={{ margin: 0 }}>
              <UserCheck size={18} /> Step 1: Station Identification & Privacy Notice
            </h2>
            <button type="button" className="btn btn-secondary" onClick={() => setShowEnroll(!showEnroll)}>
              <UserPlus size={15} /> {showEnroll ? 'Cancel Enrollment' : 'Enroll New Employee'}
            </button>
          </div>

          {showEnroll ? (
            <form onSubmit={handleEnroll} className="grid-3" style={{ marginBottom: 16, padding: 16, background: 'var(--surface-alt)', borderRadius: 8, border: '1px solid var(--border)' }}>
              <div>
                <label className="field-label">Pseudonymous Employee ID</label>
                <input className="input" required value={newEmp.employee_id} onChange={(e) => setNewEmp({ ...newEmp, employee_id: e.target.value })} />
              </div>
              <div>
                <label className="field-label">Display Alias / Role</label>
                <input className="input" required value={newEmp.display_alias} onChange={(e) => setNewEmp({ ...newEmp, display_alias: e.target.value })} />
              </div>
              <div>
                <label className="field-label">Job Category</label>
                <input className="input" required value={newEmp.job_category} onChange={(e) => setNewEmp({ ...newEmp, job_category: e.target.value })} />
              </div>
              <div>
                <label className="field-label">Job Risk Class</label>
                <select className="select" value={newEmp.risk_class} onChange={(e) => setNewEmp({ ...newEmp, risk_class: e.target.value as RiskClass })}>
                  <option value="LOW">LOW</option>
                  <option value="MEDIUM">MEDIUM</option>
                  <option value="HIGH">HIGH</option>
                  <option value="SAFETY_CRITICAL">SAFETY_CRITICAL</option>
                </select>
              </div>
              <div>
                <label className="field-label">Site</label>
                <input className="input" value={newEmp.site} onChange={(e) => setNewEmp({ ...newEmp, site: e.target.value })} />
              </div>
              <div style={{ display: 'flex', alignItems: 'flex-end' }}>
                <button type="submit" className="btn btn-primary" style={{ width: '100%' }}>
                  Create & Enroll (Practice Stage)
                </button>
              </div>
            </form>
          ) : null}

          <div className="grid-2">
            <div>
              <label className="field-label">Select Enrolled Employee (Pseudonymous ID)</label>
              <select
                className="select"
                value={selectedEmpId}
                onChange={(e) => {
                  const id = e.target.value;
                  setSelectedEmpId(id);
                  const emp = employees.find((x) => x.employee_id === id);
                  if (emp) setContext((c) => ({ ...c, task_risk_class: emp.risk_class }));
                }}
              >
                {employees.map((e) => (
                  <option key={e.employee_id} value={e.employee_id}>
                    {e.employee_id} — {e.display_alias} ({e.baseline_status})
                  </option>
                ))}
              </select>

              {selectedEmp && (
                <div style={{ marginTop: 12, padding: 12, background: 'var(--surface-alt)', borderRadius: 8, border: '1px solid var(--border)', fontSize: 13 }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 6 }}>
                    <strong>{selectedEmp.display_alias}</strong>
                    <StatusBadge value={selectedEmp.baseline_status} />
                  </div>
                  <div style={{ color: 'var(--text-muted)' }}>
                    Site: {selectedEmp.site} · Dept: {selectedEmp.department}
                  </div>
                  <div style={{ color: 'var(--text-muted)', marginTop: 4 }}>
                    Risk Class: <StatusBadge value={selectedEmp.risk_class} /> · Practice Sessions: {selectedEmp.practice_sessions_completed}
                  </div>
                </div>
              )}

              <div style={{ marginTop: 14, display: 'flex', gap: 16 }}>
                <label style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 13, cursor: 'pointer' }}>
                  <input type="checkbox" checked={isPractice} onChange={(e) => setIsPractice(e.target.checked)} />
                  Practice / Familiarization Session (excluded from baseline)
                </label>
                <label style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 13, cursor: 'pointer' }}>
                  <input type="checkbox" checked={isPostIncident} onChange={(e) => setIsPostIncident(e.target.checked)} />
                  Post-Incident Assessment
                </label>
              </div>
            </div>

            <div className="notice-box">
              <div style={{ display: 'flex', alignItems: 'center', gap: 6, fontWeight: 700, marginBottom: 6 }}>
                <Shield size={16} /> Employee Notice & Consent (UU PDP No. 27/2022)
              </div>
              <p style={{ margin: '0 0 8px 0' }}>
                This assessment supports workplace fatigue-risk management. It does <strong>not</strong> diagnose medical
                conditions, sleep disorders, or alcohol/drug intoxication, and does not automatically issue employment
                penalties.
              </p>
              <p style={{ margin: '0 0 10px 0' }}>
                Only derived cognitive &amp; quality-gated behavioral indicators are retained locally on-premise.
              </p>
              <label style={{ display: 'flex', alignItems: 'center', gap: 8, fontWeight: 600, cursor: 'pointer' }}>
                <input type="checkbox" checked={consentChecked} onChange={(e) => setConsentChecked(e.target.checked)} />
                I acknowledge the assessment notice and consent to proceed.
              </label>
            </div>
          </div>

          <div style={{ display: 'flex', justifyContent: 'flex-end', marginTop: 18 }}>
            <button
              type="button"
              className="btn btn-primary"
              disabled={!selectedEmpId || !consentChecked}
              onClick={() => setStep(2)}
            >
              Continue to Context Capture
            </button>
          </div>
        </div>
      )}

      {step === 2 && (
        <div className="card">
          <h2 className="card-title">
            <ClipboardList size={18} /> Step 2: Shift &amp; Fatigue-Risk Context Capture
          </h2>
          <div className="notice-box" style={{ marginBottom: 16 }}>
            Context variables adjust <strong>risk-prioritization and scrutiny</strong>, never automatic unfitness.
          </div>

          <div className="grid-4">
            <div>
              <label className="field-label">Shift Type</label>
              <select className="select" value={context.shift_type} onChange={(e) => setContext({ ...context, shift_type: e.target.value as ContextInput['shift_type'] })}>
                <option value="DAY">DAY</option>
                <option value="SWING">SWING</option>
                <option value="NIGHT">NIGHT</option>
              </select>
            </div>
            <div>
              <label className="field-label">Hours Since Waking</label>
              <input type="number" step="0.5" min="0" max="48" className="input" value={context.hours_awake} onChange={(e) => setContext({ ...context, hours_awake: Number(e.target.value) })} />
            </div>
            <div>
              <label className="field-label">Sleep Hours (Last 24h)</label>
              <input type="number" step="0.5" min="0" max="24" className="input" value={context.sleep_hours_last_24h} onChange={(e) => setContext({ ...context, sleep_hours_last_24h: Number(e.target.value) })} />
            </div>
            <div>
              <label className="field-label">Self-Reported Sleep Quality (1–5)</label>
              <input type="number" min="1" max="5" className="input" value={context.sleep_quality} onChange={(e) => setContext({ ...context, sleep_quality: Number(e.target.value) })} />
            </div>
            <div>
              <label className="field-label">Consecutive Shifts Worked</label>
              <input type="number" min="0" max="30" className="input" value={context.consecutive_shifts} onChange={(e) => setContext({ ...context, consecutive_shifts: Number(e.target.value) })} />
            </div>
            <div>
              <label className="field-label">Hours Since Last Break</label>
              <input type="number" step="0.5" min="0" max="24" className="input" value={context.hours_since_last_break} onChange={(e) => setContext({ ...context, hours_since_last_break: Number(e.target.value) })} />
            </div>
            <div>
              <label className="field-label">Task Risk Class</label>
              <select className="select" value={context.task_risk_class} onChange={(e) => setContext({ ...context, task_risk_class: e.target.value as RiskClass })}>
                <option value="LOW">LOW</option>
                <option value="MEDIUM">MEDIUM</option>
                <option value="HIGH">HIGH</option>
                <option value="SAFETY_CRITICAL">SAFETY_CRITICAL</option>
              </select>
            </div>
            <div style={{ display: 'flex', alignItems: 'center', paddingTop: 20 }}>
              <label style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: 13, cursor: 'pointer' }}>
                <input type="checkbox" checked={context.extended_duty} onChange={(e) => setContext({ ...context, extended_duty: e.target.checked })} />
                Extended Duty (&gt;10h shift)
              </label>
            </div>
          </div>

          <div style={{ display: 'flex', justifyContent: 'space-between', marginTop: 20 }}>
            <button type="button" className="btn btn-secondary" onClick={() => setStep(1)}>
              Back
            </button>
            <button type="button" className="btn btn-primary" onClick={() => setStep(3)}>
              Continue to Camera Quality Gate
            </button>
          </div>
        </div>
      )}

      {step === 3 && (
        <CameraQualityGate
          value={vision}
          stream={stream}
          cameraActive={cameraActive}
          cameraError={cameraError}
          wsConnected={wsConnected}
          onStartCamera={startLiveCamera}
          onStopCamera={stopCamera}
          onApplyPreset={applyPreset}
          onBack={() => setStep(2)}
          onNext={() => setStep(4)}
        />
      )}

      {step === 4 && (
        <div>
          {submitting && (
            <div className="notice-box" style={{ marginBottom: 12 }}>
              Evaluating signal quality, baseline deviation, and governed fusion rules...
            </div>
          )}
          <PvtRunner
            isPractice={isPractice}
            vision={vision}
            cameraActive={cameraActive}
            onBack={() => setStep(3)}
            onComplete={handlePvtComplete}
          />
        </div>
      )}

      {step === 5 && result && (
        <div className="card">
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', flexWrap: 'wrap', gap: 12, marginBottom: 16 }}>
            <div>
              <div style={{ fontSize: 12, color: 'var(--text-muted)', marginBottom: 4 }} className="mono">
                {result.assessment_id} · {result.employee_id} · Audit #{result.audit_hash}
              </div>
              <h2 className="card-title" style={{ margin: 0, fontSize: 20 }}>
                <CheckCircle2 size={20} /> Readiness Decision: <StatusBadge value={result.readiness_state} />
              </h2>
            </div>
            <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
              <span style={{ fontSize: 12, color: 'var(--text-muted)' }}>Confidence:</span>
              <StatusBadge value={result.confidence} />
              <button type="button" className="btn btn-primary" onClick={resetKiosk}>
                New Assessment
              </button>
            </div>
          </div>

          <div className="grid-4" style={{ marginBottom: 16 }}>
            <div className="card" style={{ padding: 14, background: 'var(--surface-alt)' }}>
              <div className="kpi-value">{result.pvt_metrics.median_rt_ms} ms</div>
              <div className="kpi-label">Median RT (MAD: {result.pvt_metrics.mad_rt_ms} ms)</div>
            </div>
            <div className="card" style={{ padding: 14, background: 'var(--surface-alt)' }}>
              <div className="kpi-value">{(result.pvt_metrics.lapse_rate * 100).toFixed(1)}%</div>
              <div className="kpi-label">Lapses ≥500ms ({result.pvt_metrics.lapse_count}/{result.pvt_metrics.trial_count})</div>
            </div>
            <div className="card" style={{ padding: 14, background: 'var(--surface-alt)' }}>
              <div className="kpi-value">{result.vision_status}</div>
              <div className="kpi-label">
                Vision ({result.vision_metrics.perclos !== null ? `PERCLOS ${(result.vision_metrics.perclos * 100).toFixed(0)}%` : 'Excluded'})
              </div>
            </div>
            <div className="card" style={{ padding: 14, background: 'var(--surface-alt)' }}>
              <div className="kpi-value">{result.context_risk}</div>
              <div className="kpi-label">Contextual Risk Priority</div>
            </div>
          </div>

          <div className="grid-2" style={{ marginBottom: 16 }}>
            <div style={{ padding: 14, border: '1px solid var(--border)', borderRadius: 8 }}>
              <div style={{ fontWeight: 600, fontSize: 13, marginBottom: 8 }}>Decision Rationale</div>
              <ul style={{ margin: 0, paddingLeft: 18, fontSize: 13 }}>
                {result.decision_rationale.map((r, i) => (
                  <li key={i} style={{ marginBottom: 4 }}>{r}</li>
                ))}
              </ul>
              <div style={{ marginTop: 10, fontSize: 12, color: 'var(--text-muted)' }}>
                <strong>Context Note:</strong> {result.context_explanation}
              </div>
            </div>

            <div style={{ padding: 14, border: '1px solid var(--border)', borderRadius: 8 }}>
              <div style={{ fontWeight: 600, fontSize: 13, marginBottom: 8 }}>6-Dimension Signal Quality Gate</div>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8, fontSize: 12 }}>
                <div>Cognitive: <StatusBadge value={result.quality_report.cognitive_quality} /></div>
                <div>Vision: <StatusBadge value={result.quality_report.vision_quality} /></div>
                <div>Device: <StatusBadge value={result.quality_report.device_quality} /></div>
                <div>Context: <StatusBadge value={result.quality_report.context_quality} /></div>
                <div>Historical: <StatusBadge value={result.quality_report.historical_quality} /></div>
              </div>
              {result.quality_report.notes.length > 0 && (
                <ul style={{ margin: '8px 0 0 0', paddingLeft: 16, fontSize: 12, color: 'var(--text-muted)' }}>
                  {result.quality_report.notes.map((n, i) => (
                    <li key={i}>{n}</li>
                  ))}
                </ul>
              )}
            </div>
          </div>

          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Rule ID</th>
                  <th>Class</th>
                  <th>Version</th>
                  <th>Triggered</th>
                  <th>Action</th>
                  <th>Explanation</th>
                </tr>
              </thead>
              <tbody>
                {result.rule_evaluations.map((re) => (
                  <tr key={re.rule_id}>
                    <td className="mono" style={{ fontWeight: 600 }}>{re.rule_id}</td>
                    <td>{re.rule_class}</td>
                    <td className="mono">{re.rule_version}</td>
                    <td>{re.triggered ? <StatusBadge value="ABNORMAL" /> : <StatusBadge value="NORMAL" />}</td>
                    <td className="mono">{re.action || '—'}</td>
                    <td>{re.explanation}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
};
