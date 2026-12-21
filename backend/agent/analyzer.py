"""Gemini-powered frame analysis module for DroneGuard AI (Phase 3).

Converts simulated drone frame descriptions and telemetry into structured
security observations using the official google-genai Python SDK.

NOTE: Inputs are simulated text descriptions, NOT real video frames or
computer-vision detections. An in-memory cache avoids redundant API calls
within a server session (database persistence is added in Phase 4).
"""

import json
import os
from typing import Any, Dict, List, Optional, Tuple

from google import genai
from google.genai import types
from pydantic import ValidationError

from schemas import DetectedObject, FrameAnalysis, FrameObservation

DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"

SYSTEM_INSTRUCTION = """You are DroneGuard AI, a careful property security analyst agent.
You receive SIMULATED textual drone frame descriptions and basic telemetry (not real video footage).
Convert each input observation into a single valid JSON object.

STRICT REASONING RULES:
1. Analyze ONLY information explicitly present in the provided description and telemetry.
2. Do NOT invent vehicle models, license plates, identities, ages, intentions, weapons, or visual details that are not stated.
3. Do NOT classify ordinary presence or routine activity (e.g., guard on shift, employees entering, normal parking, clear patrol path, normal delivery) as suspicious without contextual evidence.
4. Clearly separate observed facts (detected_objects, activities) from security interpretation (risk_level, explanation).
5. If authorization, identity, or intent cannot be determined from the text alone, explicitly state that uncertainty in explanation.
6. Set risk_level conservatively:
   - "low": normal/routine activity or empty/clear scene with no concerning indicator.
   - "medium": ambiguous or notable activity needing attention (e.g., lingering near a restricted gate, vehicle returning with no staff visible), without confirmed intrusion.
   - "high": explicit entry into a restricted zone under suspicious conditions (e.g., slipping through a restricted gate at night).
7. Return ONLY raw JSON matching this exact shape (no markdown fences, no extra text):
{
  "frame_id": "<exact frame_id from input>",
  "timestamp": "<exact ISO 8601 timestamp from input>",
  "detected_objects": [
    {
      "object_type": "<broad category like person, vehicle, gate, equipment>",
      "description": "<short factual description grounded in the input>",
      "attributes": {"<key>": "<value only if explicitly stated>"}
    }
  ],
  "activities": ["<short factual activity phrase grounded in the input>"],
  "location": "<exact location from input>",
  "risk_level": "low | medium | high",
  "explanation": "<short reasoning distinguishing fact from interpretation and noting any uncertainty>",
  "summary": "<one concise factual sentence summarizing the frame>"
}
"""

# In-memory cache keyed by frame_id to avoid unnecessary repeated Gemini API calls.
# Phase 4 will replace this ephemeral cache with SQLite persistence.
_ANALYSIS_CACHE: Dict[str, FrameAnalysis] = {}


class AnalyzerConfigError(RuntimeError):
    """Raised when required Gemini configuration (e.g. GEMINI_API_KEY) is missing."""


class AnalyzerServiceError(RuntimeError):
    """Raised when the Gemini API call fails or returns unusable output."""


def get_api_key() -> str:
    """Read GEMINI_API_KEY from environment without exposing it in responses or logs."""
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise AnalyzerConfigError(
            "GEMINI_API_KEY is not configured. Add it to backend/.env before calling analyze endpoints."
        )
    return api_key


def get_model_name() -> str:
    """Read the configurable Gemini model name from GEMINI_MODEL."""
    model = os.getenv("GEMINI_MODEL", DEFAULT_GEMINI_MODEL).strip()
    return model or DEFAULT_GEMINI_MODEL


def clear_cache() -> None:
    """Clear the in-memory analysis cache (useful for tests or manual resets)."""
    _ANALYSIS_CACHE.clear()


def _sanitize_error_message(message: str) -> str:
    """Ensure the configured API key is never leaked in an error message."""
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if api_key and api_key in message:
        return message.replace(api_key, "[REDACTED]")
    return message


def _create_client() -> genai.Client:
    """Initialize an official google-genai Client using GEMINI_API_KEY."""
    return genai.Client(api_key=get_api_key())


def _build_user_prompt(frame: FrameObservation) -> str:
    """Format a single simulated frame and its telemetry for Gemini."""
    payload = {
        "frame_id": frame.frame_id,
        "timestamp": frame.timestamp.isoformat().replace("+00:00", "Z"),
        "location": frame.location,
        "telemetry": {
            "latitude": frame.latitude,
            "longitude": frame.longitude,
            "altitude_meters": frame.altitude,
        },
        "context": {
            "lighting": frame.metadata.lighting,
            "weather": frame.metadata.weather,
            "zone_access": frame.metadata.zone_access,
            "is_simulated": frame.metadata.is_simulated,
        },
        "frame_description": frame.frame_description,
    }
    return (
        "Analyze the following simulated drone frame description and telemetry. "
        "Remember this is simulated text input, not real visual recognition.\n\n"
        f"{json.dumps(payload, indent=2)}"
    )


def _strip_code_fences(raw_text: str) -> str:
    """Strip accidental markdown ```json fences before JSON parsing."""
    text = raw_text.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    return text


