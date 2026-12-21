"""Repeatable end-to-end integration and scenario tests for DroneGuard AI (Phase 7).

Uses an isolated temporary SQLite database and mocked Gemini responses so tests
run deterministically with zero external network or paid API calls.

Run from backend/:
    .\\.venv\\Scripts\\python.exe -m unittest discover -s tests -v
"""

import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

BACKEND_DIR = Path(__file__).resolve().parent.parent
TMP_DIR = tempfile.TemporaryDirectory()
TMP_DB = Path(TMP_DIR.name) / "test_system.db"
os.environ["DATABASE_URL"] = f"sqlite:///{TMP_DB.as_posix()}"

if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import inspect, text  # noqa: E402

from agent import analyzer, assistant  # noqa: E402
from agent.alerts import evaluate_observations  # noqa: E402
from agent.memory import MemoryObject, MemoryObservation  # noqa: E402
from database import Base, SessionLocal, engine  # noqa: E402
from main import app  # noqa: E402
from models import Alert, Detection, Frame  # noqa: E402


def _mock_gemini_analysis(model, contents, config):
    if '"frame_id": "FRM-004"' in contents:
        return SimpleNamespace(
            text=json.dumps({
                "frame_id": "FRM-004",
                "timestamp": "2026-12-20T09:05:00Z",
                "detected_objects": [
                    {"object_type": "vehicle", "description": "Blue truck", "attributes": {"color": "blue"}},
                    {"object_type": "gate", "description": "Main gate barrier arm", "attributes": {"state": "rising"}},
                ],
                "activities": ["blue truck entering through the main gate"],
                "location": "Main Gate",
                "risk_level": "low",
                "explanation": "Routine entry through a controlled gate; authorization is not stated.",
                "summary": "A blue truck enters through the main gate as the barrier arm rises.",
            })
        )
    if '"frame_id": "FRM-010"' in contents:
        return SimpleNamespace(
            text=json.dumps({
                "frame_id": "FRM-010",
                "timestamp": "2026-12-20T13:40:00Z",
                "detected_objects": [],
                "activities": ["clear patrol path"],
                "location": "North Perimeter",
                "risk_level": "low",
                "explanation": "No objects or activity described.",
                "summary": "North perimeter patrol path is clear.",
            })
        )
    if '"frame_id": "FRM-017"' in contents:
        return SimpleNamespace(
            text=json.dumps({
                "frame_id": "FRM-017",
                "timestamp": "2026-12-20T23:02:00Z",
                "detected_objects": [
                    {"object_type": "person", "description": "Person slipping through east gate", "attributes": {}},
                ],
                "activities": ["entering restricted zone at night"],
                "location": "Restricted East Gate",
                "risk_level": "high",
                "explanation": "Nighttime entry into a restricted zone; identity unknown.",
                "summary": "At night, a person slips through the partially open restricted east gate.",
            })
        )
    return SimpleNamespace(
        text=json.dumps({
            "frame_id": "IGNORED",
            "timestamp": "2026-12-20T00:00:00Z",
            "detected_objects": [
                {"object_type": "person", "description": "Observed person", "attributes": {}},
            ],
            "activities": ["observed activity"],
            "location": "IGNORED",
            "risk_level": "low",
            "explanation": "Mocked analysis grounded in simulated input.",
            "summary": "Observed simulated activity.",
        })
    )


def _mock_assistant_reply(model, contents, config):
    return SimpleNamespace(
        text=(
            "Based on stored records, a blue truck entered the Main Gate in FRM-004 (2026-12-20T09:05:00Z). "
            "Alert #1 flags repeated blue truck presence, and a person remained at Restricted East Gate "
            "across FRM-013 to FRM-015. Nighttime entry occurred in FRM-017 (2026-12-20T23:02:00Z)."
        )
    )


def _make_obs(fid, iso_ts, loc, desc, objects, zone_access="public", lighting="daylight"):
    ts = datetime.fromisoformat(iso_ts.replace("Z", "+00:00")).astimezone(timezone.utc)
    return MemoryObservation(
        frame_id=fid,
        timestamp=ts,
        location=loc,
        frame_description=desc,
        zone_access=zone_access,
        lighting=lighting,
        objects=[MemoryObject(o, d, a) for o, d, a in objects],
        activities=[],
        risk_level=None,
        summary=desc,
        source="detections",
    )


