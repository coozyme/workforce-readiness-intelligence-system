from __future__ import annotations

import math
from typing import Any

import numpy as np

from .models import (
    BaselineStatus,
    ContextInput,
    ContextRiskLevel,
    ModalityStatus,
    RuleEvaluationItem,
    SignalQualityLevel,
    SignalQualityReport,
    TrialRecord,
    VisionMetricsInput,
)

# Minimum valid trials required for a reliable cognitive PVT evaluation
MIN_VALID_TRIALS = 5


def wilson_ci_95(successes: int, total: int) -> list[float]:
    """Compute 95% Wilson score confidence interval for low-count rates."""
    if total <= 0:
        return [0.0, 1.0]
    z = 1.96
    p = successes / total
    denom = 1.0 + (z * z) / total
    center = (p + (z * z) / (2.0 * total)) / denom
    half = (z * math.sqrt((p * (1.0 - p) + (z * z) / (4.0 * total)) / total)) / denom
    return [round(max(0.0, center - half), 4), round(min(1.0, center + half), 4)]


def compute_pvt_metrics(trials: list[TrialRecord]) -> dict[str, Any]:
    """Compute robust PVT summary statistics (median, MAD, IQR, P05, P95, lapses, false starts)."""
    n_trials = len(trials)
    valid_rts = [
        t.rt_ms
        for t in trials
        if t.rt_ms is not None and not t.is_false_start and not t.is_omission and t.rt_ms >= 100.0
    ]
    lapse_count = sum(1 for t in trials if t.is_lapse or (t.rt_ms is not None and t.rt_ms >= 500.0))
    false_start_count = sum(1 for t in trials if t.is_false_start or (t.rt_ms is not None and t.rt_ms < 100.0))
    omission_count = sum(1 for t in trials if t.is_omission)

    if valid_rts:
        arr = np.array(valid_rts, dtype=float)
        median_rt = float(np.median(arr))
        mad_rt = float(np.median(np.abs(arr - median_rt)))
        q25, q75 = np.percentile(arr, [25, 75])
        iqr_rt = float(q75 - q25)
        p05_rt = float(np.percentile(arr, 5))
        p95_rt = float(np.percentile(arr, 95))
        mean_rt = float(np.mean(arr))
    else:
        median_rt = 0.0
        mad_rt = 0.0
        iqr_rt = 0.0
        p05_rt = 0.0
        p95_rt = 0.0
        mean_rt = 0.0

    lapse_rate = (lapse_count / n_trials) if n_trials > 0 else 0.0
    false_start_rate = (false_start_count / n_trials) if n_trials > 0 else 0.0

    return {
        "trial_count": n_trials,
        "valid_rt_count": len(valid_rts),
        "median_rt_ms": round(median_rt, 1),
        "mad_rt_ms": round(mad_rt, 1),
        "iqr_rt_ms": round(iqr_rt, 1),
        "mean_rt_ms": round(mean_rt, 1),
        "p05_rt_ms": round(p05_rt, 1),
        "p95_rt_ms": round(p95_rt, 1),
        "lapse_count": lapse_count,
        "lapse_rate": round(lapse_rate, 4),
        "lapse_rate_ci95": wilson_ci_95(lapse_count, n_trials),
        "false_start_count": false_start_count,
        "false_start_rate": round(false_start_rate, 4),
        "false_start_rate_ci95": wilson_ci_95(false_start_count, n_trials),
        "omission_count": omission_count,
    }


