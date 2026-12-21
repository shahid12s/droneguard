# DroneGuard AI

DroneGuard AI is a full-stack **Drone Security Analyst Agent** prototype for property monitoring. It ingests simulated drone video frame descriptions and telemetry, analyzes observations with Google Gemini into structured security records, persists everything in SQLite, applies deterministic Python alert rules backed by contextual memory, and presents the results in a React security dashboard with a grounded AI assistant.

> **Important:** All observations in `backend/data/frames.json` are **simulated text descriptions and synthetic telemetry**—not live drone footage, real computer-vision detections, or biometric identity tracking.

## Architecture

```
Simulated Dataset (frames.json)
        │
        ▼  POST /api/index-frames
FastAPI Backend + SQLAlchemy (SQLite: frames, detections, alerts)
   ├── Gemini Frame Analyzer (backend/agent/analyzer.py)   → POST /api/analyze-frame, /api/analyze-all
   ├── Contextual Memory     (backend/agent/memory.py)     → temporal cues & attribute continuity
   ├── Alert Rule Engine     (backend/agent/alerts.py)     → deterministic Python rules (1–4)
   └── AI Security Assistant (backend/agent/assistant.py)  → POST /api/ask (grounded in SQLite)
        │
        ▼  REST API (Axios)
React + Vite Dashboard (Overview · Frame Explorer · Security Alerts · AI Assistant)
```

## Tech Stack

- **Frontend:** React 18, Vite 6, JavaScript, Axios, Recharts, modern CSS (no Tailwind)
- **Backend:** Python 3.10+, FastAPI, Uvicorn, Pydantic v2
- **AI:** Google Gemini via the official `google-genai` SDK (default model: `gemini-3.5-flash-lite`, configurable via `GEMINI_MODEL`)
- **Database:** SQLite + SQLAlchemy 2.0 (with foreign keys enabled and indexed query columns)

## Project Structure

```
backend/
  main.py                # FastAPI app and REST endpoints
  database.py            # SQLite engine, FK pragma, SessionLocal, init_db
  models.py              # Frame, Detection, and Alert ORM models
  schemas.py             # Pydantic request/response schemas
  data_loader.py         # frames.json loader & ISO 8601 UTC timestamp parser
  repository.py          # SQLite query, indexing, and transactional upsert helpers
  requirements.txt
  .env.example
  agent/
    config.py            # Centralized zones, thresholds, and rule keywords
    analyzer.py          # Gemini-powered structured frame analysis
    memory.py            # Historical retrieval, continuity & dwell tracking
    alerts.py            # Deterministic security alert rules & persistence
    assistant.py         # Grounded Q&A assistant over SQLite records
  data/
    frames.json          # 18 chronological simulated observations
  tests/
    test_system.py       # Repeatable integration & scenario tests (mocked Gemini)
frontend/
  src/
    services/api.js      # Axios client for all backend endpoints
    utils/formatters.js  # Formatting and grouping helpers
    components/          # Sidebar, StatCard, SeverityBadge, DashboardCharts, FrameDetailModal
    pages/               # OverviewPage, FrameExplorerPage, SecurityAlertsPage, AssistantPage
    App.jsx
    App.css
    index.css
```

## Setup Instructions

### 1. Backend

```powershell
cd "D:\Shahid Projects\FlytBase\backend"
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `backend/.env` and set your own Gemini API key (never commit `.env` to git).

### 2. Frontend

```powershell
cd "D:\Shahid Projects\FlytBase\frontend"
npm install
```

## Environment Variables

### `backend/.env`

| Variable | Required | Default | Description |
| --- | --- | --- | --- |
| `GEMINI_API_KEY` | For Gemini endpoints | *(empty)* | Google Gemini API key (kept strictly server-side) |
| `GEMINI_MODEL` | No | `gemini-3.5-flash-lite` | Gemini model name used by analyzer and assistant |
| `ALLOWED_ORIGINS` | No | `http://localhost:5173,http://127.0.0.1:5173` | Comma-separated CORS origins |
| `DATABASE_URL` | No | `sqlite:///.../backend/data/droneguard.db` | Optional SQLAlchemy database URL override |

### `frontend/.env` (optional)

| Variable | Required | Default | Description |
| --- | --- | --- | --- |
| `VITE_API_BASE_URL` | No | `http://127.0.0.1:8000` | Base URL for FastAPI backend |

## Running the Project

**Terminal 1 — Backend:**
```powershell
cd "D:\Shahid Projects\FlytBase\backend"
.\.venv\Scripts\uvicorn main:app --reload --host 127.0.0.1 --port 8000
```

**Terminal 2 — Frontend:**
```powershell
cd "D:\Shahid Projects\FlytBase\frontend"
npm run dev
```

- Dashboard UI: `http://localhost:5173`
- API Swagger docs: `http://127.0.0.1:8000/docs`
- Health check: `http://127.0.0.1:8000/health`

## API Overview

| Method | Endpoint | Description |
| --- | --- | --- |
| `GET` | `/health` | Service health check |
| `GET` | `/api/stats` | Dataset summary computed from SQLite |
| `POST` | `/api/index-frames` | Idempotently import `frames.json` into SQLite |
| `GET` | `/api/frames` | List indexed frames (`object_type`, `location`, `start_time`, `end_time`, `limit`, `offset`) |
| `GET` | `/api/frames/{frame_id}` | Single frame details, detections, and analysis |
| `GET` | `/api/detections` | List stored detections (`object_type`, `location`, `risk_level`, `limit`, `offset`) |
| `POST` | `/api/analyze-frame` | Analyze one frame with Gemini, save to SQLite, return context & alerts |
| `POST` | `/api/analyze-all` | Sequentially analyze all indexed frames and persist successes |
| `POST` | `/api/evaluate-alerts` | Run deterministic Python alert rules without duplicating alerts |
| `GET` | `/api/alerts` | List stored alerts (`severity`, `status`, `alert_type`, `limit`, `offset`) |
| `PATCH` | `/api/alerts/{alert_id}/status` | Update alert status (`open`, `acknowledged`, `resolved`) |
| `POST` | `/api/ask` | Ask the AI Security Assistant using grounded SQLite context |

## Testing

**Backend integration & scenario suite** (isolated temp SQLite DB, mocked Gemini — no paid API calls required):

```powershell
cd "D:\Shahid Projects\FlytBase\backend"
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Covers all API endpoints, end-to-end persistence/deduplication, Scenarios A–F (normal public parking, nighttime restricted entry, loitering > 5 min, repeated vehicle, unrelated people, Gemini outage/secret redaction), and SQLite foreign-key enforcement.

**Frontend production build check:**

```powershell
cd "D:\Shahid Projects\FlytBase\frontend"
npm run build
```

## Known Limitations

- **Simulated inputs:** Descriptions and telemetry are synthetic JSON records rather than real drone video or computer vision.
- **Continuity without biometrics/LPR:** Person continuity requires explicit textual temporal cues or matching distinguishing attributes within 15 minutes; vehicles match by observable color/subtype rather than license plates.
- **Gemini API availability:** Free-tier/public Gemini endpoints may occasionally return transient `503 UNAVAILABLE` spikes; the backend reports these cleanly as HTTP `502` without fabricating results or leaking the API key.
- **No migration tool:** Schema tables are created via `Base.metadata.create_all()`; changing columns requires recreating the local SQLite DB or adding Alembic.
- **Single-timezone UTC evaluation:** Nighttime alerts (`22:00–05:00`) are evaluated in UTC.
- **Manual browser verification:** Automated headless browser E2E tests are not included; verify visual layout and interactive flows directly in the browser.
# FlytBase
