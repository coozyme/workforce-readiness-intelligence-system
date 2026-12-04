import React, { useEffect, useRef, useState } from 'react';
import { Camera, CameraOff, CheckCircle2, AlertTriangle, ShieldCheck, Eye } from 'lucide-react';
import type { VisionMetricsInput } from '../types';

interface Props {
  value: VisionMetricsInput;
  stream: MediaStream | null;
  cameraActive: boolean;
  cameraError: string | null;
  wsConnected: boolean;
  onStartCamera: () => void;
  onStopCamera: () => void;
  onApplyPreset: (preset: 'UNAVAILABLE' | 'NORMAL' | 'DROWSY' | 'OCCLUDED') => void;
  onNext: () => void;
  onBack: () => void;
}

export const CameraQualityGate: React.FC<Props> = ({
  value,
  stream,
  cameraActive,
  cameraError,
  wsConnected,
  onStartCamera,
  onStopCamera,
  onApplyPreset,
  onNext,
  onBack,
}) => {
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const overlayCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const [showOverlay, setShowOverlay] = useState(true);

  // Attach persistent stream to visible preview video
  useEffect(() => {
    const v = videoRef.current;
    if (!v) return;
    if (cameraActive && stream) {
      v.srcObject = stream;
      v.play().catch(() => { });
    } else {
      v.srcObject = null;
    }
  }, [cameraActive, stream]);

  // Draw lightweight MediaPipe landmark overlay (mirrored to match video)
  useEffect(() => {
    const canvas = overlayCanvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;
    ctx.clearRect(0, 0, canvas.width, canvas.height);

    if (!cameraActive || !showOverlay || !value.overlay) return;

    const w = canvas.width;
    const h = canvas.height;
    const drawPts = (pts: [number, number][], color: string) => {
      ctx.fillStyle = color;
      for (const [nx, ny] of pts) {
        const mx = (1 - nx) * w; // mirror X to match scaleX(-1) video
        const my = ny * h;
        ctx.beginPath();
        ctx.arc(mx, my, 2.5, 0, Math.PI * 2);
        ctx.fill();
      }
    };

    drawPts(value.overlay.left_eye, '#38bdf8');
    drawPts(value.overlay.right_eye, '#38bdf8');
    drawPts([value.overlay.nose], '#34d399');
  }, [cameraActive, showOverlay, value.overlay]);

  const qualityPass =
    value.available &&
    value.quality_gate !== 'UNCERTAIN' &&
    !value.occlusion_detected &&
    value.face_detected_ratio >= 0.65 &&
    value.illumination_score >= 0.08;

  const calPct = Math.round((value.calibration_progress ?? 0) * 100);

  return (
    <div className="card">
      <h2 className="card-title">
        <Camera size={18} /> Step 3: Camera Quality Gate &amp; Complementary Vision Check
      </h2>
      <div className="notice-box" style={{ marginBottom: 16 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 8, fontWeight: 600 }}>
          <ShieldCheck size={16} /> Privacy &amp; Quality-Gate Policy (UU PDP No. 27/2022)
        </div>
        <div style={{ marginTop: 4 }}>
          Powered locally by <strong>OpenCV + MediaPipe Face Landmarker</strong> (CPU-only, ~12 FPS). No raw video
          frames are saved to disk or server—only numerical telemetry in a 20s RAM sliding window. If lighting or
          occlusion fails quality checks, the camera signal is gated out as <code>UNCERTAIN</code> without penalizing the
          employee.
        </div>
      </div>

      <div className="grid-2" style={{ gridTemplateColumns: 'minmax(0, 1.75fr) minmax(300px, 1fr)', alignItems: 'start' }}>
        <div>
          <div
            style={{
              background: '#0f172a',
              borderRadius: 10,
              width: '100%',
              aspectRatio: '16 / 9',
              minHeight: 400,
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              overflow: 'hidden',
              position: 'relative',
              color: '#94a3b8',
              border: cameraActive
                ? qualityPass
                  ? '2px solid #10b981'
                  : '2px solid #f59e0b'
                : '1px solid #1e293b',
            }}
          >
            <video
              ref={videoRef}
              muted
              playsInline
              style={{
                width: '100%',
                height: '100%',
                objectFit: 'cover',
                transform: 'scaleX(-1)',
                display: cameraActive ? 'block' : 'none',
              }}
            />
            <canvas
              ref={overlayCanvasRef}
              width={640}
              height={360}
              style={{
                position: 'absolute',
                inset: 0,
                width: '100%',
                height: '100%',
                pointerEvents: 'none',
                display: cameraActive && showOverlay ? 'block' : 'none',
              }}
            />

            {cameraActive && (
              <>
                <div
                  style={{
                    position: 'absolute',
                    top: 12,
                    left: 12,
                    display: 'flex',
                    alignItems: 'center',
                    gap: 8,
                    background: 'rgba(15, 23, 42, 0.82)',
                    backdropFilter: 'blur(4px)',
                    padding: '6px 12px',
                    borderRadius: 999,
                    fontSize: 12,
                    fontWeight: 600,
                    color: qualityPass ? '#6ee7b7' : '#fcd34d',
                    border: `1px solid ${qualityPass ? 'rgba(16, 185, 129, 0.4)' : 'rgba(245, 158, 11, 0.4)'}`,
                  }}
                >
                  <span
                    style={{
                      width: 8,
                      height: 8,
                      borderRadius: '50%',
                      background: qualityPass ? '#10b981' : '#f59e0b',
                    }}
                  />
                  {wsConnected ? 'MEDIAPIPE LIVE' : 'CONNECTING...'} · {qualityPass ? 'QUALITY ADEQUATE' : 'UNCERTAIN / GATED'}
                </div>

                {!value.calibration_complete && (
                  <div
                    style={{
                      position: 'absolute',
                      bottom: 12,
                      left: 12,
                      right: 12,
                      background: 'rgba(15, 23, 42, 0.85)',
                      padding: '8px 12px',
                      borderRadius: 8,
                      fontSize: 12,
                      color: '#e2e8f0',
                    }}
                  >
                    <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 4 }}>
                      <span>Calibrating natural baseline EAR (keep eyes open &amp; look at screen)...</span>
                      <span className="mono">{calPct}%</span>
                    </div>
                    <div style={{ height: 5, background: '#334155', borderRadius: 999, overflow: 'hidden' }}>
                      <div style={{ width: `${calPct}%`, height: '100%', background: '#38bdf8', transition: 'width 0.2s' }} />
                    </div>
                  </div>
                )}

                <div
                  style={{
                    position: 'absolute',
                    width: 210,
                    height: 270,
                    border: '2px dashed rgba(148, 163, 184, 0.4)',
                    borderRadius: '50%',
                    pointerEvents: 'none',
                  }}
                />
              </>
            )}

            {!cameraActive && (
              <div style={{ textAlign: 'center', padding: 24 }}>
                <CameraOff size={44} style={{ marginBottom: 10 }} />
                <div style={{ fontSize: 14, fontWeight: 500 }}>
                  {value.source_mode === 'SIMULATED'
                    ? 'Using Simulated Vision Telemetry for PoC'
                    : 'Webcam Inactive / Unavailable'}
                </div>
                <div style={{ fontSize: 12, color: '#64748b', marginTop: 4 }}>
                  Click &ldquo;Enable Camera&rdquo; below to start OpenCV + MediaPipe Face Landmarker
                </div>
              </div>
            )}
          </div>

          <div style={{ display: 'flex', gap: 8, marginTop: 12, flexWrap: 'wrap', alignItems: 'center' }}>
            {!cameraActive ? (
              <button type="button" className="btn btn-primary" onClick={onStartCamera}>
                <Camera size={15} /> Enable Camera
              </button>
            ) : (
              <>
                <button type="button" className="btn btn-secondary" onClick={onStopCamera}>
                  <CameraOff size={15} /> Stop Webcam
                </button>
                <button
                  type="button"
                  className="btn btn-secondary"
                  onClick={() => setShowOverlay((s) => !s)}
                >
                  <Eye size={15} /> {showOverlay ? 'Hide Landmarks' : 'Show Landmarks'}
                </button>
              </>
            )}
            <button type="button" className="btn btn-secondary" onClick={() => onApplyPreset('NORMAL')}>
              Sim: Normal
            </button>
            <button type="button" className="btn btn-secondary" onClick={() => onApplyPreset('DROWSY')}>
              Sim: Elevated PERCLOS
            </button>
            <button type="button" className="btn btn-secondary" onClick={() => onApplyPreset('OCCLUDED')}>
              Sim: Low Light / Occluded
            </button>
            <button type="button" className="btn btn-secondary" onClick={() => onApplyPreset('UNAVAILABLE')}>
              No Camera
            </button>
          </div>
          {cameraError && (
            <div className="warning-box" style={{ marginTop: 10 }}>
              {cameraError}
            </div>
          )}
        </div>

        <div style={{ background: 'var(--surface-alt)', border: '1px solid var(--border)', borderRadius: 8, padding: 16 }}>
          <div style={{ fontWeight: 600, fontSize: 13, marginBottom: 12 }}>Derived Vision Quality &amp; Indicator Telemetry</div>
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10, fontSize: 13 }}>
            <div>
              <span className="field-label">Source Mode</span>
              <span className="mono">{value.source_mode}</span>
            </div>
            <div>
              <span className="field-label">Quality Gate</span>
              {!value.available ? (
                <span style={{ color: 'var(--slate)', fontWeight: 600 }}>UNAVAILABLE (Excluded)</span>
              ) : qualityPass ? (
                <span style={{ color: 'var(--emerald)', fontWeight: 600, display: 'inline-flex', alignItems: 'center', gap: 4 }}>
                  <CheckCircle2 size={14} /> ADEQUATE
                </span>
              ) : (
                <span style={{ color: 'var(--amber)', fontWeight: 600, display: 'inline-flex', alignItems: 'center', gap: 4 }}>
                  <AlertTriangle size={14} /> UNCERTAIN
                </span>
              )}
            </div>
            <div>
              <span className="field-label">Illumination Score</span>
              <span className="mono">{value.illumination_score.toFixed(2)}</span>
            </div>
            <div>
              <span className="field-label">Landmark Stability</span>
              <span className="mono">{value.landmark_stability.toFixed(2)}</span>
            </div>
            <div>
              <span className="field-label">Face Detection Ratio</span>
              <span className="mono">{(value.face_detected_ratio * 100).toFixed(0)}%</span>
            </div>
            <div>
              <span className="field-label">Occlusion Detected</span>
              <span className="mono" style={{ color: value.occlusion_detected ? 'var(--crimson)' : 'inherit', fontWeight: value.occlusion_detected ? 700 : 400 }}>
                {value.occlusion_detected ? 'YES' : 'NO'}
              </span>
            </div>
            <div>
              <span className="field-label">EAR / Baseline</span>
              <span className="mono">
                {value.current_ear !== null && value.current_ear !== undefined ? value.current_ear.toFixed(2) : '—'}
                {value.baseline_ear ? ` / ${value.baseline_ear.toFixed(2)}` : ''}
              </span>
            </div>
            <div>
              <span className="field-label">PERCLOS (≥80% closure)</span>
              <span className="mono">{value.perclos !== null ? `${(value.perclos * 100).toFixed(1)}%` : '—'}</span>
            </div>
            <div>
              <span className="field-label">Blink Rate</span>
              <span className="mono">
                {value.blink_rate_per_min !== null ? `${value.blink_rate_per_min.toFixed(1)}/min` : '—'}
              </span>
            </div>
            <div>
              <span className="field-label">Head Nods (Pitch)</span>
              <span className="mono">
                {value.head_nod_events} nods {value.pitch_deg !== null && value.pitch_deg !== undefined ? `(${value.pitch_deg.toFixed(0)}°)` : ''}
              </span>
            </div>
          </div>
        </div>
      </div>

      <div style={{ display: 'flex', justifyContent: 'space-between', marginTop: 20 }}>
        <button type="button" className="btn btn-secondary" onClick={onBack}>
          Back to Context
        </button>
        <button type="button" className="btn btn-primary" onClick={onNext}>
          Proceed to PVT Assessment {cameraActive ? '(Stream Stays Active)' : ''}
        </button>
      </div>
    </div>
  );
};