def evaluate_signal_quality(
    completed: bool,
    trials: list[TrialRecord],
    pvt_metrics: dict[str, Any],
    focus_loss_count: int,
    max_input_latency_ms: float,
    vision: VisionMetricsInput,
    baseline_status: BaselineStatus,
    rules_by_id: dict[str, dict[str, Any]],
) -> SignalQualityReport:
    """
    Evaluate 6 quality dimensions independently.
    Critical rule: low confidence reduces decision certainty, never auto-increases risk severity.
    """
    notes: list[str] = []

    # 1. Cognitive quality
    u001_thresh = float(rules_by_id.get("U-001", {}).get("threshold_value") or 2.0)
    u001_enabled = bool(rules_by_id.get("U-001", {}).get("enabled", 1))
    if not completed or len(trials) < MIN_VALID_TRIALS or pvt_metrics["valid_rt_count"] < 3:
        cog_q: SignalQualityLevel = "INVALID"
        notes.append("PVT incomplete or insufficient valid trials.")
    elif u001_enabled and focus_loss_count > u001_thresh:
        cog_q = "INVALID"
        notes.append(f"Browser focus lost {focus_loss_count} times (> {int(u001_thresh)} limit).")
    elif pvt_metrics["false_start_rate"] > 0.35:
        cog_q = "INVALID"
        notes.append("Excessive false starts (>35%) indicate non-compliant or anticipatory responding.")
    elif focus_loss_count > 0:
        cog_q = "VALID_LOW_CONFIDENCE"
        notes.append(f"Minor browser focus interruption ({focus_loss_count}x) lowered cognitive confidence.")
    else:
        cog_q = "VALID_HIGH_CONFIDENCE"

    # 2. Device quality
    u002_thresh = float(rules_by_id.get("U-002", {}).get("threshold_value") or 80.0)
    u002_enabled = bool(rules_by_id.get("U-002", {}).get("enabled", 1))
    if u002_enabled and max_input_latency_ms > u002_thresh:
        dev_q: SignalQualityLevel = "INVALID"
        notes.append(f"Device input latency ({max_input_latency_ms:.0f} ms) exceeded {u002_thresh:.0f} ms gate.")
    elif max_input_latency_ms > 45.0:
        dev_q = "VALID_LOW_CONFIDENCE"
        notes.append(f"Elevated input latency ({max_input_latency_ms:.0f} ms) noted.")
    else:
        dev_q = "VALID_HIGH_CONFIDENCE"

    # 3. Vision quality (never penalizes unavailable or occluded feed as fatigue)
    if not vision.available or vision.source_mode == "UNAVAILABLE":
        vis_q: SignalQualityLevel = "UNAVAILABLE"
        notes.append("Camera feed unavailable; vision modality excluded without penalty.")
    elif (
        vision.occlusion_detected
        or vision.face_detected_ratio < 0.65
        or vision.illumination_score < 0.08
        or vision.illumination_score > 0.96
        or vision.perclos is None
    ):
        vis_q = "UNCERTAIN"
        notes.append("Face occlusion or low detection ratio; vision signal gated out as UNCERTAIN.")
    elif vision.illumination_score < 0.40 or vision.landmark_stability < 0.65:
        vis_q = "VALID_LOW_CONFIDENCE"
        notes.append("Suboptimal illumination or landmark stability; vision weight reduced.")
    else:
        vis_q = "VALID_HIGH_CONFIDENCE"

    # 4. Context quality
    ctx_q: SignalQualityLevel = "VALID_HIGH_CONFIDENCE"

    # 5. Historical / baseline quality
    if baseline_status == "ACTIVE":
        hist_q: SignalQualityLevel = "VALID_HIGH_CONFIDENCE"
    elif baseline_status in ("BASELINE_PROVISIONAL", "BASELINE_VALIDATED"):
        hist_q = "VALID_LOW_CONFIDENCE"
        notes.append(f"Baseline is {baseline_status}; wider uncertainty applied.")
    else:
        hist_q = "UNCERTAIN"
        notes.append(f"Employee baseline status is {baseline_status}; standard protocol thresholds used.")

    # Overall confidence
    if cog_q == "INVALID" or dev_q == "INVALID":
        overall: SignalQualityLevel = "INVALID"
    elif cog_q == "VALID_LOW_CONFIDENCE" or dev_q == "VALID_LOW_CONFIDENCE" or hist_q in ("VALID_LOW_CONFIDENCE", "UNCERTAIN"):
        overall = "VALID_LOW_CONFIDENCE"
    elif vis_q in ("UNAVAILABLE", "UNCERTAIN", "VALID_LOW_CONFIDENCE"):
        # Unavailable/uncertain camera does not invalidate a valid PVT
        overall = "VALID_HIGH_CONFIDENCE" if hist_q == "VALID_HIGH_CONFIDENCE" else "VALID_LOW_CONFIDENCE"
    else:
        overall = "VALID_HIGH_CONFIDENCE"

    return SignalQualityReport(
        overall=overall,
        cognitive_quality=cog_q,
        vision_quality=vis_q,
        device_quality=dev_q,
        context_quality=ctx_q,
        historical_quality=hist_q,
        notes=notes,
    )


