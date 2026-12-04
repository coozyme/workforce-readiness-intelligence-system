from __future__ import annotations

import hashlib
import json
import os
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

DB_PATH = Path(os.environ.get("WRIS_DB_PATH") or (Path(__file__).resolve().parent.parent / "wris.db"))


def now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def get_conn() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def compute_audit_hash(payload: dict[str, Any], prev_hash: str = "GENESIS") -> str:
    canonical = json.dumps({"prev": prev_hash, "payload": payload}, sort_keys=True)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]


def init_db() -> None:
    conn = get_conn()
    cur = conn.cursor()

    cur.executescript(
        """
        CREATE TABLE IF NOT EXISTS employees (
            employee_id TEXT PRIMARY KEY,
            display_alias TEXT NOT NULL,
            job_category TEXT NOT NULL,
            risk_class TEXT NOT NULL,
            site TEXT NOT NULL,
            department TEXT NOT NULL,
            shift_pattern TEXT NOT NULL,
            device_class TEXT NOT NULL,
            consent_accepted INTEGER NOT NULL DEFAULT 1,
            consent_version TEXT NOT NULL,
            baseline_status TEXT NOT NULL,
            practice_sessions_completed INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS baselines (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            employee_id TEXT NOT NULL,
            baseline_version INTEGER NOT NULL,
            status TEXT NOT NULL,
            protocol_id TEXT NOT NULL,
            created_at TEXT NOT NULL,
            valid_session_count INTEGER NOT NULL,
            distinct_days INTEGER NOT NULL,
            quality_threshold_met INTEGER NOT NULL,
            metrics_json TEXT NOT NULL,
            context_json TEXT NOT NULL,
            governance_json TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS rules (
            rule_id TEXT PRIMARY KEY,
            rule_version TEXT NOT NULL,
            rule_class TEXT NOT NULL,
            name TEXT NOT NULL,
            description TEXT NOT NULL,
            input_signal TEXT NOT NULL,
            condition_expr TEXT NOT NULL,
            threshold_value REAL,
            threshold_unit TEXT,
            baseline_required INTEGER NOT NULL DEFAULT 0,
            action TEXT NOT NULL,
            severity TEXT NOT NULL,
            owner TEXT NOT NULL,
            effective_date TEXT NOT NULL,
            enabled INTEGER NOT NULL DEFAULT 1
        );

        CREATE TABLE IF NOT EXISTS assessments (
            assessment_id TEXT PRIMARY KEY,
            employee_id TEXT NOT NULL,
            created_at TEXT NOT NULL,
            station_id TEXT NOT NULL,
            protocol_id TEXT NOT NULL,
            is_practice INTEGER NOT NULL DEFAULT 0,
            is_post_incident INTEGER NOT NULL DEFAULT 0,
            reassessment_number INTEGER NOT NULL DEFAULT 0,
            readiness_state TEXT NOT NULL,
            confidence TEXT NOT NULL,
            pvt_status TEXT NOT NULL,
            vision_status TEXT NOT NULL,
            context_risk TEXT NOT NULL,
            context_explanation TEXT NOT NULL,
            context_json TEXT NOT NULL,
            pvt_metrics_json TEXT NOT NULL,
            vision_metrics_json TEXT NOT NULL,
            quality_report_json TEXT NOT NULL,
            rule_evaluations_json TEXT NOT NULL,
            decision_rationale_json TEXT NOT NULL,
            trials_json TEXT NOT NULL,
            supervisor_decision TEXT,
            supervisor_actor TEXT,
            supervisor_notes TEXT,
            supervisor_decided_at TEXT,
            audit_hash TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS audit_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT NOT NULL,
            event_type TEXT NOT NULL,
            actor TEXT NOT NULL,
            employee_id TEXT,
            assessment_id TEXT,
            summary TEXT NOT NULL,
            details_json TEXT NOT NULL,
            audit_hash TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS hazards (
            hazard_id TEXT PRIMARY KEY,
            created_at TEXT NOT NULL,
            employee_id TEXT,
            station_id TEXT NOT NULL,
            category TEXT NOT NULL,
            severity TEXT NOT NULL,
            description TEXT NOT NULL,
            status TEXT NOT NULL,
            reported_by TEXT NOT NULL
        );
        """
    )

    # Seed only if empty
    count = cur.execute("SELECT COUNT(*) FROM employees").fetchone()[0]
    if count == 0:
        _seed_data(cur)

    conn.commit()
    conn.close()


