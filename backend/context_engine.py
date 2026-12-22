"""Spatio-Temporal Context Engine, Cross-Frame Entity Re-ID, Reasoning Trace, and Closed-Loop Drone Commands."""

from __future__ import annotations

import sys
import uuid
from pathlib import Path
from typing import Iterable

_ROOT = str(Path(__file__).resolve().parent.parent)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from backend.models import (
    AlertSeverity,
    DetectedEntity,
    DroneCommand,
    EntityTrack,
    IndexedFrame,
    PatrolAnalysisResult,
    RawFrameInput,
    ReasoningStep,
    RuleConfig,
    SecurityAlert,
)
from backend.parser import (
    call_vlm_for_frame,
    compute_novelty_score,
    format_canonical_log,
    parse_frame_entities,
)
from backend.rules import get_default_rules


SENSITIVE_ZONES = {"main gate", "garage", "loading bay", "north perimeter"}


def _parse_hhmm_to_minutes(ts: str) -> int | None:
    """Convert 'HH:MM' or 'HH:MM:SS' to minutes since midnight."""
    parts = ts.strip().split(":")
    if len(parts) < 2:
        return None
    try:
        hours = int(parts[0])
        mins = int(parts[1])
        return (hours % 24) * 60 + (mins % 60)
    except ValueError:
        return None


def _is_night_hour(ts: str) -> bool:
    minutes = _parse_hhmm_to_minutes(ts)
    if minutes is None:
        return False
    return minutes >= 22 * 60 or minutes <= 5 * 60 + 30


def _minutes_between(t1: str, t2: str) -> int | None:
    m1 = _parse_hhmm_to_minutes(t1)
    m2 = _parse_hhmm_to_minutes(t2)
    if m1 is None or m2 is None:
        return None
    diff = m2 - m1
    if diff < 0:
        diff += 24 * 60
    return diff


def _rule_map(rules: Iterable[RuleConfig] | None) -> dict[str, RuleConfig]:
    active = list(rules) if rules is not None else get_default_rules()
    return {r.rule_id: r for r in active}


def _build_one_sentence_summary(
    scenario_name: str,
    frames: list[IndexedFrame],
    alerts: list[SecurityAlert],
    tracks: list[EntityTrack],
) -> str:
    if not frames:
        return f"No frames were processed for {scenario_name}."

    critical_or_high = [a for a in alerts if a.severity in {AlertSeverity.CRITICAL, AlertSeverity.HIGH}]
    repeat_vehicles = [t for t in tracks if t.category == "vehicle" and t.is_repeat_visitor]
    safety_alerts = [a for a in alerts if a.category in {"SAFETY", "TELEMETRY"}]

    clauses: list[str] = []
    if critical_or_high:
        lead = critical_or_high[0]
        clean_title = lead.title.lower().replace(" detected", "").strip()
        clauses.append(f"{clean_title} at {lead.zone} ({lead.timestamp})")
    if repeat_vehicles:
        rv = repeat_vehicles[0]
        clauses.append(f"repeat sightings of {rv.display_name} ({rv.total_sightings}x)")
    if safety_alerts:
        sa_title = safety_alerts[0].title.lower()
        clauses.append(f"a {sa_title}" if "alert" in sa_title else f"a {sa_title} safety alert")

    if not clauses:
        return (
            f"Across {len(frames)} indexed frames in {scenario_name}, the docked drone "
            f"completed routine perimeter monitoring with zero critical security incidents."
        )

    joined = ", ".join(clauses[:-1]) + (f", and {clauses[-1]}" if len(clauses) > 1 else clauses[0])
    return (
        f"Across {len(frames)} indexed patrol frames in {scenario_name}, the agent identified "
        f"{joined}, logging {len(alerts)} total alerts with full cross-frame context."
    )


def _build_executive_brief(
    frames: list[IndexedFrame],
    alerts: list[SecurityAlert],
    tracks: list[EntityTrack],
    token_savings_pct: float,
) -> str:
    crit = sum(1 for a in alerts if a.severity == AlertSeverity.CRITICAL)
    high = sum(1 for a in alerts if a.severity == AlertSeverity.HIGH)
    vehicles = [t.display_name for t in tracks if t.category == "vehicle"]
    return (
        f"Processed {len(frames)} frames ({token_savings_pct:.0f}% heavy-VLM reduction via edge keyframe gating). "
        f"Raised {len(alerts)} alerts ({crit} Critical, {high} High). "
        f"Tracked {len(tracks)} distinct entities"
        + (f" including vehicles: {', '.join(vehicles)}." if vehicles else ".")
    )


