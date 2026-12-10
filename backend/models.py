"""Pydantic data contracts for AEGIS-Drone Security Analyst Agent."""

from __future__ import annotations

from enum import Enum
from typing import Any, Literal
from pydantic import BaseModel, Field


class DockStatus(str, Enum):
    DOCKED_IDLE = "DOCKED_IDLE"
    LAUNCHING = "LAUNCHING"
    AIRBORNE_PATROL = "AIRBORNE_PATROL"
    HOVER_INVESTIGATE = "HOVER_INVESTIGATE"
    RETURNING_TO_DOCK = "RETURNING_TO_DOCK"
    CHARGING = "CHARGING"


class CameraMode(str, Enum):
    RGB_DAY = "RGB_DAY"
    IR_THERMAL_NIGHT = "IR_THERMAL_NIGHT"


class AlertSeverity(str, Enum):
    INFO = "INFO"
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class TelemetryPoint(BaseModel):
    timestamp: str = Field(..., description="Timestamp string, e.g. '00:01' or '12:00:00'")
    zone: str = Field(..., description="Property zone, e.g. 'Main Gate', 'Garage'")
    lat: float = 37.4220
    lon: float = -122.0841
    altitude_m: float = Field(22.0, ge=0.0, le=500.0)
    speed_mps: float = Field(4.5, ge=0.0, le=50.0)
    heading_deg: float = Field(90.0, ge=0.0, le=360.0)
    battery_pct: float = Field(88.0, ge=0.0, le=100.0)
    signal_dbm: float = Field(-62.0, ge=-120.0, le=-20.0)
    dock_status: DockStatus = DockStatus.AIRBORNE_PATROL
    camera_mode: CameraMode = CameraMode.RGB_DAY


class RawFrameInput(BaseModel):
    frame_number: int = Field(..., ge=1)
    frame_description: str = Field(..., min_length=1)
    telemetry: TelemetryPoint
    image_base64: str | None = Field(default=None, description="Optional base64 image for VLM analysis")
    ground_truth_alert: bool | None = Field(
        default=None, description="Optional label used in ablation benchmarks"
    )
    ground_truth_label: str | None = None


class DetectedEntity(BaseModel):
    entity_id: str
    category: Literal["vehicle", "person", "wildlife", "package", "structure", "hazard", "unknown"]
    label: str = Field(..., description="Canonical label, e.g. 'Blue Ford F150' or 'Person'")
    color: str | None = None
    make_model: str | None = None
    activity: str = "observed"
    confidence: float = Field(0.92, ge=0.0, le=1.0)
    bbox: list[float] = Field(
        default_factory=lambda: [0.32, 0.42, 0.24, 0.22],
        description="Normalized [x, y, w, h] in 0..1 for HUD overlay",
    )


class SecurityAlert(BaseModel):
    alert_id: str
    rule_id: str
    title: str
    message: str
    severity: AlertSeverity
    category: Literal["SECURITY", "SAFETY", "PATTERN", "TELEMETRY"]
    timestamp: str
    frame_number: int
    zone: str
    recommendation: str
    evidence_frames: list[int] = Field(default_factory=list)
    acknowledged: bool = False


class ReasoningStep(BaseModel):
    step: int
    tool: str
    input_summary: str
    output_summary: str
    decision: str


class DroneCommand(BaseModel):
    command_id: str
    command_type: str
    target_zone: str
    frame_number: int
    timestamp: str
    parameters: dict[str, str | float | bool] = Field(default_factory=dict)
    reason: str
    status: Literal["QUEUED", "EXECUTED"] = "QUEUED"


