"""Contextual Agent Memory module for DroneGuard AI (Phase 5).

Retrieves historical observations from SQLite and identifies temporal patterns,
attribute-based repeated appearances, and dwell sequences WITHOUT claiming
biometric identity recognition or persistent visual tracking.
"""

import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from agent.config import DEFAULT_SECURITY_CONFIG, SecurityConfig
from models import Frame

PERSON_TERMS = {"person", "individual", "guard", "worker", "employee", "driver", "pedestrian"}
VEHICLE_TERMS = {"vehicle", "truck", "car", "sedan", "van", "suv", "pickup", "lorry"}
COLOR_WORDS = ("blue", "white", "silver", "black", "red", "green", "yellow", "gray", "grey")
EXPLICIT_CONTINUITY_PHRASES = (
    "same person",
    "same individual",
    "still staying",
    "remains near",
    "remains at",
    "still near",
    "still standing",
    "continues walking",
    "still outside",
)
DISTINGUISHING_WORDS = (
    "red jacket",
    "green coat",
    "blue jacket",
    "yellow vest",
    "high-visibility vest",
    "black backpack",
    "red backpack",
    "tool cart",
    "flashlight",
    "mobile phone",
    "handheld phone",
    "white helmet",
    "hard hat",
    "coffee cup",
    "coffee cups",
)


def _ensure_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _parse_json_dict(raw: Optional[str]) -> Dict[str, Any]:
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else {}
    except json.JSONDecodeError:
        return {}


@dataclass
class MemoryObject:
    """Normalized object representation from persisted detections or frame metadata."""

    object_type: str
    description: str
    attributes: Dict[str, Any] = field(default_factory=dict)


@dataclass
class MemoryObservation:
    """Lightweight historical observation snapshot retrieved from SQLite."""

    frame_id: str
    timestamp: datetime
    location: str
    frame_description: str
    zone_access: str
    lighting: str
    objects: List[MemoryObject]
    activities: List[str]
    risk_level: Optional[str]
    summary: str
    source: str  # "detections" if Gemini-analyzed, otherwise "frame_metadata"

    @property
    def combined_text(self) -> str:
        parts = [self.frame_description, self.summary, " ".join(self.activities)]
        for obj in self.objects:
            parts.append(obj.description)
        return " ".join(p for p in parts if p).lower()

    @property
    def has_person(self) -> bool:
        for obj in self.objects:
            otype = obj.object_type.lower()
            desc = obj.description.lower()
            if otype in PERSON_TERMS or any(term in desc for term in ("person", "guard", "worker", "employee", "driver")):
                return True
        text = self.frame_description.lower()
        return bool(re.search(r"\b(person|people|guard|worker|employee|driver|pedestrian)\b", text))

    @property
    def has_vehicle(self) -> bool:
        for obj in self.objects:
            otype = obj.object_type.lower()
            if otype in VEHICLE_TERMS:
                return True
        text = self.frame_description.lower()
        return bool(re.search(r"\b(vehicle|truck|car|sedan|van|suv|pickup|lorry)\b", text))


@dataclass
class VehicleSignature:
    """Conservative attribute-based vehicle signature (not license plate recognition)."""

    key: str
    label: str
    color: Optional[str]
    subtype: str


@dataclass
class PersonDescriptor:
    """Conservative person descriptor extracted from text without inventing identity."""

    has_person: bool
    role_or_label: Optional[str]
    distinguishing_traits: frozenset
    has_explicit_continuity_cue: bool


@dataclass
class RepeatedAppearance:
    """Tracks repeated sightings of a matching vehicle signature across frames."""

    signature: VehicleSignature
    location: str
    frame_ids: List[str]
    timestamps: List[datetime]
    confidence: str
    uncertainty_note: str


@dataclass
class DwellSequence:
    """Consecutive observations of a person at a location with documented continuity basis."""

    location: str
    frame_ids: List[str]
    timestamps: List[datetime]
    duration_minutes: float
    continuity_basis: str  # "explicit_temporal_cue" | "shared_attributes"
    uncertainty_note: str


