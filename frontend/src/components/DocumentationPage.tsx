import React from 'react';
import {
  Activity,
  ArrowLeft,
  BookOpen,
  Camera,
  Database,
  GitBranch,
  ShieldCheck,
  Sliders,
} from 'lucide-react';

interface Props {
  onBackToKiosk: () => void;
}

export const DocumentationPage: React.FC<Props> = ({ onBackToKiosk }) => {
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      <div className="card" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 12 }}>
        <div>
          <h1 className="card-title" style={{ margin: 0, fontSize: 20 }}>
            <BookOpen size={20} color="#0f4c81" /> WRIS — System Documentation &amp; Architecture Guide
          </h1>
          <div style={{ fontSize: 13, color: 'var(--text-muted)', marginTop: 4 }}>
            Workforce Readiness Intelligence System · Architecture D (On-Premise, Offline-Capable Decision Support)
          </div>
        </div>
        <button type="button" className="btn btn-secondary" onClick={onBackToKiosk}>
          <ArrowLeft size={15} /> Back to Employee Kiosk
        </button>
      </div>

      <div className="notice-box">
        <strong>Core Governance Principle:</strong> WRIS is a <strong>readiness decision-support system</strong>, not a
        medical diagnostic tool or alcohol/drug intoxication detector. It identifies potential vigilance or drowsiness
        concerns, triggers controlled reassessment or human review, and preserves final operational authority with a
        trained supervisor.
      </div>

      <div className="grid-2">
        <div className="card">
          <h2 className="card-title">
            <Activity size={18} color="#0f4c81" /> 1. Assessment Workflow (Steps 1–5)
          </h2>
          <ol style={{ margin: 0, paddingLeft: 18, fontSize: 13, lineHeight: 1.7 }}>
            <li>
              <strong>Identity &amp; Consent:</strong> Pseudonymous employee ID selection or enrollment with explicit
              notice under <em>UU PDP No. 27/2022</em>. Supports <em>Practice</em> (excluded from baseline) and{' '}
              <em>Post-Incident</em> modes.
            </li>
            <li>
              <strong>Fatigue-Risk Context:</strong> Captures shift type, hours awake, self-reported sleep, consecutive
              shifts, break history, and task risk class. Context adjusts scrutiny (<code>LOW</code> /{' '}
              <code>ELEVATED</code> / <code>HIGH</code>), never auto-fails.
            </li>
            <li>
              <strong>Camera Quality Gate:</strong> Optional complementary vision check with persistent local webcam
              stream and 6-second natural EAR baseline calibration.
            </li>
            <li>
              <strong>PVT Cognitive Assessment:</strong> Browser-based Psychomotor Vigilance Test using{' '}
              <code>performance.now()</code> precision, randomized interstimulus intervals, browser focus-loss
              tracking, lapse detection (<code>≥500 ms</code>), and false-start detection (<code>&lt;100 ms</code>).
            </li>
            <li>
              <strong>Explainable Readiness Decision:</strong> Fuses quality-gated modalities into{' '}
              <code>READY</code>, <code>READY_WITH_LIMITATION</code>, <code>REASSESSMENT_REQUIRED</code>,{' '}
              <code>HUMAN_REVIEW</code>, or <code>ASSESSMENT_UNRELIABLE</code> (manual supervisor fallback).
            </li>
          </ol>
        </div>

        <div className="card">
          <h2 className="card-title">
            <Camera size={18} color="#0f4c81" /> 2. Computer Vision &amp; Privacy (UU PDP)
          </h2>
          <ul style={{ margin: 0, paddingLeft: 18, fontSize: 13, lineHeight: 1.7 }}>
            <li>
              <strong>CPU-First Local Processing:</strong> Uses <code>OpenCV</code> +{' '}
              <code>MediaPipe Face Landmarker</code> (478 landmarks) at ~12 FPS over local WebSocket{' '}
              <code>/ws/vision</code>.
            </li>
            <li>
              <strong>Zero Raw Video Storage:</strong> Frames are decoded in RAM, converted to numerical telemetry in a
              20-second sliding window, and immediately discarded.
            </li>
            <li>
              <strong>Quality-First Gating:</strong> Evaluates Illumination Score (<code>0.08–0.96</code> with CLAHE
              low-light boost), Face Detection Ratio (<code>≥65%</code>), Landmark Stability, and Occlusion Masking.
              Low-quality or unavailable camera feeds are gated out as <code>UNCERTAIN</code> /{' '}
              <code>UNAVAILABLE</code> without penalizing the employee.
            </li>
            <li>
              <strong>Drowsiness Indicators:</strong> 6-point Eye Aspect Ratio (EAR), PERCLOS (<code>≥80%</code>{' '}
              closure), blink rate, and 3D head-pose pitch (<code>cv2.solvePnP</code>) for microsleep nod detection.
            </li>
          </ul>
        </div>
      </div>

      <div className="grid-2">
        <div className="card">
          <h2 className="card-title">
            <GitBranch size={18} color="#0f4c81" /> 3. Individual Baseline &amp; Robust Statistics
          </h2>
          <p style={{ fontSize: 13, marginTop: 0 }}>
            Reaction-time data are right-skewed, so WRIS uses non-parametric statistics instead of naive means:
            <strong> Median RT</strong>, <strong>MAD</strong> (Median Absolute Deviation), <strong>IQR</strong>,{' '}
            <strong>P05/P95</strong>, and <strong>95% Wilson Confidence Intervals</strong> for lapse and false-start
            rates.
          </p>
          <div style={{ fontSize: 13 }}>
            <strong>Lifecycle Stages:</strong>{' '}
            <code>PRACTICE</code> (1–2 sessions) → <code>BASELINE_PENDING</code> →{' '}
            <code>BASELINE_PROVISIONAL</code> (3+ valid sessions) → <code>BASELINE_VALIDATED</code> (5+ sessions,
            2+ days) → <code>ACTIVE</code> (governance approved). Invalid, practice, or post-incident sessions never
            contaminate baselines.
          </div>
        </div>

        <div className="card">
          <h2 className="card-title">
            <Sliders size={18} color="#0f4c81" /> 4. Governed Rule Registry &amp; Safeguards
          </h2>
          <ul style={{ margin: 0, paddingLeft: 18, fontSize: 13, lineHeight: 1.7 }}>
            <li><code>U-001 / U-002</code>: Universal completion, focus-loss, and device latency gates → <code>ASSESSMENT_UNRELIABLE</code>.</li>
            <li><code>I-001 – I-004</code>: Individual baseline-relative Median RT, Lapse Rate, False Starts, and MAD variability.</li>
            <li><code>C-001</code>: Night shift + short sleep priority modifier (never auto-fails).</li>
            <li><code>V-001</code>: Quality-gated PERCLOS / head-nod trigger.</li>
            <li><code>F-001 / F-002</code>: Multimodal fusion — concordant high-risk abnormality escalates to <code>HUMAN_REVIEW</code>; single-modality conflict triggers controlled reassessment (max 2 per shift).</li>
          </ul>
        </div>
      </div>

      <div className="card">
        <h2 className="card-title">
          <Database size={18} color="#0f4c81" /> 5. Local API &amp; WebSocket Reference
        </h2>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Endpoint</th>
                <th>Method</th>
                <th>Purpose</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <td className="mono">/api/health</td>
                <td className="mono">GET</td>
                <td>Verify local on-premise API status and architecture mode.</td>
              </tr>
              <tr>
                <td className="mono">/api/employees</td>
                <td className="mono">GET / POST</td>
                <td>List or enroll pseudonymous employee profiles and consent records.</td>
              </tr>
              <tr>
                <td className="mono">/api/employees/&#123;id&#125;/baseline</td>
                <td className="mono">GET / POST transition</td>
                <td>Inspect baseline metrics/history or approve governance lifecycle transitions.</td>
              </tr>
              <tr>
                <td className="mono">/ws/vision</td>
                <td className="mono">WebSocket</td>
                <td>Stream ~12 FPS JPEG frames in RAM; returns OpenCV + MediaPipe telemetry JSON.</td>
              </tr>
              <tr>
                <td className="mono">/api/assessments/submit</td>
                <td className="mono">POST</td>
                <td>Submit PVT trials, context, and derived vision metrics for fusion &amp; decision.</td>
              </tr>
              <tr>
                <td className="mono">/api/assessments/&#123;id&#125;/supervisor-decision</td>
                <td className="mono">POST</td>
                <td>Record human-authority decision, reason code, and hash-chained audit entry.</td>
              </tr>
              <tr>
                <td className="mono">/api/rules</td>
                <td className="mono">GET / PATCH</td>
                <td>Inspect or update governed thresholds and rule enablement with version bump.</td>
              </tr>
              <tr>
                <td className="mono">/api/analytics &amp; /api/audit-logs</td>
                <td className="mono">GET</td>
                <td>Fleet readiness KPIs, FRMS hazard log, and immutable audit trail.</td>
              </tr>
            </tbody>
          </table>
        </div>
        <div style={{ marginTop: 12, fontSize: 12, color: 'var(--text-muted)', display: 'flex', alignItems: 'center', gap: 6 }}>
          <ShieldCheck size={14} /> All readiness records, rule versions, and supervisor overrides are stored locally in SQLite with SHA-256 audit chaining.
        </div>
      </div>
    </div>
  );
};