def _seed_data(cur: sqlite3.Cursor) -> None:
    now = datetime.now(timezone.utc).astimezone()

    employees = [
        ("EMP-00123", "Operator A (Forklift)", "forklift_operator", "HIGH", "Site Alpha - Jakarta", "Warehouse & Logistics", "ROTATING_NIGHT", "DESKTOP_BROWSER_V1", 1, "PDP-ID-2026.1", "ACTIVE", 2),
        ("EMP-00241", "Operator B (Overhead Crane)", "crane_operator", "SAFETY_CRITICAL", "Site Alpha - Jakarta", "Heavy Lifting", "ROTATING_3_SHIFT", "DESKTOP_BROWSER_V1", 1, "PDP-ID-2026.1", "ACTIVE", 2),
        ("EMP-00318", "Operator C (Haul Truck)", "haul_truck_driver", "SAFETY_CRITICAL", "Site Beta - Kalimantan", "Pit Transport", "NIGHT_FIXED", "TOUCH_KIOSK_V1", 1, "PDP-ID-2026.1", "BASELINE_PROVISIONAL", 2),
        ("EMP-00405", "Operator D (Control Room)", "control_room_operator", "HIGH", "Site Alpha - Jakarta", "Process Control", "DAY_SHIFT", "DESKTOP_BROWSER_V1", 1, "PDP-ID-2026.1", "PRACTICE", 1),
        ("EMP-00512", "Technician E (Maintenance)", "maintenance_technician", "MEDIUM", "Site Beta - Kalimantan", "Field Maintenance", "DAY_SHIFT", "DESKTOP_BROWSER_V1", 1, "PDP-ID-2026.1", "RECALIBRATION_REQUIRED", 2),
    ]
    for e in employees:
        cur.execute(
            """
            INSERT INTO employees (
                employee_id, display_alias, job_category, risk_class, site, department,
                shift_pattern, device_class, consent_accepted, consent_version,
                baseline_status, practice_sessions_completed, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (*e, (now - timedelta(days=21)).isoformat(timespec="seconds")),
        )

    # Baselines matching the blueprint schema
    baselines = [
        (
            "EMP-00123", 4, "ACTIVE", "PVT3_v1", (now - timedelta(days=3)).isoformat(timespec="seconds"), 7, 4, 1,
            {
                "median_rt_ms": {"value": 287.0, "mad": 21.0, "iqr": 34.0, "p05": 252.0, "p95": 334.0},
                "lapse_rate": {"value": 0.031, "ci95": [0.008, 0.072]},
                "false_start_rate": {"value": 0.018, "ci95": [0.003, 0.055]},
                "perclos": {"value": 0.11, "mad": 0.04, "usable_sessions": 5},
            },
            {"job_category": "forklift_operator", "risk_class": "HIGH", "shift_pattern": "ROTATING_NIGHT", "device_class": "DESKTOP_BROWSER_V1"},
            {"approved_by": "safety_committee", "effective_from": (now - timedelta(days=10)).date().isoformat(), "next_review": (now + timedelta(days=80)).date().isoformat()},
        ),
        (
            "EMP-00241", 3, "ACTIVE", "PVT3_v1", (now - timedelta(days=2)).isoformat(timespec="seconds"), 6, 4, 1,
            {
                "median_rt_ms": {"value": 268.0, "mad": 18.0, "iqr": 29.0, "p05": 238.0, "p95": 310.0},
                "lapse_rate": {"value": 0.022, "ci95": [0.005, 0.061]},
                "false_start_rate": {"value": 0.015, "ci95": [0.002, 0.048]},
                "perclos": {"value": 0.09, "mad": 0.03, "usable_sessions": 6},
            },
            {"job_category": "crane_operator", "risk_class": "SAFETY_CRITICAL", "shift_pattern": "ROTATING_3_SHIFT", "device_class": "DESKTOP_BROWSER_V1"},
            {"approved_by": "safety_committee", "effective_from": (now - timedelta(days=8)).date().isoformat(), "next_review": (now + timedelta(days=82)).date().isoformat()},
        ),
        (
            "EMP-00318", 1, "BASELINE_PROVISIONAL", "PVT3_v1", (now - timedelta(days=1)).isoformat(timespec="seconds"), 3, 2, 1,
            {
                "median_rt_ms": {"value": 304.0, "mad": 26.0, "iqr": 42.0, "p05": 260.0, "p95": 362.0},
                "lapse_rate": {"value": 0.045, "ci95": [0.012, 0.098]},
                "false_start_rate": {"value": 0.025, "ci95": [0.005, 0.071]},
                "perclos": {"value": 0.12, "mad": 0.04, "usable_sessions": 3},
            },
            {"job_category": "haul_truck_driver", "risk_class": "SAFETY_CRITICAL", "shift_pattern": "NIGHT_FIXED", "device_class": "TOUCH_KIOSK_V1"},
            {"approved_by": "provisional_auto", "effective_from": (now - timedelta(days=1)).date().isoformat(), "next_review": (now + timedelta(days=14)).date().isoformat()},
        ),
        (
            "EMP-00512", 2, "RECALIBRATION_REQUIRED", "PVT3_v1", (now - timedelta(days=45)).isoformat(timespec="seconds"), 5, 3, 1,
            {
                "median_rt_ms": {"value": 295.0, "mad": 22.0, "iqr": 36.0, "p05": 258.0, "p95": 345.0},
                "lapse_rate": {"value": 0.035, "ci95": [0.009, 0.080]},
                "false_start_rate": {"value": 0.020, "ci95": [0.004, 0.060]},
                "perclos": {"value": 0.10, "mad": 0.03, "usable_sessions": 4},
            },
            {"job_category": "maintenance_technician", "risk_class": "MEDIUM", "shift_pattern": "DAY_SHIFT", "device_class": "DESKTOP_BROWSER_V1"},
            {"approved_by": "safety_committee", "effective_from": (now - timedelta(days=45)).date().isoformat(), "next_review": (now - timedelta(days=5)).date().isoformat()},
        ),
    ]
    for b in baselines:
        cur.execute(
            """
            INSERT INTO baselines (
                employee_id, baseline_version, status, protocol_id, created_at,
                valid_session_count, distinct_days, quality_threshold_met,
                metrics_json, context_json, governance_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                b[0], b[1], b[2], b[3], b[4], b[5], b[6], b[7],
                json.dumps(b[8]), json.dumps(b[9]), json.dumps(b[10]),
            ),
        )

    # Governed Rule Registry from Blueprint
    rules = [
        ("U-001", "1.0.0", "Universal", "Test Completion & Timing Integrity", "Test incomplete or browser focus lost multiple times", "PVT completion / focus", "completed == false OR focus_loss > 2", 2.0, "events", 0, "ASSESSMENT_UNRELIABLE", "HIGH", "safety_governance", "2026-11-01", 1),
        ("U-002", "1.0.0", "Universal", "Device Input Latency Gate", "Input latency exceeds configured maximum", "max_input_latency_ms", "max_input_latency_ms > threshold", 80.0, "ms", 0, "ASSESSMENT_UNRELIABLE", "MEDIUM", "safety_governance", "2026-11-01", 1),
        ("I-001", "1.1.0", "Individual", "Baseline-Relative Median RT Deterioration", "Current median RT > baseline median + k * baseline MAD", "median_rt_ms", "rt > base_med + k * base_mad", 2.0, "MAD_multiplier", 1, "REASSESSMENT_REQUIRED", "HIGH", "algorithmic_governed", "2026-11-15", 1),
        ("I-002", "1.1.0", "Individual", "Personal Lapse-Rate Elevation", "Current lapse rate (>=500ms) exceeds baseline P95/CI upper bound", "lapse_rate", "lapse_rate > base_upper", 0.072, "rate", 1, "REASSESSMENT_REQUIRED", "HIGH", "algorithmic_governed", "2026-11-15", 1),
        ("I-003", "1.0.0", "Individual", "False-Start Commission Spike", "Current false-start rate exceeds baseline upper bound", "false_start_rate", "false_start_rate > base_upper", 0.055, "rate", 1, "REASSESSMENT_REQUIRED", "MEDIUM", "algorithmic_governed", "2026-11-15", 1),
        ("I-004", "1.0.0", "Individual", "RT Variability Expansion", "Current MAD exceeds baseline MAD * factor", "mad_rt_ms", "mad_rt > base_mad * factor", 2.0, "multiplier", 1, "REASSESSMENT_REQUIRED", "MEDIUM", "algorithmic_governed", "2026-11-15", 1),
        ("C-001", "1.0.0", "Contextual", "Night Shift + Short Sleep Priority", "Night shift with self-reported sleep < min hours raises monitoring sensitivity (never auto-fails)", "shift_type + sleep_hours", "NIGHT AND sleep < min_h", 6.0, "hours", 0, "ELEVATE_CONTEXT_RISK", "MEDIUM", "site_safety_committee", "2026-11-10", 1),
        ("V-001", "1.0.0", "Vision", "Quality-Gated PERCLOS Elevation", "PERCLOS exceeds individual/default threshold when vision quality is adequate", "perclos", "vision_valid AND perclos > threshold", 0.20, "ratio", 0, "REASSESSMENT_REQUIRED", "MEDIUM", "safety_governance", "2026-11-10", 1),
        ("F-001", "1.0.0", "Combined", "Concordant Multimodal + High-Risk Escalation", "PVT abnormal AND Vision abnormal AND High/Safety-Critical context", "pvt + vision + context", "pvt_abn AND vis_abn AND high_risk", 1.0, "boolean", 0, "HUMAN_REVIEW", "CRITICAL", "safety_governance", "2026-11-15", 1),
        ("F-002", "1.0.0", "Combined", "Modality Conflict Resolution", "PVT normal but quality-gated Vision abnormal triggers reassessment, not unfit", "pvt + vision", "pvt_norm AND vis_abn", 1.0, "boolean", 0, "REASSESSMENT_REQUIRED", "MEDIUM", "safety_governance", "2026-11-15", 1),
    ]
    for r in rules:
        cur.execute(
            """
            INSERT INTO rules (
                rule_id, rule_version, rule_class, name, description, input_signal,
                condition_expr, threshold_value, threshold_unit, baseline_required,
                action, severity, owner, effective_date, enabled
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            r,
        )

    # Seed realistic historical assessments so Supervisor Queue & Analytics are populated
    seeded_assessments = [
        (
            "ASM-20261204-001", "EMP-00123", (now - timedelta(hours=3, minutes=15)).isoformat(timespec="seconds"),
            "STATION-01", "PVT3_v1", 0, 0, 0, "READY", "VALID_HIGH_CONFIDENCE", "NORMAL", "NORMAL", "LOW",
            "Day/early shift with 7.5h sleep and 2.0h awake; baseline active.",
            {"shift_type": "DAY", "hours_awake": 2.0, "sleep_hours_last_24h": 7.5, "sleep_quality": 4, "consecutive_shifts": 2, "hours_since_last_break": 0.0, "extended_duty": False, "task_risk_class": "HIGH"},
            {"trial_count": 28, "median_rt_ms": 284.0, "mad_rt_ms": 19.0, "iqr_rt_ms": 31.0, "p05_rt_ms": 248.0, "p95_rt_ms": 330.0, "lapse_count": 1, "lapse_rate": 0.036, "false_start_count": 0, "false_start_rate": 0.0},
            {"available": True, "source_mode": "WEBCAM_LIVE", "perclos": 0.10, "blink_rate_per_min": 14.0, "face_detected_ratio": 0.96, "illumination_score": 0.82, "landmark_stability": 0.91},
            {"overall": "VALID_HIGH_CONFIDENCE", "cognitive_quality": "VALID_HIGH_CONFIDENCE", "vision_quality": "VALID_HIGH_CONFIDENCE", "device_quality": "VALID_HIGH_CONFIDENCE", "context_quality": "VALID_HIGH_CONFIDENCE", "historical_quality": "VALID_HIGH_CONFIDENCE", "notes": []},
            [],
            ["PVT median RT (284 ms) within personal baseline (287 ± 21 ms).", "Quality-gated vision metrics normal (PERCLOS 0.10).", "Cleared as READY."],
            None, None, None, None,
        ),
        (
            "ASM-20261204-002", "EMP-00241", (now - timedelta(minutes=42)).isoformat(timespec="seconds"),
            "STATION-01", "PVT3_v1", 0, 0, 1, "HUMAN_REVIEW", "VALID_HIGH_CONFIDENCE", "ABNORMAL", "ABNORMAL", "HIGH",
            "Night shift, 14.5 hours since waking, and 4.5h self-reported sleep increase scrutiny; no automatic unfitness decision is made.",
            {"shift_type": "NIGHT", "hours_awake": 14.5, "sleep_hours_last_24h": 4.5, "sleep_quality": 2, "consecutive_shifts": 4, "hours_since_last_break": 3.5, "extended_duty": True, "task_risk_class": "SAFETY_CRITICAL"},
            {"trial_count": 26, "median_rt_ms": 342.0, "mad_rt_ms": 41.0, "iqr_rt_ms": 68.0, "p05_rt_ms": 265.0, "p95_rt_ms": 540.0, "lapse_count": 4, "lapse_rate": 0.154, "false_start_count": 2, "false_start_rate": 0.077},
            {"available": True, "source_mode": "WEBCAM_LIVE", "perclos": 0.24, "blink_rate_per_min": 21.0, "face_detected_ratio": 0.92, "illumination_score": 0.75, "landmark_stability": 0.86},
            {"overall": "VALID_HIGH_CONFIDENCE", "cognitive_quality": "VALID_HIGH_CONFIDENCE", "vision_quality": "VALID_HIGH_CONFIDENCE", "device_quality": "VALID_HIGH_CONFIDENCE", "context_quality": "VALID_HIGH_CONFIDENCE", "historical_quality": "VALID_HIGH_CONFIDENCE", "notes": []},
            [
                {"rule_id": "I-001", "rule_version": "1.1.0", "rule_class": "Individual", "triggered": True, "action": "REASSESSMENT_REQUIRED", "explanation": "Median RT 342 ms > baseline threshold 304 ms (268 + 2.0*18)."},
                {"rule_id": "I-002", "rule_version": "1.1.0", "rule_class": "Individual", "triggered": True, "action": "REASSESSMENT_REQUIRED", "explanation": "Lapse rate 15.4% > upper bound 6.1%."},
                {"rule_id": "V-001", "rule_version": "1.0.0", "rule_class": "Vision", "triggered": True, "action": "REASSESSMENT_REQUIRED", "explanation": "Quality-gated PERCLOS 0.24 > 0.20."},
                {"rule_id": "F-001", "rule_version": "1.0.0", "rule_class": "Combined", "triggered": True, "action": "HUMAN_REVIEW", "explanation": "Concordant PVT + Vision abnormality in SAFETY_CRITICAL context."},
            ],
            ["Concordant abnormal PVT (342 ms, 15.4% lapses) and elevated PERCLOS (0.24) under HIGH contextual risk.", "Escalated to HUMAN_REVIEW for supervisor decision."],
            None, None, None, None,
        ),
        (
            "ASM-20261204-003", "EMP-00318", (now - timedelta(minutes=25)).isoformat(timespec="seconds"),
            "STATION-02", "PVT3_v1", 0, 0, 0, "REASSESSMENT_REQUIRED", "VALID_LOW_CONFIDENCE", "NORMAL", "ABNORMAL", "ELEVATED",
            "Night shift with 11.0 hours awake; provisional baseline in use (wider uncertainty).",
            {"shift_type": "NIGHT", "hours_awake": 11.0, "sleep_hours_last_24h": 6.0, "sleep_quality": 3, "consecutive_shifts": 3, "hours_since_last_break": 2.0, "extended_duty": False, "task_risk_class": "SAFETY_CRITICAL"},
            {"trial_count": 27, "median_rt_ms": 312.0, "mad_rt_ms": 24.0, "iqr_rt_ms": 39.0, "p05_rt_ms": 265.0, "p95_rt_ms": 360.0, "lapse_count": 1, "lapse_rate": 0.037, "false_start_count": 0, "false_start_rate": 0.0},
            {"available": True, "source_mode": "SIMULATED", "perclos": 0.22, "blink_rate_per_min": 19.0, "face_detected_ratio": 0.88, "illumination_score": 0.68, "landmark_stability": 0.82},
            {"overall": "VALID_LOW_CONFIDENCE", "cognitive_quality": "VALID_HIGH_CONFIDENCE", "vision_quality": "VALID_LOW_CONFIDENCE", "device_quality": "VALID_HIGH_CONFIDENCE", "context_quality": "VALID_HIGH_CONFIDENCE", "historical_quality": "VALID_LOW_CONFIDENCE", "notes": ["Provisional baseline only (3 sessions)."]},
            [
                {"rule_id": "V-001", "rule_version": "1.0.0", "rule_class": "Vision", "triggered": True, "action": "REASSESSMENT_REQUIRED", "explanation": "PERCLOS 0.22 > 0.20."},
                {"rule_id": "F-002", "rule_version": "1.0.0", "rule_class": "Combined", "triggered": True, "action": "REASSESSMENT_REQUIRED", "explanation": "PVT normal but vision elevated; trigger controlled reassessment, not unfit."},
            ],
            ["PVT performance within provisional baseline, but camera PERCLOS elevated (0.22).", "Per F-002, triggered REASSESSMENT_REQUIRED (10-15 min cooldown)."],
            None, None, None, None,
        ),
    ]
    prev_h = "GENESIS"
    for a in seeded_assessments:
        h = compute_audit_hash({"assessment_id": a[0], "employee_id": a[1], "state": a[8]}, prev_h)
        prev_h = h
        cur.execute(
            """
            INSERT INTO assessments (
                assessment_id, employee_id, created_at, station_id, protocol_id,
                is_practice, is_post_incident, reassessment_number, readiness_state,
                confidence, pvt_status, vision_status, context_risk, context_explanation,
                context_json, pvt_metrics_json, vision_metrics_json, quality_report_json,
                rule_evaluations_json, decision_rationale_json, trials_json,
                supervisor_decision, supervisor_actor, supervisor_notes, supervisor_decided_at,
                audit_hash
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                a[0], a[1], a[2], a[3], a[4], a[5], a[6], a[7], a[8], a[9], a[10], a[11], a[12], a[13],
                json.dumps(a[14]), json.dumps(a[15]), json.dumps(a[16]), json.dumps(a[17]),
                json.dumps(a[18]), json.dumps(a[19]), "[]",
                a[20], a[21], a[22], a[23], h,
            ),
        )
        cur.execute(
            """
            INSERT INTO audit_logs (created_at, event_type, actor, employee_id, assessment_id, summary, details_json, audit_hash)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (a[2], "ASSESSMENT_COMPLETED", "system_engine", a[1], a[0], f"Assessment {a[0]} -> {a[8]} ({a[9]})", json.dumps({"state": a[8], "confidence": a[9]}), h),
        )

    cur.execute(
        """
        INSERT INTO hazards (hazard_id, created_at, employee_id, station_id, category, severity, description, status, reported_by)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            "HAZ-20261204-01", (now - timedelta(hours=1)).isoformat(timespec="seconds"),
            "EMP-00241", "STATION-01", "Extended Duty / Short Sleep", "HIGH",
            "Consecutive night shift #4 with <5h self-reported sleep prior to safety-critical crane operation.",
            "OPEN", "shift_supervisor_01",
        ),
    )
