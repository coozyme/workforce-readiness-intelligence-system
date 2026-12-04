import { useCallback, useEffect, useRef, useState } from 'react';
import type { VisionMetricsInput } from '../types';

function resolveWsUrl(): string {
  const configured = import.meta.env.VITE_WS_URL;
  if (configured === 'auto' || (!configured && import.meta.env.VITE_API_URL?.startsWith('/'))) {
    const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    return `${proto}//${window.location.host}/ws/vision`;
  }
  return (configured || 'ws://127.0.0.1:8000') + '/ws/vision';
}

const WS_BASE = resolveWsUrl();

export const DEFAULT_UNAVAILABLE_VISION: VisionMetricsInput = {
  available: false,
  source_mode: 'UNAVAILABLE',
  observation_seconds: 0,
  face_detected_ratio: 0,
  landmark_stability: 0,
  illumination_score: 0,
  occlusion_detected: false,
  perclos: null,
  blink_rate_per_min: null,
  avg_blink_duration_ms: null,
  head_nod_events: 0,
  yawn_events: 0,
  quality_gate: 'UNAVAILABLE',
  calibration_complete: false,
  calibration_progress: 0,
  baseline_ear: null,
  current_ear: null,
  pitch_deg: null,
  overlay: null,
};

export function usePersistentVision() {
  const [vision, setVision] = useState<VisionMetricsInput>(DEFAULT_UNAVAILABLE_VISION);
  const [cameraActive, setCameraActive] = useState(false);
  const [cameraError, setCameraError] = useState<string | null>(null);
  const [wsConnected, setWsConnected] = useState(false);

  const streamRef = useRef<MediaStream | null>(null);
  const bgVideoRef = useRef<HTMLVideoElement | null>(null);
  const bgCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const wsRef = useRef<WebSocket | null>(null);
  const timerRef = useRef<number | null>(null);
  const inFlightRef = useRef<boolean>(false);

  const stopCamera = useCallback(() => {
    if (timerRef.current) {
      window.clearInterval(timerRef.current);
      timerRef.current = null;
    }
    if (wsRef.current) {
      try {
        wsRef.current.close();
      } catch {
        // ignore
      }
      wsRef.current = null;
    }
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    }
    if (bgVideoRef.current) {
      bgVideoRef.current.srcObject = null;
    }
    inFlightRef.current = false;
    setWsConnected(false);
    setCameraActive(false);
  }, []);

  useEffect(() => {
    return () => stopCamera();
  }, [stopCamera]);

  const startLiveCamera = useCallback(async () => {
    setCameraError(null);
    stopCamera();

    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      setCameraError('Browser does not support webcam access (getUserMedia).');
      setVision(DEFAULT_UNAVAILABLE_VISION);
      return;
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { width: { ideal: 1280 }, height: { ideal: 720 }, facingMode: 'user' },
      });
      streamRef.current = stream;

      // Attach persistent offscreen <video> to DOM (1x1 invisible) so browser always decodes frames
      if (!bgVideoRef.current) {
        const v = document.createElement('video');
        v.muted = true;
        v.playsInline = true;
        v.autoplay = true;
        v.style.position = 'fixed';
        v.style.width = '1px';
        v.style.height = '1px';
        v.style.opacity = '0';
        v.style.pointerEvents = 'none';
        v.style.bottom = '0';
        v.style.right = '0';
        document.body.appendChild(v);
        bgVideoRef.current = v;
      }
      bgVideoRef.current.srcObject = stream;
      await bgVideoRef.current.play();

      if (!bgCanvasRef.current) {
        const c = document.createElement('canvas');
        c.width = 320;
        c.height = 240;
        bgCanvasRef.current = c;
      }

      setCameraActive(true);

      // Connect WebSocket to OpenCV + MediaPipe backend
      const ws = new WebSocket(WS_BASE);
      wsRef.current = ws;

      ws.onopen = () => {
        setWsConnected(true);
        // ~12 FPS (83ms) CPU-friendly sampling
        timerRef.current = window.setInterval(() => {
          const v = bgVideoRef.current;
          const c = bgCanvasRef.current;
          if (!v || !c || v.readyState < 2 || ws.readyState !== WebSocket.OPEN || inFlightRef.current) {
            return;
          }
          const ctx = c.getContext('2d');
          if (!ctx) return;
          ctx.drawImage(v, 0, 0, c.width, c.height);
          inFlightRef.current = true;
          c.toBlob(
            (blob) => {
              if (blob && ws.readyState === WebSocket.OPEN) {
                ws.send(blob);
              } else {
                inFlightRef.current = false;
              }
            },
            'image/jpeg',
            0.65,
          );
        }, 85);
      };

      ws.onmessage = (evt) => {
        inFlightRef.current = false;
        try {
          const data = JSON.parse(evt.data) as VisionMetricsInput;
          setVision(data);
        } catch {
          // ignore malformed packet
        }
      };

      ws.onerror = () => {
        inFlightRef.current = false;
        setWsConnected(false);
        setCameraError('WebSocket connection to local Vision Service failed. Ensure FastAPI is running on :8000.');
      };

      ws.onclose = () => {
        inFlightRef.current = false;
        setWsConnected(false);
      };
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Permission denied';
      setCameraError(
        `Webcam unavailable or permission denied (${msg}). Per WRIS policy, unavailable camera never penalizes readiness.`,
      );
      setVision(DEFAULT_UNAVAILABLE_VISION);
    }
  }, [stopCamera]);

  const applyPreset = useCallback(
    (preset: 'UNAVAILABLE' | 'NORMAL' | 'DROWSY' | 'OCCLUDED') => {
      stopCamera();
      setCameraError(null);
      if (preset === 'UNAVAILABLE') {
        setVision(DEFAULT_UNAVAILABLE_VISION);
      } else if (preset === 'NORMAL') {
        setVision({
          available: true,
          source_mode: 'SIMULATED',
          observation_seconds: 15,
          face_detected_ratio: 0.96,
          landmark_stability: 0.92,
          illumination_score: 0.84,
          occlusion_detected: false,
          perclos: 0.09,
          blink_rate_per_min: 14,
          avg_blink_duration_ms: 185,
          head_nod_events: 0,
          yawn_events: 0,
          quality_gate: 'ADEQUATE',
          calibration_complete: true,
          calibration_progress: 1,
          baseline_ear: 0.29,
          current_ear: 0.28,
          pitch_deg: 2.1,
          overlay: null,
        });
      } else if (preset === 'DROWSY') {
        setVision({
          available: true,
          source_mode: 'SIMULATED',
          observation_seconds: 20,
          face_detected_ratio: 0.93,
          landmark_stability: 0.87,
          illumination_score: 0.78,
          occlusion_detected: false,
          perclos: 0.27,
          blink_rate_per_min: 23,
          avg_blink_duration_ms: 340,
          head_nod_events: 2,
          yawn_events: 2,
          quality_gate: 'ADEQUATE',
          calibration_complete: true,
          calibration_progress: 1,
          baseline_ear: 0.29,
          current_ear: 0.14,
          pitch_deg: 15.4,
          overlay: null,
        });
      } else {
        setVision({
          available: true,
          source_mode: 'SIMULATED',
          observation_seconds: 12,
          face_detected_ratio: 0.42,
          landmark_stability: 0.48,
          illumination_score: 0.14,
          occlusion_detected: true,
          perclos: null,
          blink_rate_per_min: 0,
          avg_blink_duration_ms: 0,
          head_nod_events: 0,
          yawn_events: 0,
          quality_gate: 'UNCERTAIN',
          calibration_complete: false,
          calibration_progress: 0.3,
          baseline_ear: null,
          current_ear: null,
          pitch_deg: null,
          overlay: null,
        });
      }
    },
    [stopCamera],
  );

  return {
    vision,
    stream: streamRef.current,
    cameraActive,
    cameraError,
    wsConnected,
    startLiveCamera,
    stopCamera,
    applyPreset,
  };
}