class TestEndToEndAndEndpoints(unittest.TestCase):
    def setUp(self):
        Base.metadata.drop_all(bind=engine)
        Base.metadata.create_all(bind=engine)
        analyzer.clear_cache()

    def test_01_health_and_root(self):
        with TestClient(app) as client:
            r_health = client.get("/health")
            self.assertEqual(r_health.status_code, 200)
            self.assertEqual(r_health.json()["status"], "ok")

            r_root = client.get("/")
            self.assertEqual(r_root.status_code, 200)
            for key in ("docs", "health", "frames", "detections", "alerts", "ask", "stats"):
                self.assertIn(key, r_root.json())

    def test_02_full_end_to_end_workflow(self):
        fake_analyzer = SimpleNamespace(models=SimpleNamespace(generate_content=_mock_gemini_analysis))
        fake_assistant = SimpleNamespace(models=SimpleNamespace(generate_content=_mock_assistant_reply))

        with TestClient(app) as client:
            # 1-2. Index dataset (and confirm idempotency)
            r1 = client.post("/api/index-frames")
            self.assertEqual(r1.status_code, 200)
            self.assertEqual(r1.json()["inserted_count"], 18)
            self.assertEqual(r1.json()["total_frames_in_db"], 18)

            r2 = client.post("/api/index-frames")
            self.assertEqual(r2.json()["inserted_count"], 0)
            self.assertEqual(r2.json()["existing_count"], 18)

            # Stats derived from SQLite
            stats = client.get("/api/stats").json()
            self.assertEqual(stats["total_frames"], 18)
            self.assertEqual(stats["unique_locations"], 7)

            # Bug fix regression: object_type='battery' must NOT match JSON key 'battery_pct'
            self.assertEqual(client.get("/api/frames", params={"object_type": "battery"}).json(), [])

            # Filtering & pagination
            pg1 = client.get("/api/frames", params={"limit": 5, "offset": 0}).json()
            pg2 = client.get("/api/frames", params={"limit": 5, "offset": 5}).json()
            self.assertEqual(len(pg1), 5)
            self.assertEqual(len(pg2), 5)
            self.assertNotEqual(pg1[0]["frame_id"], pg2[0]["frame_id"])

            # Invalid time filter returns 400
            self.assertEqual(client.get("/api/frames", params={"start_time": "invalid"}).status_code, 400)

            # 3-5. Analyze single frame, persist, and re-analyze without duplicates
            with patch.object(analyzer, "_create_client", return_value=fake_analyzer):
                r_af1 = client.post("/api/analyze-frame", json={"frame_id": "FRM-004"})
                self.assertEqual(r_af1.status_code, 200)
                self.assertEqual(r_af1.json()["risk_level"], "low")
                self.assertIn("contextual_memory", r_af1.json())

                r_af2 = client.post("/api/analyze-frame", json={"frame_id": "FRM-004", "force_refresh": True})
                self.assertEqual(r_af2.status_code, 200)

            detail = client.get("/api/frames/FRM-004").json()
            self.assertTrue(detail["is_analyzed"])
            self.assertEqual(len(detail["detections"]), 2)

            # 6. Analyze all sequentially (reusing persisted FRM-004)
            with patch.object(analyzer, "_create_client", return_value=fake_analyzer):
                r_all = client.post("/api/analyze-all")
                self.assertEqual(r_all.status_code, 200)
                self.assertEqual(r_all.json()["cached_count"], 1)
                self.assertEqual(r_all.json()["analyzed_count"], 17)
                self.assertEqual(r_all.json()["failed_count"], 0)

            # Empty-object frame persisted cleanly
            d_010 = client.get("/api/frames/FRM-010").json()
            self.assertTrue(d_010["is_analyzed"])
            self.assertEqual(d_010["detections"][0]["object_type"], "none")

            # Detection search
            veh = client.get("/api/detections", params={"object_type": "vehicle"}).json()
            self.assertTrue(any(d["frame_id"] == "FRM-004" for d in veh))
            self.assertEqual(client.get("/api/detections", params={"risk_level": "nope"}).status_code, 400)

            # 7-8. Evaluate alerts (and verify no duplicates on repeat)
            e1 = client.post("/api/evaluate-alerts").json()
            self.assertEqual(e1["total_alerts_in_db"], 7)
            e2 = client.post("/api/evaluate-alerts").json()
            self.assertEqual(e2["new_alerts_count"], 0)
            self.assertEqual(e2["updated_alerts_count"], 0)

            # 9. Retrieve & update alert status
            alerts = client.get("/api/alerts").json()
            self.assertEqual(len(alerts), 7)
            target_id = alerts[0]["id"]
            self.assertEqual(
                client.patch(f"/api/alerts/{target_id}/status", json={"status": "acknowledged"}).json()["status"],
                "acknowledged",
            )
            self.assertEqual(
                client.patch(f"/api/alerts/{target_id}/status", json={"status": "resolved"}).json()["status"],
                "resolved",
            )
            self.assertEqual(client.patch("/api/alerts/99999/status", json={"status": "open"}).status_code, 404)

            # 10-11. Ask AI assistant grounded in SQLite records
            with patch.object(assistant, "_create_client", return_value=fake_assistant):
                r_ask = client.post("/api/ask", json={"question": "Summarise recorded events."})
                self.assertEqual(r_ask.status_code, 200)
                body = r_ask.json()
                self.assertEqual(body["observations_count"], 18)
                self.assertEqual(body["alerts_count"], 7)
                self.assertIn("FRM-004", body["referenced_frame_ids"])
                self.assertIn("FRM-017", body["referenced_frame_ids"])
                self.assertIn(1, body["referenced_alert_ids"])

            # Verify persistence & uniqueness directly in a fresh DB session
            with SessionLocal() as db:
                self.assertEqual(db.query(Frame).count(), 18)
                self.assertEqual(db.query(Alert).count(), 7)
                self.assertGreaterEqual(db.query(Detection).count(), 18)
                tables = set(inspect(engine).get_table_names())
                self.assertTrue({"frames", "detections", "alerts"}.issubset(tables))
                # FK constraint enabled check
                fk_state = db.execute(text("PRAGMA foreign_keys")).scalar()
                self.assertEqual(fk_state, 1)


