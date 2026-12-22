"""FastAPI Backend & Static SPA Host for AEGIS-Drone (FlytBase Assignment)."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Literal

_ROOT = str(Path(__file__).resolve().parent.parent)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from backend.context_engine import run_patrol_analysis
from backend.experiments import run_ablation_benchmark
from backend.indexer import FrameIndexStore
from backend.models import (
    AnalyzeImageRequest,
    BenchmarkResponse,
    CameraMode,
    ChatQuestion,
    ChatResponse,
    CustomStreamRequest,
    DockStatus,
    PatrolAnalysisResult,
    RawFrameInput,
    RuleConfig,
    ScenarioInfo,
    SearchQuery,
    SearchResult,
    TelemetryPoint,
)
from backend.parser import analyze_image_locally
from backend.qa_agent import answer_followup_question
from backend.rules import get_default_rules
from backend.scenarios import get_scenario_frames, list_scenarios


app = FastAPI(
    title="AEGIS-Drone · FlytBase Security Analyst Agent",
    version="1.0.0",
    description="Docked-drone telemetry + video frame analysis, FTS5 indexing, alerting, and grounded Q&A.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

DB_DIR = Path(__file__).resolve().parent.parent / "data"
DB_DIR.mkdir(parents=True, exist_ok=True)
STORE = FrameIndexStore(DB_DIR / "aegis_index.db")


class RunScenarioRequest(BaseModel):
    scenario_id: str = "patrol_24h"
    rules: list[RuleConfig] | None = None
    api_key: str | None = None
    provider: Literal["auto", "gemini", "openai", "local"] = "auto"


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "aegis-drone"}


@app.get("/api/scenarios", response_model=list[ScenarioInfo])
def api_list_scenarios() -> list[ScenarioInfo]:
    return list_scenarios()


@app.get("/api/rules", response_model=list[RuleConfig])
def api_default_rules() -> list[RuleConfig]:
    return get_default_rules()


@app.post("/api/patrol/run", response_model=PatrolAnalysisResult)
async def api_run_scenario(req: RunScenarioRequest) -> PatrolAnalysisResult:
    try:
        info, raw_frames = get_scenario_frames(req.scenario_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    result = await run_patrol_analysis(
        scenario_name=info.name,
        raw_frames=raw_frames,
        rules=req.rules,
        api_key=req.api_key,
        provider=req.provider,
    )
    STORE.save_patrol(result)
    return result


@app.post("/api/patrol/custom", response_model=PatrolAnalysisResult)
async def api_run_custom_stream(req: CustomStreamRequest) -> PatrolAnalysisResult:
    if not req.frames:
        raise HTTPException(status_code=400, detail="At least one frame is required.")
    result = await run_patrol_analysis(
        scenario_name=req.scenario_name,
        raw_frames=req.frames,
        rules=req.rules,
        api_key=req.api_key,
        provider=req.provider,
    )
    STORE.save_patrol(result)
    return result


@app.post("/api/patrol/analyze-image", response_model=PatrolAnalysisResult)
async def api_analyze_uploaded_image(req: AnalyzeImageRequest) -> PatrolAnalysisResult:
    """Analyze a real uploaded image frame with telemetry + optional VLM or local PIL fallback."""
    desc = req.hint_description.strip()
    if not req.api_key:
        local_summary = analyze_image_locally(req.image_base64, hint=desc)
        frame_desc = local_summary
    else:
        frame_desc = desc or f"Uploaded drone surveillance image ({req.filename})."

    is_night = req.timestamp.startswith(("22:", "23:", "00:", "01:", "02:", "03:", "04:", "05:"))
    raw = RawFrameInput(
        frame_number=1,
        frame_description=frame_desc,
        image_base64=req.image_base64,
        telemetry=TelemetryPoint(
            timestamp=req.timestamp,
            zone=req.zone,
            altitude_m=req.altitude_m,
            battery_pct=req.battery_pct,
            dock_status=DockStatus.HOVER_INVESTIGATE,
            camera_mode=CameraMode.IR_THERMAL_NIGHT if is_night else CameraMode.RGB_DAY,
        ),
    )
    result = await run_patrol_analysis(
        scenario_name=f"Live Upload: {req.filename}",
        raw_frames=[raw],
        api_key=req.api_key,
        provider=req.provider,
    )
    STORE.save_patrol(result)
    return result


@app.post("/api/patrol/{patrol_id}/search", response_model=SearchResult)
def api_search_frames(patrol_id: str, query: SearchQuery) -> SearchResult:
    patrol = STORE.get_patrol(patrol_id)
    if not patrol:
        raise HTTPException(status_code=404, detail="Patrol not found in index.")
    return STORE.search_frames(patrol_id, query)


@app.post("/api/patrol/{patrol_id}/chat", response_model=ChatResponse)
async def api_chat(patrol_id: str, req: ChatQuestion) -> ChatResponse:
    patrol = STORE.get_patrol(patrol_id)
    if not patrol:
        raise HTTPException(status_code=404, detail="Patrol not found in index.")
    return await answer_followup_question(req, patrol, STORE)


@app.post("/api/patrol/{patrol_id}/alerts/{alert_id}/ack")
def api_ack_alert(patrol_id: str, alert_id: str) -> dict[str, bool]:
    ok = STORE.acknowledge_alert(patrol_id, alert_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Alert or patrol not found.")
    return {"acknowledged": True}


@app.post("/api/patrol/{patrol_id}/commands/{command_id}/execute")
def api_execute_command(patrol_id: str, command_id: str) -> dict[str, bool]:
    ok = STORE.execute_command(patrol_id, command_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Command or patrol not found.")
    return {"executed": True}


@app.get("/api/patrol/{patrol_id}/export")
def api_export_forensic_brief(patrol_id: str) -> dict[str, str]:
    patrol = STORE.get_patrol(patrol_id)
    if not patrol:
        raise HTTPException(status_code=404, detail="Patrol not found.")
    lines = [
        f"# AEGIS-Drone Forensic Shift Dossier — {patrol.scenario_name}",
        f"**Patrol ID:** `{patrol.patrol_id}`",
        f"**One-Sentence Summary:** {patrol.one_sentence_summary}",
        f"**Executive Brief:** {patrol.executive_brief}",
        "",
        "## Security & Safety Alerts",
    ]
    for a in patrol.alerts:
        lines.append(f"- **[{a.severity.value}] {a.title}** ({a.timestamp} @ {a.zone}) — {a.message} | *Action:* {a.recommendation}")
    lines.append("\n## Cross-Frame Entity Memory")
    for t in patrol.entity_tracks:
        lines.append(f"- **{t.display_name}** ({t.category}): {t.total_sightings}x ({t.first_seen}–{t.last_seen}) @ {', '.join(t.zones_visited)}")
    lines.append("\n## Canonical Frame-by-Frame Logs")
    for f in patrol.indexed_frames:
        lines.append(f"- `F#{f.frame_number:02d} [{f.timestamp} · {f.zone} · {f.inference_tier}]` {f.canonical_log}")
    return {"filename": f"{patrol.patrol_id}_forensic_dossier.md", "markdown": "\n".join(lines)}


@app.get("/api/benchmark/{scenario_id}", response_model=BenchmarkResponse)
async def api_benchmark(scenario_id: str) -> BenchmarkResponse:
    try:
        return await run_ablation_benchmark(scenario_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


# Serve built React SPA if present
FRONTEND_DIST = Path(__file__).resolve().parent.parent / "frontend" / "dist"
if FRONTEND_DIST.exists():
    assets_dir = FRONTEND_DIST / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

    @app.get("/{full_path:path}")
    def serve_spa(full_path: str) -> FileResponse:
        target = FRONTEND_DIST / full_path
        if full_path and target.is_file():
            return FileResponse(target)
        return FileResponse(FRONTEND_DIST / "index.html")