def evaluate_context_risk(
    ctx: ContextInput,
    rules_by_id: dict[str, dict[str, Any]],
) -> tuple[ContextRiskLevel, str, bool]:
    """
    Compute contextual risk-prioritization score (LOW, ELEVATED, HIGH).
    Context modifies assessment priority and escalation, never auto-declares unfit.
    """
    score = 0
    reasons: list[str] = []

    c001_min_sleep = float(rules_by_id.get("C-001", {}).get("threshold_value") or 6.0)
    c001_enabled = bool(rules_by_id.get("C-001", {}).get("enabled", 1))

    if ctx.shift_type == "NIGHT":
        score += 2
        reasons.append("night shift")
    elif ctx.shift_type == "SWING":
        score += 1
        reasons.append("swing shift")

    if ctx.hours_awake >= 14.0:
        score += 2
        reasons.append(f"{ctx.hours_awake:.1f}h since waking")
    elif ctx.hours_awake >= 10.0:
        score += 1
        reasons.append(f"{ctx.hours_awake:.1f}h since waking")

    if ctx.sleep_hours_last_24h < c001_min_sleep:
        score += 2
        reasons.append(f"short self-reported sleep ({ctx.sleep_hours_last_24h:.1f}h)")

    if ctx.consecutive_shifts >= 4:
        score += 1
        reasons.append(f"{ctx.consecutive_shifts} consecutive shifts")

    if ctx.extended_duty:
        score += 1
        reasons.append("extended duty")

    if ctx.hours_since_last_break >= 4.0:
        score += 1
        reasons.append(f"{ctx.hours_since_last_break:.1f}h since break")

    c001_triggered = bool(c001_enabled and ctx.shift_type == "NIGHT" and ctx.sleep_hours_last_24h < c001_min_sleep)

    if score >= 4 or (score >= 3 and ctx.task_risk_class in ("HIGH", "SAFETY_CRITICAL")):
        level: ContextRiskLevel = "HIGH"
    elif score >= 2:
        level = "ELEVATED"
    else:
        level = "LOW"

    if reasons:
        explanation = (
            f"Contextual factors ({', '.join(reasons)}) indicate {level} priority for {ctx.task_risk_class} task; "
            "no automatic unfitness decision is made."
        )
    else:
        explanation = f"Contextual risk is LOW for {ctx.task_risk_class} task."

    return level, explanation, c001_triggered


