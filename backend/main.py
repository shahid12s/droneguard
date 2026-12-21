"""DroneGuard AI - FastAPI backend entry point (Phase 5: memory & alert engine)."""

import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Dict, List, Optional

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session

# Load environment variables from backend/.env before importing database/analyzer modules
load_dotenv(Path(__file__).resolve().parent / ".env")

from agent.alerts import (  # noqa: E402
    evaluate_and_store_alerts,
    query_alerts,
    update_alert_status,
)
from agent.analyzer import (  # noqa: E402
    AnalyzerConfigError,
    AnalyzerServiceError,
    analyze_frame,
    get_api_key,
    get_model_name,
)
from agent.assistant import answer_question  # noqa: E402
from agent.memory import build_frame_context  # noqa: E402
from data_loader import load_frames, parse_timestamp  # noqa: E402
from database import get_db, init_db  # noqa: E402
from repository import (  # noqa: E402
    db_frame_to_observation,
    get_db_stats,
    get_frame_detail,
    get_frame_row_by_id,
    get_persisted_analysis,
    index_frames_from_dataset,
    query_detections,
    query_frames,
    save_analysis,
)
from schemas import (  # noqa: E402
    AlertRecord,
    AnalyzeAllResponse,
    AnalyzeFrameRequest,
    AnalyzeFrameWithContextResponse,
    AskRequest,
    AskResponse,
    DatasetStats,
    DetectionRecord,
    EvaluateAlertsResponse,
    FrameAnalysis,
    FrameDetailResponse,
    FrameObservation,
    IndexFramesResponse,
    UpdateAlertStatusRequest,
)

