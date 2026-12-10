"""Grounded Follow-Up Q&A Agent for AEGIS-Drone.

Answers user questions about objects, timestamps, repeat vehicles, alerts,
and recommendations using the SQLite frame index + entity memory, with clickable
frame citations. Uses Gemini/OpenAI when an API key is provided, or deterministic
RAG synthesis otherwise.
"""

from __future__ import annotations

import re
import httpx

from backend.indexer import FrameIndexStore
from backend.models import (
    ChatCitation,
    ChatQuestion,
    ChatResponse,
    PatrolAnalysisResult,
    SearchQuery,
)


DEFAULT_FOLLOWUPS = [
    "What objects were in the video?",
    "Show all truck events and repeat visits",
    "Why was an alert raised at midnight?",
    "What actions should security take now?",
]


def _build_citations(frames) -> list[ChatCitation]:
    return [
        ChatCitation(
            frame_number=f.frame_number,
            timestamp=f.timestamp,
            zone=f.zone,
            snippet=f.canonical_log,
        )
        for f in frames[:5]
    ]


def _deterministic_answer(question: str, patrol: PatrolAnalysisResult, store: FrameIndexStore) -> ChatResponse:
    q = question.lower().strip()

    # 1. "What objects were in the video?" / inventory questions
    if any(k in q for k in ["what objects", "objects were", "list objects", "what was seen", "detected"]):
        if not patrol.entity_tracks:
            ans = "No distinct foreground objects (vehicles, persons, or wildlife) were detected in this patrol."
            return ChatResponse(
                question=question,
                answer=ans,
                citations=_build_citations(patrol.indexed_frames[:2]),
                suggested_followups=DEFAULT_FOLLOWUPS,
                engine_used="AEGIS Grounded Index Synthesizer",
            )
        lines = []
        evidence_frames = []
        for tr in patrol.entity_tracks:
            repeat_tag = " [REPEAT VISITOR]" if tr.is_repeat_visitor else ""
            lines.append(
                f"- **{tr.display_name}** ({tr.category}){repeat_tag}: {tr.total_sightings} sighting(s) "
                f"across {', '.join(tr.zones_visited)} between {tr.first_seen} and {tr.last_seen}."
            )
            for fn in tr.frame_numbers[:2]:
                fr = next((f for f in patrol.indexed_frames if f.frame_number == fn), None)
                if fr and fr not in evidence_frames:
                    evidence_frames.append(fr)
        ans = (
            f"The agent indexed **{len(patrol.entity_tracks)} distinct entities** across "
            f"{patrol.frames_processed} frames:\n" + "\n".join(lines)
        )
        return ChatResponse(
            question=question,
            answer=ans,
            citations=_build_citations(evidence_frames),
            suggested_followups=DEFAULT_FOLLOWUPS,
            engine_used="AEGIS Grounded Index Synthesizer",
        )

    # 2. Summary / overview questions
    if any(k in q for k in ["summary", "summarize", "overview", "what happened"]):
        ans = (
            f"**One-Sentence Summary:** {patrol.one_sentence_summary}\n\n"
            f"**Operational Brief:** {patrol.executive_brief}"
        )
        cited = [f for f in patrol.indexed_frames if f.alerts_triggered] or patrol.indexed_frames[:3]
        return ChatResponse(
            question=question,
            answer=ans,
            citations=_build_citations(cited),
            suggested_followups=DEFAULT_FOLLOWUPS,
            engine_used="AEGIS Grounded Index Synthesizer",
        )

    # 3. Recommendation / action questions
    if any(k in q for k in ["recommend", "action", "do now", "should security", "response"]):
        if not patrol.alerts:
            ans = "No active alerts fired; recommended action is to maintain scheduled autonomous patrols."
            cited = patrol.indexed_frames[:2]
        else:
            rec_lines = [f"- **[{a.severity.value}] {a.title} ({a.timestamp} @ {a.zone}):** {a.recommendation}" for a in patrol.alerts]
            ans = "Recommended immediate security & safety actions:\n" + "\n".join(rec_lines)
            cited = [
                f for f in patrol.indexed_frames
                if f.frame_number in {a.frame_number for a in patrol.alerts}
            ]
        return ChatResponse(
            question=question,
            answer=ans,
            citations=_build_citations(cited),
            suggested_followups=DEFAULT_FOLLOWUPS,
            engine_used="AEGIS Grounded Index Synthesizer",
        )

    # 4. General Hybrid FTS5 + Entity Retrieval
    search_res = store.search_frames(patrol.patrol_id, SearchQuery(query=question, limit=10))
    matched_frames = search_res.frames

    # Also match alerts directly
    tokens = [t for t in re.findall(r"[a-z0-9:]+", q) if len(t) > 2]
    matching_alerts = [
        a for a in patrol.alerts
        if any(t in f"{a.title} {a.message} {a.zone} {a.timestamp} {a.severity.value}".lower() for t in tokens)
    ]

    if not matched_frames and not matching_alerts:
        return ChatResponse(
            question=question,
            answer=(
                f"I searched all {patrol.frames_processed} indexed frames in *{patrol.scenario_name}* "
                "and found no direct match for that query. Try asking about specific objects "
                "(e.g., 'Ford F150', 'person', 'deer'), zones ('Main Gate', 'Garage'), or alerts."
            ),
            citations=[],
            suggested_followups=DEFAULT_FOLLOWUPS,
            engine_used="AEGIS Grounded Index Synthesizer",
        )

    parts: list[str] = []
    if matched_frames:
        parts.append(f"Found **{len(matched_frames)} matching frame(s)** in the index:")
        for fr in matched_frames[:5]:
            parts.append(f"- **Frame #{fr.frame_number} ({fr.timestamp} · {fr.zone}):** {fr.canonical_log}")

    # Add repeat-visitor insight if vehicle is relevant
    for tr in patrol.entity_tracks:
        if any(t in tr.display_name.lower() for t in tokens) or (
            "truck" in q and tr.category == "vehicle"
        ):
            parts.append(
                f"\n**Cross-Frame Memory:** `{tr.display_name}` appeared **{tr.total_sightings} time(s)** "
                f"({', '.join(tr.zones_visited)} from {tr.first_seen} to {tr.last_seen})."
            )

    if matching_alerts:
        parts.append("\n**Related Alerts:**")
        for al in matching_alerts[:3]:
            parts.append(f"- **[{al.severity.value}]** {al.message} — *Action:* {al.recommendation}")

    return ChatResponse(
        question=question,
        answer="\n".join(parts),
        citations=_build_citations(matched_frames),
        suggested_followups=DEFAULT_FOLLOWUPS,
        engine_used="AEGIS Grounded Index Synthesizer",
    )


