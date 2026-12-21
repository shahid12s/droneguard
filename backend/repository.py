"""SQLAlchemy persistence and query helpers for DroneGuard AI (Phase 4)."""

import json
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import exists, func, or_
from sqlalchemy.orm import Session, joinedload

from data_loader import compute_stats
from models import Detection, Frame
from schemas import (
    DatasetStats,
    DetectedObject,
    DetectionRecord,
    FrameAnalysis,
    FrameDetailResponse,
    FrameObservation,
    IndexFramesResponse,
    SimulationMetadata,
)


def _ensure_utc(value: datetime) -> datetime:
    """Restore UTC timezone info because SQLite stores naive datetime strings."""
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _parse_json_dict(raw: Optional[str]) -> Dict[str, Any]:
    """Safely deserialize a JSON object stored as TEXT in SQLite."""
    if not raw:
        return {}
    try:
        data = json.loads(raw)
        return data if isinstance(data, dict) else {}
    except json.JSONDecodeError:
        return {}


def db_frame_to_observation(row: Frame) -> FrameObservation:
    """Convert a SQLAlchemy Frame row into the Pydantic FrameObservation schema."""
    raw_meta = _parse_json_dict(row.metadata_json)
    metadata = SimulationMetadata.model_validate(
        {
            "drone_id": raw_meta.get("drone_id", "UNKNOWN"),
            "battery_pct": raw_meta.get("battery_pct", 0),
            "lighting": raw_meta.get("lighting", "unknown"),
            "weather": raw_meta.get("weather", "unknown"),
            "zone_access": raw_meta.get("zone_access", "unknown"),
            "simulated_objects": raw_meta.get("simulated_objects", []),
            "is_simulated": raw_meta.get("is_simulated", True),
        }
    )
    return FrameObservation(
        frame_id=row.frame_id,
        timestamp=_ensure_utc(row.timestamp),
        frame_description=row.frame_description,
        latitude=row.latitude,
        longitude=row.longitude,
        altitude=row.altitude,
        location=row.location,
        metadata=metadata,
    )


def db_detection_to_record(row: Detection) -> DetectionRecord:
    """Convert a SQLAlchemy Detection row (with loaded Frame) to DetectionRecord."""
    return DetectionRecord(
        id=row.id,
        frame_id=row.frame_id,
        timestamp=_ensure_utc(row.frame.timestamp),
        location=row.frame.location,
        object_type=row.object_type,
        description=row.description,
        attributes=_parse_json_dict(row.attributes),
        activity=row.activity,
        risk_level=row.risk_level,
        explanation=row.explanation,
        summary=row.summary,
        model_used=row.model_used,
    )


def _reconstruct_analysis(frame_row: Frame) -> Optional[FrameAnalysis]:
    """Reconstruct a FrameAnalysis object from persisted Detection rows."""
    if not frame_row.detections:
        return None

    first = frame_row.detections[0]
    detected_objects = [
        DetectedObject(
            object_type=det.object_type,
            description=det.description,
            attributes=_parse_json_dict(det.attributes),
        )
        for det in frame_row.detections
        if det.object_type.lower() != "none"
    ]
    activities = [item.strip() for item in first.activity.split(" | ") if item.strip()]
    raw_meta = _parse_json_dict(frame_row.metadata_json)

    return FrameAnalysis(
        frame_id=frame_row.frame_id,
        timestamp=_ensure_utc(frame_row.timestamp),
        detected_objects=detected_objects,
        activities=activities,
        location=frame_row.location,
        risk_level=first.risk_level,
        explanation=first.explanation,
        summary=first.summary,
        model_used=first.model_used or "unknown",
        is_simulated_input=bool(raw_meta.get("is_simulated", True)),
    )


def index_frames_from_dataset(
    db: Session,
    frames: List[FrameObservation],
    source_file: str = "backend/data/frames.json",
) -> IndexFramesResponse:
    """Import simulated frames into SQLite, skipping any existing frame_id rows."""
    existing_ids = {row[0] for row in db.query(Frame.frame_id).all()}
    inserted_count = 0
    existing_count = 0

    for item in frames:
        if item.frame_id in existing_ids:
            existing_count += 1
            continue

        db.add(
            Frame(
                frame_id=item.frame_id,
                timestamp=_ensure_utc(item.timestamp),
                frame_description=item.frame_description,
                latitude=item.latitude,
                longitude=item.longitude,
                altitude=item.altitude,
                location=item.location,
                metadata_json=json.dumps(item.metadata.model_dump()),
            )
        )
        existing_ids.add(item.frame_id)
        inserted_count += 1

    if inserted_count:
        db.commit()

    total_in_db = db.query(func.count(Frame.id)).scalar() or 0
    return IndexFramesResponse(
        inserted_count=inserted_count,
        existing_count=existing_count,
        total_frames_in_db=total_in_db,
        source_file=source_file,
    )