VALID_RISK_LEVELS = {"low", "medium", "high"}
VALID_ALERT_STATUSES = {"open", "acknowledged", "resolved"}


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize SQLite tables on startup, and optionally seed frames idempotently."""
    init_db()
    if os.getenv("AUTO_INDEX_ON_STARTUP", "false").strip().lower() in {"1", "true", "yes"}:
        from database import SessionLocal

        db = SessionLocal()
        try:
            dataset = load_frames()
            index_frames_from_dataset(db, dataset)
        finally:
            db.close()
    yield


app = FastAPI(
    title="DroneGuard AI API",
    description=(
        "Backend API for the DroneGuard AI Security Analyst Agent. "
        "Indexes simulated drone frames, Gemini analysis results, contextual memory, "
        "and deterministic security alerts in SQLite "
        "(inputs are simulated text descriptions, not live footage or computer vision)."
    ),
    version="0.6.0",
    lifespan=lifespan,
)

# Configure CORS from environment variables (strip trailing slashes for exact Origin matching)
raw_origins = os.getenv(
    "ALLOWED_ORIGINS",
    "http://localhost:5173,http://127.0.0.1:5173",
)
allowed_origins = [
    origin.strip().rstrip("/")
    for origin in raw_origins.split(",")
    if origin.strip()
]
allow_origin_regex = os.getenv("ALLOWED_ORIGIN_REGEX", "").strip() or None

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_origin_regex=allow_origin_regex,
    # Browsers reject Allow-Credentials: true paired with wildcard '*'.
    allow_credentials="*" not in allowed_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _get_validated_dataset() -> List[FrameObservation]:
    """Load the simulated dataset JSON and convert loader errors into HTTP 500."""
    try:
        return load_frames()
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.get("/")
def read_root():
    """Basic root endpoint confirming the API server is reachable."""
    return {
        "message": "Welcome to DroneGuard AI API",
        "docs": "/docs",
        "health": "/health",
        "index_frames": "/api/index-frames",
        "frames": "/api/frames",
        "detections": "/api/detections",
        "stats": "/api/stats",
        "analyze_frame": "/api/analyze-frame",
        "analyze_all": "/api/analyze-all",
        "evaluate_alerts": "/api/evaluate-alerts",
        "alerts": "/api/alerts",
        "ask": "/api/ask",
    }


@app.get("/health")
def health_check():
    """Health-check endpoint used to verify the backend is running."""
    return {
        "status": "ok",
        "service": "DroneGuard AI",
        "version": "0.6.0",
    }


@app.post("/api/index-frames", response_model=IndexFramesResponse)
def index_frames(db: Session = Depends(get_db)):
    """Import backend/data/frames.json into SQLite without creating duplicates."""
    dataset = _get_validated_dataset()
    return index_frames_from_dataset(db, dataset)


@app.get("/api/frames", response_model=List[FrameObservation])
def get_frames(
    object_type: Optional[str] = Query(
        default=None,
        description="Case-insensitive filter matched against stored detections, frame descriptions, and metadata.",
    ),
    location: Optional[str] = Query(
        default=None,
        description="Case-insensitive filter matched against the location column.",
    ),
    start_time: Optional[str] = Query(
        default=None,
        description="Optional ISO 8601 lower bound timestamp (e.g. 2026-12-20T09:00:00Z).",
    ),
    end_time: Optional[str] = Query(
        default=None,
        description="Optional ISO 8601 upper bound timestamp (e.g. 2026-12-20T18:30:00Z).",
    ),
    limit: int = Query(default=100, ge=1, le=500, description="Maximum number of frames to return."),
    offset: int = Query(default=0, ge=0, description="Number of frames to skip for pagination."),
    db: Session = Depends(get_db),
):
    """Return indexed drone frame observations from SQLite in chronological order."""
    parsed_start = None
    parsed_end = None

    if start_time is not None:
        try:
            parsed_start = parse_timestamp(start_time)
        except ValueError as exc:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid start_time '{start_time}'. Use ISO 8601 format (e.g. 2026-12-20T09:00:00Z).",
            ) from exc

    if end_time is not None:
        try:
            parsed_end = parse_timestamp(end_time)
        except ValueError as exc:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid end_time '{end_time}'. Use ISO 8601 format (e.g. 2026-12-20T18:30:00Z).",
            ) from exc

    if parsed_start is not None and parsed_end is not None and parsed_start > parsed_end:
        raise HTTPException(
            status_code=400,
            detail="start_time must be earlier than or equal to end_time.",
        )

    return query_frames(
        db,
        object_type=object_type,
        location=location,
        start_time=parsed_start,
        end_time=parsed_end,
        limit=limit,
        offset=offset,
    )


@app.get("/api/frames/{frame_id}", response_model=FrameDetailResponse)
def get_single_frame(frame_id: str, db: Session = Depends(get_db)):
    """Return one indexed frame from SQLite together with its detections and analysis."""
    detail = get_frame_detail(db, frame_id)
    if detail is None:
        raise HTTPException(
            status_code=404,
            detail=f"Frame '{frame_id}' not found in the database. Call POST /api/index-frames first.",
        )
    return detail


@app.get("/api/detections", response_model=List[DetectionRecord])
def get_detections(
    object_type: Optional[str] = Query(
        default=None,
        description="Case-insensitive filter matched against detection object_type or description.",
    ),
    location: Optional[str] = Query(
        default=None,
        description="Case-insensitive filter matched against the linked frame location.",
    ),
    risk_level: Optional[str] = Query(
        default=None,
        description="Exact filter for risk_level: low, medium, or high.",
    ),
    limit: int = Query(default=100, ge=1, le=500, description="Maximum number of detections to return."),
    offset: int = Query(default=0, ge=0, description="Number of detections to skip for pagination."),
    db: Session = Depends(get_db),
):
    """Return stored detections from SQLite with optional filters and pagination."""
    if risk_level is not None:
        normalized_risk = risk_level.strip().lower()
        if normalized_risk not in VALID_RISK_LEVELS:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid risk_level '{risk_level}'. Allowed values: low, medium, high.",
            )
        risk_level = normalized_risk

    return query_detections(
        db,
        object_type=object_type,
        location=location,
        risk_level=risk_level,
        limit=limit,
        offset=offset,
    )


@app.get("/api/stats", response_model=DatasetStats)
def get_stats(db: Session = Depends(get_db)):
    """Return summary statistics computed dynamically from SQLite frames."""
    return get_db_stats(db)


@app.post("/api/analyze-frame", response_model=AnalyzeFrameWithContextResponse)
def analyze_single_frame(request: AnalyzeFrameRequest, db: Session = Depends(get_db)):
    """Analyze one indexed frame with Gemini, persist it, and run contextual alert rules."""
    frame_row = get_frame_row_by_id(db, request.frame_id)
    if frame_row is None:
        raise HTTPException(
            status_code=404,
            detail=f"Frame '{request.frame_id}' not found in the database. Call POST /api/index-frames first.",
        )

    model_used = get_model_name()
    analysis = None
    if not request.force_refresh:
        analysis = get_persisted_analysis(db, frame_row.frame_id, model_used=model_used)

    if analysis is None:
        observation = db_frame_to_observation(frame_row)
        try:
            analysis, _was_cached = analyze_frame(
                observation,
                model=model_used,
                force_refresh=True,
            )
        except AnalyzerConfigError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except AnalyzerServiceError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

        save_analysis(db, analysis)

    context = build_frame_context(db, frame_row.frame_id)
    alert_result = evaluate_and_store_alerts(
        db,
        up_to_timestamp=analysis.timestamp,
        only_touching_frame_id=frame_row.frame_id,
    )

    return AnalyzeFrameWithContextResponse(
        **analysis.model_dump(),
        contextual_memory=context,
        alerts_triggered=alert_result.alerts,
    )


@app.post("/api/analyze-all", response_model=AnalyzeAllResponse)
def analyze_all_indexed_frames(
    force_refresh: bool = Query(
        default=False,
        description="Set true to re-run Gemini for all frames and update existing SQLite detections.",
    ),
    db: Session = Depends(get_db),
):
    """Sequentially analyze all indexed SQLite frames with Gemini and persist results."""
    observations = query_frames(db, limit=500, offset=0)
    model_used = get_model_name()

    results: List[FrameAnalysis] = []
    errors: List[Dict[str, str]] = []
    analyzed_count = 0
    cached_count = 0

    # Fail fast only if we actually need to call Gemini and no API key is configured.
    checked_api_key = False

    for frame in observations:
        if not force_refresh:
            existing = get_persisted_analysis(db, frame.frame_id, model_used=model_used)
            if existing is not None:
                results.append(existing)
                cached_count += 1
                continue

        if not checked_api_key:
            try:
                get_api_key()
            except AnalyzerConfigError as exc:
                raise HTTPException(status_code=503, detail=str(exc)) from exc
            checked_api_key = True

        try:
            analysis, _was_cached = analyze_frame(
                frame,
                model=model_used,
                force_refresh=True,
            )
            save_analysis(db, analysis)
            evaluate_and_store_alerts(
                db,
                up_to_timestamp=frame.timestamp,
                only_touching_frame_id=frame.frame_id,
            )
            results.append(analysis)
            analyzed_count += 1
        except AnalyzerServiceError as exc:
            errors.append({"frame_id": frame.frame_id, "error": str(exc)})

    return AnalyzeAllResponse(
        total_frames=len(observations),
        analyzed_count=analyzed_count,
        cached_count=cached_count,
        failed_count=len(errors),
        model_used=model_used,
        results=results,
        errors=errors,
    )


@app.post("/api/evaluate-alerts", response_model=EvaluateAlertsResponse)
def evaluate_alerts(db: Session = Depends(get_db)):
    """Evaluate stored SQLite observations against deterministic security rules."""
    return evaluate_and_store_alerts(db)


@app.get("/api/alerts", response_model=List[AlertRecord])
def get_alerts(
    severity: Optional[str] = Query(
        default=None,
        description="Optional exact filter: low, medium, or high.",
    ),
    status: Optional[str] = Query(
        default=None,
        description="Optional exact filter: open, acknowledged, or resolved.",
    ),
    alert_type: Optional[str] = Query(
        default=None,
        description="Optional exact filter (e.g. loitering, nighttime_restricted, repeated_vehicle, safety_concern).",
    ),
    limit: int = Query(default=100, ge=1, le=500, description="Maximum number of alerts to return."),
    offset: int = Query(default=0, ge=0, description="Number of alerts to skip for pagination."),
    db: Session = Depends(get_db),
):
    """Return persisted security alerts from SQLite with filtering and pagination."""
    if severity is not None:
        normalized_sev = severity.strip().lower()
        if normalized_sev not in VALID_RISK_LEVELS:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid severity '{severity}'. Allowed values: low, medium, high.",
            )
        severity = normalized_sev

    if status is not None:
        normalized_status = status.strip().lower()
        if normalized_status not in VALID_ALERT_STATUSES:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid status '{status}'. Allowed values: open, acknowledged, resolved.",
            )
        status = normalized_status

    return query_alerts(
        db,
        severity=severity,
        status=status,
        alert_type=alert_type,
        limit=limit,
        offset=offset,
    )


@app.patch("/api/alerts/{alert_id}/status", response_model=AlertRecord)
def patch_alert_status(
    alert_id: int,
    payload: UpdateAlertStatusRequest,
    db: Session = Depends(get_db),
):
    """Update an alert's status (open, acknowledged, or resolved)."""
    updated = update_alert_status(db, alert_id, payload.status)
    if updated is None:
        raise HTTPException(status_code=404, detail=f"Alert {alert_id} not found.")
    return updated


@app.post("/api/ask", response_model=AskResponse)
def ask_security_assistant(payload: AskRequest, db: Session = Depends(get_db)):
    """Answer natural-language questions using stored SQLite frames, detections, and alerts."""
    try:
        return answer_question(db, payload.question)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except AnalyzerConfigError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except AnalyzerServiceError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