class IndexedFrame(BaseModel):
    frame_number: int
    timestamp: str
    zone: str
    raw_description: str
    canonical_log: str
    ai_caption: str
    telemetry: TelemetryPoint
    entities: list[DetectedEntity] = Field(default_factory=list)
    inference_tier: Literal["SKIPPED_CACHED", "EDGE_TIER1", "VLM_ESCALATED"] = "EDGE_TIER1"
    novelty_score: float = Field(0.5, ge=0.0, le=1.0)
    risk_score: float = Field(0.0, ge=0.0, le=1.0)
    alerts_triggered: list[str] = Field(default_factory=list)
    context_notes: list[str] = Field(default_factory=list)
    reasoning_trace: list[ReasoningStep] = Field(default_factory=list)
    suggested_commands: list[DroneCommand] = Field(default_factory=list)


class EntityTrack(BaseModel):
    entity_key: str
    display_name: str
    category: str
    total_sightings: int
    first_seen: str
    last_seen: str
    zones_visited: list[str]
    frame_numbers: list[int]
    activities: list[str]
    dwell_ticks: int = 1
    is_repeat_visitor: bool = False


class RuleConfig(BaseModel):
    rule_id: str
    name: str
    description: str
    enabled: bool = True
    severity: AlertSeverity
    category: Literal["SECURITY", "SAFETY", "PATTERN", "TELEMETRY"]
    threshold_value: float = 1.0
    threshold_unit: str = "ticks"


class ScenarioInfo(BaseModel):
    scenario_id: str
    name: str
    description: str
    duration_label: str
    frame_count: int
    highlights: list[str]


class PatrolAnalysisResult(BaseModel):
    patrol_id: str
    scenario_name: str
    one_sentence_summary: str
    executive_brief: str
    frames_processed: int
    edge_only_frames: int
    vlm_escalated_frames: int
    token_savings_pct: float
    logs: list[str]
    indexed_frames: list[IndexedFrame]
    alerts: list[SecurityAlert]
    entity_tracks: list[EntityTrack]
    recommendations: list[str]
    drone_commands: list[DroneCommand] = Field(default_factory=list)


class SearchQuery(BaseModel):
    query: str = ""
    zone: str | None = None
    category: str | None = None
    severity: str | None = None
    start_time: str | None = None
    end_time: str | None = None
    limit: int = Field(50, ge=1, le=200)


class SearchResult(BaseModel):
    query: str
    expanded_terms: list[str]
    total_matches: int
    frames: list[IndexedFrame]
    match_reasons: dict[int, str] = Field(default_factory=dict)


class ChatQuestion(BaseModel):
    question: str = Field(..., min_length=1)
    patrol_id: str | None = None
    api_key: str | None = None
    provider: Literal["auto", "gemini", "openai", "local"] = "auto"


class ChatCitation(BaseModel):
    frame_number: int
    timestamp: str
    zone: str
    snippet: str


class ChatResponse(BaseModel):
    question: str
    answer: str
    citations: list[ChatCitation]
    suggested_followups: list[str]
    engine_used: str


class StrategyMetrics(BaseModel):
    strategy_name: str
    description: str
    precision: float
    recall: float
    f1_score: float
    repeat_entity_accuracy: float
    vlm_calls: int
    total_frames: int
    estimated_cost_usd_per_1k_frames: float
    avg_latency_ms: float


class BenchmarkResponse(BaseModel):
    scenario_id: str
    strategies: list[StrategyMetrics]
    winner: str
    key_takeaway: str


class CustomStreamRequest(BaseModel):
    scenario_name: str = "Custom Patrol Stream"
    frames: list[RawFrameInput]
    rules: list[RuleConfig] | None = None
    api_key: str | None = None
    provider: Literal["auto", "gemini", "openai", "local"] = "auto"


class AnalyzeImageRequest(BaseModel):
    filename: str = "uploaded_frame.jpg"
    image_base64: str
    timestamp: str = "12:30"
    zone: str = "Main Gate"
    altitude_m: float = 24.0
    battery_pct: float = 82.0
    hint_description: str = ""
    api_key: str | None = None
    provider: Literal["auto", "gemini", "openai", "local"] = "auto"
