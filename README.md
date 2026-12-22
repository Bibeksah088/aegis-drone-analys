---
title: AEGIS-Drone FlytBase Security Analyst
emoji: 🛸
colorFrom: blue
colorTo: cyan
sdk: docker
app_port: 7860
---

# AEGIS-Drone · FlytBase Autonomous Drone Security Analyst Agent

AEGIS-Drone is a full-stack Agentic AI prototype built for the **FlytBase Hiring Assignment (Agentic AI Engineer)**. It ingests docked-drone flight telemetry and video frames (simulated or uploaded images), performs spatio-temporal reasoning with cross-frame entity Re-ID, raises security & safety alerts with actionable recommendations, indexes every frame in **SQLite + FTS5**, and serves a Mission Control dashboard with a 1-sentence AI summary and grounded follow-up Q&A.

## Project Structure
- `backend/` — FastAPI app, Pydantic v2 schemas, Tier-1 entity/novelty parser, spatio-temporal context & dwell engine, configurable rule engine, SQLite FTS5 hybrid indexer, grounded Q&A agent, and ablation benchmark runner.
- `frontend/` — React 18 + Vite + TypeScript + Tailwind CSS Mission Control UI with tactical SVG property map, RGB/IR gimbal HUD, timeline playback, FTS5 search explorer, Q&A chat with clickable frame citations, custom stream/image uploader, and ablation/scalability tools.
- `tests/` — `pytest` suite (`7/7` passing) covering canonical logs, repeat-vehicle Re-ID, midnight loitering, wildlife false-alarm suppression, tailgating, low-battery/RF safety alerts, FTS5 search, Q&A, and HTTP endpoints.
- `report/FlytBase_Drone_Security_Analyst_Report.pdf` — 2-page technical report with architecture diagram and live benchmark results.
- `WALKTHROUGH_SCRIPT.md` — Timed 5-minute voiceover guide (80% demo / 20% process).

## Run Locally
```powershell
# 1. Start unified backend + built React SPA
.\.venv\Scripts\uvicorn.exe backend.main:app --host 127.0.0.1 --port 8000
# Open http://127.0.0.1:8000

# 2. Run automated tests
.\.venv\Scripts\pytest.exe -v

# 3. Regenerate PDF report
$env:PYTHONPATH="."; .\.venv\Scripts\python.exe scripts\generate_report.py
```

## Deploy Live (Recommended Free Options)
1. **Streamlit Community Cloud (1-Click GitHub Deploy)**
   - Connect `Bibeksah088/aegis-drone-analys` -> set **Main file path** to `streamlit_app.py` -> Deploy!
2. **Hugging Face Spaces (Docker SDK — React + FastAPI)**
   - Create a new Space -> Select **Docker** (Blank).
   - Push this folder (or upload files excluding `.venv/`, `frontend/node_modules/`, `data/`).
   - The included `Dockerfile` builds `frontend/dist` and serves FastAPI + SPA on port `7860` automatically.
3. **Render.com / Railway (Docker Web Service)**
   - Connect a GitHub repo containing this project -> Choose **Docker** runtime -> Deploy (`PORT` env var is handled automatically by `Dockerfile`).
