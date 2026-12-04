from __future__ import annotations

import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import db
from app.main import app


@pytest.fixture(autouse=True)
def temp_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    test_db = tmp_path / "test_wris.db"
    monkeypatch.setattr(db, "DB_PATH", test_db)
    db.init_db()


def _make_trials(rt_ms: float = 285.0, count: int = 12, lapses: int = 0, false_starts: int = 0) -> list[dict]:
    trials = []
    t = 1000.0
    for i in range(count):
        isi = 2000 + (i % 4) * 500
        if i < false_starts:
            trials.append(
                {
                    "trial_index": i + 1,
                    "isi_ms": isi,
                    "stimulus_at_ms": t,
                    "response_at_ms": t + 60.0,
                    "rt_ms": 60.0,
                    "is_lapse": False,
                    "is_false_start": True,
                    "is_omission": False,
                }
            )
        elif i < false_starts + lapses:
            trials.append(
                {
                    "trial_index": i + 1,
                    "isi_ms": isi,
                    "stimulus_at_ms": t,
                    "response_at_ms": t + 620.0,
                    "rt_ms": 620.0,
                    "is_lapse": True,
                    "is_false_start": False,
                    "is_omission": False,
                }
            )
        else:
            trials.append(
                {
                    "trial_index": i + 1,
                    "isi_ms": isi,
                    "stimulus_at_ms": t,
                    "response_at_ms": t + rt_ms,
                    "rt_ms": rt_ms,
                    "is_lapse": False,
                    "is_false_start": False,
                    "is_omission": False,
                }
            )
        t += isi + 1000.0
    return trials


def test_normal_pvt_unavailable_camera_returns_ready_with_limitation() -> None:
    client = TestClient(app)
    res = client.post(
        "/api/assessments/submit",
        json={
            "employee_id": "EMP-00123",
            "completed": True,
            "trials": _make_trials(rt_ms=285.0, count=12),
            "context": {
                "shift_type": "DAY",
                "hours_awake": 2.0,
                "sleep_hours_last_24h": 7.5,
                "task_risk_class": "HIGH",
            },
            "vision": {"available": False, "source_mode": "UNAVAILABLE"},
        },
    )
    assert res.status_code == 200
    data = res.json()
    assert data["readiness_state"] == "READY_WITH_LIMITATION"
    assert data["vision_status"] == "UNAVAILABLE"


def test_invalid_pvt_returns_assessment_unreliable_not_unfit() -> None:
    client = TestClient(app)
    res = client.post(
        "/api/assessments/submit",
        json={
            "employee_id": "EMP-00123",
            "completed": False,
            "browser_focus_loss_count": 4,
            "trials": _make_trials(rt_ms=285.0, count=3),
            "context": {
                "shift_type": "NIGHT",
                "hours_awake": 15.0,
                "sleep_hours_last_24h": 4.0,
                "task_risk_class": "SAFETY_CRITICAL",
            },
            "vision": {"available": True, "source_mode": "SIMULATED", "perclos": 0.25, "face_detected_ratio": 0.9, "illumination_score": 0.8, "landmark_stability": 0.9},
        },
    )
    assert res.status_code == 200
    data = res.json()
    assert data["readiness_state"] == "ASSESSMENT_UNRELIABLE"
    assert data["confidence"] == "INVALID"


def test_conflict_normal_pvt_abnormal_vision_triggers_reassessment() -> None:
    client = TestClient(app)
    res = client.post(
        "/api/assessments/submit",
        json={
            "employee_id": "EMP-00123",
            "completed": True,
            "trials": _make_trials(rt_ms=285.0, count=12),
            "context": {
                "shift_type": "DAY",
                "hours_awake": 3.0,
                "sleep_hours_last_24h": 7.0,
                "task_risk_class": "HIGH",
            },
            "vision": {
                "available": True,
                "source_mode": "SIMULATED",
                "face_detected_ratio": 0.95,
                "illumination_score": 0.8,
                "landmark_stability": 0.9,
                "perclos": 0.28,
            },
        },
    )
    assert res.status_code == 200
    data = res.json()
    assert data["pvt_status"] == "NORMAL"
    assert data["vision_status"] == "ABNORMAL"
    assert data["readiness_state"] == "REASSESSMENT_REQUIRED"


def test_concordant_abnormal_high_risk_triggers_human_review() -> None:
    client = TestClient(app)
    res = client.post(
        "/api/assessments/submit",
        json={
            "employee_id": "EMP-00123",
            "completed": True,
            "trials": _make_trials(rt_ms=390.0, count=12, lapses=3),
            "context": {
                "shift_type": "NIGHT",
                "hours_awake": 15.0,
                "sleep_hours_last_24h": 4.5,
                "task_risk_class": "SAFETY_CRITICAL",
            },
            "vision": {
                "available": True,
                "source_mode": "SIMULATED",
                "face_detected_ratio": 0.95,
                "illumination_score": 0.85,
                "landmark_stability": 0.92,
                "perclos": 0.27,
            },
        },
    )
    assert res.status_code == 200
    data = res.json()
    assert data["pvt_status"] == "ABNORMAL"
    assert data["vision_status"] == "ABNORMAL"
    assert data["readiness_state"] == "HUMAN_REVIEW"


def test_supervisor_decision_updates_state_and_audit() -> None:
    client = TestClient(app)
    res = client.post(
        "/api/assessments/ASM-20261204-002/supervisor-decision",
        json={
            "actor": "supervisor_budi",
            "decision": "REST_AND_RECOVER",
            "reason_code": "FATIGUE_CONFIRMED",
            "notes": "Assigned 4h rest break and standby operator.",
        },
    )
    assert res.status_code == 200
    data = res.json()
    assert data["readiness_state"] == "CLOSED"
    assert data["supervisor_decision"] == "REST_AND_RECOVER"


def test_vision_websocket_accepts_jpeg_and_returns_telemetry() -> None:
    import cv2
    import numpy as np

    client = TestClient(app)
    blank = np.zeros((120, 160, 3), dtype=np.uint8)
    ok, buf = cv2.imencode(".jpg", blank)
    assert ok
    with client.websocket_connect("/ws/vision") as ws:
        ws.send_bytes(buf.tobytes())
        data = ws.receive_json()
        assert data["source_mode"] == "WEBCAM_LIVE"
        assert data["quality_gate"] == "UNCERTAIN"
        assert data["illumination_score"] == 0.0