def _row_to_memory_observation(row: Frame) -> MemoryObservation:
    meta = _parse_json_dict(row.metadata_json)
    zone_access = str(meta.get("zone_access", "unknown")).lower()
    lighting = str(meta.get("lighting", "unknown")).lower()

    if row.detections:
        objects = [
            MemoryObject(
                object_type=det.object_type.strip().lower(),
                description=det.description.strip(),
                attributes=_parse_json_dict(det.attributes),
            )
            for det in row.detections
            if det.object_type.strip().lower() != "none"
        ]
        first = row.detections[0]
        activities = [item.strip() for item in first.activity.split(" | ") if item.strip()]
        risk_level = first.risk_level
        summary = first.summary
        source = "detections"
    else:
        sim_objects = meta.get("simulated_objects", [])
        objects = [
            MemoryObject(object_type=str(obj).strip().lower(), description=str(obj).strip())
            for obj in sim_objects
            if str(obj).strip()
        ]
        activities = []
        risk_level = None
        summary = row.frame_description
        source = "frame_metadata"

    return MemoryObservation(
        frame_id=row.frame_id,
        timestamp=_ensure_utc(row.timestamp),
        location=row.location,
        frame_description=row.frame_description,
        zone_access=zone_access,
        lighting=lighting,
        objects=objects,
        activities=activities,
        risk_level=risk_level,
        summary=summary,
        source=source,
    )


def load_observations(
    db: Session,
    up_to_timestamp: Optional[datetime] = None,
    location: Optional[str] = None,
) -> List[MemoryObservation]:
    """Load indexed SQLite observations chronologically, using detections when available."""
    query = db.query(Frame).options(joinedload(Frame.detections))
    if up_to_timestamp is not None:
        query = query.filter(Frame.timestamp <= _ensure_utc(up_to_timestamp))
    if location and location.strip():
        query = query.filter(func.lower(Frame.location) == location.strip().lower())

    rows = query.order_by(Frame.timestamp.asc(), Frame.id.asc()).all()
    return [_row_to_memory_observation(row) for row in rows]


def get_previous_observations_at_location(
    db: Session,
    location: str,
    before_timestamp: Optional[datetime] = None,
    limit: int = 20,
) -> List[MemoryObservation]:
    """Retrieve prior observations recorded at a specific location from SQLite."""
    query = (
        db.query(Frame)
        .options(joinedload(Frame.detections))
        .filter(func.lower(Frame.location) == location.strip().lower())
    )
    if before_timestamp is not None:
        query = query.filter(Frame.timestamp < _ensure_utc(before_timestamp))

    rows = query.order_by(Frame.timestamp.desc(), Frame.id.desc()).limit(limit).all()
    rows.reverse()
    return [_row_to_memory_observation(row) for row in rows]


def extract_vehicle_signatures(obs: MemoryObservation) -> List[VehicleSignature]:
    """Extract conservative vehicle signatures based on stated color and subtype."""
    if not obs.has_vehicle:
        return []

    found: Dict[str, VehicleSignature] = {}
    text = obs.combined_text

    # First check structured object entries (preferring Gemini attributes when available)
    for obj in obs.objects:
        otype = obj.object_type.lower()
        desc = obj.description.lower()
        if otype not in VEHICLE_TERMS and not any(t in desc for t in ("truck", "van", "sedan", "car", "suv")):
            continue

        subtype = "vehicle"
        for cand in ("truck", "van", "sedan", "suv", "pickup", "lorry", "car"):
            if cand in desc or cand == otype:
                subtype = cand
                break

        color = None
        raw_color = obj.attributes.get("color")
        if isinstance(raw_color, str) and raw_color.strip():
            color = raw_color.strip().lower()
        else:
            for c in COLOR_WORDS:
                if re.search(rf"\b{c}\b", desc) or re.search(rf"\b{c}\s+{subtype}\b", text):
                    color = c
                    break

        # Skip generic "vehicle" label if a more specific subtype exists in the same observation
        if subtype == "vehicle" and any(s.subtype != "vehicle" for s in found.values()):
            continue

        label = f"{color} {subtype}" if color else subtype
        key = label.replace(" ", "_")
        found[key] = VehicleSignature(key=key, label=label, color=color, subtype=subtype)

    # Fall back to description text if no specific subtype was parsed from object list
    if not found:
        for subtype in ("truck", "van", "sedan", "suv", "pickup", "lorry", "car", "vehicle"):
            if re.search(rf"\b{subtype}\b", text):
                color = None
                for c in COLOR_WORDS:
                    if re.search(rf"\b{c}\s+{subtype}\b", text):
                        color = c
                        break
                label = f"{color} {subtype}" if color else subtype
                key = label.replace(" ", "_")
                found[key] = VehicleSignature(key=key, label=label, color=color, subtype=subtype)
                break

    # Drop generic "vehicle" entry if a specific subtype (e.g. "blue_truck") was also extracted
    if len(found) > 1 and "vehicle" in found:
        del found["vehicle"]
    return list(found.values())


