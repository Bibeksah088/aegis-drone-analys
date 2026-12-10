"""Comprehensive automated test suite for AEGIS-Drone Security Analyst Agent."""

from __future__ import annotations

import base64
import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from backend.context_engine import run_patrol_analysis
from backend.experiments import run_ablation_benchmark
from backend.indexer import FrameIndexStore
from backend.main import app
from backend.models import (
    AlertSeverity,
    CameraMode,
    ChatQuestion,
    DockStatus,
    RawFrameInput,
    SearchQuery,
    TelemetryPoint,
)
from backend.qa_agent import answer_followup_question
from backend.scenarios import get_scenario_frames


@pytest.mark.asyncio
async def test_truck_logged_and_repeat_vehicle_reid() -> None:
    """Verify 'Blue Ford F150 spotted at garage, 12:00.' and cross-frame repeat detection."""
    info, frames = get_scenario_frames("patrol_24h")
    result = await run_patrol_analysis(info.name, frames)

    assert "Blue Ford F150 spotted at garage, 12:00." in result.logs
    f150_tracks = [t for t in result.entity_tracks if "f150" in t.entity_key]
    assert len(f150_tracks) == 1
    assert f150_tracks[0].is_repeat_visitor is True
    assert f150_tracks[0].total_sightings >= 2
    assert any("Repeat Vehicle Visit" in a.title for a in result.alerts)


@pytest.mark.asyncio
async def test_midnight_loitering_alert_and_wildlife_suppression() -> None:
    """Verify midnight loitering raises CRITICAL alert while dawn deer does not trigger false alarm."""
    info, frames = get_scenario_frames("patrol_24h")
    result = await run_patrol_analysis(info.name, frames)

    loiter_alerts = [a for a in result.alerts if a.rule_id == "RULE_NIGHT_LOITERING"]
    assert len(loiter_alerts) == 1
    assert loiter_alerts[0].severity == AlertSeverity.CRITICAL
    assert loiter_alerts[0].message == "Person loitering at main gate, 00:01."

    # Wildlife frame (#5) must not trigger any alert
    frame5 = next(f for f in result.indexed_frames if f.frame_number == 5)
    assert frame5.alerts_triggered == []
    assert frame5.risk_score <= 0.2


@pytest.mark.asyncio
async def test_tailgating_and_telemetry_safety_alerts() -> None:
    """Verify tailgating detection and low-battery / RF degradation alerts."""
    _, tail_frames = get_scenario_frames("midnight_tailgating")
    tail_res = await run_patrol_analysis("Tailgating Test", tail_frames)
    assert any(a.rule_id == "RULE_TAILGATING" for a in tail_res.alerts)
    assert any(a.rule_id == "RULE_AFTER_HOURS_INTRUSION" for a in tail_res.alerts)

    _, telem_frames = get_scenario_frames("telemetry_anomaly")
    telem_res = await run_patrol_analysis("Telemetry Test", telem_frames)
    assert any(a.rule_id == "RULE_LOW_BATTERY_RTH" for a in telem_res.alerts)
    assert any(a.rule_id == "RULE_TELEMETRY_DEGRADATION" for a in telem_res.alerts)


@pytest.mark.asyncio
async def test_sqlite_fts5_indexing_and_synonym_query() -> None:
    """Verify frame-by-frame index answers 'show all truck events' and time/zone filters."""
    info, frames = get_scenario_frames("patrol_24h")
    result = await run_patrol_analysis(info.name, frames)

    store = FrameIndexStore(":memory:")
    store.save_patrol(result)

    res_truck = store.search_frames(result.patrol_id, SearchQuery(query="show all truck events"))
    assert res_truck.total_matches >= 3
    assert all("Ford F150" in f.canonical_log for f in res_truck.frames)

    res_gate = store.search_frames(
        result.patrol_id,
        SearchQuery(query="", zone="Main Gate", start_time="00:00", end_time="00:10"),
    )
    assert res_gate.total_matches == 3
    assert all(f.zone == "Main Gate" for f in res_gate.frames)


@pytest.mark.asyncio
async def test_one_sentence_summary_and_followup_qa() -> None:
    """Verify 1-sentence video summary and grounded follow-up Q&A with citations."""
    info, frames = get_scenario_frames("patrol_24h")
    result = await run_patrol_analysis(info.name, frames)
    store = FrameIndexStore(":memory:")
    store.save_patrol(result)

    assert len(result.one_sentence_summary) > 30
    assert result.one_sentence_summary.count(".") <= 2

    qa = await answer_followup_question(
        ChatQuestion(question="What objects were in the video?", provider="local"),
        result,
        store,
    )
    assert "Blue Ford F150" in qa.answer
    assert "Person" in qa.answer
    assert len(qa.citations) >= 1