def _parse_model_response(
    raw_text: str,
    frame: FrameObservation,
    model_used: str,
) -> FrameAnalysis:
    """Parse and validate Gemini's JSON text into a strict FrameAnalysis schema."""
    if not raw_text or not raw_text.strip():
        raise AnalyzerServiceError(f"Gemini returned an empty response for frame {frame.frame_id}.")

    try:
        data = json.loads(_strip_code_fences(raw_text))
    except json.JSONDecodeError as exc:
        raise AnalyzerServiceError(
            f"Gemini returned invalid JSON for frame {frame.frame_id}: {exc.msg}"
        ) from exc

    if not isinstance(data, dict):
        raise AnalyzerServiceError(
            f"Gemini returned unexpected JSON type ({type(data).__name__}) for frame {frame.frame_id}."
        )

    raw_risk = str(data.get("risk_level", "")).strip().lower()
    if raw_risk not in {"low", "medium", "high"}:
        raise AnalyzerServiceError(
            f"Gemini returned invalid risk_level '{data.get('risk_level')}' for frame {frame.frame_id}."
        )

    raw_objects = data.get("detected_objects", [])
    if not isinstance(raw_objects, list):
        raise AnalyzerServiceError(
            f"Gemini returned non-list detected_objects for frame {frame.frame_id}."
        )

    raw_activities = data.get("activities", [])
    if not isinstance(raw_activities, list):
        raise AnalyzerServiceError(
            f"Gemini returned non-list activities for frame {frame.frame_id}."
        )

    try:
        detected_objects = [DetectedObject.model_validate(item) for item in raw_objects]
        # Pin frame_id, timestamp, and location to authoritative dataset values.
        return FrameAnalysis(
            frame_id=frame.frame_id,
            timestamp=frame.timestamp,
            detected_objects=detected_objects,
            activities=[str(act).strip() for act in raw_activities if str(act).strip()],
            location=frame.location,
            risk_level=raw_risk,
            explanation=str(data.get("explanation", "")).strip() or "No explanation provided.",
            summary=str(data.get("summary", "")).strip() or frame.frame_description,
            model_used=model_used,
            is_simulated_input=frame.metadata.is_simulated,
        )
    except ValidationError as exc:
        raise AnalyzerServiceError(
            f"Gemini output failed schema validation for frame {frame.frame_id}: {exc}"
        ) from exc


def analyze_frame(
    frame: FrameObservation,
    *,
    client: Optional[Any] = None,
    model: Optional[str] = None,
    force_refresh: bool = False,
) -> Tuple[FrameAnalysis, bool]:
    """Analyze one simulated frame with Gemini.

    Returns a tuple of (FrameAnalysis, was_cached).
    Pass `client` to inject a mock client in automated tests.
    """
    model_used = (model or get_model_name()).strip()

    if not force_refresh and frame.frame_id in _ANALYSIS_CACHE:
        cached = _ANALYSIS_CACHE[frame.frame_id]
        if cached.model_used == model_used:
            return cached, True

    active_client = client if client is not None else _create_client()
    prompt = _build_user_prompt(frame)

    config = types.GenerateContentConfig(
        system_instruction=SYSTEM_INSTRUCTION,
        temperature=0.1,
        response_mime_type="application/json",
    )

    try:
        response = active_client.models.generate_content(
            model=model_used,
            contents=prompt,
            config=config,
        )
    except AnalyzerConfigError:
        raise
    except Exception as exc:
        safe_msg = _sanitize_error_message(str(exc))
        raise AnalyzerServiceError(
            f"Gemini API call failed for frame {frame.frame_id}: {safe_msg}"
        ) from exc

    raw_text = getattr(response, "text", None) or ""
    analysis = _parse_model_response(raw_text, frame, model_used)
    _ANALYSIS_CACHE[frame.frame_id] = analysis
    return analysis, False


def analyze_all_frames(
    frames: List[FrameObservation],
    *,
    client: Optional[Any] = None,
    model: Optional[str] = None,
    force_refresh: bool = False,
) -> Dict[str, Any]:
    """Sequentially analyze all provided frames using Gemini.

    Fails fast with AnalyzerConfigError if GEMINI_API_KEY is missing and no
    client was injected. Collects per-frame service errors so one failure does
    not discard successful observations.
    """
    model_used = (model or get_model_name()).strip()
    active_client = client if client is not None else _create_client()

    results: List[FrameAnalysis] = []
    errors: List[Dict[str, str]] = []
    analyzed_count = 0
    cached_count = 0

    for frame in frames:
        try:
            analysis, was_cached = analyze_frame(
                frame,
                client=active_client,
                model=model_used,
                force_refresh=force_refresh,
            )
            results.append(analysis)
            if was_cached:
                cached_count += 1
            else:
                analyzed_count += 1
        except AnalyzerServiceError as exc:
            errors.append({"frame_id": frame.frame_id, "error": str(exc)})

    return {
        "total_frames": len(frames),
        "analyzed_count": analyzed_count,
        "cached_count": cached_count,
        "failed_count": len(errors),
        "model_used": model_used,
        "results": results,
        "errors": errors,
    }
