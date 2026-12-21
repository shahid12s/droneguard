"""Dataset loading, filtering, and statistics helpers for simulated frames."""

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

from schemas import DatasetStats, FrameObservation

DATA_FILE_PATH = Path(__file__).resolve().parent / "data" / "frames.json"


def parse_timestamp(value: str) -> datetime:
    """Parse an ISO 8601 timestamp string into a timezone-aware UTC datetime.

    Accepts strings ending in 'Z' (e.g. '2026-12-20T09:00:00Z') or explicit
    UTC offsets (e.g. '2026-12-20T09:00:00+00:00'). Naive timestamps are
    treated as UTC. Raises ValueError if the string cannot be parsed.
    """
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("Timestamp cannot be empty.")

    normalized = cleaned[:-1] + "+00:00" if cleaned.endswith("Z") else cleaned
    parsed = datetime.fromisoformat(normalized)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def load_frames(file_path: Path = DATA_FILE_PATH) -> List[FrameObservation]:
    """Load, validate, verify uniqueness, and chronologically sort simulated frames."""
    if not file_path.exists():
        raise FileNotFoundError(f"Simulated dataset not found at: {file_path}")

    with file_path.open("r", encoding="utf-8") as handle:
        raw_records = json.load(handle)

    if not isinstance(raw_records, list):
        raise ValueError("Dataset JSON must be a list of frame observation objects.")

    frames = [FrameObservation.model_validate(record) for record in raw_records]

    seen_ids = set()
    for frame in frames:
        if frame.frame_id in seen_ids:
            raise ValueError(f"Duplicate frame_id detected in dataset: {frame.frame_id}")
        seen_ids.add(frame.frame_id)

    frames.sort(key=lambda item: item.timestamp)
    return frames


def get_frame_by_id(
    frame_id: str,
    frames: Optional[List[FrameObservation]] = None,
) -> Optional[FrameObservation]:
    """Return the matching frame observation by frame_id (case-insensitive), or None."""
    target = frame_id.strip().lower()
    if not target:
        return None

    dataset = frames if frames is not None else load_frames()
    for frame in dataset:
        if frame.frame_id.lower() == target:
            return frame
    return None


def filter_frames(
    frames: List[FrameObservation],
    object_type: Optional[str] = None,
    location: Optional[str] = None,
    start_time: Optional[datetime] = None,
    end_time: Optional[datetime] = None,
) -> List[FrameObservation]:
    """Filter chronological frame observations using optional query criteria."""
    results = frames

    if object_type and object_type.strip():
        needle = object_type.strip().lower()
        results = [
            frame
            for frame in results
            if needle in frame.frame_description.lower()
            or any(needle in obj.lower() for obj in frame.metadata.simulated_objects)
        ]

    if location and location.strip():
        needle = location.strip().lower()
        results = [frame for frame in results if needle in frame.location.lower()]

    if start_time is not None:
        results = [frame for frame in results if frame.timestamp >= start_time]

    if end_time is not None:
        results = [frame for frame in results if frame.timestamp <= end_time]

    return results


def _format_duration(total_seconds: int) -> str:
    """Format a duration in seconds as a readable string (e.g. '15h 10m 0s')."""
    hours, remainder = divmod(total_seconds, 3600)
    minutes, seconds = divmod(remainder, 60)

    parts = []
    if hours:
        parts.append(f"{hours}h")
    if minutes or hours:
        parts.append(f"{minutes}m")
    parts.append(f"{seconds}s")
    return " ".join(parts)


def compute_stats(frames: List[FrameObservation]) -> DatasetStats:
    """Compute basic summary statistics directly from the loaded dataset."""
    if not frames:
        return DatasetStats(
            total_frames=0,
            first_timestamp=None,
            last_timestamp=None,
            unique_locations=0,
            locations=[],
            duration_seconds=0,
            total_duration_display="0s",
            is_simulated=True,
        )

    ordered = sorted(frames, key=lambda item: item.timestamp)
    first_ts = ordered[0].timestamp
    last_ts = ordered[-1].timestamp
    duration_seconds = int((last_ts - first_ts).total_seconds())
    unique_locations = sorted({frame.location for frame in ordered})

    return DatasetStats(
        total_frames=len(ordered),
        first_timestamp=first_ts,
        last_timestamp=last_ts,
        unique_locations=len(unique_locations),
        locations=unique_locations,
        duration_seconds=duration_seconds,
        total_duration_display=_format_duration(duration_seconds),
        is_simulated=all(frame.metadata.is_simulated for frame in ordered),
    )