def extract_person_descriptor(obs: MemoryObservation) -> PersonDescriptor:
    """Extract conservative person continuity descriptors from an observation."""
    if not obs.has_person:
        return PersonDescriptor(False, None, frozenset(), False)

    text = obs.combined_text
    has_cue = any(phrase in text for phrase in EXPLICIT_CONTINUITY_PHRASES)

    role = None
    for cand in ("security guard", "facilities worker", "maintenance worker", "guard", "worker", "driver", "employee"):
        if cand in text:
            role = cand
            break

    traits = set()
    for term in DISTINGUISHING_WORDS:
        if term in text:
            traits.add(term)

    for obj in obs.objects:
        if obj.object_type.lower() in PERSON_TERMS:
            for k, v in obj.attributes.items():
                if k.lower() in {"clothing", "jacket", "coat", "backpack", "helmet", "vest", "color"} and v:
                    traits.add(f"{k.lower()}:{str(v).strip().lower()}")

    # Extract simple color + clothing pairs directly from text (e.g., "red jacket", "green coat")
    for match in re.finditer(r"\b(red|green|blue|black|white|yellow|gray|grey)\s+(jacket|coat|shirt|hoodie|cap|hat|backpack|vest)\b", text):
        traits.add(f"{match.group(1)} {match.group(2)}")

    return PersonDescriptor(
        has_person=True,
        role_or_label=role,
        distinguishing_traits=frozenset(traits),
        has_explicit_continuity_cue=has_cue,
    )


def _check_person_continuity(
    prev_obs: MemoryObservation,
    curr_obs: MemoryObservation,
    max_gap_minutes: float,
) -> Tuple[bool, str]:
    """Check whether two observations of a person have supported continuity.

    Never assumes two generic 'person' observations are the same individual.
    """
    prev_desc = extract_person_descriptor(prev_obs)
    curr_desc = extract_person_descriptor(curr_obs)
    if not prev_desc.has_person or not curr_desc.has_person:
        return False, "missing_person"

    gap_minutes = (curr_obs.timestamp - prev_obs.timestamp).total_seconds() / 60.0
    if gap_minutes < 0 or gap_minutes > max_gap_minutes:
        return False, "gap_exceeded"

    # If both carry conflicting distinguishing clothing/items (e.g. red jacket vs green coat),
    # explicitly treat them as distinct people unless an explicit continuity phrase exists.
    clothing_colors_prev = {t for t in prev_desc.distinguishing_traits if any(w in t for w in ("jacket", "coat", "hoodie", "shirt"))}
    clothing_colors_curr = {t for t in curr_desc.distinguishing_traits if any(w in t for w in ("jacket", "coat", "hoodie", "shirt"))}
    if clothing_colors_prev and clothing_colors_curr and clothing_colors_prev.isdisjoint(clothing_colors_curr):
        return False, "conflicting_attributes"

    if curr_desc.has_explicit_continuity_cue:
        return True, "explicit_temporal_cue"

    shared_traits = prev_desc.distinguishing_traits & curr_desc.distinguishing_traits
    if shared_traits:
        return True, "shared_attributes"

    return False, "uncertain_identity"


def find_dwell_sequences(
    observations: List[MemoryObservation],
    config: SecurityConfig = DEFAULT_SECURITY_CONFIG,
) -> List[DwellSequence]:
    """Group consecutive observations of a person at each location into dwell sequences."""
    by_location: Dict[str, List[MemoryObservation]] = {}
    for obs in observations:
        if obs.has_person:
            by_location.setdefault(obs.location, []).append(obs)

    sequences: List[DwellSequence] = []
    for location, loc_obs in by_location.items():
        loc_obs.sort(key=lambda item: item.timestamp)
        current_group: List[MemoryObservation] = []
        bases: List[str] = []

        for obs in loc_obs:
            if not current_group:
                current_group = [obs]
                bases = []
                continue

            linked, reason = _check_person_continuity(
                current_group[-1],
                obs,
                max_gap_minutes=config.loitering_max_gap_minutes,
            )
            if linked:
                current_group.append(obs)
                bases.append(reason)
            else:
                if len(current_group) >= 2:
                    duration = (current_group[-1].timestamp - current_group[0].timestamp).total_seconds() / 60.0
                    basis = "explicit_temporal_cue" if "explicit_temporal_cue" in bases else "shared_attributes"
                    sequences.append(
                        DwellSequence(
                            location=location,
                            frame_ids=[o.frame_id for o in current_group],
                            timestamps=[o.timestamp for o in current_group],
                            duration_minutes=round(duration, 2),
                            continuity_basis=basis,
                            uncertainty_note=(
                                "Continuity is inferred from textual/temporal cues or shared attributes, "
                                "not biometric or persistent visual identity tracking."
                            ),
                        )
                    )
                current_group = [obs]
                bases = []

        if len(current_group) >= 2:
            duration = (current_group[-1].timestamp - current_group[0].timestamp).total_seconds() / 60.0
            basis = "explicit_temporal_cue" if "explicit_temporal_cue" in bases else "shared_attributes"
            sequences.append(
                DwellSequence(
                    location=location,
                    frame_ids=[o.frame_id for o in current_group],
                    timestamps=[o.timestamp for o in current_group],
                    duration_minutes=round(duration, 2),
                    continuity_basis=basis,
                    uncertainty_note=(
                        "Continuity is inferred from textual/temporal cues or shared attributes, "
                        "not biometric or persistent visual identity tracking."
                    ),
                )
            )

    return sequences


