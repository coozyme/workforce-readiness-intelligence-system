from __future__ import annotations

from typing import Any, Literal
from pydantic import BaseModel, Field


RiskClass = Literal["LOW", "MEDIUM", "HIGH", "SAFETY_CRITICAL"]
ShiftType = Literal["DAY", "SWING", "NIGHT"]
BaselineStatus = Literal[
    "NOT_ENROLLED",
    "PRACTICE",
    "BASELINE_PENDING",
    "BASELINE_PROVISIONAL",
    "BASELINE_VALIDATED",
    "ACTIVE",
    "SUSPENDED",
    "RECALIBRATION_REQUIRED",
    "RETIRED",
]
SignalQualityLevel = Literal[
    "VALID_HIGH_CONFIDENCE",
    "VALID_LOW_CONFIDENCE",
    "UNCERTAIN",
    "UNAVAILABLE",
    "INVALID",
]
ModalityStatus = Literal["NORMAL", "ABNORMAL", "UNCERTAIN", "UNAVAILABLE", "INVALID"]
ReadinessState = Literal[
    "READY",
    "READY_WITH_LIMITATION",
    "REASSESSMENT_REQUIRED",
    "HUMAN_REVIEW",
    "ASSESSMENT_UNRELIABLE",
    "MANUAL_FALLBACK",
    "CLOSED",
]
ContextRiskLevel = Literal["LOW", "ELEVATED", "HIGH"]


class Employee(BaseModel):
    employee_id: str
    display_alias: str
    job_category: str
    risk_class: RiskClass
    site: str
    department: str
    shift_pattern: str
    device_class: str = "DESKTOP_BROWSER_V1"
    consent_accepted: bool = True
    consent_version: str = "PDP-ID-2026.1"
    baseline_status: BaselineStatus = "PRACTICE"
    practice_sessions_completed: int = 0


class EmployeeCreate(BaseModel):
    employee_id: str
    display_alias: str
    job_category: str
    risk_class: RiskClass
    site: str = "Site Alpha - Jakarta"
    department: str = "Operations"
    shift_pattern: str = "ROTATING_3_SHIFT"
    consent_accepted: bool = True


class ContextInput(BaseModel):
    shift_type: ShiftType
    hours_awake: float = Field(ge=0, le=48)
    sleep_hours_last_24h: float = Field(ge=0, le=24)
    sleep_quality: int = Field(ge=1, le=5, default=3)
    consecutive_shifts: int = Field(ge=0, le=30, default=1)
    hours_since_last_break: float = Field(ge=0, le=24, default=0)
    extended_duty: bool = False
    task_risk_class: RiskClass = "HIGH"


class TrialRecord(BaseModel):
    trial_index: int
    isi_ms: int
    stimulus_at_ms: float
    response_at_ms: float | None = None
    rt_ms: float | None = None
    is_lapse: bool = False
    is_false_start: bool = False
    is_omission: bool = False


class VisionMetricsInput(BaseModel):
    available: bool = False
    source_mode: Literal["WEBCAM_LIVE", "SIMULATED", "UNAVAILABLE"] = "UNAVAILABLE"
    observation_seconds: float = 0.0
    face_detected_ratio: float = 0.0
    landmark_stability: float = 0.0
    illumination_score: float = 0.0
    occlusion_detected: bool = False
    perclos: float | None = None
    blink_rate_per_min: float | None = None
    avg_blink_duration_ms: float | None = None
    head_nod_events: int = 0
    yawn_events: int = 0


class AssessmentSubmitRequest(BaseModel):
    employee_id: str
    station_id: str = "STATION-01"
    protocol_id: str = "PVT3_v1"
    is_practice: bool = False
    is_post_incident: bool = False
    duration_target_sec: int = 180
    actual_duration_sec: float = 180.0
    completed: bool = True
    browser_focus_loss_count: int = 0
    max_input_latency_ms: float = 12.0
    trials: list[TrialRecord] = Field(default_factory=list)
    context: ContextInput
    vision: VisionMetricsInput = Field(default_factory=VisionMetricsInput)


class SignalQualityReport(BaseModel):
    overall: SignalQualityLevel
    cognitive_quality: SignalQualityLevel
    vision_quality: SignalQualityLevel
    device_quality: SignalQualityLevel
    context_quality: SignalQualityLevel
    historical_quality: SignalQualityLevel
    notes: list[str] = Field(default_factory=list)


class RuleEvaluationItem(BaseModel):
    rule_id: str
    rule_version: str
    rule_class: str
    triggered: bool
    action: str | None = None
    explanation: str


class AssessmentResult(BaseModel):
    assessment_id: str
    employee_id: str
    created_at: str
    station_id: str
    protocol_id: str
    is_practice: bool
    is_post_incident: bool
    reassessment_number: int
    readiness_state: ReadinessState
    confidence: SignalQualityLevel
    pvt_status: ModalityStatus
    vision_status: ModalityStatus
    context_risk: ContextRiskLevel
    context_explanation: str
    pvt_metrics: dict[str, Any]
    vision_metrics: dict[str, Any]
    quality_report: SignalQualityReport
    rule_evaluations: list[RuleEvaluationItem]
    decision_rationale: list[str]
    supervisor_decision: str | None = None
    supervisor_actor: str | None = None
    supervisor_notes: str | None = None
    supervisor_decided_at: str | None = None
    audit_hash: str


class SupervisorDecisionRequest(BaseModel):
    actor: str
    decision: Literal[
        "CLEARED_FOR_DUTY",
        "REASSIGN_LOW_RISK",
        "REST_AND_RECOVER",
        "OCCUPATIONAL_HEALTH_REFERRAL",
        "MANUAL_FALLBACK_READY",
    ]
    reason_code: str
    notes: str = ""


class RuleUpdateRequest(BaseModel):
    enabled: bool | None = None
    threshold_value: float | None = None
    updated_by: str = "safety_committee"


class BaselineTransitionRequest(BaseModel):
    target_status: BaselineStatus
    actor: str = "safety_committee"
    reason: str = ""


class HazardReportRequest(BaseModel):
    employee_id: str | None = None
    station_id: str = "STATION-01"
    category: str
    severity: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]
    description: str
    reported_by: str = "supervisor"
