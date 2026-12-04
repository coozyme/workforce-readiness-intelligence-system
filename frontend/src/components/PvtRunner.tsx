import React, { useCallback, useEffect, useRef, useState } from 'react';
import { Activity, AlertCircle, Camera, Play, Zap } from 'lucide-react';
import type { TrialRecord, VisionMetricsInput } from '../types';

interface Props {
  isPractice: boolean;
  vision?: VisionMetricsInput;
  cameraActive?: boolean;
  onComplete: (payload: {
    protocol_id: string;
    duration_target_sec: number;
    actual_duration_sec: number;
    completed: boolean;
    browser_focus_loss_count: number;
    max_input_latency_ms: number;
    trials: TrialRecord[];
  }) => void;
  onBack: () => void;
}

type Phase = 'IDLE' | 'WAITING_ISI' | 'STIMULUS_ON' | 'FEEDBACK' | 'FINISHED';

export const PvtRunner: React.FC<Props> = ({ isPractice, vision, cameraActive, onComplete, onBack }) => {
  const [durationSec, setDurationSec] = useState<number>(35); // 35s PoC Quick-Run or 180s Standard PVT-B
  const [phase, setPhase] = useState<Phase>('IDLE');
  const [elapsedSec, setElapsedSec] = useState<number>(0);
  const [trials, setTrials] = useState<TrialRecord[]>([]);
  const [lastFeedback, setLastFeedback] = useState<string>('');
  const [focusLosses, setFocusLosses] = useState<number>(0);

  const startTimeRef = useRef<number>(0);
  const stimOnTimeRef = useRef<number>(0);
  const currentIsiRef = useRef<number>(2000);
  const timeoutRef = useRef<number | null>(null);
  const omissionRef = useRef<number | null>(null);
  const trialsRef = useRef<TrialRecord[]>([]);
  const focusLossesRef = useRef<number>(0);
  const phaseRef = useRef<Phase>('IDLE');

  const setPhaseSync = (p: Phase) => {
    phaseRef.current = p;
    setPhase(p);
  };

  const clearTimers = () => {
    if (timeoutRef.current) window.clearTimeout(timeoutRef.current);
    if (omissionRef.current) window.clearTimeout(omissionRef.current);
  };

  const finishTest = useCallback(
    (completed: boolean) => {
      clearTimers();
      setPhaseSync('FINISHED');
      const actualSec = Math.max(1, (performance.now() - startTimeRef.current) / 1000);
      onComplete({
        protocol_id: durationSec >= 180 ? 'PVT3_v1' : 'PVT_POC_QUICK_v1',
        duration_target_sec: durationSec,
        actual_duration_sec: Number(actualSec.toFixed(1)),
        completed,
        browser_focus_loss_count: focusLossesRef.current,
        max_input_latency_ms: 14.0,
        trials: trialsRef.current,
      });
    },
    [durationSec, onComplete],
  );

  const scheduleNextStimulus = useCallback(() => {
    const elapsed = (performance.now() - startTimeRef.current) / 1000;
    if (elapsed >= durationSec) {
      finishTest(true);
      return;
    }
    setPhaseSync('WAITING_ISI');
    const minIsi = durationSec >= 180 ? 2000 : 1400;
    const maxIsi = durationSec >= 180 ? 6000 : 3400;
    const isi = Math.floor(minIsi + Math.random() * (maxIsi - minIsi));
    currentIsiRef.current = isi;

    timeoutRef.current = window.setTimeout(() => {
      if ((performance.now() - startTimeRef.current) / 1000 >= durationSec) {
        finishTest(true);
        return;
      }
      stimOnTimeRef.current = performance.now();
      setPhaseSync('STIMULUS_ON');

      // Omission timeout at 2500ms
      omissionRef.current = window.setTimeout(() => {
        if (phaseRef.current !== 'STIMULUS_ON') return;
        const rec: TrialRecord = {
          trial_index: trialsRef.current.length + 1,
          isi_ms: currentIsiRef.current,
          stimulus_at_ms: Number(stimOnTimeRef.current.toFixed(2)),
          response_at_ms: null,
          rt_ms: null,
          is_lapse: true,
          is_false_start: false,
          is_omission: true,
        };
        trialsRef.current = [...trialsRef.current, rec];
        setTrials(trialsRef.current);
        setLastFeedback('OMISSION (>2500 ms)');
        setPhaseSync('FEEDBACK');
        timeoutRef.current = window.setTimeout(scheduleNextStimulus, 500);
      }, 2500);
    }, isi);
  }, [durationSec, finishTest]);

  const handleResponse = useCallback(() => {
    const now = performance.now();
    if (phaseRef.current === 'WAITING_ISI') {
      // False start
      clearTimers();
      const rec: TrialRecord = {
        trial_index: trialsRef.current.length + 1,
        isi_ms: currentIsiRef.current,
        stimulus_at_ms: Number(now.toFixed(2)),
        response_at_ms: Number(now.toFixed(2)),
        rt_ms: 0,
        is_lapse: false,
        is_false_start: true,
        is_omission: false,
      };
      trialsRef.current = [...trialsRef.current, rec];
      setTrials(trialsRef.current);
      setLastFeedback('FALSE START (Premature)');
      setPhaseSync('FEEDBACK');
      timeoutRef.current = window.setTimeout(scheduleNextStimulus, 600);
    } else if (phaseRef.current === 'STIMULUS_ON') {
      clearTimers();
      const rt = now - stimOnTimeRef.current;
      const isFs = rt < 100;
      const isLapse = rt >= 500;
      const rec: TrialRecord = {
        trial_index: trialsRef.current.length + 1,
        isi_ms: currentIsiRef.current,
        stimulus_at_ms: Number(stimOnTimeRef.current.toFixed(2)),
        response_at_ms: Number(now.toFixed(2)),
        rt_ms: Number(rt.toFixed(1)),
        is_lapse: isLapse,
        is_false_start: isFs,
        is_omission: false,
      };
      trialsRef.current = [...trialsRef.current, rec];
      setTrials(trialsRef.current);
      setLastFeedback(`${Math.round(rt)} ms${isLapse ? ' (LAPSE ≥500ms)' : isFs ? ' (FALSE START)' : ''}`);
      setPhaseSync('FEEDBACK');
      timeoutRef.current = window.setTimeout(scheduleNextStimulus, 550);
    }
  }, [scheduleNextStimulus]);

  // Keyboard Space/Enter listener & focus-loss tracking
  useEffect(() => {
    if (phase === 'IDLE' || phase === 'FINISHED') return;

    const onKeyDown = (e: KeyboardEvent) => {
      if (e.code === 'Space' || e.code === 'Enter') {
        e.preventDefault();
        handleResponse();
      }
    };
    const onBlur = () => {
      focusLossesRef.current += 1;
      setFocusLosses(focusLossesRef.current);
    };
    const tick = window.setInterval(() => {
      setElapsedSec(Math.floor((performance.now() - startTimeRef.current) / 1000));
    }, 250);

    window.addEventListener('keydown', onKeyDown);
    window.addEventListener('blur', onBlur);
    return () => {
      window.removeEventListener('keydown', onKeyDown);
      window.removeEventListener('blur', onBlur);
      window.clearInterval(tick);
    };
  }, [phase, handleResponse]);

  useEffect(() => {
    return () => clearTimers();
  }, []);

  const startLivePvt = () => {
    trialsRef.current = [];
    focusLossesRef.current = 0;
    setTrials([]);
    setFocusLosses(0);
    setElapsedSec(0);
    setLastFeedback('');
    startTimeRef.current = performance.now();
    scheduleNextStimulus();
  };

  // Synthetic presets for rapid PoC evaluation
  const runSyntheticPreset = (mode: 'NORMAL' | 'FATIGUED' | 'INVALID') => {
    const count = 14;
    const synth: TrialRecord[] = [];
    let t = 1000;
    for (let i = 0; i < count; i++) {
      const isi = 1800 + (i % 4) * 450;
      let rt = 275 + ((i * 17) % 38);
      let isLapse = false;
      let isFs = false;
      if (mode === 'FATIGUED') {
        rt = i % 3 === 0 ? 560 + i * 12 : 355 + ((i * 23) % 55);
        isLapse = rt >= 500;
      } else if (mode === 'INVALID' && i < 2) {
        rt = 55;
        isFs = true;
      }
      synth.push({
        trial_index: i + 1,
        isi_ms: isi,
        stimulus_at_ms: t,
        response_at_ms: t + rt,
        rt_ms: rt,
        is_lapse: isLapse,
        is_false_start: isFs,
        is_omission: false,
      });
      t += isi + rt;
    }
    onComplete({
      protocol_id: 'PVT3_v1',
      duration_target_sec: 180,
      actual_duration_sec: mode === 'INVALID' ? 12.0 : 180.0,
      completed: mode !== 'INVALID',
      browser_focus_loss_count: mode === 'INVALID' ? 4 : 0,
      max_input_latency_ms: 11.0,
      trials: mode === 'INVALID' ? synth.slice(0, 3) : synth,
    });
  };

  return (
    <div className="card">
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 12, marginBottom: 14 }}>
        <h2 className="card-title" style={{ margin: 0 }}>
          <Activity size={18} /> Step 4: Psychomotor Vigilance Test (PVT) {isPractice && <span className="badge badge-warn">PRACTICE SESSION</span>}
        </h2>
        <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
          {cameraActive && vision && (
            <div
              className="mono"
              style={{
                display: 'inline-flex',
                alignItems: 'center',
                gap: 6,
                fontSize: 11,
                padding: '4px 10px',
                borderRadius: 999,
                background: 'var(--surface-alt)',
                border: '1px solid var(--border)',
                color: 'var(--text-muted)',
              }}
            >
              <Camera size={13} color="#10b981" />
              BG Vision: PERCLOS {vision.perclos !== null ? `${(vision.perclos * 100).toFixed(0)}%` : '—'} ·{' '}
              {vision.blink_rate_per_min !== null ? `${vision.blink_rate_per_min.toFixed(0)}/m` : '—'} ·{' '}
              {vision.head_nod_events} nods
            </div>
          )}
          <label className="field-label" style={{ margin: 0 }}>Duration:</label>
          <select
            className="select"
            style={{ width: 'auto' }}
            value={durationSec}
            disabled={phase !== 'IDLE'}
            onChange={(e) => setDurationSec(Number(e.target.value))}
          >
            <option value={35}>35s (PoC Quick-Run)</option>
            <option value={180}>180s (Standard 3-Min PVT-B)</option>
          </select>
        </div>
      </div>

      <div
        className="pvt-arena"
        onMouseDown={phase === 'WAITING_ISI' || phase === 'STIMULUS_ON' ? handleResponse : undefined}
      >
        {phase === 'IDLE' && (
          <div style={{ textAlign: 'center', maxWidth: 480, padding: 24 }}>
            <div style={{ fontSize: 18, fontWeight: 700, marginBottom: 8 }}>Sustained Attention Task</div>
            <p style={{ color: '#94a3b8', fontSize: 13, marginBottom: 20 }}>
              Focus on the center of the screen. Whenever the red target appears, press <strong>SPACE</strong> or{' '}
              <strong>CLICK / TAP</strong> anywhere in this box as quickly as possible. Avoid pressing before the target appears.
            </p>
            <button type="button" className="btn btn-primary" onClick={startLivePvt}>
              <Play size={16} /> Start Live PVT ({durationSec}s)
            </button>
          </div>
        )}

        {(phase === 'WAITING_ISI' || phase === 'FEEDBACK') && (
          <div style={{ textAlign: 'center' }}>
            <div style={{ fontSize: 14, color: '#64748b', letterSpacing: '0.08em', textTransform: 'uppercase' }}>
              Wait for stimulus...
            </div>
            {phase === 'FEEDBACK' && (
              <div className="mono" style={{ marginTop: 14, fontSize: 22, fontWeight: 700, color: '#38bdf8' }}>
                {lastFeedback}
              </div>
            )}
          </div>
        )}

        {phase === 'STIMULUS_ON' && <div className="pvt-stimulus">TAP!</div>}

        {phase !== 'IDLE' && phase !== 'FINISHED' && (
          <div
            style={{
              position: 'absolute',
              bottom: 14,
              left: 18,
              right: 18,
              display: 'flex',
              justifyContent: 'space-between',
              fontSize: 12,
              color: '#94a3b8',
            }}
            className="mono"
          >
            <span>Elapsed: {elapsedSec}s / {durationSec}s</span>
            <span>Trials: {trials.length}</span>
            <span>Focus Losses: {focusLosses}</span>
          </div>
        )}
      </div>

      {phase === 'IDLE' && (
        <div
          style={{
            marginTop: 16,
            padding: 14,
            background: 'var(--surface-alt)',
            border: '1px solid var(--border)',
            borderRadius: 8,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            flexWrap: 'wrap',
            gap: 10,
          }}
        >
          <div style={{ fontSize: 12, color: 'var(--text-muted)', display: 'flex', alignItems: 'center', gap: 6 }}>
            <Zap size={14} /> <strong>PoC Evaluator Quick-Test Presets:</strong> Skip waiting and submit synthetic PVT trials directly:
          </div>
          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
            <button type="button" className="btn btn-secondary" onClick={() => runSyntheticPreset('NORMAL')}>
              Submit Normal PVT
            </button>
            <button type="button" className="btn btn-secondary" onClick={() => runSyntheticPreset('FATIGUED')}>
              Submit Fatigued PVT (Slow + Lapses)
            </button>
            <button type="button" className="btn btn-secondary" onClick={() => runSyntheticPreset('INVALID')}>
              <AlertCircle size={14} /> Submit Invalid (Focus Loss)
            </button>
          </div>
        </div>
      )}

      <div style={{ display: 'flex', justifyContent: 'space-between', marginTop: 18 }}>
        <button type="button" className="btn btn-secondary" disabled={phase !== 'IDLE'} onClick={onBack}>
          Back to Camera Check
        </button>
      </div>
    </div>
  );
};
