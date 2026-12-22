"""AEGIS-Drone · FlytBase Autonomous Drone Security Analyst (Streamlit Cloud Entrypoint)."""

from __future__ import annotations

import asyncio
import base64
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pandas as pd
import streamlit as st

from backend.context_engine import run_patrol_analysis
from backend.experiments import run_ablation_benchmark
from backend.indexer import FrameIndexStore
from backend.models import (
    CameraMode,
    ChatQuestion,
    DockStatus,
    IndexedFrame,
    PatrolAnalysisResult,
    RawFrameInput,
    RuleConfig,
    SearchQuery,
    TelemetryPoint,
)
from backend.parser import analyze_image_locally
from backend.qa_agent import answer_followup_question
from backend.rules import get_default_rules
from backend.scenarios import get_scenario_frames, list_scenarios


st.set_page_config(
    page_title="AEGIS-Drone · FlytBase Security Analyst",
    page_icon="🛸",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Custom Mission Control CSS
st.markdown(
    """
    <style>
    .stApp { background-color: #020617; color: #f1f5f9; }
    .kpi-card {
        background: #0f172a;
        border: 1px solid #1e293b;
        border-radius: 12px;
        padding: 14px 16px;
    }
    .kpi-label { font-size: 11px; color: #94a3b8; text-transform: uppercase; letter-spacing: 0.06em; }
    .kpi-value { font-size: 26px; font-weight: 700; font-family: monospace; margin-top: 4px; }
    .kpi-sub { font-size: 11px; color: #64748b; margin-top: 2px; }
    .summary-banner {
        background: linear-gradient(90deg, rgba(8,145,178,0.22) 0%, rgba(15,23,42,0.95) 70%);
        border: 1px solid rgba(6,182,212,0.4);
        border-radius: 12px;
        padding: 12px 16px;
        margin: 10px 0 14px 0;
        font-size: 13px;
    }
    .trace-step {
        background: #020617;
        border: 1px solid #1e293b;
        border-radius: 8px;
        padding: 8px 12px;
        margin-bottom: 6px;
        font-size: 12px;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


ZONE_COORDS = {
    "helipad / dock": (150, 120),
    "main gate": (255, 72),
    "north perimeter": (150, 34),
    "garage": (235, 156),
    "loading bay": (64, 152),
}


def _run_async(coro):
    return asyncio.run(coro)


@st.cache_resource
def _get_store() -> FrameIndexStore:
    data_dir = ROOT / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    return FrameIndexStore(data_dir / "aegis_streamlit.db")


def _ensure_state() -> None:
    if "rules" not in st.session_state:
        st.session_state.rules = get_default_rules()
    if "scenario_id" not in st.session_state:
        st.session_state.scenario_id = "patrol_24h"
    if "api_key" not in st.session_state:
        st.session_state.api_key = ""
    if "frame_idx" not in st.session_state:
        st.session_state.frame_idx = 0
    if "chat_history" not in st.session_state:
        st.session_state.chat_history = []
    if "patrol" not in st.session_state:
        _load_scenario("patrol_24h")


def _load_scenario(scenario_id: str) -> None:
    info, raw_frames = get_scenario_frames(scenario_id)
    res = _run_async(
        run_patrol_analysis(
            scenario_name=info.name,
            raw_frames=raw_frames,
            rules=st.session_state.rules,
            api_key=st.session_state.api_key or None,
        )
    )
    _get_store().save_patrol(res)
    st.session_state.patrol = res
    st.session_state.scenario_id = scenario_id
    st.session_state.frame_idx = 0
    st.session_state.chat_history = []


def _render_tactical_svg(frame: IndexedFrame, all_frames: list[IndexedFrame]) -> str:
    zx, zy = ZONE_COORDS.get(frame.zone.lower(), (150, 110))
    pts = " ".join(
        f"{ZONE_COORDS.get(f.zone.lower(), (150, 110))[0]},{ZONE_COORDS.get(f.zone.lower(), (150, 110))[1]}"
        for f in all_frames[: frame.frame_number]
    )
    has_alert = bool(frame.alerts_triggered) or frame.risk_score >= 0.7
    drone_fill = "#ef4444" if has_alert else "#22d3ee"
    alert_ring = (
        f'<circle cx="{zx}" cy="{zy}" r="20" fill="rgba(239,68,68,0.22)" stroke="#ef4444" stroke-width="1.5" />'
        if has_alert
        else ""
    )
    return f"""
    <svg viewBox="0 0 320 200" style="width:100%;height:230px;background:#020617;border:1px solid #1e293b;border-radius:10px;">
      <rect x="22" y="22" width="276" height="160" rx="6" fill="rgba(15,23,42,0.55)" stroke="#334155" stroke-width="1.5" stroke-dasharray="5 3"/>
      <rect x="75" y="25" width="150" height="20" rx="3" fill="rgba(30,41,59,0.8)" stroke="#475569" stroke-width="0.8"/>
      <text x="150" y="38" text-anchor="middle" fill="#94a3b8" font-size="8" font-weight="600">NORTH PERIMETER</text>
      <rect x="225" y="54" width="66" height="36" rx="4" fill="rgba(14,116,144,0.22)" stroke="#0891b2" stroke-width="1"/>
      <text x="258" y="75" text-anchor="middle" fill="#67e8f9" font-size="8" font-weight="700">MAIN GATE</text>
      <circle cx="150" cy="120" r="22" fill="rgba(15,118,110,0.18)" stroke="#14b8a6" stroke-width="1.2"/>
      <text x="150" y="123" text-anchor="middle" fill="#5eead4" font-size="8" font-weight="700">DOCK (H)</text>
      <rect x="32" y="132" width="68" height="40" rx="4" fill="rgba(30,41,59,0.85)" stroke="#475569" stroke-width="1"/>
      <text x="66" y="155" text-anchor="middle" fill="#cbd5e1" font-size="8" font-weight="600">LOADING BAY</text>
      <rect x="200" y="134" width="76" height="40" rx="4" fill="rgba(30,41,59,0.85)" stroke="#475569" stroke-width="1"/>
      <text x="238" y="157" text-anchor="middle" fill="#cbd5e1" font-size="8" font-weight="600">GARAGE</text>
      <polyline fill="none" stroke="#22d3ee" stroke-width="1.8" stroke-dasharray="3 3" stroke-opacity="0.7" points="{pts}"/>
      {alert_ring}
      <g transform="translate({zx},{zy}) rotate({frame.telemetry.heading_deg})">
        <polygon points="0,0 -14,-28 14,-28" fill="rgba(34,211,238,0.18)"/>
        <circle cx="0" cy="0" r="6" fill="{drone_fill}" stroke="#0f172a" stroke-width="2"/>
      </g>
    </svg>
    """


def _render_gimbal_html(frame: IndexedFrame) -> str:
    is_ir = frame.telemetry.camera_mode == CameraMode.IR_THERMAL_NIGHT
    bg = (
        "linear-gradient(135deg,#020617,#1e1b4b,#0f172a)"
        if is_ir
        else "linear-gradient(135deg,#0f172a,#0c4a6e,#020617)"
    )
    boxes = []
    for ent in frame.entities:
        bx, by, bw, bh = ent.bbox if len(ent.bbox) == 4 else [0.3, 0.4, 0.25, 0.22]
        danger = ent.activity in {"loitering", "tailgating", "forced_entry"} or ent.category == "hazard"
        color = "#fb7185" if danger else ("#22d3ee" if ent.category == "vehicle" else "#34d399")
        boxes.append(
            f'<div style="position:absolute;left:{bx*100:.0f}%;top:{by*100:.0f}%;width:{bw*100:.0f}%;height:{bh*100:.0f}%;'
            f'border:2px solid {color};border-radius:4px;background:rgba(15,23,42,0.25);">'
            f'<span style="position:absolute;top:-20px;left:0;background:{color};color:#020617;font-family:monospace;'
            f'font-size:10px;font-weight:700;padding:1px 5px;border-radius:3px;white-space:nowrap;">'
            f'{ent.label} · {round(ent.confidence*100)}% [{ent.activity}]</span></div>'
        )
    if not boxes:
        boxes.append(
            '<div style="position:absolute;inset:0;display:flex;align-items:center;justify-content:center;">'
            '<span style="font-family:monospace;font-size:11px;color:#94a3b8;background:#0f172a;padding:4px 10px;'
            'border:1px solid #334155;border-radius:6px;">PERIMETER NOMINAL · NO FOREGROUND TARGETS</span></div>'
        )
    return f"""
    <div style="position:relative;height:230px;background:{bg};border:1px solid #334155;border-radius:10px;overflow:hidden;">
      <div style="position:absolute;top:8px;left:12px;right:12px;display:flex;justify-content:space-between;font-family:monospace;font-size:11px;color:#a5f3fc;">
        <span>ZONE: {frame.zone.upper()} · {frame.telemetry.camera_mode.value}</span>
        <span>GPS {frame.telemetry.lat:.4f}, {frame.telemetry.lon:.4f}</span>
      </div>
      {''.join(boxes)}
      <div style="position:absolute;bottom:8px;right:12px;font-family:monospace;font-size:11px;background:#0f172a;padding:3px 8px;border-radius:6px;border:1px solid #334155;">
        TIER: {frame.inference_tier} · RISK {round(frame.risk_score*100)}%
      </div>
    </div>
    """


def _build_dossier_md(patrol: PatrolAnalysisResult) -> str:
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
    return "\n".join(lines)


def main() -> None:
    _ensure_state()
    store = _get_store()
    scenarios = list_scenarios()
    scenario_map = {s.scenario_id: s for s in scenarios}

    # Sidebar Controls
    with st.sidebar:
        st.markdown("## 🛸 AEGIS-Drone Controls")
        chosen_id = st.selectbox(
            "Patrol Scenario",
            options=[s.scenario_id for s in scenarios],
            format_func=lambda sid: f"{scenario_map[sid].name}",
            index=[s.scenario_id for s in scenarios].index(st.session_state.scenario_id)
            if st.session_state.scenario_id in scenario_map
            else 0,
        )
        if chosen_id != st.session_state.scenario_id:
            _load_scenario(chosen_id)
            st.rerun()

        api_key_in = st.text_input(
            "Optional Gemini / OpenAI API Key",
            value=st.session_state.api_key,
            type="password",
            help="Leave blank for 100% deterministic zero-key mode.",
        )
        if api_key_in != st.session_state.api_key:
            st.session_state.api_key = api_key_in
            _load_scenario(st.session_state.scenario_id)
            st.rerun()

        patrol: PatrolAnalysisResult = st.session_state.patrol
        st.download_button(
            "⬇ Export Shift Dossier (.md)",
            data=_build_dossier_md(patrol),
            file_name=f"{patrol.patrol_id}_forensic_dossier.md",
            mime="text/markdown",
            use_container_width=True,
        )
        st.caption(f"Scenario: {scenario_map.get(st.session_state.scenario_id, scenarios[0]).duration_label}")

    patrol = st.session_state.patrol
    frames = patrol.indexed_frames

    # Header & KPI Strip
    st.markdown("### 🛸 AEGIS-Drone · FlytBase Autonomous Security Analyst")
    crit_high = sum(1 for a in patrol.alerts if a.severity.value in {"CRITICAL", "HIGH"})
    repeat_cnt = sum(1 for t in patrol.entity_tracks if t.is_repeat_visitor)

    k1, k2, k3, k4 = st.columns(4)
    k1.markdown(
        f'<div class="kpi-card"><div class="kpi-label">Frames Indexed</div>'
        f'<div class="kpi-value" style="color:#f8fafc;">{patrol.frames_processed}</div>'
        f'<div class="kpi-sub">{patrol.vlm_escalated_frames} escalated · {patrol.edge_only_frames} edge-gated</div></div>',
        unsafe_allow_html=True,
    )
    k2.markdown(
        f'<div class="kpi-card"><div class="kpi-label">Active Alerts</div>'
        f'<div class="kpi-value" style="color:#fb7185;">{len(patrol.alerts)}</div>'
        f'<div class="kpi-sub">{crit_high} Critical / High severity</div></div>',
        unsafe_allow_html=True,
    )
    k3.markdown(
        f'<div class="kpi-card"><div class="kpi-label">Entities Tracked</div>'
        f'<div class="kpi-value" style="color:#34d399;">{len(patrol.entity_tracks)}</div>'
        f'<div class="kpi-sub">{repeat_cnt} repeat Re-ID match(es)</div></div>',
        unsafe_allow_html=True,
    )
    k4.markdown(
        f'<div class="kpi-card"><div class="kpi-label">VLM Cost Savings</div>'
        f'<div class="kpi-value" style="color:#fbbf24;">{patrol.token_savings_pct:.0f}%</div>'
        f'<div class="kpi-sub">Edge Tier-1 keyframe gating</div></div>',
        unsafe_allow_html=True,
    )

    st.markdown(
        f'<div class="summary-banner"><strong style="color:#67e8f9;">ONE-SENTENCE AI VIDEO SUMMARY:</strong> '
        f'{patrol.one_sentence_summary}</div>',
        unsafe_allow_html=True,
    )

    tab_mc, tab_idx, tab_qa, tab_sim, tab_exp = st.tabs(
        [
            "🎯 Mission Control",
            "🗄 Frame-by-Frame Index",
            "🤖 Analyst Q&A",
            "🧪 Custom Stream & Image Upload",
            "📊 Experiments, Rules & Scale",
        ]
    )

    # TAB 1: MISSION CONTROL
    with tab_mc:
        if frames:
            idx = min(st.session_state.frame_idx, len(frames) - 1)
            c_prev, c_sel, c_next = st.columns([1, 6, 1])
            if c_prev.button("◀ Prev", use_container_width=True) and idx > 0:
                st.session_state.frame_idx = idx - 1
                st.rerun()
            selected_num = c_sel.select_slider(
                "Patrol Timeline Frame",
                options=[f.frame_number for f in frames],
                value=frames[idx].frame_number,
                format_func=lambda fn: f"Frame #{fn} ({next(f.timestamp for f in frames if f.frame_number == fn)} · {next(f.zone for f in frames if f.frame_number == fn)})",
                label_visibility="collapsed",
            )
            if selected_num != frames[idx].frame_number:
                st.session_state.frame_idx = next(
                    i for i, f in enumerate(frames) if f.frame_number == selected_num
                )
                st.rerun()
            if c_next.button("Next ▶", use_container_width=True) and idx < len(frames) - 1:
                st.session_state.frame_idx = idx + 1
                st.rerun()

            active = frames[st.session_state.frame_idx]

            # Tactical Map + Gimbal Feed
            col_map, col_cam = st.columns(2)
            with col_map:
                st.markdown("**Property Tactical Map · Autonomous Patrol Path**")
                st.markdown(_render_tactical_svg(active, frames), unsafe_allow_html=True)
                t1, t2, t3, t4 = st.columns(4)
                t1.metric("Altitude", f"{active.telemetry.altitude_m:.0f} m")
                t2.metric("Battery", f"{active.telemetry.battery_pct:.0f}%")
                t3.metric("RF Link", f"{active.telemetry.signal_dbm:.0f} dBm")
                t4.metric("Heading", f"{active.telemetry.heading_deg:.0f}°")

            with col_cam:
                st.markdown(f"**Drone Gimbal Feed · Frame #{active.frame_number} ({active.timestamp})**")
                st.markdown(_render_gimbal_html(active), unsafe_allow_html=True)
                st.info(f"**Agent Observation:** {active.ai_caption}")

            # Telemetry & Threat Sparklines
            st.markdown("**Synchronized Flight Telemetry & Threat Profile**")
            spark_df = pd.DataFrame(
                {
                    "Frame": [f"F#{f.frame_number} ({f.timestamp})" for f in frames],
                    "Battery %": [f.telemetry.battery_pct for f in frames],
                    "Threat Risk %": [round(f.risk_score * 100, 1) for f in frames],
                }
            ).set_index("Frame")
            st.line_chart(spark_df, height=170)

            # 4-Step Reasoning Trace + Closed-Loop Drone Commands
            col_tr, col_cmd = st.columns(2)
            with col_tr:
                st.markdown(f"**Agent Reasoning Trace · Frame #{active.frame_number} (Novelty {active.novelty_score:.2f})**")
                for step in active.reasoning_trace:
                    st.markdown(
                        f'<div class="trace-step"><strong style="color:#22d3ee;">{step.step}. {step.tool}()</strong> '
                        f'<span style="float:right;color:#34d399;font-family:monospace;">{step.decision}</span><br/>'
                        f'<span style="color:#94a3b8;">{step.input_summary} → {step.output_summary}</span></div>',
                        unsafe_allow_html=True,
                    )

            with col_cmd:
                st.markdown(f"**Closed-Loop Drone Dispatch Commands ({len(patrol.drone_commands)})**")
                if not patrol.drone_commands:
                    st.caption("No autonomous overrides required.")
                for cmd in patrol.drone_commands:
                    with st.container(border=True):
                        cc1, cc2 = st.columns([3, 1])
                        cc1.markdown(f"**`{cmd.command_type}`** · F#{cmd.frame_number} ({cmd.timestamp} · {cmd.target_zone})")
                        cc1.caption(f"{cmd.reason} | params: `{json.dumps(cmd.parameters)}`")
                        if cmd.status == "EXECUTED":
                            cc2.success("EXECUTED")
                        else:
                            if cc2.button("Execute", key=f"exec_{cmd.command_id}", use_container_width=True):
                                store.execute_command(patrol.patrol_id, cmd.command_id)
                                cmd.status = "EXECUTED"
                                st.rerun()

            # Alerts, Entity Memory, Canonical Logs
            c_al, c_mem, c_log = st.columns(3)
            with c_al:
                st.markdown(f"**Security & Safety Alerts ({len(patrol.alerts)})**")
                for al in patrol.alerts:
                    with st.container(border=True):
                        st.markdown(f"**[{al.severity.value}] {al.message}**")
                        st.caption(f"Action: {al.recommendation}")
                        if al.acknowledged:
                            st.caption("✅ Acknowledged")
                        elif st.button("Acknowledge", key=f"ack_{al.alert_id}"):
                            store.acknowledge_alert(patrol.patrol_id, al.alert_id)
                            al.acknowledged = True
                            st.rerun()

            with c_mem:
                st.markdown(f"**Cross-Frame Entity Memory ({len(patrol.entity_tracks)})**")
                for tr in patrol.entity_tracks:
                    with st.container(border=True):
                        badge = f" · 🔁 REPEAT ({tr.total_sightings}x)" if tr.is_repeat_visitor else ""
                        st.markdown(f"**{tr.display_name}** (`{tr.category}`){badge}")
                        st.caption(f"{tr.first_seen} → {tr.last_seen} · Zones: {', '.join(tr.zones_visited)}")

            with c_log:
                st.markdown(f"**Canonical Event Log Stream ({len(frames)})**")
                for fr in frames:
                    icon = "🚨" if fr.alerts_triggered else "👁"
                    st.text(f"F{fr.frame_number:02d} {icon} {fr.canonical_log}")

    # TAB 2: FRAME-BY-FRAME INDEX
    with tab_idx:
        st.markdown("Query the **SQLite FTS5 + Cosine RRF** frame index by object, behavior, time, or zone.")
        q_col, z_col, cat_col = st.columns([3, 1, 1])
        q_text = q_col.text_input(
            "Search query",
            value=st.session_state.get("idx_query", ""),
            placeholder='Try "show all truck events" or "someone lingering near entrance at night"...',
        )
        zone_opt = z_col.selectbox("Zone", ["all"] + sorted({f.zone for f in frames}))
        cat_opt = cat_col.selectbox("Object", ["all", "vehicle", "person", "wildlife", "package", "hazard"])

        qc1, qc2, qc3, qc4 = st.columns(4)
        if qc1.button("show all truck events", use_container_width=True):
            q_text = "show all truck events"
        if qc2.button("someone lingering near entrance at night", use_container_width=True):
            q_text = "someone lingering near entrance at night"
        if qc3.button("midnight", use_container_width=True):
            q_text = "midnight"
        if qc4.button("battery", use_container_width=True):
            q_text = "battery"

        res = store.search_frames(
            patrol.patrol_id,
            SearchQuery(query=q_text, zone=zone_opt, category=cat_opt),
        )
        st.caption(
            f"Matched **{res.total_matches}** frame(s)"
            + (f" · Expanded Terms: `{res.expanded_terms}`" if res.expanded_terms else "")
        )
        rows = [
            {
                "Frame": f"#{f.frame_number}",
                "Time": f.timestamp,
                "Zone": f.zone,
                "Canonical Log": f.canonical_log,
                "Entities": ", ".join(e.label for e in f.entities) or "—",
                "RRF Match": res.match_reasons.get(f.frame_number, "Filter match"),
                "Risk %": f"{round(f.risk_score * 100)}%",
            }
            for f in res.frames
        ]
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

    # TAB 3: ANALYST Q&A
    with tab_qa:
        st.markdown("Ask follow-up questions grounded in the indexed patrol frames and entity memory.")
        sc1, sc2, sc3, sc4 = st.columns(4)
        starter = None
        if sc1.button("What objects were in the video?", use_container_width=True):
            starter = "What objects were in the video?"
        if sc2.button("Why was an alert raised at midnight?", use_container_width=True):
            starter = "Why was an alert raised at midnight?"
        if sc3.button("How many times did the Ford F150 enter?", use_container_width=True):
            starter = "How many times did the blue Ford F150 enter?"
        if sc4.button("What actions should security take?", use_container_width=True):
            starter = "What actions should security take right now?"

        prompt_q = st.chat_input("Ask AEGIS a follow-up question...") or starter
        if prompt_q:
            st.session_state.chat_history.append({"role": "user", "text": prompt_q})
            ans = _run_async(
                answer_followup_question(
                    ChatQuestion(question=prompt_q, patrol_id=patrol.patrol_id, api_key=st.session_state.api_key or None),
                    patrol,
                    store,
                )
            )
            st.session_state.chat_history.append(
                {
                    "role": "assistant",
                    "text": ans.answer,
                    "citations": [f"Frame #{c.frame_number} ({c.timestamp} · {c.zone})" for c in ans.citations],
                    "engine": ans.engine_used,
                }
            )

        for msg in st.session_state.chat_history:
            with st.chat_message(msg["role"]):
                st.markdown(msg["text"])
                if msg.get("citations"):
                    st.caption("Citations: " + " · ".join(msg["citations"]))
                if msg.get("engine"):
                    st.caption(f"Engine: {msg['engine']}")

    # TAB 4: CUSTOM STREAM & IMAGE UPLOAD
    with tab_sim:
        c_left, c_right = st.columns(2)
        with c_left:
            st.markdown("**Dynamic Frame & Telemetry Stream Injector**")
            custom_json = st.text_area(
                "Edit JSON frames to test custom/emergency inputs:",
                value=json.dumps(
                    [
                        {
                            "frame_number": 1,
                            "frame_description": "Blue Ford F150 spotted at garage driveway.",
                            "timestamp": "12:00",
                            "zone": "Garage",
                            "battery_pct": 82,
                        },
                        {
                            "frame_number": 2,
                            "frame_description": "Person loitering near main gate keypad.",
                            "timestamp": "00:01",
                            "zone": "Main Gate",
                            "battery_pct": 16,
                        },
                    ],
                    indent=2,
                ),
                height=260,
            )
            if st.button("Run Agent on Custom Stream", type="primary", use_container_width=True):
                parsed = json.loads(custom_json)
                custom_frames = []
                for i, item in enumerate(parsed):
                    ts = str(item.get("timestamp", "12:00"))
                    is_night = ts.startswith(("22:", "23:", "00:", "01:", "02:", "03:", "04:", "05:"))
                    custom_frames.append(
                        RawFrameInput(
                            frame_number=int(item.get("frame_number", i + 1)),
                            frame_description=str(item.get("frame_description", "Perimeter clear")),
                            telemetry=TelemetryPoint(
                                timestamp=ts,
                                zone=str(item.get("zone", "Main Gate")),
                                battery_pct=float(item.get("battery_pct", 80)),
                                dock_status=DockStatus.RETURNING_TO_DOCK
                                if float(item.get("battery_pct", 80)) <= 20
                                else DockStatus.AIRBORNE_PATROL,
                                camera_mode=CameraMode.IR_THERMAL_NIGHT if is_night else CameraMode.RGB_DAY,
                            ),
                        )
                    )
                res = _run_async(
                    run_patrol_analysis(
                        "Custom Patrol Stream",
                        custom_frames,
                        rules=st.session_state.rules,
                        api_key=st.session_state.api_key or None,
                    )
                )
                store.save_patrol(res)
                st.session_state.patrol = res
                st.session_state.frame_idx = 0
                st.success("Custom stream processed! Switch to Mission Control to inspect.")

        with c_right:
            st.markdown("**Real Image Frame Analyzer**")
            up = st.file_uploader("Upload PNG / JPG drone frame", type=["png", "jpg", "jpeg"])
            img_zone = st.selectbox("Image Zone", ["Main Gate", "Garage", "Loading Bay", "North Perimeter"])
            img_ts = st.text_input("Image Timestamp", value="00:05")
            img_hint = st.text_input("Observation / Sensor Hint", value="Person standing near gate entrance")
            if up and st.button("Analyze Uploaded Image", use_container_width=True):
                b64 = base64.b64encode(up.read()).decode("ascii")
                desc = img_hint if st.session_state.api_key else analyze_image_locally(b64, hint=img_hint)
                is_night = img_ts.startswith(("22:", "23:", "00:", "01:", "02:", "03:", "04:", "05:"))
                raw = RawFrameInput(
                    frame_number=1,
                    frame_description=desc,
                    image_base64=b64,
                    telemetry=TelemetryPoint(
                        timestamp=img_ts,
                        zone=img_zone,
                        dock_status=DockStatus.HOVER_INVESTIGATE,
                        camera_mode=CameraMode.IR_THERMAL_NIGHT if is_night else CameraMode.RGB_DAY,
                    ),
                )
                res = _run_async(
                    run_patrol_analysis(
                        f"Live Upload: {up.name}",
                        [raw],
                        rules=st.session_state.rules,
                        api_key=st.session_state.api_key or None,
                    )
                )
                store.save_patrol(res)
                st.session_state.patrol = res
                st.session_state.frame_idx = 0
                st.success("Uploaded frame analyzed and indexed!")

    # TAB 5: EXPERIMENTS, RULES & SCALE
    with tab_exp:
        st.markdown("**Experimentation & Ablation Study (Live Benchmark)**")
        bench = _run_async(run_ablation_benchmark(st.session_state.scenario_id))
        st.success(bench.key_takeaway)
        bench_df = pd.DataFrame(
            [
                {
                    "Strategy": s.strategy_name,
                    "Precision": f"{s.precision * 100:.0f}%",
                    "Recall": f"{s.recall * 100:.0f}%",
                    "F1": f"{s.f1_score:.2f}",
                    "Repeat Re-ID": f"{s.repeat_entity_accuracy * 100:.0f}%",
                    "VLM Calls": f"{s.vlm_calls}/{s.total_frames}",
                    "Est. $/1k Frames": f"${s.estimated_cost_usd_per_1k_frames:.2f}",
                    "Avg Latency": f"{s.avg_latency_ms} ms",
                }
                for s in bench.strategies
            ]
        )
        st.dataframe(bench_df, use_container_width=True, hide_index=True)

        col_r, col_s = st.columns(2)
        with col_r:
            st.markdown("**Configurable Security & Safety Rules**")
            updated_rules: list[RuleConfig] = []
            for r in st.session_state.rules:
                rc1, rc2 = st.columns([3, 1])
                en = rc1.checkbox(r.name, value=r.enabled, key=f"rule_en_{r.rule_id}")
                th = rc2.number_input(
                    r.threshold_unit,
                    value=float(r.threshold_value),
                    key=f"rule_th_{r.rule_id}",
                )
                rc1.caption(r.description)
                updated_rules.append(r.model_copy(update={"enabled": en, "threshold_value": th}))
            if st.button("Apply Rules & Re-run Patrol", type="primary"):
                st.session_state.rules = updated_rules
                _load_scenario(st.session_state.scenario_id)
                st.rerun()

        with col_s:
            st.markdown("**Fleet Scalability & Cost Simulator**")
            docks = st.slider("Active Docked Drones", min_value=1, max_value=500, value=25)
            cand = docks * 2880
            gated = round(cand * 0.28)
            s1, s2 = st.columns(2)
            s1.metric("Candidate Frames / Day", f"{cand:,}", f"Naive: ${cand * 0.0025:.2f}/day")
            s2.metric("AEGIS VLM Calls / Day", f"{gated:,}", f"Tiered: ${gated * 0.0025:.2f}/day (~72% saved)")
            st.info(
                "**Production Scaling:** (1) Edge Dock motion/SSIM pre-filter keeps ~72% static frames local; "
                "(2) MQTT -> Kafka partitioned by `site_id/dock_id`; "
                "(3) Hot Postgres+pgvector / FTS5 metadata + cold S3 raw video retention."
            )


if __name__ == "__main__":
    main()
