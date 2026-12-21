# DroneGuard AI — Production Deployment Guide

This guide covers deploying **DroneGuard AI** with:
- **Backend:** Render (FastAPI + Uvicorn)
- **Frontend:** Vercel (React + Vite)
- **Database:** SQLite (configurable via `DATABASE_URL`)

> **Important:** Nothing is deployed automatically by this guide, and no real API keys are committed in any config file.

---

## 1. SQLite Persistence on Render (Read First)

- **Local default:** `backend/data/droneguard.db` (resolved automatically when `DATABASE_URL` is unset).
- **Render Persistent Disk (recommended if keeping SQLite):** `render.yaml` mounts a 1 GB persistent disk at `/var/data` and sets:
  ```
  DATABASE_URL=sqlite:////var/data/droneguard.db
  ```
  (Notice the **four slashes** `sqlite:////var/data/...` — the first three indicate a SQLite URL, and the fourth starts the absolute Linux path `/var/data/droneguard.db`.)
- **Plan requirement:** Render Persistent Disks require a **paid Render plan (`starter` or higher)**.
- **If using Render's Free tier:** Free web services have an **ephemeral filesystem**. Any SQLite file is wiped on restart, redeploy, or spin-down. If you deploy on Free tier, remove the `disk:` block from `render.yaml` and leave `DATABASE_URL` unset (or set `AUTO_INDEX_ON_STARTUP=true` so `frames.json` re-imports idempotently on boot). For durable Free-tier storage later, migrate `DATABASE_URL` to a managed PostgreSQL database.
- **No duplicate frames:** `init_db()` creates tables on startup without deleting data, and `AUTO_INDEX_ON_STARTUP=true` (as well as `POST /api/index-frames`) skips existing `frame_id` values.

---

## 2. Environment Variables You Must Enter Manually

### Render (Backend)

| Variable | Value | Notes |
| --- | --- | --- |
| `GEMINI_API_KEY` | Your Google Gemini API key | Kept server-side only (`sync: false`) |
| `GEMINI_MODEL` | `gemini-3.5-flash-lite` | Optional; defaults to `gemini-3.5-flash-lite` |
| `ALLOWED_ORIGINS` | `https://<your-project>.vercel.app` | Exact Vercel origin (comma-separated if multiple) |
| `ALLOWED_ORIGIN_REGEX` | `https://.*\.vercel\.app` | Optional, if you want Vercel preview URLs allowed |
| `DATABASE_URL` | `sqlite:////var/data/droneguard.db` | Matches the Render persistent disk mount path |
| `AUTO_INDEX_ON_STARTUP` | `true` | Seeds `frames.json` once idempotently on startup |
| `PYTHON_VERSION` | `3.10.11` | Matches local verified Python version |

### Vercel (Frontend)

| Variable | Value | Notes |
| --- | --- | --- |
| `VITE_API_BASE_URL` | `https://<your-service>.onrender.com` | No trailing slash; baked in at build time |

---

## 3. Step-by-Step Deployment Order

### Step 1: Push repository to GitHub
Make sure `.gitignore` excludes `backend/.env`, `backend/.venv/`, `backend/data/droneguard.db`, and `frontend/node_modules/`.
(Verify `backend/.env` is **not** staged before pushing.)

### Step 2: Deploy the Backend on Render
1. In the Render dashboard, click **New → Blueprint** (to use [render.yaml](render.yaml)) or **New → Web Service**.
2. If configuring manually:
   - **Root Directory:** `backend`
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `uvicorn main:app --host 0.0.0.0 --port $PORT`
   - **Health Check Path:** `/health`
   - **Disk (Starter+ plan):** Name `droneguard-sqlite-data`, Mount Path `/var/data`, Size `1 GB`
3. Add `GEMINI_API_KEY` and temporarily set `ALLOWED_ORIGINS` to `http://localhost:5173` (you'll update it right after Step 3).
4. Deploy and copy your live Render URL (e.g., `https://droneguard-ai-api.onrender.com`).
5. Verify:
   - `GET https://<render-url>/health` returns `{"status":"ok","service":"DroneGuard AI","version":"0.6.0"}`.
   - `GET https://<render-url>/docs` loads Swagger UI.
   - `GET https://<render-url>/api/stats` returns `total_frames: 18` if `AUTO_INDEX_ON_STARTUP=true`.

### Step 3: Deploy the Frontend on Vercel
1. In Vercel, click **Add New → Project** and import the same GitHub repository.
2. Set **Root Directory** to `frontend`.
3. Confirm settings (also defined in [frontend/vercel.json](frontend/vercel.json)):
   - **Framework Preset:** `Vite`
   - **Build Command:** `npm run build`
   - **Output Directory:** `dist`
4. Add environment variable:
   - `VITE_API_BASE_URL` = `https://<your-render-service>.onrender.com` (no trailing slash).
5. Click **Deploy** and copy your live Vercel URL (e.g., `https://droneguard-ai.vercel.app`).

### Step 4: Update Render CORS
1. Go back to Render → your service → **Environment**.
2. Update `ALLOWED_ORIGINS` to your exact Vercel URL (e.g., `https://droneguard-ai.vercel.app`).
3. Save and let Render redeploy.

### Step 5: Post-Deployment Verification
1. Open `https://<your-project>.vercel.app` and confirm the sidebar shows **API Online (v0.6.0)**.
2. Confirm **Overview** displays `18` indexed frames (or click **Index Frames** if `AUTO_INDEX_ON_STARTUP` was `false`).
3. Click **Evaluate Alerts** and confirm `7` alerts appear under **Security Alerts**.
4. Acknowledge one alert, refresh the page (`F5`), and verify the status persists.
5. Click **Analyze with Gemini** on one frame (or **Analyze All**) and test a question in **AI Assistant**. *(Remember: free-tier Gemini models can occasionally return transient `503` spikes, surfaced cleanly as HTTP `502`.)*
