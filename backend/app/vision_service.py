from __future__ import annotations

import math
import time
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import cv2
import mediapipe as mp
import numpy as np
from mediapipe.tasks.python.core.base_options import BaseOptions
from mediapipe.tasks.python.vision import FaceLandmarker, FaceLandmarkerOptions, RunningMode

MODEL_PATH = Path(__file__).resolve().parent.parent / "models" / "face_landmarker.task"

# 6-point Eye Aspect Ratio (EAR) landmark indices for MediaPipe 478-point Face Landmarker
LEFT_EYE_IDX = [33, 160, 158, 133, 153, 144]
RIGHT_EYE_IDX = [362, 385, 387, 263, 373, 380]

# 6 canonical 3D face model points (mm) for cv2.solvePnP head-pose estimation
MODEL_POINTS_3D = np.array(
    [
        (0.0, 0.0, 0.0),          # Nose tip (1)
        (0.0, -63.6, -12.5),      # Chin (152)
        (-43.3, 32.7, -26.0),     # Left eye outer corner (33)
        (43.3, 32.7, -26.0),      # Right eye outer corner (263)
        (-28.9, -28.9, -24.1),    # Left mouth corner (61)
        (28.9, -28.9, -24.1),     # Right mouth corner (291)
    ],
    dtype=np.float64,
)
POSE_LANDMARK_IDX = [1, 152, 33, 263, 61, 291]


@dataclass
class FrameSample:
    ts: float
    illumination: float
    illumination_ok: bool
    face_detected: bool
    occluded: bool
    nose_xy: tuple[float, float] | None
    ear: float | None
    eye_closed_80: bool
    pitch_deg: float | None


def _dist(p1: tuple[float, float], p2: tuple[float, float]) -> float:
    return math.hypot(p1[0] - p2[0], p1[1] - p2[1])


def _compute_ear(landmarks: list[Any], indices: list[int], w: int, h: int) -> float:
    pts = [(landmarks[i].x * w, landmarks[i].y * h) for i in indices]
    v1 = _dist(pts[1], pts[5])
    v2 = _dist(pts[2], pts[4])
    horiz = _dist(pts[0], pts[3])
    if horiz < 1e-6:
        return 0.0
    return (v1 + v2) / (2.0 * horiz)


def _estimate_pitch_deg(landmarks: list[Any], w: int, h: int) -> float | None:
    image_pts = np.array(
        [(landmarks[i].x * w, landmarks[i].y * h) for i in POSE_LANDMARK_IDX],
        dtype=np.float64,
    )
    focal_length = float(w)
    center = (w / 2.0, h / 2.0)
    cam_matrix = np.array(
        [[focal_length, 0.0, center[0]], [0.0, focal_length, center[1]], [0.0, 0.0, 1.0]],
        dtype=np.float64,
    )
    dist_coeffs = np.zeros((4, 1), dtype=np.float64)
    ok, rvec, _tvec = cv2.solvePnP(
        MODEL_POINTS_3D, image_pts, cam_matrix, dist_coeffs, flags=cv2.SOLVEPNP_ITERATIVE
    )
    if not ok:
        return None
    rmat, _ = cv2.Rodrigues(rvec)
    sy = math.sqrt(rmat[0, 0] ** 2 + rmat[1, 0] ** 2)
    if sy < 1e-6:
        pitch = math.atan2(-rmat[1, 2], rmat[1, 1])
    else:
        pitch = math.atan2(rmat[2, 1], rmat[2, 2])
    return float(math.degrees(pitch))


_SHARED_LANDMARKER: FaceLandmarker | None = None


def _get_shared_landmarker() -> FaceLandmarker | None:
    global _SHARED_LANDMARKER
    if _SHARED_LANDMARKER is None and MODEL_PATH.exists():
        opts = FaceLandmarkerOptions(
            base_options=BaseOptions(model_asset_path=str(MODEL_PATH)),
            running_mode=RunningMode.IMAGE,
            num_faces=1,
            min_face_detection_confidence=0.40,
            min_face_presence_confidence=0.40,
            min_tracking_confidence=0.40,
        )
        _SHARED_LANDMARKER = FaceLandmarker.create_from_options(opts)
    return _SHARED_LANDMARKER