class TestSecurityScenarios(unittest.TestCase):
    def test_scenario_a_normal_vehicle_public_parking(self):
        obs = [
            _make_obs(
                "SC-A1",
                "2026-12-20T08:30:00Z",
                "Parking Area",
                "A silver sedan parks inside visitor slot B2.",
                [("vehicle", "Silver sedan", {"color": "silver"})],
            ),
            _make_obs(
                "SC-A2",
                "2026-12-20T12:30:00Z",
                "Parking Area",
                "A silver sedan remains parked inside visitor slot B2.",
                [("vehicle", "Silver sedan", {"color": "silver"})],
            ),
        ]
        self.assertEqual(evaluate_observations(obs), [])

    def test_scenario_b_person_restricted_zone_night(self):
        obs = [
            _make_obs(
                "SC-B1",
                "2026-12-20T23:05:00Z",
                "Restricted East Gate",
                "A person slips through the restricted east gate at night.",
                [("person", "Person", {})],
                zone_access="restricted",
                lighting="night_low",
            )
        ]
        alerts = evaluate_observations(obs)
        self.assertTrue(any(a.rule_name == "RULE_2_NIGHTTIME_RESTRICTED" and a.severity == "high" for a in alerts))

    def test_scenario_c_loitering_over_five_minutes(self):
        obs = [
            _make_obs(
                "SC-C1",
                "2026-12-20T18:00:00Z",
                "Restricted East Gate",
                "A person stands directly outside the locked restricted east gate.",
                [("person", "Person", {})],
                zone_access="restricted",
            ),
            _make_obs(
                "SC-C2",
                "2026-12-20T18:08:00Z",
                "Restricted East Gate",
                "A person remains near the restricted east gate waiting by the card reader.",
                [("person", "Person", {})],
                zone_access="restricted",
            ),
        ]
        alerts_8m = [a for a in evaluate_observations(obs) if a.rule_name == "RULE_1_LOITERING"]
        self.assertEqual(len(alerts_8m), 1)
        self.assertEqual(alerts_8m[0].severity, "medium")

        obs.append(
            _make_obs(
                "SC-C3",
                "2026-12-20T18:16:00Z",
                "Restricted East Gate",
                "The same person is still staying near the restricted east gate.",
                [("person", "Person", {})],
                zone_access="restricted",
            )
        )
        alerts_16m = [a for a in evaluate_observations(obs) if a.rule_name == "RULE_1_LOITERING"]
        self.assertEqual(len(alerts_16m), 1)
        self.assertEqual(alerts_16m[0].severity, "high")

    def test_scenario_d_repeated_vehicle_near_restricted_area(self):
        obs = [
            _make_obs(
                "SC-D1",
                "2026-12-20T09:00:00Z",
                "Loading Dock",
                "A blue truck reverses into bay 2.",
                [("vehicle", "Blue truck", {"color": "blue"})],
                zone_access="controlled",
            ),
            _make_obs(
                "SC-D2",
                "2026-12-20T15:50:00Z",
                "Loading Dock",
                "The blue truck parks near bay 2 again.",
                [("vehicle", "Blue truck", {"color": "blue"})],
                zone_access="controlled",
            ),
        ]
        alerts = [a for a in evaluate_observations(obs) if a.rule_name == "RULE_3_REPEATED_VEHICLE"]
        self.assertEqual(len(alerts), 1)
        self.assertEqual(alerts[0].severity, "medium")

    def test_scenario_e_two_unrelated_people_same_location(self):
        obs = [
            _make_obs(
                "SC-E1",
                "2026-12-20T14:00:00Z",
                "Restricted East Gate",
                "A person in a red jacket stands near the restricted east gate.",
                [("person", "Person", {"clothing": "red jacket"})],
                zone_access="restricted",
            ),
            _make_obs(
                "SC-E2",
                "2026-12-20T14:07:00Z",
                "Restricted East Gate",
                "A person wearing a green coat walks past the restricted east gate.",
                [("person", "Person", {"clothing": "green coat"})],
                zone_access="restricted",
            ),
        ]
        self.assertEqual(evaluate_observations(obs), [])

    def test_scenario_f_gemini_api_unavailable(self):
        Base.metadata.drop_all(bind=engine)
        Base.metadata.create_all(bind=engine)
        analyzer.clear_cache()

        secret = "MOCK-SECRET-DO-NOT-LEAK"

        def failing_call(**kwargs):
            raise RuntimeError(f"503 UNAVAILABLE for key {secret}")

        failing_client = SimpleNamespace(models=SimpleNamespace(generate_content=failing_call))

        with TestClient(app) as client:
            client.post("/api/index-frames")

            # Missing API key -> 503
            with patch.dict(os.environ, {"GEMINI_API_KEY": ""}, clear=False):
                self.assertEqual(client.post("/api/analyze-frame", json={"frame_id": "FRM-004"}).status_code, 503)
                self.assertEqual(client.post("/api/ask", json={"question": "What happened?"}).status_code, 503)

            # Upstream failure -> 502 with secret redacted and NO fabricated detections persisted
            with patch.dict(os.environ, {"GEMINI_API_KEY": secret}, clear=False):
                with patch.object(analyzer, "_create_client", return_value=failing_client):
                    r_f = client.post("/api/analyze-frame", json={"frame_id": "FRM-004"})
                    self.assertEqual(r_f.status_code, 502)
                    self.assertNotIn(secret, r_f.json()["detail"])
                    self.assertIn("[REDACTED]", r_f.json()["detail"])
                    self.assertFalse(client.get("/api/frames/FRM-004").json()["is_analyzed"])

                with patch.object(assistant, "_create_client", return_value=failing_client):
                    r_a = client.post("/api/ask", json={"question": "Summarise alerts."})
                    self.assertEqual(r_a.status_code, 502)
                    self.assertNotIn(secret, r_a.json()["detail"])


def tearDownModule():
    engine.dispose()
    TMP_DIR.cleanup()


if __name__ == "__main__":
    unittest.main()