def evaluate_rules_and_fusion(
    pvt_metrics: dict[str, Any],
    vision: VisionMetricsInput,
    quality: SignalQualityReport,
    ctx: ContextInput,
    context_risk: ContextRiskLevel,
    c001_triggered: bool,
    baseline: dict[str, Any] | None,
    baseline_status: BaselineStatus,
    rules_by_id: dict[str, dict[str, Any]],
    prior_abnormal_reassessments_today: int,
    is_practice: bool,
) -> tuple[ModalityStatus, ModalityStatus, str, list[RuleEvaluationItem], list[str]]:
    """
    Staged, explainable multimodal fusion & governed rule evaluation.
    Returns: (pvt_status, vision_status, readiness_state, rule_evaluations, rationale)
    """
    evals: list[RuleEvaluationItem] = []
    rationale: list[str] = []

    # Practice sessions never produce operational unfitness/escalation
    if is_practice:
        rationale.append("Familiarization/practice session recorded; excluded from operational baseline and readiness gating.")
        return "NORMAL", "UNAVAILABLE" if not vision.available else "NORMAL", "READY", evals, rationale

    # Stage 1: Universal quality gates (U-001, U-002)
    u001 = rules_by_id.get("U-001", {})
    u002 = rules_by_id.get("U-002", {})
    if quality.cognitive_quality == "INVALID":
        evals.append(
            RuleEvaluationItem(
                rule_id="U-001",
                rule_version=u001.get("rule_version", "1.0.0"),
                rule_class="Universal",
                triggered=True,
                action="ASSESSMENT_UNRELIABLE",
                explanation="PVT completion or timing/focus integrity failed; no readiness inference made.",
            )
        )
        rationale.append("Assessment marked ASSESSMENT_UNRELIABLE due to invalid cognitive test quality; use supervisor manual fallback.")
        return "INVALID", "UNAVAILABLE" if quality.vision_quality == "UNAVAILABLE" else "UNCERTAIN", "ASSESSMENT_UNRELIABLE", evals, rationale

    if quality.device_quality == "INVALID":
        evals.append(
            RuleEvaluationItem(
                rule_id="U-002",
                rule_version=u002.get("rule_version", "1.0.0"),
                rule_class="Universal",
                triggered=True,
                action="ASSESSMENT_UNRELIABLE",
                explanation="Device input latency exceeded governed threshold.",
            )
        )
        rationale.append("Assessment marked ASSESSMENT_UNRELIABLE due to device input latency; use supervisor manual fallback.")
        return "INVALID", "UNAVAILABLE" if quality.vision_quality == "UNAVAILABLE" else "UNCERTAIN", "ASSESSMENT_UNRELIABLE", evals, rationale

    # Stage 2: Interpret PVT against individual baseline (or standard provisional fallback)
    has_active_or_prov = baseline is not None and baseline_status in ("ACTIVE", "BASELINE_VALIDATED", "BASELINE_PROVISIONAL")
    if has_active_or_prov and baseline is not None:
        bm = baseline["metrics"]
        base_med = float(bm["median_rt_ms"]["value"])
        base_mad = max(10.0, float(bm["median_rt_ms"]["mad"]))
        base_lapse_upper = float(bm["lapse_rate"]["ci95"][1])
        base_fs_upper = float(bm["false_start_rate"]["ci95"][1])
        base_perclos = float(bm.get("perclos", {}).get("value", 0.12))
    else:
        # Standard fallback bounds (wider uncertainty)
        base_med = 310.0
        base_mad = 30.0
        base_lapse_upper = 0.12
        base_fs_upper = 0.10
        base_perclos = 0.12

    pvt_abnormal_reasons: list[str] = []

    # I-001: Median RT > base_med + k * base_mad
    i001 = rules_by_id.get("I-001", {})
    if i001.get("enabled", 1):
        k = float(i001.get("threshold_value") or 2.0)
        # Wider margin if provisional
        if baseline_status == "BASELINE_PROVISIONAL":
            k += 0.5
        rt_thresh = base_med + k * base_mad
        trig = pvt_metrics["median_rt_ms"] > rt_thresh
        evals.append(
            RuleEvaluationItem(
                rule_id="I-001",
                rule_version=i001.get("rule_version", "1.1.0"),
                rule_class="Individual",
                triggered=trig,
                action="REASSESSMENT_REQUIRED" if trig else None,
                explanation=f"Median RT {pvt_metrics['median_rt_ms']:.1f} ms vs threshold {rt_thresh:.1f} ms (base {base_med:.0f} + {k:.1f}×{base_mad:.0f}).",
            )
        )
        if trig:
            pvt_abnormal_reasons.append(f"Median RT ({pvt_metrics['median_rt_ms']:.0f} ms) > personal threshold ({rt_thresh:.0f} ms)")

    # I-002: Lapse rate > baseline upper bound (or governed threshold)
    i002 = rules_by_id.get("I-002", {})
    if i002.get("enabled", 1):
        lapse_thresh = max(base_lapse_upper, float(i002.get("threshold_value") or 0.072))
        trig = pvt_metrics["lapse_rate"] > lapse_thresh
        evals.append(
            RuleEvaluationItem(
                rule_id="I-002",
                rule_version=i002.get("rule_version", "1.1.0"),
                rule_class="Individual",
                triggered=trig,
                action="REASSESSMENT_REQUIRED" if trig else None,
                explanation=f"Lapse rate {pvt_metrics['lapse_rate']*100:.1f}% vs threshold {lapse_thresh*100:.1f}%.",
            )
        )
        if trig:
            pvt_abnormal_reasons.append(f"Lapse rate ({pvt_metrics['lapse_rate']*100:.1f}%) > {lapse_thresh*100:.1f}%")

    # I-003: False start rate
    i003 = rules_by_id.get("I-003", {})
    if i003.get("enabled", 1):
        fs_thresh = max(base_fs_upper, float(i003.get("threshold_value") or 0.055))
        trig = pvt_metrics["false_start_rate"] > fs_thresh
        evals.append(
            RuleEvaluationItem(
                rule_id="I-003",
                rule_version=i003.get("rule_version", "1.0.0"),
                rule_class="Individual",
                triggered=trig,
                action="REASSESSMENT_REQUIRED" if trig else None,
                explanation=f"False-start rate {pvt_metrics['false_start_rate']*100:.1f}% vs threshold {fs_thresh*100:.1f}%.",
            )
        )
        if trig:
            pvt_abnormal_reasons.append(f"False-start rate ({pvt_metrics['false_start_rate']*100:.1f}%) > {fs_thresh*100:.1f}%")

    # I-004: RT variability (MAD)
    i004 = rules_by_id.get("I-004", {})
    if i004.get("enabled", 1):
        mad_factor = float(i004.get("threshold_value") or 2.0)
        mad_thresh = base_mad * mad_factor
        trig = pvt_metrics["mad_rt_ms"] > mad_thresh
        evals.append(
            RuleEvaluationItem(
                rule_id="I-004",
                rule_version=i004.get("rule_version", "1.0.0"),
                rule_class="Individual",
                triggered=trig,
                action="REASSESSMENT_REQUIRED" if trig else None,
                explanation=f"RT MAD {pvt_metrics['mad_rt_ms']:.1f} ms vs threshold {mad_thresh:.1f} ms.",
            )
        )
        if trig:
            pvt_abnormal_reasons.append(f"RT variability MAD ({pvt_metrics['mad_rt_ms']:.0f} ms) > {mad_thresh:.0f} ms")

    pvt_status: ModalityStatus = "ABNORMAL" if pvt_abnormal_reasons else "NORMAL"

    # C-001: Contextual rule log
    c001 = rules_by_id.get("C-001", {})
    evals.append(
        RuleEvaluationItem(
            rule_id="C-001",
            rule_version=c001.get("rule_version", "1.0.0"),
            rule_class="Contextual",
            triggered=c001_triggered,
            action="ELEVATE_CONTEXT_RISK" if c001_triggered else None,
            explanation="Night shift + short sleep sensitivity modifier." if c001_triggered else "C-001 not triggered.",
        )
    )

    # Stage 3: Interpret Vision (only when quality is adequate!)
    v001 = rules_by_id.get("V-001", {})
    if quality.vision_quality == "UNAVAILABLE":
        vision_status: ModalityStatus = "UNAVAILABLE"
    elif quality.vision_quality == "UNCERTAIN":
        vision_status = "UNCERTAIN"
    else:
        perclos_val = vision.perclos if vision.perclos is not None else 0.0
        perclos_thresh = max(float(v001.get("threshold_value") or 0.20), base_perclos + 0.08)
        v_trig = bool(v001.get("enabled", 1) and (perclos_val > perclos_thresh or vision.head_nod_events >= 2))
        evals.append(
            RuleEvaluationItem(
                rule_id="V-001",
                rule_version=v001.get("rule_version", "1.0.0"),
                rule_class="Vision",
                triggered=v_trig,
                action="REASSESSMENT_REQUIRED" if v_trig else None,
                explanation=f"Quality-gated PERCLOS {perclos_val:.2f} (head nods: {vision.head_nod_events}) vs threshold {perclos_thresh:.2f}.",
            )
        )
        vision_status = "ABNORMAL" if v_trig else "NORMAL"

    # Stage 4: Multimodal Fusion & Safeguards (max 2 automated reassessments per shift)
    f001 = rules_by_id.get("F-001", {})
    f002 = rules_by_id.get("F-002", {})

    if pvt_status == "NORMAL" and vision_status == "NORMAL":
        readiness_state = "READY"
        rationale.append(f"PVT metrics normal (Median RT {pvt_metrics['median_rt_ms']:.0f} ms, Lapse rate {pvt_metrics['lapse_rate']*100:.1f}%).")
        rationale.append("Quality-gated camera indicators normal.")
        rationale.append("Decision: READY.")
    elif pvt_status == "NORMAL" and vision_status in ("UNAVAILABLE", "UNCERTAIN"):
        readiness_state = "READY_WITH_LIMITATION" if vision_status == "UNAVAILABLE" else "READY"
        rationale.append(f"Primary PVT signal normal (Median RT {pvt_metrics['median_rt_ms']:.0f} ms).")
        rationale.append(f"Camera modality {vision_status}; per policy, unavailable/uncertain camera does not penalize readiness.")
    elif pvt_status == "NORMAL" and vision_status == "ABNORMAL":
        # F-002: Conflict resolution
        evals.append(
            RuleEvaluationItem(
                rule_id="F-002",
                rule_version=f002.get("rule_version", "1.0.0"),
                rule_class="Combined",
                triggered=True,
                action="REASSESSMENT_REQUIRED",
                explanation="PVT normal but quality-gated vision abnormal; trigger reassessment rather than automatic unfit.",
            )
        )
        if prior_abnormal_reassessments_today >= 2:
            readiness_state = "HUMAN_REVIEW"
            rationale.append("Maximum automated reassessments (2) reached for this shift; escalated to HUMAN_REVIEW.")
        else:
            readiness_state = "REASSESSMENT_REQUIRED"
            rationale.append("PVT normal, but quality-gated vision indicators elevated (F-002). Triggering controlled reassessment (10–15 min cooldown).")
    elif pvt_status == "ABNORMAL" and vision_status == "ABNORMAL" and (
        context_risk == "HIGH" or ctx.task_risk_class in ("HIGH", "SAFETY_CRITICAL")
    ):
        # F-001: Concordant abnormal + high-risk
        evals.append(
            RuleEvaluationItem(
                rule_id="F-001",
                rule_version=f001.get("rule_version", "1.0.0"),
                rule_class="Combined",
                triggered=True,
                action="HUMAN_REVIEW",
                explanation="Concordant PVT + Vision abnormality in high-risk context.",
            )
        )
        readiness_state = "HUMAN_REVIEW"
        rationale.append(f"PVT abnormal ({'; '.join(pvt_abnormal_reasons)}) AND camera indicators elevated in {ctx.task_risk_class} context.")
        rationale.append("Escalated to HUMAN_REVIEW for supervisor decision.")
    else:
        # Single abnormal PVT (or abnormal PVT + normal/unavailable vision)
        if prior_abnormal_reassessments_today >= 2:
            readiness_state = "HUMAN_REVIEW"
            rationale.append(f"PVT abnormal ({'; '.join(pvt_abnormal_reasons)}) after 2 prior reassessments; escalated to HUMAN_REVIEW.")
        elif ctx.task_risk_class == "SAFETY_CRITICAL" and context_risk == "HIGH" and prior_abnormal_reassessments_today >= 1:
            readiness_state = "HUMAN_REVIEW"
            rationale.append("Repeated PVT abnormality in SAFETY_CRITICAL + HIGH contextual risk; escalated to HUMAN_REVIEW.")
        else:
            readiness_state = "REASSESSMENT_REQUIRED"
            rationale.append(f"PVT deviation detected ({'; '.join(pvt_abnormal_reasons)}). Single abnormal signal triggers controlled reassessment, not automatic unfitness.")

    return pvt_status, vision_status, readiness_state, evals, rationale
