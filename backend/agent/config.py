"""Centralized configuration for DroneGuard AI contextual memory and alert rules."""

from dataclasses import dataclass, field
from typing import FrozenSet


@dataclass(frozen=True)
class SecurityConfig:
    """Configurable zones and thresholds used by deterministic Python alert rules."""

    # Restricted property zones (lowercase normalized names)
    restricted_locations: FrozenSet[str] = field(
        default_factory=lambda: frozenset(
            {
                "restricted east gate",
                "warehouse courtyard",
                "north perimeter",
            }
        )
    )

    # Controlled entry/access zones monitored alongside restricted zones for repeated vehicles
    vehicle_monitored_locations: FrozenSet[str] = field(
        default_factory=lambda: frozenset(
            {
                "restricted east gate",
                "warehouse courtyard",
                "north perimeter",
                "main gate",
                "loading dock",
            }
        )
    )

    # RULE 1 — Loitering thresholds
    loitering_min_minutes: float = 5.0
    loitering_high_severity_minutes: float = 15.0
    loitering_max_gap_minutes: float = 15.0

    # RULE 2 — Nighttime window (22:00 through 04:59 UTC)
    night_start_hour: int = 22
    night_end_hour: int = 5

    # RULE 3 — Repeated vehicle presence thresholds
    repeated_vehicle_min_count: int = 2
    repeated_vehicle_window_hours: float = 24.0

    # RULE 4 — Safety / hazard keywords
    hazard_keywords: FrozenSet[str] = field(
        default_factory=lambda: frozenset(
            {
                "hazard",
                "hazardous",
                "high voltage",
                "chemical",
                "spill",
                "fire",
                "smoke",
                "exposed wire",
                "forklift",
                "heavy machinery",
                "unconscious",
                "injury",
                "injured",
                "fall",
            }
        )
    )

    restricted_entry_keywords: FrozenSet[str] = field(
        default_factory=lambda: frozenset(
            {
                "enters the restricted",
                "entering the restricted",
                "entering restricted",
                "slips through",
                "slipping through",
                "inside the restricted",
                "breach",
                "climbs over",
                "climbing fence",
            }
        )
    )

    routine_authorized_roles: FrozenSet[str] = field(
        default_factory=lambda: frozenset(
            {
                "security guard",
                "uniformed security",
                "facilities worker",
                "maintenance worker",
                "authorized staff",
                "authorized worker",
            }
        )
    )


DEFAULT_SECURITY_CONFIG = SecurityConfig()