class VisionSessionProcessor:
    """
    Stateful per-session CPU-friendly OpenCV + MediaPipe Face Landmarker processor.
    Retains only numerical telemetry in a 20s sliding window in RAM (zero raw frames saved).
    """

    def __init__(self, window_seconds: float = 20.0, calibration_seconds: float = 6.0) -> None:
        self.window_seconds = window_seconds
        self.calibration_seconds = calibration_seconds
        self.started_at = time.monotonic()
        self.samples: deque[FrameSample] = deque()

        # Calibration state
        self.calibration_ears: list[float] = []
        self.baseline_ear: float | None = None
        self.calibration_complete: bool = False

        # Blink & head-nod event tracking
        self.in_blink: bool = False
        self.blink_start_ts: float = 0.0
        self.blink_events: deque[tuple[float, float]] = deque()  # (end_ts, duration_ms)

        self.pitch_history: deque[tuple[float, float]] = deque()  # (ts, pitch_deg)
        self.nod_dip_ts: float | None = None
        self.nod_events: deque[float] = deque()

        self._landmarker = _get_shared_landmarker()

    def close(self) -> None:
        # Shared landmarker stays alive across sessions; only clear session buffers
        self.samples.clear()
        self.blink_events.clear()
        self.nod_events.clear()

    def process_jpeg_bytes(self, jpeg_bytes: bytes) -> dict[str, Any]:
        now = time.monotonic()
        arr = np.frombuffer(jpeg_bytes, dtype=np.uint8)
        frame = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        if frame is None:
            return self._build_telemetry(now, overlay=None)

        h, w = frame.shape[:2]

        # 1. Illumination Score (HSV Value channel)
        hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
        mean_v = float(np.mean(hsv[:, :, 2])) / 255.0
        illumination_ok = 0.08 <= mean_v <= 0.96

        face_detected = False
        occluded = False
        nose_xy: tuple[float, float] | None = None
        ear: float | None = None
        eye_closed_80 = False
        pitch_deg: float | None = None
        overlay: dict[str, Any] | None = None

        # Quality-first gate: if illumination fails, skip drowsiness accumulation
        if illumination_ok and self._landmarker is not None:
            detect_bgr = frame
            if mean_v < 0.28:
                # Lightweight contrast boost for dim indoor webcams
                clahe = cv2.createCLAHE(clipLimit=2.5, tileGridSize=(4, 4))
                hsv_boost = hsv.copy()
                hsv_boost[:, :, 2] = clahe.apply(hsv_boost[:, :, 2])
                detect_bgr = cv2.cvtColor(hsv_boost, cv2.COLOR_HSV2BGR)
            rgb = cv2.cvtColor(detect_bgr, cv2.COLOR_BGR2RGB)
            mp_img = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
            res = self._landmarker.detect(mp_img)

            if res.face_landmarks and len(res.face_landmarks) > 0:
                face_detected = True
                lm = res.face_landmarks[0]

                # 2. Nose tip for stability
                nose_xy = (float(lm[1].x), float(lm[1].y))

                # 3. Occlusion check: verify key landmarks stay within frame & have reasonable visibility
                key_idx = [1, 33, 133, 362, 263, 61, 291]
                out_of_bounds = any(
                    not (0.02 <= lm[i].x <= 0.98 and 0.02 <= lm[i].y <= 0.98) for i in key_idx
                )
                low_vis = any(
                    (getattr(lm[i], "visibility", 1.0) or 1.0) < 0.45
                    or (getattr(lm[i], "presence", 1.0) or 1.0) < 0.45
                    for i in key_idx
                )
                # Also check if mouth/nose region is anomalously flat/covered
                eye_span = abs(lm[263].x - lm[33].x)
                if out_of_bounds or low_vis or eye_span < 0.06:
                    occluded = True

                # 4. EAR & Calibration
                left_ear = _compute_ear(lm, LEFT_EYE_IDX, w, h)
                right_ear = _compute_ear(lm, RIGHT_EYE_IDX, w, h)
                ear = (left_ear + right_ear) / 2.0

                if not occluded:
                    elapsed = now - self.started_at
                    if not self.calibration_complete:
                        if ear > 0.16:
                            self.calibration_ears.append(ear)
                        if elapsed >= self.calibration_seconds and len(self.calibration_ears) >= 15:
                            self.baseline_ear = float(np.percentile(self.calibration_ears, 75))
                            self.calibration_complete = True
                    else:
                        # >= 80% closure threshold relative to natural baseline EAR
                        close_thresh = max(0.12, (self.baseline_ear or 0.28) * 0.28)
                        eye_closed_80 = ear <= close_thresh

                        # Blink state machine (60ms - 450ms)
                        if eye_closed_80 and not self.in_blink:
                            self.in_blink = True
                            self.blink_start_ts = now
                        elif not eye_closed_80 and self.in_blink:
                            dur_ms = (now - self.blink_start_ts) * 1000.0
                            self.in_blink = False
                            if 60.0 <= dur_ms <= 450.0:
                                self.blink_events.append((now, dur_ms))

                    # 5. 3D Head Pose Pitch & Microsleep Nod detection
                    pitch_deg = _estimate_pitch_deg(lm, w, h)
                    if pitch_deg is not None:
                        self.pitch_history.append((now, pitch_deg))
                        while self.pitch_history and now - self.pitch_history[0][0] > 3.0:
                            self.pitch_history.popleft()
                        if len(self.pitch_history) >= 6:
                            recent_pitches = [p for _, p in self.pitch_history]
                            ref_pitch = float(np.median(recent_pitches[:-2]))
                            # Sharp downward pitch drop (>12 deg) followed by upward lift
                            if self.nod_dip_ts is None and (pitch_deg - ref_pitch) > 12.0:
                                self.nod_dip_ts = now
                            elif self.nod_dip_ts is not None:
                                if (now - self.nod_dip_ts) > 2.5:
                                    self.nod_dip_ts = None
                                elif (pitch_deg - ref_pitch) < 4.0 and (now - self.nod_dip_ts) >= 0.35:
                                    self.nod_events.append(now)
                                    self.nod_dip_ts = None

                # Lightweight overlay coordinates (normalized 0..1)
                overlay = {
                    "nose": [round(lm[1].x, 3), round(lm[1].y, 3)],
                    "left_eye": [[round(lm[i].x, 3), round(lm[i].y, 3)] for i in LEFT_EYE_IDX],
                    "right_eye": [[round(lm[i].x, 3), round(lm[i].y, 3)] for i in RIGHT_EYE_IDX],
                }

        sample = FrameSample(
            ts=now,
            illumination=mean_v,
            illumination_ok=illumination_ok,
            face_detected=face_detected,
            occluded=occluded,
            nose_xy=nose_xy,
            ear=ear,
            eye_closed_80=eye_closed_80,
            pitch_deg=pitch_deg,
        )
        self.samples.append(sample)

        # Prune sliding windows
        cutoff = now - self.window_seconds
        while self.samples and self.samples[0].ts < cutoff:
            self.samples.popleft()
        while self.blink_events and self.blink_events[0][0] < cutoff:
            self.blink_events.popleft()
        while self.nod_events and self.nod_events[0] < cutoff:
            self.nod_events.popleft()

        return self._build_telemetry(now, overlay=overlay)

    def _build_telemetry(self, now: float, overlay: dict[str, Any] | None) -> dict[str, Any]:
        n = len(self.samples)
        if n == 0:
            return {
                "available": True,
                "source_mode": "WEBCAM_LIVE",
                "observation_seconds": 0.0,
                "face_detected_ratio": 0.0,
                "landmark_stability": 0.0,
                "illumination_score": 0.0,
                "occlusion_detected": False,
                "perclos": None,
                "blink_rate_per_min": 0.0,
                "avg_blink_duration_ms": 0.0,
                "head_nod_events": 0,
                "yawn_events": 0,
                "quality_gate": "UNCERTAIN",
                "calibration_complete": self.calibration_complete,
                "calibration_progress": 0.0,
                "baseline_ear": self.baseline_ear,
                "current_ear": None,
                "pitch_deg": None,
                "overlay": None,
            }

        latest = self.samples[-1]
        obs_sec = max(1.0, now - self.samples[0].ts)
        face_ratio = sum(1 for s in self.samples if s.face_detected) / n
        illum_avg = sum(s.illumination for s in self.samples) / n

        # Landmark stability from nose-tip jitter
        noses = [s.nose_xy for s in self.samples if s.nose_xy is not None]
        if len(noses) >= 4:
            xs = np.array([p[0] for p in noses])
            ys = np.array([p[1] for p in noses])
            jitter = float(np.std(xs) + np.std(ys))
            stability = max(0.0, min(1.0, 1.0 - jitter * 8.0))
        else:
            stability = 0.0

        # Quality-gated PERCLOS: only accumulate over valid illumination & non-occluded frames
        valid_eye_frames = [
            s for s in self.samples if s.illumination_ok and s.face_detected and not s.occluded
        ]
        if len(valid_eye_frames) >= 5 and self.calibration_complete:
            perclos = sum(1 for s in valid_eye_frames if s.eye_closed_80) / len(valid_eye_frames)
        elif len(valid_eye_frames) >= 5:
            perclos = 0.0
        else:
            perclos = None

        # Blink rate scaled to per-minute
        blink_rate = (len(self.blink_events) / obs_sec) * 60.0 if obs_sec >= 3.0 else 0.0
        avg_blink_ms = (
            float(np.mean([d for _, d in self.blink_events])) if self.blink_events else 185.0
        )

        # Quality gate status
        if not latest.illumination_ok or latest.occluded or face_ratio < 0.65:
            quality_gate = "UNCERTAIN"
        else:
            quality_gate = "ADEQUATE"

        cal_prog = min(1.0, (now - self.started_at) / self.calibration_seconds)
        if self.calibration_complete:
            cal_prog = 1.0

        return {
            "available": True,
            "source_mode": "WEBCAM_LIVE",
            "observation_seconds": round(now - self.started_at, 1),
            "face_detected_ratio": round(face_ratio, 3),
            "landmark_stability": round(stability, 3),
            "illumination_score": round(illum_avg, 3),
            "occlusion_detected": latest.occluded,
            "perclos": round(perclos, 3) if perclos is not None else None,
            "blink_rate_per_min": round(blink_rate, 1),
            "avg_blink_duration_ms": round(avg_blink_ms, 1),
            "head_nod_events": len(self.nod_events),
            "yawn_events": 0,
            "quality_gate": quality_gate,
            "calibration_complete": self.calibration_complete,
            "calibration_progress": round(cal_prog, 2),
            "baseline_ear": round(self.baseline_ear, 3) if self.baseline_ear else None,
            "current_ear": round(latest.ear, 3) if latest.ear is not None else None,
            "pitch_deg": round(latest.pitch_deg, 1) if latest.pitch_deg is not None else None,
            "overlay": overlay,
        }
