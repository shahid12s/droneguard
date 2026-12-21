"""Pydantic response schemas for DroneGuard AI (Phase 2)."""

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field


class Telemetry(BaseModel):
    """Reusable telemetry snapshot schema representing drone position."""

    latitude: float = Field(..., description="Simulated GPS latitude in decimal degrees.")
    longitude: float = Field(..., description="Simulated GPS longitude in decimal degrees.")
    altitude: float = Field(..., description="Simulated drone altitude in meters above ground.")
    location: str = Field(..., description="Named property zone observed by the drone.")


class SimulationMetadata(BaseModel):
    """Metadata clarifying frame context and noting that records are simulated."""

    drone_id: str
    battery_pct: int = Field(..., ge=0, le=100)
    lighting: str
    weather: str
    zone_access: str
    simulated_objects: List[str] = Field(default_factory=list)
    is_simulated: bool = True


class FrameObservation(Telemetry):
    """Single simulated drone video frame paired with its telemetry."""

    frame_id: str = Field(..., description="Unique identifier for the frame observation.")
    timestamp: datetime = Field(..., description="ISO 8601 UTC timestamp of the observation.")
    frame_description: str = Field(
        ...,
        description="Human-written description of the simulated scene (not AI-analyzed).",
    )
    metadata: SimulationMetadata


class DatasetStats(BaseModel):
    """Summary statistics computed dynamically from the loaded dataset."""

    total_frames: int
    first_timestamp: Optional[datetime] = None
    last_timestamp: Optional[datetime] = None
    unique_locations: int
    locations: List[str] = Field(default_factory=list)
    duration_seconds: int = 0
    total_duration_display: str = "0s"
    is_simulated: bool = True


RiskLevel = Literal["low", "medium", "high"]


class DetectedObject(BaseModel):
    """Structured object extracted by Gemini from a simulated frame description."""

    object_type: str = Field(..., description="Broad category such as person, vehicle, or gate.")
    description: str = Field(..., description="Short factual description grounded in the input text.")
    attributes: Dict[str, Any] = Field(
        default_factory=dict,
        description="Optional attributes explicitly stated in the input (e.g. color).",
    )


class FrameAnalysis(BaseModel):
    """Structured security observation produced by Gemini for a single frame."""

    frame_id: str
    timestamp: datetime
    detected_objects: List[DetectedObject] = Field(default_factory=list)
    activities: List[str] = Field(default_factory=list)
    location: str
    risk_level: RiskLevel
    explanation: str
    summary: str
    model_used: str = Field(..., description="Configured Gemini model used for analysis.")
    is_simulated_input: bool = Field(
        default=True,
        description="Clarifies that input came from simulated text descriptions, not live video.",
    )


class AnalyzeFrameRequest(BaseModel):
    """Request body for POST /api/analyze-frame."""

    frame_id: str = Field(..., min_length=1, description="Frame ID from the dataset (e.g. 'FRM-004').")
    force_refresh: bool = Field(
        default=False,
        description="Set true to re-run Gemini even if this frame is already cached in memory.",
    )


class AnalyzeAllResponse(BaseModel):
    """Batch response returned by POST /api/analyze-all."""

    total_frames: int
    analyzed_count: int
    cached_count: int
    failed_count: int
    model_used: str
    results: List[FrameAnalysis] = Field(default_factory=list)
    errors: List[Dict[str, str]] = Field(default_factory=list)


class DetectionRecord(BaseModel):
    """Database-backed detection row returned by GET /api/detections and frame details."""

    id: int
    frame_id: str
    timestamp: datetime
    location: str
    object_type: str
    description: str
    attributes: Dict[str, Any] = Field(default_factory=dict)
    activity: str
    risk_level: RiskLevel
    explanation: str
    summary: str
    model_used: Optional[str] = None


class FrameDetailResponse(FrameObservation):
    """Detailed frame record with its stored detections and reconstructed analysis."""

    is_analyzed: bool = False
    detections: List[DetectionRecord] = Field(default_factory=list)
    analysis: Optional[FrameAnalysis] = None


class IndexFramesResponse(BaseModel):
    """Summary returned by POST /api/index-frames after importing frames.json."""

    inserted_count: int
    existing_count: int
    total_frames_in_db: int
    source_file: str


AlertStatus = Literal["open", "acknowledged", "resolved"]


class AlertRecord(BaseModel):
    """Stored security alert returned by the Phase 5 alert endpoints."""

    id: int
    alert_type: str
    severity: RiskLevel
    title: str
    description: str
    location: str
    triggered_at: datetime
    rule_name: str
    evidence_frame_ids: List[str] = Field(default_factory=list)
    evidence_timestamps: Dict[str, datetime] = Field(default_factory=dict)
    status: AlertStatus = "open"


class EvaluateAlertsResponse(BaseModel):
    """Result returned by POST /api/evaluate-alerts."""

    new_alerts_count: int
    updated_alerts_count: int = 0
    total_alerts_in_db: int
    evaluated_frames_count: int
    alerts: List[AlertRecord] = Field(default_factory=list)


class UpdateAlertStatusRequest(BaseModel):
    """Request body for PATCH /api/alerts/{alert_id}/status."""

    status: AlertStatus


class AnalyzeFrameWithContextResponse(FrameAnalysis):
    """Extended response for POST /api/analyze-frame including Phase 5 context."""

    contextual_memory: Optional[Dict[str, Any]] = None
    alerts_triggered: List[AlertRecord] = Field(default_factory=list)


class AskRequest(BaseModel):
    """Request body for POST /api/ask."""

    question: str = Field(..., min_length=1, max_length=1000)


class AskResponse(BaseModel):
    """Grounded answer returned by the AI Security Assistant."""

    question: str
    answer: str
    referenced_frame_ids: List[str] = Field(default_factory=list)
    referenced_alert_ids: List[int] = Field(default_factory=list)
    model_used: str
    observations_count: int
    alerts_count: int
