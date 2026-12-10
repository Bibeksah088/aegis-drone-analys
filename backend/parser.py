"""Tier-1 Frame Parser & Optional VLM Adapter for AEGIS-Drone.

Extracts structured entities (vehicles, persons, wildlife, packages, hazards),
behaviors, novelty scores, and canonical logs from frame text descriptions or
uploaded images (using Gemini/OpenAI VLM when an API key is supplied, with a
deterministic zero-dependency local fallback).
"""

from __future__ import annotations

import base64
import io
import json
import re
from typing import Any

import httpx
from PIL import Image, ImageStat

from backend.models import DetectedEntity, RawFrameInput


COLORS = [
    "blue", "white", "black", "red", "silver", "gray", "grey", "green",
    "yellow", "brown", "dark", "orange", "gold",
]

VEHICLE_MODELS = [
    "ford f150", "f150", "toyota tacoma", "tacoma", "honda civic", "civic",
    "sprinter", "chevy silverado", "silverado", "tesla model 3", "ram 1500",
    "pickup truck", "pickup", "service van", "delivery van", "van", "truck",
    "sedan", "suv", "car", "motorcycle", "forklift",
]

PERSON_KEYWORDS = [
    "person", "individual", "man", "woman", "pedestrian", "intruder",
    "courier", "driver", "guard", "people", "persons", "individuals",
]

WILDLIFE_KEYWORDS = ["deer", "wildlife", "fox", "coyote", "dog", "bird", "animal"]
PACKAGE_KEYWORDS = ["package", "parcel", "box", "crate", "delivery"]
HAZARD_KEYWORDS = ["forced open", "pries", "tampering", "smoke", "fire", "broken", "breach"]

STATIC_CLEAR_KEYWORDS = [
    "empty", "clear", "no persons", "no vehicles", "zero activity",
    "all doors sealed", "shutters locked", "no ground targets", "unchanged",
]

ACTIVITY_PATTERNS: list[tuple[str, str]] = [
    (r"\bloiter(?:ing|s|ed)?\b|\bpacing\b|\blinger(?:ing)?\b", "loitering"),
    (r"\btailgat(?:ing|ed)?\b|\bpiggyback", "tailgating"),
    (r"\bpries\b|\bforced\s+open\b|\bbreak(?:ing)?\s+in\b|\btamper", "forced_entry"),
    (r"\bspeeding\b|\baccelerat", "speeding"),
    (r"\bentering\b|\barriving\b|\bpulling\s+up\b", "entering"),
    (r"\bdeparting\b|\bleaving\b|\bwalking\s+away\b|\bexited\b", "departing"),
    (r"\bparked\b|\bidling\b|\bstanding\b", "stationary"),
    (r"\bplacing\b|\bdeliver", "delivering"),
    (r"\bcrossing\b", "crossing"),
]


def _extract_activity(text: str) -> str:
    lower = text.lower()
    for pattern, label in ACTIVITY_PATTERNS:
        if re.search(pattern, lower):
            return label
    return "observed"


def _extract_vehicle(text: str, activity: str) -> DetectedEntity | None:
    lower = text.lower()
    matched_model = None
    for model in VEHICLE_MODELS:
        if re.search(rf"\b{re.escape(model)}\b", lower):
            matched_model = model
            break
    if not matched_model:
        return None

    matched_color = None
    for color in COLORS:
        if re.search(rf"\b{re.escape(color)}\b", lower):
            matched_color = "gray" if color == "grey" else color
            break

    # Normalize label nicely, e.g. "Blue Ford F150"
    pretty_model = " ".join(w.upper() if w == "f150" or w == "suv" else w.capitalize() for w in matched_model.split())
    if matched_color:
        label = f"{matched_color.capitalize()} {pretty_model}"
    else:
        label = pretty_model

    entity_id = re.sub(r"[^a-z0-9]+", "_", label.lower()).strip("_")
    return DetectedEntity(
        entity_id=entity_id,
        category="vehicle",
        label=label,
        color=matched_color,
        make_model=pretty_model,
        activity=activity,
        confidence=0.95,
        bbox=[0.28, 0.44, 0.34, 0.26],
    )