def find_repeated_vehicles(
    observations: List[MemoryObservation],
    config: SecurityConfig = DEFAULT_SECURITY_CONFIG,
) -> List[RepeatedAppearance]:
    """Identify repeated vehicle appearances at the same location using matching attributes."""
    groups: Dict[Tuple[str, str], Tuple[VehicleSignature, str, List[MemoryObservation]]] = {}

    for obs in observations:
        for sig in extract_vehicle_signatures(obs):
            # Require at least a color or specific subtype to avoid lumping unrelated "vehicles"
            if sig.key == "vehicle":
                continue
            group_key = (obs.location.lower(), sig.key)
            if group_key not in groups:
                groups[group_key] = (sig, obs.location, [obs])
            else:
                groups[group_key][2].append(obs)

    repeated: List[RepeatedAppearance] = []
    max_window_seconds = config.repeated_vehicle_window_hours * 3600.0
    for sig, location, matched_obs in groups.values():
        matched_obs.sort(key=lambda item: item.timestamp)
        if len(matched_obs) < config.repeated_vehicle_min_count:
            continue

        span_seconds = (matched_obs[-1].timestamp - matched_obs[0].timestamp).total_seconds()
        if span_seconds > max_window_seconds:
            continue

        confidence = "attribute_match" if sig.color else "subtype_match_only"
        uncertainty = (
            f"Matched based on observable attribute description ('{sig.label}'); "
            "no license plate or unique vehicle ID is available, so distinct identical-looking vehicles cannot be ruled out."
        )
        repeated.append(
            RepeatedAppearance(
                signature=sig,
                location=location,
                frame_ids=[o.frame_id for o in matched_obs],
                timestamps=[o.timestamp for o in matched_obs],
                confidence=confidence,
                uncertainty_note=uncertainty,
            )
        )

    return repeated


def build_frame_context(
    db: Session,
    frame_id: str,
    config: SecurityConfig = DEFAULT_SECURITY_CONFIG,
) -> Dict[str, Any]:
    """Build a contextual memory summary for a single indexed frame."""
    all_obs = load_observations(db)
    target = next((obs for obs in all_obs if obs.frame_id.lower() == frame_id.strip().lower()), None)
    if target is None:
        return {"frame_id": frame_id, "found": False}

    prior_same_location = [
        obs for obs in all_obs
        if obs.location.lower() == target.location.lower() and obs.timestamp < target.timestamp
    ]
    up_to_target = [obs for obs in all_obs if obs.timestamp <= target.timestamp]

    matching_dwell = [
        seq for seq in find_dwell_sequences(up_to_target, config)
        if target.frame_id in seq.frame_ids
    ]
    matching_vehicles = [
        rep for rep in find_repeated_vehicles(up_to_target, config)
        if target.frame_id in rep.frame_ids
    ]

    # Check if an earlier person appeared at the same location with uncertain continuity
    uncertain_person_matches = []
    if target.has_person:
        for prev in reversed(prior_same_location):
            if not prev.has_person:
                continue
            linked, reason = _check_person_continuity(prev, target, config.loitering_max_gap_minutes)
            if not linked and reason == "uncertain_identity":
                uncertain_person_matches.append(prev.frame_id)

    return {
        "frame_id": target.frame_id,
        "location": target.location,
        "prior_observations_at_location": [p.frame_id for p in prior_same_location[-5:]],
        "active_dwell_sequences": [
            {
                "frame_ids": seq.frame_ids,
                "duration_minutes": seq.duration_minutes,
                "continuity_basis": seq.continuity_basis,
                "uncertainty_note": seq.uncertainty_note,
            }
            for seq in matching_dwell
        ],
        "repeated_vehicle_matches": [
            {
                "vehicle_label": rep.signature.label,
                "frame_ids": rep.frame_ids,
                "confidence": rep.confidence,
                "uncertainty_note": rep.uncertainty_note,
            }
            for rep in matching_vehicles
        ],
        "uncertain_person_matches": uncertain_person_matches,
    }
