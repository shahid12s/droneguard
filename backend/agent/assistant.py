"""AI Security Assistant module for DroneGuard AI (Phase 6).

Answers natural-language questions using stored SQLite frames, detections,
and security alerts as grounded context for Google Gemini.
"""

import json
import re
from typing import Any, Dict, List, Optional

from google import genai
from google.genai import types
from sqlalchemy.orm import Session

from agent.alerts import query_alerts
from agent.analyzer import (
    AnalyzerConfigError,
    AnalyzerServiceError,
    _sanitize_error_message,
    get_api_key,
    get_model_name,
)
from agent.memory import load_observations

ASSISTANT_SYSTEM_INSTRUCTION = """You are the DroneGuard AI Security Analyst Assistant.
You answer user questions about recorded property monitoring events using ONLY the structured SQLite context provided to you.

STRICT RULES:
1. Base every claim strictly on the provided frames, detections, alerts, and summary counts.
2. Always cite relevant frame IDs (e.g., FRM-013), UTC timestamps, and locations when mentioning specific events.
3. NEVER invent detections, alerts, license plates, identities, vehicle models, or events that are not in the context.
4. Clearly state when requested information is missing or unavailable in the recorded data.
5. Distinguish stored observations/facts from security interpretations or rule-triggered alerts.
6. Note briefly when appropriate that underlying inputs are simulated text descriptions (not real camera video or biometric tracking).
7. Keep answers concise, clear, and well-structured using short paragraphs or bullet points.
"""


def _create_client() -> genai.Client:
    """Initialize an official google-genai Client using GEMINI_API_KEY."""
    return genai.Client(api_key=get_api_key())


def _extract_referenced_ids(answer: str, valid_frame_ids: List[str], valid_alert_ids: List[int]) -> Dict[str, List[Any]]:
    """Find frame IDs and alert IDs mentioned in the model's answer."""
    frame_hits = []
    for fid in valid_frame_ids:
        if re.search(rf"\b{re.escape(fid)}\b", answer, flags=re.IGNORECASE):
            frame_hits.append(fid)

    alert_hits = []
    for aid in valid_alert_ids:
        if re.search(rf"(?:alert\s*#?\s*{aid}\b|#{aid}\b)", answer, flags=re.IGNORECASE):
            alert_hits.append(aid)

    return {"frame_ids": frame_hits, "alert_ids": alert_hits}


def _build_assistant_context(db: Session) -> Dict[str, Any]:
    """Assemble grounded SQLite observations, alerts, and counts for Gemini."""
    observations = load_observations(db)
    alerts = query_alerts(db, limit=200, offset=0)

    analyzed_count = sum(1 for o in observations if o.source == "detections")
    total_detected_objects = sum(
        len(o.objects) for o in observations if o.source == "detections"
    )

    frame_context = [
        {
            "frame_id": o.frame_id,
            "timestamp": o.timestamp.isoformat().replace("+00:00", "Z"),
            "location": o.location,
            "zone_access": o.zone_access,
            "lighting": o.lighting,
            "data_source": o.source,
            "frame_description": o.frame_description,
            "objects": [
                {"object_type": obj.object_type, "description": obj.description, "attributes": obj.attributes}
                for obj in o.objects
            ],
            "activities": o.activities,
            "risk_level": o.risk_level,
            "summary": o.summary,
        }
        for o in observations
    ]

    alert_context = [
        {
            "alert_id": a.id,
            "alert_type": a.alert_type,
            "severity": a.severity,
            "status": a.status,
            "title": a.title,
            "location": a.location,
            "triggered_at": a.triggered_at.isoformat().replace("+00:00", "Z"),
            "rule_name": a.rule_name,
            "evidence_frame_ids": a.evidence_frame_ids,
            "description": a.description,
        }
        for a in alerts
    ]

    return {
        "summary_counts": {
            "total_frames_indexed": len(observations),
            "frames_analyzed_by_gemini": analyzed_count,
            "total_stored_object_detections": total_detected_objects,
            "total_alerts": len(alerts),
            "open_alerts": sum(1 for a in alerts if a.status == "open"),
            "high_severity_alerts": sum(1 for a in alerts if a.severity == "high"),
            "note": "Observations with data_source='frame_metadata' have not yet been analyzed by Gemini.",
        },
        "observations": frame_context,
        "alerts": alert_context,
    }


def answer_question(
    db: Session,
    question: str,
    *,
    client: Optional[Any] = None,
    model: Optional[str] = None,
) -> Dict[str, Any]:
    """Answer a security analyst question using SQLite records as Gemini context."""
    cleaned_question = question.strip()
    if not cleaned_question:
        raise ValueError("Question cannot be empty.")

    context = _build_assistant_context(db)
    model_used = (model or get_model_name()).strip()
    active_client = client if client is not None else _create_client()

    prompt = (
        "Here is the current SQLite monitoring context for DroneGuard AI "
        "(simulated drone text observations and stored alerts):\n\n"
        f"{json.dumps(context, indent=2)}\n\n"
        f"User question: {cleaned_question}\n\n"
        "Provide a clear, evidence-grounded answer citing frame IDs, timestamps, and locations."
    )

    config = types.GenerateContentConfig(
        system_instruction=ASSISTANT_SYSTEM_INSTRUCTION,
        temperature=0.2,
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
        raise AnalyzerServiceError(f"Gemini assistant request failed: {safe_msg}") from exc

    answer_text = (getattr(response, "text", None) or "").strip()
    if not answer_text:
        raise AnalyzerServiceError("Gemini returned an empty answer.")

    valid_frame_ids = [item["frame_id"] for item in context["observations"]]
    valid_alert_ids = [item["alert_id"] for item in context["alerts"]]
    refs = _extract_referenced_ids(answer_text, valid_frame_ids, valid_alert_ids)

    return {
        "question": cleaned_question,
        "answer": answer_text,
        "referenced_frame_ids": refs["frame_ids"],
        "referenced_alert_ids": refs["alert_ids"],
        "model_used": model_used,
        "observations_count": len(context["observations"]),
        "alerts_count": len(context["alerts"]),
    }