def _extract_person(text: str, activity: str) -> DetectedEntity | None:
    lower = text.lower()
    if not any(re.search(rf"\b{re.escape(k)}\b", lower) for k in PERSON_KEYWORDS):
        return None
    if re.search(r"\bno\s+(?:persons|people|individuals)\b", lower):
        return None

    count_label = "Multiple Persons" if re.search(r"\b(two|three|2|3|persons|people|individuals)\b", lower) else "Person"
    if "courier" in lower:
        count_label = "Delivery Courier"
    elif "driver" in lower:
        count_label = "Driver"

    return DetectedEntity(
        entity_id=count_label.lower().replace(" ", "_"),
        category="person",
        label=count_label,
        activity=activity,
        confidence=0.93,
        bbox=[0.46, 0.40, 0.14, 0.28],
    )


def _extract_secondary_entities(text: str, activity: str) -> list[DetectedEntity]:
    lower = text.lower()
    entities: list[DetectedEntity] = []
    for kw in WILDLIFE_KEYWORDS:
        if re.search(rf"\b{re.escape(kw)}\b", lower):
            entities.append(
                DetectedEntity(
                    entity_id=f"wildlife_{kw}",
                    category="wildlife",
                    label=f"Wildlife ({kw.capitalize()})",
                    activity=activity,
                    confidence=0.89,
                    bbox=[0.58, 0.52, 0.16, 0.18],
                )
            )
            break

    for kw in PACKAGE_KEYWORDS:
        if re.search(rf"\b{re.escape(kw)}\b", lower):
            entities.append(
                DetectedEntity(
                    entity_id="package_parcel",
                    category="package",
                    label="Parcel / Package",
                    activity=activity,
                    confidence=0.90,
                    bbox=[0.54, 0.62, 0.11, 0.12],
                )
            )
            break

    for kw in HAZARD_KEYWORDS:
        if kw in lower:
            entities.append(
                DetectedEntity(
                    entity_id="structural_breach",
                    category="hazard",
                    label="Forced Access / Tampering",
                    activity="forced_entry",
                    confidence=0.94,
                    bbox=[0.22, 0.30, 0.25, 0.32],
                )
            )
            break
    return entities


def compute_novelty_score(
    frame: RawFrameInput,
    entities: list[DetectedEntity],
    previous_frame: RawFrameInput | None,
) -> float:
    """Compute a 0..1 novelty/entropy score for Keyframe Tier-1 gating."""
    lower = frame.frame_description.lower()
    is_static_clear = any(k in lower for k in STATIC_CLEAR_KEYWORDS) and not entities

    if is_static_clear and frame.telemetry.battery_pct > 25 and frame.telemetry.signal_dbm > -84:
        return 0.12

    score = 0.35
    if entities:
        score += 0.30
    if any(e.category in {"person", "hazard"} for e in entities):
        score += 0.20
    if frame.telemetry.battery_pct <= 22 or frame.telemetry.signal_dbm <= -84:
        score += 0.25
    if previous_frame and previous_frame.telemetry.zone != frame.telemetry.zone:
        score += 0.08
    return min(1.0, round(score, 2))


def format_canonical_log(frame: RawFrameInput, entities: list[DetectedEntity]) -> str:
    """Produce concise FlytBase-style operational log lines, e.g. 'Blue Ford F150 spotted at garage, 12:00.'"""
    zone = frame.telemetry.zone
    ts = frame.telemetry.timestamp
    if not entities:
        return f"{zone} perimeter clear, {ts}."

    primary = entities[0]
    act = primary.activity
    if act == "loitering":
        return f"{primary.label} loitering at {zone.lower()}, {ts}."
    if act == "tailgating":
        return f"{primary.label} tailgating at {zone.lower()}, {ts}."
    if act == "forced_entry":
        return f"{primary.label} / forced entry at {zone.lower()}, {ts}."
    if act == "entering":
        return f"{primary.label} entering {zone.lower()}, {ts}."
    if act == "departing":
        return f"{primary.label} departing {zone.lower()}, {ts}."
    return f"{primary.label} spotted at {zone.lower()}, {ts}."