async def run_patrol_analysis(
    scenario_name: str,
    raw_frames: list[RawFrameInput],
    rules: list[RuleConfig] | None = None,
    api_key: str | None = None,
    provider: str = "auto",
    enable_keyframe_gating: bool = True,
) -> PatrolAnalysisResult:
    """Execute the full tiered spatio-temporal agent pipeline with transparent reasoning traces."""
    rules_by_id = _rule_map(rules)
    tracks_map: dict[str, EntityTrack] = {}
    indexed_frames: list[IndexedFrame] = []
    alerts: list[SecurityAlert] = []
    all_commands: list[DroneCommand] = []
    logs: list[str] = []

    zone_person_dwell: dict[str, list[int]] = {}
    last_gate_vehicle: tuple[str, str, int] | None = None
    alerted_repeat_keys: set[str] = set()
    alerted_loitering_zones: set[str] = set()

    prev_frame: RawFrameInput | None = None
    edge_only_count = 0
    vlm_escalated_count = 0

    for raw in raw_frames:
        entities: list[DetectedEntity] = parse_frame_entities(raw)
        novelty = compute_novelty_score(raw, entities, prev_frame)
        trace: list[ReasoningStep] = []
        frame_commands: list[DroneCommand] = []

        if enable_keyframe_gating and novelty < 0.30:
            inference_tier = "SKIPPED_CACHED"
            edge_only_count += 1
        elif enable_keyframe_gating and novelty < 0.65 and not api_key:
            inference_tier = "EDGE_TIER1"
            edge_only_count += 1
        else:
            inference_tier = "VLM_ESCALATED"
            vlm_escalated_count += 1

        trace.append(
            ReasoningStep(
                step=1,
                tool="edge_novelty_gate",
                input_summary=f"Frame #{raw.frame_number} ({raw.telemetry.zone}, bat={raw.telemetry.battery_pct:.0f}%)",
                output_summary=f"novelty={novelty:.2f}, entities={len(entities)}",
                decision=f"Route to {inference_tier}",
            )
        )

        vlm_data = None
        if api_key and inference_tier == "VLM_ESCALATED":
            vlm_data = await call_vlm_for_frame(raw, api_key=api_key, provider=provider)

        canonical_log = format_canonical_log(raw, entities)
        logs.append(canonical_log)

        context_notes: list[str] = []
        frame_alert_ids: list[str] = []
        risk_score = 0.05

        zone_key = raw.telemetry.zone.lower()
        is_night = _is_night_hour(raw.telemetry.timestamp)

        # Step 2: Cross-Frame Entity Re-ID Memory
        reid_hits: list[str] = []
        for ent in entities:
            key = ent.entity_id
            if key not in tracks_map:
                tracks_map[key] = EntityTrack(
                    entity_key=key,
                    display_name=ent.label,
                    category=ent.category,
                    total_sightings=1,
                    first_seen=raw.telemetry.timestamp,
                    last_seen=raw.telemetry.timestamp,
                    zones_visited=[raw.telemetry.zone],
                    frame_numbers=[raw.frame_number],
                    activities=[ent.activity],
                    dwell_ticks=1,
                    is_repeat_visitor=False,
                )
                reid_hits.append(f"New track {ent.label}")
            else:
                tr = tracks_map[key]
                tr.total_sightings += 1
                tr.last_seen = raw.telemetry.timestamp
                if raw.telemetry.zone not in tr.zones_visited:
                    tr.zones_visited.append(raw.telemetry.zone)
                tr.frame_numbers.append(raw.frame_number)
                if ent.activity not in tr.activities:
                    tr.activities.append(ent.activity)
                tr.dwell_ticks += 1
                reid_hits.append(f"Matched {ent.label} (sighting #{tr.total_sightings})")

                repeat_rule = rules_by_id.get("RULE_REPEAT_VEHICLE")
                if ent.category == "vehicle" and repeat_rule and repeat_rule.enabled:
                    prev_frame_num = tr.frame_numbers[-2]
                    prev_idx = next((f for f in indexed_frames if f.frame_number == prev_frame_num), None)
                    gap = _minutes_between(prev_idx.timestamp, raw.telemetry.timestamp) if prev_idx else 0
                    if (gap is not None and gap >= 15) or (
                        prev_idx and prev_idx.zone != raw.telemetry.zone and ent.activity == "entering"
                    ):
                        tr.is_repeat_visitor = True
                        context_notes.append(
                            f"Cross-frame Re-ID: {ent.label} spotted {tr.total_sightings}x today "
                            f"(first at {tr.first_seen})."
                        )
                        if key not in alerted_repeat_keys and tr.total_sightings >= int(repeat_rule.threshold_value):
                            alerted_repeat_keys.add(key)
                            aid = f"ALT-{len(alerts) + 1:03d}"
                            alerts.append(
                                SecurityAlert(
                                    alert_id=aid,
                                    rule_id=repeat_rule.rule_id,
                                    title=f"Repeat Vehicle Visit: {ent.label}",
                                    message=(
                                        f"{ent.label} entered/spotted {tr.total_sightings} times today "
                                        f"({tr.first_seen} {tr.zones_visited[0]} -> {raw.telemetry.timestamp} {raw.telemetry.zone})."
                                    ),
                                    severity=repeat_rule.severity,
                                    category="PATTERN",
                                    timestamp=raw.telemetry.timestamp,
                                    frame_number=raw.frame_number,
                                    zone=raw.telemetry.zone,
                                    recommendation=(
                                        f"Cross-check {ent.label} against authorized visitor roster; "
                                        "log license plate if unverified."
                                    ),
                                    evidence_frames=list(tr.frame_numbers),
                                )
                            )
                            frame_alert_ids.append(aid)
                            risk_score = max(risk_score, 0.55)
                            frame_commands.append(
                                DroneCommand(
                                    command_id=f"CMD-{len(all_commands) + len(frame_commands) + 1:03d}",
                                    command_type="CAPTURE_PLATE_BURST",
                                    target_zone=raw.telemetry.zone,
                                    frame_number=raw.frame_number,
                                    timestamp=raw.telemetry.timestamp,
                                    parameters={"zoom": 4.0, "burst_frames": 5, "entity": ent.label},
                                    reason=f"Repeat vehicle Re-ID ({tr.total_sightings}x)",
                                )
                            )

        trace.append(
            ReasoningStep(
                step=2,
                tool="entity_reid_memory",
                input_summary=", ".join(e.label for e in entities) or "No foreground entities",
                output_summary="; ".join(reid_hits) or "Memory unchanged",
                decision="Repeat visitor flagged" if any("Cross-frame Re-ID" in n for n in context_notes) else "Tracks updated",
            )
        )

        # Step 3: Dwell State Machine & Security Rules
        has_person = any(e.category == "person" for e in entities)
        explicit_loitering = any(e.category == "person" and e.activity == "loitering" for e in entities)
        departing_person = any(e.category == "person" and e.activity == "departing" for e in entities)

        if has_person and not departing_person:
            zone_person_dwell.setdefault(zone_key, []).append(raw.frame_number)
        elif departing_person:
            zone_person_dwell[zone_key] = []
            alerted_loitering_zones.discard(zone_key)
            context_notes.append(f"Person departed {raw.telemetry.zone}; dwell timer reset.")

        loiter_rule = rules_by_id.get("RULE_NIGHT_LOITERING")
        dwell_frames = zone_person_dwell.get(zone_key, [])
        dwell_decision = "No active dwell"

        if (
            loiter_rule
            and loiter_rule.enabled
            and has_person
            and not departing_person
            and (is_night or explicit_loitering)
            and zone_key in SENSITIVE_ZONES
            and (len(dwell_frames) >= int(loiter_rule.threshold_value) or explicit_loitering)
        ):
            if zone_key not in alerted_loitering_zones:
                alerted_loitering_zones.add(zone_key)
                first_dwell_frame = dwell_frames[0] if dwell_frames else raw.frame_number
                first_ts = next(
                    (f.timestamp for f in indexed_frames if f.frame_number == first_dwell_frame),
                    raw.telemetry.timestamp,
                )
                aid = f"ALT-{len(alerts) + 1:03d}"
                alerts.append(
                    SecurityAlert(
                        alert_id=aid,
                        rule_id=loiter_rule.rule_id,
                        title="Person Loitering Detected",
                        message=f"Person loitering at {raw.telemetry.zone.lower()}, {first_ts}.",
                        severity=loiter_rule.severity,
                        category="SECURITY",
                        timestamp=first_ts,
                        frame_number=raw.frame_number,
                        zone=raw.telemetry.zone,
                        recommendation=(
                            f"Hold drone in HOVER_INVESTIGATE over {raw.telemetry.zone} at 18m, "
                            "trigger perimeter floodlights & audio warning, and dispatch guard."
                        ),
                        evidence_frames=list(dwell_frames) or [raw.frame_number],
                    )
                )
                frame_alert_ids.append(aid)
                context_notes.append(
                    f"Dwell state escalated to CRITICAL after {len(dwell_frames)} consecutive observations."
                )
                risk_score = max(risk_score, 0.96)
                dwell_decision = f"ESCALATED CRITICAL (dwell={len(dwell_frames)})"
                frame_commands.append(
                    DroneCommand(
                        command_id=f"CMD-{len(all_commands) + len(frame_commands) + 1:03d}",
                        command_type="HOVER_AND_TRACK",
                        target_zone=raw.telemetry.zone,
                        frame_number=raw.frame_number,
                        timestamp=raw.telemetry.timestamp,
                        parameters={"altitude_m": 18.0, "gimbal_pitch_deg": -45, "floodlight": True},
                        reason=f"Midnight loitering confirmed at {raw.telemetry.zone}",
                    )
                )
            else:
                risk_score = max(risk_score, 0.72)
                dwell_decision = "ACTIVE_INCIDENT_TRACKING"
        elif has_person and is_night and zone_key in SENSITIVE_ZONES and not departing_person:
            context_notes.append(
                f"After-hours person presence noted at {raw.telemetry.zone}; monitoring dwell timer (1/{int(loiter_rule.threshold_value) if loiter_rule else 2})."
            )
            risk_score = max(risk_score, 0.60)
            dwell_decision = f"WATCH (1/{int(loiter_rule.threshold_value) if loiter_rule else 2})"
        elif departing_person:
            dwell_decision = "RESET (person departed)"

        trace.append(
            ReasoningStep(
                step=3,
                tool="dwell_fsm",
                input_summary=f"zone={raw.telemetry.zone}, night={is_night}, person={has_person}",
                output_summary=f"dwell_frames={dwell_frames or []}",
                decision=dwell_decision,
            )
        )

        # Rule 3: Gate Tailgating
        tailgate_rule = rules_by_id.get("RULE_TAILGATING")
        vehicles_here = [e for e in entities if e.category == "vehicle"]
        if tailgate_rule and tailgate_rule.enabled and zone_key == "main gate" and vehicles_here:
            v = vehicles_here[0]
            if v.activity in {"entering", "tailgating", "speeding"}:
                if last_gate_vehicle and last_gate_vehicle[0] != v.entity_id:
                    gap_min = _minutes_between(last_gate_vehicle[1], raw.telemetry.timestamp)
                    if (
                        v.activity == "tailgating"
                        or (gap_min is not None and gap_min <= int(tailgate_rule.threshold_value))
                    ):
                        aid = f"ALT-{len(alerts) + 1:03d}"
                        alerts.append(
                            SecurityAlert(
                                alert_id=aid,
                                rule_id=tailgate_rule.rule_id,
                                title="Main Gate Tailgating Detected",
                                message=(
                                    f"{v.label} tailgated through {raw.telemetry.zone} within "
                                    f"{gap_min if gap_min is not None else 1}m of prior vehicle."
                                ),
                                severity=tailgate_rule.severity,
                                category="SECURITY",
                                timestamp=raw.telemetry.timestamp,
                                frame_number=raw.frame_number,
                                zone=raw.telemetry.zone,
                                recommendation=(
                                    "Lock secondary security barrier, capture high-res plate zoom, "
                                    "and track suspect vehicle across property zones."
                                ),
                                evidence_frames=[last_gate_vehicle[2], raw.frame_number],
                            )
                        )
                        frame_alert_ids.append(aid)
                        context_notes.append("Tailgating correlated with prior gate vehicle entry.")
                        risk_score = max(risk_score, 0.88)
                        frame_commands.append(
                            DroneCommand(
                                command_id=f"CMD-{len(all_commands) + len(frame_commands) + 1:03d}",
                                command_type="LOCK_BOLLARD_AND_FOLLOW",
                                target_zone=raw.telemetry.zone,
                                frame_number=raw.frame_number,
                                timestamp=raw.telemetry.timestamp,
                                parameters={"follow_target": v.label, "max_speed_mps": 8.0},
                                reason="Gate tailgating detected",
                            )
                        )
                last_gate_vehicle = (v.entity_id, raw.telemetry.timestamp, raw.frame_number)

        # Rule 4: Forced Entry / After-hours multi-person breach
        intrusion_rule = rules_by_id.get("RULE_AFTER_HOURS_INTRUSION")
        has_hazard = any(e.category == "hazard" for e in entities)
        multi_person_night = is_night and any(
            e.category == "person" and "Multiple" in e.label for e in entities
        )
        if intrusion_rule and intrusion_rule.enabled and (has_hazard or multi_person_night):
            aid = f"ALT-{len(alerts) + 1:03d}"
            sev = AlertSeverity.CRITICAL if has_hazard else intrusion_rule.severity
            alerts.append(
                SecurityAlert(
                    alert_id=aid,
                    rule_id=intrusion_rule.rule_id,
                    title="Forced Entry / Unauthorized Access" if has_hazard else "After-Hours Multi-Person Approach",
                    message=f"{raw.frame_description} ({raw.telemetry.zone}, {raw.telemetry.timestamp})",
                    severity=sev,
                    category="SECURITY",
                    timestamp=raw.telemetry.timestamp,
                    frame_number=raw.frame_number,
                    zone=raw.telemetry.zone,
                    recommendation=(
                        "Trigger facility lockdown, notify Security Operations Center immediately, "
                        "and stream live IR feed to responding units."
                    ),
                    evidence_frames=[raw.frame_number],
                )
            )
            frame_alert_ids.append(aid)
            risk_score = max(risk_score, 0.94 if has_hazard else 0.82)
            frame_commands.append(
                DroneCommand(
                    command_id=f"CMD-{len(all_commands) + len(frame_commands) + 1:03d}",
                    command_type="SOC_LOCKDOWN_AND_RECORD",
                    target_zone=raw.telemetry.zone,
                    frame_number=raw.frame_number,
                    timestamp=raw.telemetry.timestamp,
                    parameters={"record_4k": True, "siren": True},
                    reason="Forced entry / unauthorized multi-person breach",
                )
            )

        # Step 4: Telemetry-Fused Safety & RF Correlation
        telem_issues: list[str] = []
        bat_rule = rules_by_id.get("RULE_LOW_BATTERY_RTH")
        if bat_rule and bat_rule.enabled and raw.telemetry.battery_pct <= bat_rule.threshold_value:
            aid = f"ALT-{len(alerts) + 1:03d}"
            alerts.append(
                SecurityAlert(
                    alert_id=aid,
                    rule_id=bat_rule.rule_id,
                    title="Low Battery Auto-RTH Safety Alert",
                    message=(
                        f"Drone battery at {raw.telemetry.battery_pct:.0f}% near {raw.telemetry.zone} "
                        f"at {raw.telemetry.timestamp} (status: {raw.telemetry.dock_status.value})."
                    ),
                    severity=AlertSeverity.CRITICAL if risk_score >= 0.7 else bat_rule.severity,
                    category="SAFETY",
                    timestamp=raw.telemetry.timestamp,
                    frame_number=raw.frame_number,
                    zone=raw.telemetry.zone,
                    recommendation=(
                        "Execute automated Return-to-Dock for recharge and hand off active "
                        "overwatch to secondary dock or fixed perimeter CCTV."
                    ),
                    evidence_frames=[raw.frame_number],
                )
            )
            frame_alert_ids.append(aid)
            context_notes.append(f"Telemetry safety check: battery {raw.telemetry.battery_pct:.0f}% <= {bat_rule.threshold_value:.0f}%.")
            telem_issues.append("LOW_BATTERY_RTH")
            risk_score = max(risk_score, 0.75)
            frame_commands.append(
                DroneCommand(
                    command_id=f"CMD-{len(all_commands) + len(frame_commands) + 1:03d}",
                    command_type="STANDBY_DOCK_HANDOFF",
                    target_zone="Helipad / Dock",
                    frame_number=raw.frame_number,
                    timestamp=raw.telemetry.timestamp,
                    parameters={"rth_dock": "Dock-Alpha", "handoff_dock": "Dock-Beta", "battery_pct": raw.telemetry.battery_pct},
                    reason=f"Battery {raw.telemetry.battery_pct:.0f}% requires RTH",
                )
            )

        rf_rule = rules_by_id.get("RULE_TELEMETRY_DEGRADATION")
        if rf_rule and rf_rule.enabled and raw.telemetry.signal_dbm <= rf_rule.threshold_value:
            aid = f"ALT-{len(alerts) + 1:03d}"
            alerts.append(
                SecurityAlert(
                    alert_id=aid,
                    rule_id=rf_rule.rule_id,
                    title="RF Telemetry Link Degradation",
                    message=(
                        f"Weak control/video link ({raw.telemetry.signal_dbm:.0f} dBm) at "
                        f"{raw.telemetry.zone} ({raw.telemetry.timestamp})."
                    ),
                    severity=rf_rule.severity,
                    category="TELEMETRY",
                    timestamp=raw.telemetry.timestamp,
                    frame_number=raw.frame_number,
                    zone=raw.telemetry.zone,
                    recommendation=(
                        "Ascend +5m to restore line-of-sight RF link; switch stream to low-bitrate "
                        "keyframe mode until signal recovers above -80 dBm."
                    ),
                    evidence_frames=[raw.frame_number],
                )
            )
            frame_alert_ids.append(aid)
            context_notes.append(f"RF link degraded to {raw.telemetry.signal_dbm:.0f} dBm.")
            telem_issues.append("RF_DEGRADED")
            risk_score = max(risk_score, 0.65)
            frame_commands.append(
                DroneCommand(
                    command_id=f"CMD-{len(all_commands) + len(frame_commands) + 1:03d}",
                    command_type="ASCEND_RF_RECOVERY",
                    target_zone=raw.telemetry.zone,
                    frame_number=raw.frame_number,
                    timestamp=raw.telemetry.timestamp,
                    parameters={"delta_alt_m": 5.0, "keyframe_only": True},
                    reason=f"RF signal {raw.telemetry.signal_dbm:.0f} dBm below threshold",
                )
            )

        trace.append(
            ReasoningStep(
                step=4,
                tool="telemetry_correlator",
                input_summary=f"bat={raw.telemetry.battery_pct:.0f}%, rf={raw.telemetry.signal_dbm:.0f}dBm, alt={raw.telemetry.altitude_m:.0f}m",
                output_summary=", ".join(telem_issues) if telem_issues else "Telemetry nominal",
                decision=f"Emitted {len(frame_commands)} drone command(s)" if frame_commands else "Continue scheduled patrol",
            )
        )

        if any(e.category == "wildlife" for e in entities):
            context_notes.append("Classified as benign wildlife; suppressed security escalation to avoid false alarm.")
            risk_score = min(risk_score, 0.15)

        if vlm_data and isinstance(vlm_data.get("caption"), str):
            ai_caption = vlm_data["caption"]
        else:
            note_suffix = f" [{context_notes[0]}]" if context_notes else ""
            ai_caption = (
                f"[{raw.telemetry.camera_mode.value} · {raw.telemetry.altitude_m:.0f}m] "
                f"{raw.frame_description}{note_suffix}"
            )

        all_commands.extend(frame_commands)
        indexed_frames.append(
            IndexedFrame(
                frame_number=raw.frame_number,
                timestamp=raw.telemetry.timestamp,
                zone=raw.telemetry.zone,
                raw_description=raw.frame_description,
                canonical_log=canonical_log,
                ai_caption=ai_caption,
                telemetry=raw.telemetry,
                entities=entities,
                inference_tier=inference_tier,
                novelty_score=novelty,
                risk_score=round(risk_score, 2),
                alerts_triggered=frame_alert_ids,
                context_notes=context_notes,
                reasoning_trace=trace,
                suggested_commands=frame_commands,
            )
        )
        prev_frame = raw

    tracks_list = sorted(tracks_map.values(), key=lambda t: (-t.total_sightings, t.first_seen))
    total = len(indexed_frames) or 1
    token_savings = round((edge_only_count / total) * 100.0, 1)

    recommendations = list(dict.fromkeys(a.recommendation for a in alerts))
    if not recommendations:
        recommendations = ["Continue scheduled autonomous perimeter patrol; no operator intervention required."]

    return PatrolAnalysisResult(
        patrol_id=f"patrol_{uuid.uuid4().hex[:8]}",
        scenario_name=scenario_name,
        one_sentence_summary=_build_one_sentence_summary(scenario_name, indexed_frames, alerts, tracks_list),
        executive_brief=_build_executive_brief(indexed_frames, alerts, tracks_list, token_savings),
        frames_processed=len(indexed_frames),
        edge_only_frames=edge_only_count,
        vlm_escalated_frames=vlm_escalated_count,
        token_savings_pct=token_savings,
        logs=logs,
        indexed_frames=indexed_frames,
        alerts=alerts,
        entity_tracks=tracks_list,
        recommendations=recommendations,
        drone_commands=all_commands,
    )