def query_frames(
    db: Session,
    object_type: Optional[str] = None,
    location: Optional[str] = None,
    start_time: Optional[datetime] = None,
    end_time: Optional[datetime] = None,
    limit: int = 100,
    offset: int = 0,
) -> List[FrameObservation]:
    """Query indexed frames directly from SQLite with filtering and pagination."""
    query = db.query(Frame)

    if object_type and object_type.strip():
        pattern = f"%{object_type.strip()}%"
        has_matching_detection = exists().where(
            Detection.frame_id == Frame.frame_id,
            or_(
                Detection.object_type.ilike(pattern),
                Detection.description.ilike(pattern),
            ),
        )
        query = query.filter(
            or_(
                has_matching_detection,
                Frame.frame_description.ilike(pattern),
                func.json_extract(Frame.metadata_json, "$.simulated_objects").ilike(pattern),
            )
        )

    if location and location.strip():
        query = query.filter(Frame.location.ilike(f"%{location.strip()}%"))

    if start_time is not None:
        query = query.filter(Frame.timestamp >= _ensure_utc(start_time))

    if end_time is not None:
        query = query.filter(Frame.timestamp <= _ensure_utc(end_time))

    rows = (
        query.order_by(Frame.timestamp.asc(), Frame.id.asc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return [db_frame_to_observation(row) for row in rows]


def get_frame_row_by_id(db: Session, frame_id: str) -> Optional[Frame]:
    """Retrieve a SQLAlchemy Frame row (case-insensitive) with its detections."""
    target = frame_id.strip().lower()
    if not target:
        return None
    return (
        db.query(Frame)
        .options(joinedload(Frame.detections))
        .filter(func.lower(Frame.frame_id) == target)
        .first()
    )


def get_frame_detail(db: Session, frame_id: str) -> Optional[FrameDetailResponse]:
    """Return a frame observation alongside its stored detections and analysis."""
    row = get_frame_row_by_id(db, frame_id)
    if row is None:
        return None

    observation = db_frame_to_observation(row)
    detections = [db_detection_to_record(det) for det in row.detections]
    analysis = _reconstruct_analysis(row)

    return FrameDetailResponse(
        **observation.model_dump(),
        is_analyzed=bool(detections),
        detections=detections,
        analysis=analysis,
    )


def get_persisted_analysis(
    db: Session,
    frame_id: str,
    model_used: Optional[str] = None,
) -> Optional[FrameAnalysis]:
    """Return the persisted FrameAnalysis from SQLite if present (and model matches)."""
    row = get_frame_row_by_id(db, frame_id)
    if row is None:
        return None
    analysis = _reconstruct_analysis(row)
    if analysis is None:
        return None
    if model_used and analysis.model_used != model_used:
        return None
    return analysis


def save_analysis(db: Session, analysis: FrameAnalysis) -> List[Detection]:
    """Atomically replace a frame's detections in SQLite with a fresh analysis."""
    frame_row = get_frame_row_by_id(db, analysis.frame_id)
    if frame_row is None:
        raise ValueError(f"Cannot save analysis: frame '{analysis.frame_id}' is not indexed in SQLite.")

    activity_text = " | ".join(analysis.activities)

    try:
        # Remove existing detections through the ORM relationship and flush so SQLAlchemy
        # keeps the identity map clean if SQLite reuses primary-key integers.
        frame_row.detections.clear()
        db.flush()

        new_rows: List[Detection] = []
        if analysis.detected_objects:
            for obj in analysis.detected_objects:
                row = Detection(
                    frame_id=frame_row.frame_id,
                    object_type=obj.object_type.strip().lower(),
                    description=obj.description.strip(),
                    attributes=json.dumps(obj.attributes or {}),
                    activity=activity_text,
                    risk_level=analysis.risk_level,
                    explanation=analysis.explanation,
                    summary=analysis.summary,
                    model_used=analysis.model_used,
                )
                db.add(row)
                new_rows.append(row)
        else:
            # Persist a placeholder row so frames with zero detected objects (e.g. clear path)
            # are still recorded as analyzed in SQLite.
            row = Detection(
                frame_id=frame_row.frame_id,
                object_type="none",
                description="No objects detected",
                attributes="{}",
                activity=activity_text,
                risk_level=analysis.risk_level,
                explanation=analysis.explanation,
                summary=analysis.summary,
                model_used=analysis.model_used,
            )
            db.add(row)
            new_rows.append(row)

        db.commit()
        for row in new_rows:
            db.refresh(row)
        return new_rows
    except Exception:
        db.rollback()
        raise


def query_detections(
    db: Session,
    object_type: Optional[str] = None,
    location: Optional[str] = None,
    risk_level: Optional[str] = None,
    limit: int = 100,
    offset: int = 0,
) -> List[DetectionRecord]:
    """Query stored detections from SQLite with optional filters and pagination."""
    query = db.query(Detection).join(Frame, Detection.frame_id == Frame.frame_id).options(
        joinedload(Detection.frame)
    )

    if object_type and object_type.strip():
        pattern = f"%{object_type.strip()}%"
        query = query.filter(
            or_(
                Detection.object_type.ilike(pattern),
                Detection.description.ilike(pattern),
            )
        )

    if location and location.strip():
        query = query.filter(Frame.location.ilike(f"%{location.strip()}%"))

    if risk_level and risk_level.strip():
        query = query.filter(func.lower(Detection.risk_level) == risk_level.strip().lower())

    rows = (
        query.order_by(Frame.timestamp.asc(), Detection.id.asc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return [db_detection_to_record(row) for row in rows]


def get_db_stats(db: Session) -> DatasetStats:
    """Compute dataset summary statistics directly from SQLite frames."""
    rows = db.query(Frame).order_by(Frame.timestamp.asc()).all()
    observations = [db_frame_to_observation(row) for row in rows]
    return compute_stats(observations)