def analyze_image_locally(image_base64: str, hint: str = "") -> str:
    """Inspect an uploaded image via PIL luminance/color heuristics when no VLM key is set."""
    raw = image_base64.split(",", 1)[-1]
    img_bytes = base64.b64decode(raw)
    with Image.open(io.BytesIO(img_bytes)) as img:
        rgb = img.convert("RGB")
        w, h = rgb.size
        stat = ImageStat.Stat(rgb)
        r_mean, g_mean, b_mean = stat.mean[:3]
        brightness = (0.299 * r_mean + 0.587 * g_mean + 0.114 * b_mean) / 255.0

    lighting = "low-light / night" if brightness < 0.30 else "daylight"
    dominant = "blue" if b_mean > r_mean + 18 and b_mean > g_mean + 10 else (
        "red" if r_mean > b_mean + 25 and r_mean > g_mean + 20 else "neutral"
    )
    base_desc = (
        f"Uploaded aerial/security frame ({w}x{h}, {lighting}, brightness={brightness:.2f}, "
        f"dominant_tone={dominant})."
    )
    return f"{hint.strip()} — {base_desc}".strip(" —") if hint.strip() else base_desc


async def call_vlm_for_frame(
    frame: RawFrameInput,
    api_key: str,
    provider: str = "auto",
) -> dict[str, Any] | None:
    """Optionally call Gemini or OpenAI for live AI frame captioning when an API key is provided."""
    if not api_key:
        return None

    chosen = provider
    if chosen == "auto":
        chosen = "gemini" if api_key.startswith("AIza") else "openai"

    prompt = (
        "You are an autonomous docked-drone security analyst. "
        "Given the drone telemetry and frame input, return JSON with keys: "
        "`caption` (1 concise factual sentence), `entities` (list of strings), "
        "and `risk_hint` ('low'|'medium'|'high'|'critical').\n"
        f"Telemetry: time={frame.telemetry.timestamp}, zone={frame.telemetry.zone}, "
        f"alt={frame.telemetry.altitude_m}m, battery={frame.telemetry.battery_pct}%, "
        f"camera={frame.telemetry.camera_mode.value}.\n"
        f"Observation: {frame.frame_description}"
    )

    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            if chosen == "gemini":
                parts: list[dict[str, Any]] = [{"text": prompt}]
                if frame.image_base64:
                    b64 = frame.image_base64.split(",", 1)[-1]
                    parts.append({"inline_data": {"mime_type": "image/jpeg", "data": b64}})
                url = (
                    "https://generativelanguage.googleapis.com/v1beta/models/"
                    f"gemini-2.5-flash:generateContent?key={api_key}"
                )
                resp = await client.post(
                    url,
                    json={
                        "contents": [{"parts": parts}],
                        "generationConfig": {"responseMimeType": "application/json"},
                    },
                )
                resp.raise_for_status()
                text = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
                return json.loads(text)

            content: list[dict[str, Any]] = [{"type": "text", "text": prompt}]
            if frame.image_base64:
                img_url = frame.image_base64 if frame.image_base64.startswith("data:") else f"data:image/jpeg;base64,{frame.image_base64}"
                content.append({"type": "image_url", "image_url": {"url": img_url}})
            resp = await client.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {api_key}"},
                json={
                    "model": "gpt-4o-mini",
                    "messages": [{"role": "user", "content": content}],
                    "response_format": {"type": "json_object"},
                },
            )
            resp.raise_for_status()
            text = resp.json()["choices"][0]["message"]["content"]
            return json.loads(text)
    except Exception:
        return None


def parse_frame_entities(frame: RawFrameInput) -> list[DetectedEntity]:
    """Deterministic Tier-1 entity extraction from frame description."""
    text = frame.frame_description
    activity = _extract_activity(text)
    entities: list[DetectedEntity] = []

    vehicle = _extract_vehicle(text, activity)
    if vehicle:
        entities.append(vehicle)

    person = _extract_person(text, activity)
    if person:
        entities.append(person)

    entities.extend(_extract_secondary_entities(text, activity))
    return entities