async def answer_followup_question(
    req: ChatQuestion,
    patrol: PatrolAnalysisResult,
    store: FrameIndexStore,
) -> ChatResponse:
    """Answer follow-up questions with optional LLM RAG over indexed frames, or local synthesis."""
    local_resp = _deterministic_answer(req.question, patrol, store)

    if not req.api_key or req.provider == "local":
        return local_resp

    # Retrieve top relevant frames for grounded RAG context
    search_res = store.search_frames(patrol.patrol_id, SearchQuery(query=req.question, limit=8))
    context_frames = search_res.frames or patrol.indexed_frames[:8]
    context_block = "\n".join(
        f"Frame #{f.frame_number} | {f.timestamp} | {f.zone} | Bat {f.telemetry.battery_pct}% | {f.canonical_log} | Notes: {'; '.join(f.context_notes)}"
        for f in context_frames
    )
    alerts_block = "\n".join(
        f"[{a.severity.value}] {a.timestamp} @ {a.zone}: {a.message} -> {a.recommendation}"
        for a in patrol.alerts
    )

    prompt = (
        "You are AEGIS, a docked-drone security analyst. Answer the user's question concisely and accurately "
        "using ONLY the grounded telemetry, indexed frames, and alerts below. Cite frame numbers like [Frame #2].\n\n"
        f"Summary: {patrol.one_sentence_summary}\n\n"
        f"Indexed Frames:\n{context_block}\n\n"
        f"Alerts:\n{alerts_block or 'None'}\n\n"
        f"User Question: {req.question}"
    )

    chosen = req.provider
    if chosen == "auto":
        chosen = "gemini" if req.api_key.startswith("AIza") else "openai"

    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            if chosen == "gemini":
                url = (
                    "https://generativelanguage.googleapis.com/v1beta/models/"
                    f"gemini-2.5-flash:generateContent?key={req.api_key}"
                )
                resp = await client.post(url, json={"contents": [{"parts": [{"text": prompt}]}]})
                resp.raise_for_status()
                answer_text = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
                engine = "Gemini 2.5 Flash (Grounded RAG)"
            else:
                resp = await client.post(
                    "https://api.openai.com/v1/chat/completions",
                    headers={"Authorization": f"Bearer {req.api_key}"},
                    json={
                        "model": "gpt-4o-mini",
                        "messages": [{"role": "user", "content": prompt}],
                    },
                )
                resp.raise_for_status()
                answer_text = resp.json()["choices"][0]["message"]["content"]
                engine = "OpenAI gpt-4o-mini (Grounded RAG)"

        return ChatResponse(
            question=req.question,
            answer=answer_text.strip(),
            citations=_build_citations(context_frames),
            suggested_followups=DEFAULT_FOLLOWUPS,
            engine_used=engine,
        )
    except Exception:
        return local_resp
