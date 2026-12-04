from __future__ import annotations

import base64
import json
import uuid
from datetime import datetime, timezone
from typing import Any

import numpy as np
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from .vision_service import MODEL_PATH, VisionSessionProcessor

from .db import compute_audit_hash, get_conn, init_db, now_iso
from .engine import (
    compute_pvt_metrics,
    evaluate_context_risk,
    evaluate_rules_and_fusion,
    evaluate_signal_quality,
    wilson_ci_95,
)
from .models import (
    AssessmentResult,
    AssessmentSubmitRequest,
    BaselineTransitionRequest,
    EmployeeCreate,
    HazardReportRequest,
    RuleUpdateRequest,
    SupervisorDecisionRequest,
)

app = FastAPI(
    title="Workforce Readiness Intelligence System (WRIS) PoC",
    version="0.1.0",
    description="On-premise, privacy-preserving, quality-aware readiness decision-support API (Architecture D).",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def on_startup() -> None:
    init_db()


def _latest_audit_hash(cur: Any) -> str:
    row = cur.execute("SELECT audit_hash FROM audit_logs ORDER BY id DESC LIMIT 1").fetchone()
    return row["audit_hash"] if row else "GENESIS"


def _append_audit(
    cur: Any,
    event_type: str,
    actor: str,
    summary: str,
    details: dict[str, Any],
    employee_id: str | None = None,
    assessment_id: str | None = None,
) -> str:
    prev = _latest_audit_hash(cur)
    ts = now_iso()
    h = compute_audit_hash(
        {"ts": ts, "event_type": event_type, "actor": actor, "summary": summary, "details": details},
        prev,
    )
    cur.execute(
        """
        INSERT INTO audit_logs (created_at, event_type, actor, employee_id, assessment_id, summary, details_json, audit_hash)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (ts, event_type, actor, employee_id, assessment_id, summary, json.dumps(details), h),
    )
    return h


def _row_to_baseline(row: Any) -> dict[str, Any] | None:
    if row is None:
        return None
    return {
        "id": row["id"],
        "employee_id": row["employee_id"],
        "baseline_version": row["baseline_version"],
        "status": row["status"],
        "protocol_id": row["protocol_id"],
        "created_at": row["created_at"],
        "valid_session_count": row["valid_session_count"],
        "distinct_days": row["distinct_days"],
        "quality_threshold_met": bool(row["quality_threshold_met"]),
        "metrics": json.loads(row["metrics_json"]),
        "context": json.loads(row["context_json"]),
        "governance": json.loads(row["governance_json"]),
    }


def _row_to_assessment(row: Any) -> dict[str, Any]:
    return {
        "assessment_id": row["assessment_id"],
        "employee_id": row["employee_id"],
        "created_at": row["created_at"],
        "station_id": row["station_id"],
        "protocol_id": row["protocol_id"],
        "is_practice": bool(row["is_practice"]),
        "is_post_incident": bool(row["is_post_incident"]),
        "reassessment_number": row["reassessment_number"],
        "readiness_state": row["readiness_state"],
        "confidence": row["confidence"],
        "pvt_status": row["pvt_status"],
        "vision_status": row["vision_status"],
        "context_risk": row["context_risk"],
        "context_explanation": row["context_explanation"],
        "context": json.loads(row["context_json"]),
        "pvt_metrics": json.loads(row["pvt_metrics_json"]),
        "vision_metrics": json.loads(row["vision_metrics_json"]),
        "quality_report": json.loads(row["quality_report_json"]),
        "rule_evaluations": json.loads(row["rule_evaluations_json"]),
        "decision_rationale": json.loads(row["decision_rationale_json"]),
        "supervisor_decision": row["supervisor_decision"],
        "supervisor_actor": row["supervisor_actor"],
        "supervisor_notes": row["supervisor_notes"],
        "supervisor_decided_at": row["supervisor_decided_at"],
        "audit_hash": row["audit_hash"],
    }


@app.get("/api/health")
def health() -> dict[str, Any]:
    return {"status": "ok", "mode": "on-premise-offline", "architecture": "D", "timestamp": now_iso()}


@app.get("/api/employees")
def list_employees() -> list[dict[str, Any]]:
    conn = get_conn()
    rows = conn.execute("SELECT * FROM employees ORDER BY employee_id").fetchall()
    conn.close()
    return [
        {
            "employee_id": r["employee_id"],
            "display_alias": r["display_alias"],
            "job_category": r["job_category"],
            "risk_class": r["risk_class"],
            "site": r["site"],
            "department": r["department"],
            "shift_pattern": r["shift_pattern"],
            "device_class": r["device_class"],
            "consent_accepted": bool(r["consent_accepted"]),
            "consent_version": r["consent_version"],
            "baseline_status": r["baseline_status"],
            "practice_sessions_completed": r["practice_sessions_completed"],
            "created_at": r["created_at"],
        }
        for r in rows
    ]


@app.get("/api/vision/health")
def vision_health() -> dict[str, Any]:
    return {
        "opencv": True,
        "mediapipe_face_landmarker": MODEL_PATH.exists(),
        "model_path": MODEL_PATH.name,
        "raw_video_storage": False,
        "privacy_mode": "RAM_SLIDING_WINDOW_ONLY",
    }


@app.websocket("/ws/vision")
async def vision_websocket(websocket: WebSocket) -> None:
    await websocket.accept()
    processor = VisionSessionProcessor(window_seconds=20.0, calibration_seconds=6.0)
    try:
        while True:
            msg = await websocket.receive()
            if msg.get("type") == "websocket.disconnect":
                break
            jpeg_bytes: bytes | None = None
            if msg.get("bytes") is not None:
                jpeg_bytes = msg["bytes"]
            elif msg.get("text") is not None:
                raw_text = msg["text"]
                if raw_text.startswith("{"):
                    payload = json.loads(raw_text)
                    b64 = payload.get("frame", "")
                    if "," in b64:
                        b64 = b64.split(",", 1)[1]
                    jpeg_bytes = base64.b64decode(b64)
            if jpeg_bytes:
                telemetry = processor.process_jpeg_bytes(jpeg_bytes)
                await websocket.send_json(telemetry)
    except WebSocketDisconnect:
        pass
    finally:
        processor.close()



@app.post("/api/employees")
def create_employee(req: EmployeeCreate) -> dict[str, Any]:
    conn = get_conn()
    cur = conn.cursor()
    existing = cur.execute("SELECT employee_id FROM employees WHERE employee_id = ?", (req.employee_id,)).fetchone()
    if existing:
        conn.close()
        raise HTTPException(status_code=409, detail="Employee ID already enrolled.")
    ts = now_iso()
    cur.execute(
        """
        INSERT INTO employees (
            employee_id, display_alias, job_category, risk_class, site, department,
            shift_pattern, device_class, consent_accepted, consent_version,
            baseline_status, practice_sessions_completed, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            req.employee_id,
            req.display_alias,
            req.job_category,
            req.risk_class,
            req.site,
            req.department,
            req.shift_pattern,
            "DESKTOP_BROWSER_V1",
            1 if req.consent_accepted else 0,
            "PDP-ID-2026.1",
            "PRACTICE",
            0,
            ts,
        ),
    )
    _append_audit(
        cur,
        "EMPLOYEE_ENROLLED",
        "kiosk_enrollment",
        f"Enrolled {req.employee_id} ({req.job_category}, {req.risk_class}) into PRACTICE stage",
        {"consent_accepted": req.consent_accepted, "risk_class": req.risk_class},
        employee_id=req.employee_id,
    )
    conn.commit()
    conn.close()
    return {"employee_id": req.employee_id, "baseline_status": "PRACTICE", "created_at": ts}


@app.get("/api/employees/{employee_id}/baseline")
def get_employee_baseline(employee_id: str) -> dict[str, Any]:
    conn = get_conn()
    emp = conn.execute("SELECT * FROM employees WHERE employee_id = ?", (employee_id,)).fetchone()
    if not emp:
        conn.close()
        raise HTTPException(status_code=404, detail="Employee not found.")
    bl_rows = conn.execute(
        "SELECT * FROM baselines WHERE employee_id = ? ORDER BY baseline_version DESC",
        (employee_id,),
    ).fetchall()
    sess_rows = conn.execute(
        "SELECT assessment_id, created_at, is_practice, readiness_state, confidence, pvt_metrics_json, vision_metrics_json "
        "FROM assessments WHERE employee_id = ? ORDER BY created_at DESC LIMIT 20",
        (employee_id,),
    ).fetchall()
    conn.close()
    return {
        "employee": {
            "employee_id": emp["employee_id"],
            "display_alias": emp["display_alias"],
            "job_category": emp["job_category"],
            "risk_class": emp["risk_class"],
            "baseline_status": emp["baseline_status"],
            "practice_sessions_completed": emp["practice_sessions_completed"],
        },
        "current_baseline": _row_to_baseline(bl_rows[0]) if bl_rows else None,
        "baseline_history": [_row_to_baseline(r) for r in bl_rows],
        "recent_sessions": [
            {
                "assessment_id": r["assessment_id"],
                "created_at": r["created_at"],
                "is_practice": bool(r["is_practice"]),
                "readiness_state": r["readiness_state"],
                "confidence": r["confidence"],
                "pvt_metrics": json.loads(r["pvt_metrics_json"]),
                "vision_metrics": json.loads(r["vision_metrics_json"]),
            }
            for r in sess_rows
        ],
    }


@app.post("/api/employees/{employee_id}/baseline/transition")
def transition_baseline(employee_id: str, req: BaselineTransitionRequest) -> dict[str, Any]:
    conn = get_conn()
    cur = conn.cursor()
    emp = cur.execute("SELECT * FROM employees WHERE employee_id = ?", (employee_id,)).fetchone()
    if not emp:
        conn.close()
        raise HTTPException(status_code=404, detail="Employee not found.")

    prev_status = emp["baseline_status"]
    cur.execute("UPDATE employees SET baseline_status = ? WHERE employee_id = ?", (req.target_status, employee_id))

    latest_bl = cur.execute(
        "SELECT * FROM baselines WHERE employee_id = ? ORDER BY baseline_version DESC LIMIT 1",
        (employee_id,),
    ).fetchone()
    if latest_bl:
        gov = json.loads(latest_bl["governance_json"])
        gov["approved_by"] = req.actor
        gov["transition_reason"] = req.reason
        gov["updated_at"] = now_iso()
        cur.execute(
            "UPDATE baselines SET status = ?, governance_json = ? WHERE id = ?",
            (req.target_status, json.dumps(gov), latest_bl["id"]),
        )

    _append_audit(
        cur,
        "BASELINE_LIFECYCLE_TRANSITION",
        req.actor,
        f"Baseline for {employee_id} transitioned {prev_status} -> {req.target_status}",
        {"from": prev_status, "to": req.target_status, "reason": req.reason},
        employee_id=employee_id,
    )
    conn.commit()
    conn.close()
    return {"employee_id": employee_id, "previous_status": prev_status, "baseline_status": req.target_status}


@app.post("/api/assessments/submit", response_model=AssessmentResult)
def submit_assessment(req: AssessmentSubmitRequest) -> dict[str, Any]:
    conn = get_conn()
    cur = conn.cursor()

    emp = cur.execute("SELECT * FROM employees WHERE employee_id = ?", (req.employee_id,)).fetchone()
    if not emp:
        conn.close()
        raise HTTPException(status_code=404, detail="Employee not found.")

    rules_rows = cur.execute("SELECT * FROM rules").fetchall()
    rules_by_id = {r["rule_id"]: dict(r) for r in rules_rows}

    bl_row = cur.execute(
        "SELECT * FROM baselines WHERE employee_id = ? ORDER BY baseline_version DESC LIMIT 1",
        (req.employee_id,),
    ).fetchone()
    baseline = _row_to_baseline(bl_row)
    baseline_status = emp["baseline_status"]

    # Count abnormal/reassessment attempts in last 12 hours (current shift)
    today_prefix = datetime.now(timezone.utc).astimezone().date().isoformat()
    prior_reassess = cur.execute(
        """
        SELECT COUNT(*) FROM assessments
        WHERE employee_id = ? AND created_at LIKE ? AND is_practice = 0
          AND readiness_state IN ('REASSESSMENT_REQUIRED', 'HUMAN_REVIEW')
        """,
        (req.employee_id, f"{today_prefix}%"),
    ).fetchone()[0]

    pvt_metrics = compute_pvt_metrics(req.trials)
    quality = evaluate_signal_quality(
        completed=req.completed,
        trials=req.trials,
        pvt_metrics=pvt_metrics,
        focus_loss_count=req.browser_focus_loss_count,
        max_input_latency_ms=req.max_input_latency_ms,
        vision=req.vision,
        baseline_status=baseline_status,  # type: ignore[arg-type]
        rules_by_id=rules_by_id,
    )
    context_risk, context_explanation, c001_triggered = evaluate_context_risk(req.context, rules_by_id)
    pvt_status, vision_status, readiness_state, rule_evals, rationale = evaluate_rules_and_fusion(
        pvt_metrics=pvt_metrics,
        vision=req.vision,
        quality=quality,
        ctx=req.context,
        context_risk=context_risk,
        c001_triggered=c001_triggered,
        baseline=baseline,
        baseline_status=baseline_status,  # type: ignore[arg-type]
        rules_by_id=rules_by_id,
        prior_abnormal_reassessments_today=prior_reassess,
        is_practice=req.is_practice,
    )

    ts = now_iso()
    assessment_id = f"ASM-{datetime.now().strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"
    vision_dict = req.vision.model_dump()
    quality_dict = quality.model_dump()
    rule_evals_dict = [r.model_dump() for r in rule_evals]

    audit_hash = _append_audit(
        cur,
        "ASSESSMENT_COMPLETED",
        req.station_id,
        f"Assessment {assessment_id} for {req.employee_id} -> {readiness_state} ({quality.overall})",
        {
            "is_practice": req.is_practice,
            "pvt_status": pvt_status,
            "vision_status": vision_status,
            "context_risk": context_risk,
            "readiness_state": readiness_state,
        },
        employee_id=req.employee_id,
        assessment_id=assessment_id,
    )

    cur.execute(
        """
        INSERT INTO assessments (
            assessment_id, employee_id, created_at, station_id, protocol_id,
            is_practice, is_post_incident, reassessment_number, readiness_state,
            confidence, pvt_status, vision_status, context_risk, context_explanation,
            context_json, pvt_metrics_json, vision_metrics_json, quality_report_json,
            rule_evaluations_json, decision_rationale_json, trials_json, audit_hash
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            assessment_id,
            req.employee_id,
            ts,
            req.station_id,
            req.protocol_id,
            1 if req.is_practice else 0,
            1 if req.is_post_incident else 0,
            prior_reassess if not req.is_practice else 0,
            readiness_state,
            quality.overall,
            pvt_status,
            vision_status,
            context_risk,
            context_explanation,
            json.dumps(req.context.model_dump()),
            json.dumps(pvt_metrics),
            json.dumps(vision_dict),
            json.dumps(quality_dict),
            json.dumps(rule_evals_dict),
            json.dumps(rationale),
            json.dumps([t.model_dump() for t in req.trials]),
            audit_hash,
        ),
    )

    # Baseline lifecycle progression (never update baseline with practice, invalid, abnormal, or post-incident sessions)
    if req.is_practice:
        new_practice_count = emp["practice_sessions_completed"] + 1
        new_status = baseline_status
        if baseline_status == "PRACTICE" and new_practice_count >= 2:
            new_status = "BASELINE_PENDING"
        cur.execute(
            "UPDATE employees SET practice_sessions_completed = ?, baseline_status = ? WHERE employee_id = ?",
            (new_practice_count, new_status, req.employee_id),
        )
    elif (
        not req.is_post_incident
        and readiness_state in ("READY", "READY_WITH_LIMITATION")
        and quality.cognitive_quality != "INVALID"
        and baseline_status in ("BASELINE_PENDING", "BASELINE_PROVISIONAL", "BASELINE_VALIDATED", "ACTIVE")
    ):
        _recompute_baseline_from_valid_sessions(cur, emp, req.protocol_id)

    conn.commit()
    row = cur.execute("SELECT * FROM assessments WHERE assessment_id = ?", (assessment_id,)).fetchone()
    conn.close()
    return _row_to_assessment(row)


def _recompute_baseline_from_valid_sessions(cur: Any, emp: Any, protocol_id: str) -> None:
    emp_id = emp["employee_id"]
    rows = cur.execute(
        """
        SELECT created_at, pvt_metrics_json, vision_metrics_json, quality_report_json
        FROM assessments
        WHERE employee_id = ? AND is_practice = 0 AND is_post_incident = 0
          AND readiness_state IN ('READY', 'READY_WITH_LIMITATION')
        ORDER BY created_at DESC LIMIT 15
        """,
        (emp_id,),
    ).fetchall()
    if not rows:
        return

    med_rts = []
    total_trials = 0
    total_lapses = 0
    total_fs = 0
    perclos_vals = []
    days = set()

    for r in rows:
        pm = json.loads(r["pvt_metrics_json"])
        vm = json.loads(r["vision_metrics_json"])
        qr = json.loads(r["quality_report_json"])
        if pm.get("median_rt_ms", 0) > 0:
            med_rts.append(float(pm["median_rt_ms"]))
        total_trials += int(pm.get("trial_count", 0))
        total_lapses += int(pm.get("lapse_count", 0))
        total_fs += int(pm.get("false_start_count", 0))
        if vm.get("available") and qr.get("vision_quality") in ("VALID_HIGH_CONFIDENCE", "VALID_LOW_CONFIDENCE") and vm.get("perclos") is not None:
            perclos_vals.append(float(vm["perclos"]))
        days.add(r["created_at"][:10])

    if not med_rts:
        return

    arr = np.array(med_rts, dtype=float)
    med = float(np.median(arr))
    mad = float(np.median(np.abs(arr - med))) if len(arr) > 1 else 20.0
    mad = max(12.0, mad)
    q25, q75 = np.percentile(arr, [25, 75])
    p05 = float(np.percentile(arr, 5))
    p95 = float(np.percentile(arr, 95))

    lapse_rate = (total_lapses / total_trials) if total_trials > 0 else 0.0
    fs_rate = (total_fs / total_trials) if total_trials > 0 else 0.0

    perclos_med = float(np.median(perclos_vals)) if perclos_vals else 0.11
    perclos_mad = float(np.median(np.abs(np.array(perclos_vals) - perclos_med))) if len(perclos_vals) > 1 else 0.04

    valid_count = len(rows)
    distinct_days = len(days)
    current_status = emp["baseline_status"]
    new_status = current_status
    if current_status == "BASELINE_PENDING" and valid_count >= 3:
        new_status = "BASELINE_PROVISIONAL"
    elif current_status == "BASELINE_PROVISIONAL" and valid_count >= 5 and distinct_days >= 2:
        new_status = "BASELINE_VALIDATED"

    latest_bl = cur.execute(
        "SELECT MAX(baseline_version) FROM baselines WHERE employee_id = ?", (emp_id,)
    ).fetchone()[0]
    next_ver = (latest_bl or 0) + 1

    metrics_obj = {
        "median_rt_ms": {"value": round(med, 1), "mad": round(mad, 1), "iqr": round(float(q75 - q25), 1), "p05": round(p05, 1), "p95": round(p95, 1)},
        "lapse_rate": {"value": round(lapse_rate, 4), "ci95": wilson_ci_95(total_lapses, total_trials)},
        "false_start_rate": {"value": round(fs_rate, 4), "ci95": wilson_ci_95(total_fs, total_trials)},
        "perclos": {"value": round(perclos_med, 3), "mad": round(max(0.02, perclos_mad), 3), "usable_sessions": len(perclos_vals)},
    }
    ctx_obj = {
        "job_category": emp["job_category"],
        "risk_class": emp["risk_class"],
        "shift_pattern": emp["shift_pattern"],
        "device_class": emp["device_class"],
    }
    gov_obj = {
        "approved_by": "auto_provisional" if new_status != "ACTIVE" else "safety_committee",
        "effective_from": now_iso()[:10],
        "next_review": "2027-03-04",
    }

    cur.execute(
        """
        INSERT INTO baselines (
            employee_id, baseline_version, status, protocol_id, created_at,
            valid_session_count, distinct_days, quality_threshold_met,
            metrics_json, context_json, governance_json
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            emp_id, next_ver, new_status, protocol_id, now_iso(),
            valid_count, distinct_days, 1 if valid_count >= 3 else 0,
            json.dumps(metrics_obj), json.dumps(ctx_obj), json.dumps(gov_obj),
        ),
    )
    if new_status != current_status:
        cur.execute("UPDATE employees SET baseline_status = ? WHERE employee_id = ?", (new_status, emp_id))


@app.get("/api/assessments")
def list_assessments(limit: int = 50, state: str | None = None) -> list[dict[str, Any]]:
    conn = get_conn()
    if state:
        rows = conn.execute(
            "SELECT * FROM assessments WHERE readiness_state = ? ORDER BY created_at DESC LIMIT ?",
            (state, limit),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM assessments ORDER BY created_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
    conn.close()
    return [_row_to_assessment(r) for r in rows]


@app.post("/api/assessments/{assessment_id}/supervisor-decision")
def record_supervisor_decision(assessment_id: str, req: SupervisorDecisionRequest) -> dict[str, Any]:
    conn = get_conn()
    cur = conn.cursor()
    row = cur.execute("SELECT * FROM assessments WHERE assessment_id = ?", (assessment_id,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="Assessment not found.")

    ts = now_iso()
    new_state = "READY" if req.decision in ("CLEARED_FOR_DUTY", "MANUAL_FALLBACK_READY") else "CLOSED"
    cur.execute(
        """
        UPDATE assessments
        SET readiness_state = ?, supervisor_decision = ?, supervisor_actor = ?,
            supervisor_notes = ?, supervisor_decided_at = ?
        WHERE assessment_id = ?
        """,
        (new_state, req.decision, req.actor, f"[{req.reason_code}] {req.notes}".strip(), ts, assessment_id),
    )
    _append_audit(
        cur,
        "SUPERVISOR_DECISION",
        req.actor,
        f"Supervisor {req.actor} recorded {req.decision} ({req.reason_code}) for {assessment_id}",
        {"decision": req.decision, "reason_code": req.reason_code, "notes": req.notes, "new_state": new_state},
        employee_id=row["employee_id"],
        assessment_id=assessment_id,
    )
    conn.commit()
    updated = cur.execute("SELECT * FROM assessments WHERE assessment_id = ?", (assessment_id,)).fetchone()
    conn.close()
    return _row_to_assessment(updated)


@app.get("/api/rules")
def list_rules() -> list[dict[str, Any]]:
    conn = get_conn()
    rows = conn.execute("SELECT * FROM rules ORDER BY rule_id").fetchall()
    conn.close()
    return [dict(r) | {"enabled": bool(r["enabled"]), "baseline_required": bool(r["baseline_required"])} for r in rows]


@app.patch("/api/rules/{rule_id}")
def update_rule(rule_id: str, req: RuleUpdateRequest) -> dict[str, Any]:
    conn = get_conn()
    cur = conn.cursor()
    row = cur.execute("SELECT * FROM rules WHERE rule_id = ?", (rule_id,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="Rule not found.")

    enabled = row["enabled"] if req.enabled is None else (1 if req.enabled else 0)
    thresh = row["threshold_value"] if req.threshold_value is None else req.threshold_value

    # Bump patch version on governed edit
    parts = row["rule_version"].split(".")
    try:
        new_ver = f"{parts[0]}.{parts[1]}.{int(parts[2]) + 1}"
    except Exception:
        new_ver = row["rule_version"]

    cur.execute(
        "UPDATE rules SET enabled = ?, threshold_value = ?, rule_version = ? WHERE rule_id = ?",
        (enabled, thresh, new_ver, rule_id),
    )
    _append_audit(
        cur,
        "RULE_UPDATED",
        req.updated_by,
        f"Rule {rule_id} updated to v{new_ver} (enabled={bool(enabled)}, threshold={thresh})",
        {"rule_id": rule_id, "enabled": bool(enabled), "threshold_value": thresh, "version": new_ver},
    )
    conn.commit()
    updated = cur.execute("SELECT * FROM rules WHERE rule_id = ?", (rule_id,)).fetchone()
    conn.close()
    return dict(updated) | {"enabled": bool(updated["enabled"]), "baseline_required": bool(updated["baseline_required"])}


@app.get("/api/analytics")
def get_analytics() -> dict[str, Any]:
    conn = get_conn()
    assessments = conn.execute("SELECT * FROM assessments WHERE is_practice = 0").fetchall()
    hazards = conn.execute("SELECT * FROM hazards ORDER BY created_at DESC").fetchall()
    employees = conn.execute("SELECT baseline_status FROM employees").fetchall()
    conn.close()

    total = len(assessments)
    state_counts: dict[str, int] = {}
    conf_counts: dict[str, int] = {}
    high_conf = 0
    reassess_count = 0
    human_review_count = 0
    supervisor_cleared_count = 0
    rts = []

    for a in assessments:
        st = a["readiness_state"]
        cf = a["confidence"]
        state_counts[st] = state_counts.get(st, 0) + 1
        conf_counts[cf] = conf_counts.get(cf, 0) + 1
        if cf == "VALID_HIGH_CONFIDENCE":
            high_conf += 1
        if st == "REASSESSMENT_REQUIRED":
            reassess_count += 1
        if st == "HUMAN_REVIEW":
            human_review_count += 1
        if a["supervisor_decision"] in ("CLEARED_FOR_DUTY", "MANUAL_FALLBACK_READY"):
            supervisor_cleared_count += 1
        pm = json.loads(a["pvt_metrics_json"])
        if pm.get("median_rt_ms", 0) > 0:
            rts.append(float(pm["median_rt_ms"]))

    baseline_dist: dict[str, int] = {}
    for e in employees:
        bs = e["baseline_status"]
        baseline_dist[bs] = baseline_dist.get(bs, 0) + 1

    return {
        "total_operational_assessments": total,
        "valid_high_confidence_rate": round(high_conf / total, 3) if total else 0.0,
        "reassessment_rate": round(reassess_count / total, 3) if total else 0.0,
        "pending_human_review": human_review_count,
        "supervisor_override_cleared": supervisor_cleared_count,
        "median_fleet_rt_ms": round(float(np.median(rts)), 1) if rts else 0.0,
        "state_distribution": state_counts,
        "confidence_distribution": conf_counts,
        "baseline_lifecycle_distribution": baseline_dist,
        "open_hazards": sum(1 for h in hazards if h["status"] == "OPEN"),
        "hazards": [dict(h) for h in hazards],
    }


@app.post("/api/hazards")
def create_hazard(req: HazardReportRequest) -> dict[str, Any]:
    conn = get_conn()
    cur = conn.cursor()
    hid = f"HAZ-{datetime.now().strftime('%Y%m%d')}-{uuid.uuid4().hex[:4].upper()}"
    ts = now_iso()
    cur.execute(
        """
        INSERT INTO hazards (hazard_id, created_at, employee_id, station_id, category, severity, description, status, reported_by)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (hid, ts, req.employee_id, req.station_id, req.category, req.severity, req.description, "OPEN", req.reported_by),
    )
    _append_audit(
        cur,
        "FRMS_HAZARD_REPORTED",
        req.reported_by,
        f"FRMS Hazard {hid} ({req.severity}): {req.category}",
        req.model_dump(),
        employee_id=req.employee_id,
    )
    conn.commit()
    conn.close()
    return {"hazard_id": hid, "created_at": ts, "status": "OPEN"}


@app.get("/api/audit-logs")
def list_audit_logs(limit: int = 80) -> list[dict[str, Any]]:
    conn = get_conn()
    rows = conn.execute("SELECT * FROM audit_logs ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    conn.close()
    return [
        {
            "id": r["id"],
            "created_at": r["created_at"],
            "event_type": r["event_type"],
            "actor": r["actor"],
            "employee_id": r["employee_id"],
            "assessment_id": r["assessment_id"],
            "summary": r["summary"],
            "details": json.loads(r["details_json"]),
            "audit_hash": r["audit_hash"],
        }
        for r in rows
    ]


@app.get("/api/vision/health")
def vision_health() -> dict[str, Any]:
    return {
        "opencv": True,
        "mediapipe_face_landmarker": MODEL_PATH.exists(),
        "model_path": MODEL_PATH.name,
        "raw_video_storage": False,
        "privacy_mode": "RAM_SLIDING_WINDOW_ONLY",
    }


@app.websocket("/ws/vision")
async def vision_websocket(websocket: WebSocket) -> None:
    await websocket.accept()
    processor = VisionSessionProcessor(window_seconds=20.0, calibration_seconds=6.0)
    try:
        while True:
            msg = await websocket.receive()
            if msg.get("type") == "websocket.disconnect":
                break
            jpeg_bytes: bytes | None = None
            if msg.get("bytes") is not None:
                jpeg_bytes = msg["bytes"]
            elif msg.get("text") is not None:
                raw_text = msg["text"]
                if raw_text.startswith("{"):
                    payload = json.loads(raw_text)
                    b64 = payload.get("frame", "")
                    if "," in b64:
                        b64 = b64.split(",", 1)[1]
                    jpeg_bytes = base64.b64decode(b64)
            if jpeg_bytes:
                telemetry = processor.process_jpeg_bytes(jpeg_bytes)
                await websocket.send_json(telemetry)
    except WebSocketDisconnect:
        pass
    finally:
        processor.close()