@pytest.mark.asyncio
async def test_ablation_benchmark_shows_aegis_advantage() -> None:
    """Verify AEGIS Tiered Agent outperforms stateless baseline on F1 and reduces VLM calls."""
    bench = await run_ablation_benchmark("patrol_24h")
    stateless, full_ctx, aegis = bench.strategies
    assert aegis.f1_score >= stateless.f1_score
    assert aegis.repeat_entity_accuracy == 1.0
    assert stateless.repeat_entity_accuracy == 0.0
    assert aegis.vlm_calls < full_ctx.vlm_calls


def test_fastapi_endpoints_end_to_end() -> None:
    """Exercise all primary FastAPI routes including custom stream, image upload, search, chat, ack."""
    client = TestClient(app)

    assert client.get("/api/health").status_code == 200
    assert len(client.get("/api/scenarios").json()) >= 3
    assert len(client.get("/api/rules").json()) >= 5

    run_resp = client.post("/api/patrol/run", json={"scenario_id": "patrol_24h"})
    assert run_resp.status_code == 200
    patrol = run_resp.json()
    pid = patrol["patrol_id"]

    search_resp = client.post(f"/api/patrol/{pid}/search", json={"query": "truck"})
    assert search_resp.status_code == 200
    assert search_resp.json()["total_matches"] >= 3

    chat_resp = client.post(
        f"/api/patrol/{pid}/chat",
        json={"question": "Why was an alert raised at midnight?", "provider": "local"},
    )
    assert chat_resp.status_code == 200
    assert "00:01" in chat_resp.json()["answer"] or "loitering" in chat_resp.json()["answer"].lower()

    first_alert_id = patrol["alerts"][0]["alert_id"]
    ack_resp = client.post(f"/api/patrol/{pid}/alerts/{first_alert_id}/ack")
    assert ack_resp.status_code == 200
    assert ack_resp.json()["acknowledged"] is True

    # Closed-loop drone command execution & reasoning trace checks
    assert len(patrol["drone_commands"]) >= 2
    assert len(patrol["indexed_frames"][0]["reasoning_trace"]) == 4
    first_cmd_id = patrol["drone_commands"][0]["command_id"]
    exec_resp = client.post(f"/api/patrol/{pid}/commands/{first_cmd_id}/execute")
    assert exec_resp.status_code == 200
    assert exec_resp.json()["executed"] is True

    # Forensic dossier export check
    export_resp = client.get(f"/api/patrol/{pid}/export")
    assert export_resp.status_code == 200
    assert "AEGIS-Drone Forensic Shift Dossier" in export_resp.json()["markdown"]

    # Hybrid RRF semantic query check ("someone lingering near entrance at night")
    sem_resp = client.post(
        f"/api/patrol/{pid}/search",
        json={"query": "someone lingering near entrance at night"},
    )
    assert sem_resp.status_code == 200
    assert sem_resp.json()["total_matches"] >= 1
    assert len(sem_resp.json()["match_reasons"]) >= 1

    # Dynamic custom frame injection test
    custom_payload = {
        "scenario_name": "Dynamic Test",
        "frames": [
            {
                "frame_number": 1,
                "frame_description": "Red Toyota Tacoma speeding at main gate",
                "telemetry": {
                    "timestamp": "01:15",
                    "zone": "Main Gate",
                    "altitude_m": 20.0,
                    "battery_pct": 15.0,
                    "dock_status": "AIRBORNE_PATROL",
                    "camera_mode": "IR_THERMAL_NIGHT",
                },
            }
        ],
    }
    custom_resp = client.post("/api/patrol/custom", json=custom_payload)
    assert custom_resp.status_code == 200
    assert any("Low Battery" in a["title"] for a in custom_resp.json()["alerts"])

    # Real image upload test (synthetic PNG in memory)
    buf = io.BytesIO()
    Image.new("RGB", (64, 64), color=(20, 60, 180)).save(buf, format="PNG")
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    img_resp = client.post(
        "/api/patrol/analyze-image",
        json={
            "filename": "gate_sample.png",
            "image_base64": b64,
            "timestamp": "00:10",
            "zone": "Main Gate",
            "hint_description": "Person loitering near keypad",
        },
    )
    assert img_resp.status_code == 200
    assert img_resp.json()["frames_processed"] == 1
