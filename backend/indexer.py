"""Frame-by-Frame Hybrid SQLite FTS5 + TF-IDF Cosine RRF Indexer for AEGIS-Drone.

Combines:
  1. SQLite FTS5 full-text search with domain synonym expansion ('truck' -> 'f150', 'tacoma', ...)
  2. Lightweight word + character-trigram TF-IDF cosine similarity for semantic phrasing
  3. Reciprocal Rank Fusion (RRF) + explainable per-frame match reasons
"""

from __future__ import annotations

import math
import re
import sqlite3
from collections import Counter
from pathlib import Path

from backend.models import (
    IndexedFrame,
    PatrolAnalysisResult,
    SearchQuery,
    SearchResult,
)


SYNONYM_MAP: dict[str, list[str]] = {
    "truck": ["truck", "f150", "ford", "pickup", "tacoma", "silverado", "ram"],
    "vehicle": ["vehicle", "truck", "f150", "sedan", "civic", "van", "sprinter", "car", "tacoma"],
    "car": ["car", "sedan", "civic", "vehicle"],
    "van": ["van", "sprinter", "service"],
    "person": ["person", "persons", "people", "courier", "driver", "loitering", "intruder"],
    "loiter": ["loiter", "loitering", "pacing", "linger", "lingering", "hover_investigate"],
    "midnight": ["00:00", "00:01", "00:02", "00:03", "00:04", "midnight", "ir_thermal_night"],
    "night": ["ir_thermal_night", "night", "midnight", "00:", "23:", "02:"],
    "entrance": ["gate", "door", "driveway", "entry"],
    "alert": ["alert", "critical", "high", "loitering", "tailgating", "battery", "forced"],
    "delivery": ["delivery", "courier", "package", "parcel"],
    "wildlife": ["wildlife", "deer", "animal"],
    "battery": ["battery", "rth", "returning_to_dock", "charging"],
}

STOP_WORDS = {
    "show", "all", "events", "event", "frames", "frame", "find", "list",
    "get", "me", "the", "a", "an", "in", "at", "on", "of", "for", "with", "any",
}


def _vector_tokens(text: str) -> Counter[str]:
    """Build hybrid word + char-3gram token counts for lightweight semantic matching."""
    words = re.findall(r"[a-z0-9:]+", text.lower())
    counts: Counter[str] = Counter(words)
    for w in words:
        if len(w) >= 4:
            for i in range(len(w) - 2):
                counts[f"~{w[i:i+3]}"] += 1
    return counts


def _cosine_similarity(a: Counter[str], b: Counter[str]) -> float:
    if not a or not b:
        return 0.0
    common = set(a.keys()) & set(b.keys())
    if not common:
        return 0.0
    dot = sum(a[k] * b[k] for k in common)
    norm_a = math.sqrt(sum(v * v for v in a.values()))
    norm_b = math.sqrt(sum(v * v for v in b.values()))
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)


class FrameIndexStore:
    """Thread-safe SQLite + FTS5 + Hybrid Cosine RRF frame-by-frame index."""

    def __init__(self, db_path: str | Path = ":memory:") -> None:
        self.db_path = str(db_path)
        self.conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        cur = self.conn.cursor()
        cur.executescript(
            """
            CREATE TABLE IF NOT EXISTS patrols (
                patrol_id TEXT PRIMARY KEY,
                scenario_name TEXT NOT NULL,
                summary TEXT NOT NULL,
                brief TEXT NOT NULL,
                payload_json TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS frames (
                patrol_id TEXT NOT NULL,
                frame_number INTEGER NOT NULL,
                timestamp TEXT NOT NULL,
                zone TEXT NOT NULL,
                risk_score REAL NOT NULL,
                inference_tier TEXT NOT NULL,
                camera_mode TEXT NOT NULL,
                categories TEXT NOT NULL,
                frame_json TEXT NOT NULL,
                PRIMARY KEY (patrol_id, frame_number)
            );

            CREATE VIRTUAL TABLE IF NOT EXISTS frames_fts USING fts5(
                patrol_id UNINDEXED,
                frame_number UNINDEXED,
                timestamp,
                zone,
                searchable_text
            );

            CREATE TABLE IF NOT EXISTS alerts (
                patrol_id TEXT NOT NULL,
                alert_id TEXT NOT NULL,
                severity TEXT NOT NULL,
                category TEXT NOT NULL,
                zone TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                frame_number INTEGER NOT NULL,
                acknowledged INTEGER NOT NULL DEFAULT 0,
                alert_json TEXT NOT NULL,
                PRIMARY KEY (patrol_id, alert_id)
            );
            """
        )
        self.conn.commit()

    def save_patrol(self, result: PatrolAnalysisResult) -> None:
        """Persist an entire analyzed patrol into relational + FTS5 tables."""
        cur = self.conn.cursor()
        pid = result.patrol_id
        cur.execute("DELETE FROM frames WHERE patrol_id = ?", (pid,))
        cur.execute("DELETE FROM frames_fts WHERE patrol_id = ?", (pid,))
        cur.execute("DELETE FROM alerts WHERE patrol_id = ?", (pid,))
        cur.execute("DELETE FROM patrols WHERE patrol_id = ?", (pid,))

        cur.execute(
            "INSERT INTO patrols (patrol_id, scenario_name, summary, brief, payload_json) VALUES (?, ?, ?, ?, ?)",
            (pid, result.scenario_name, result.one_sentence_summary, result.executive_brief, result.model_dump_json()),
        )

        for frame in result.indexed_frames:
            categories = ",".join(sorted({e.category for e in frame.entities}))
            cur.execute(
                """
                INSERT INTO frames (patrol_id, frame_number, timestamp, zone, risk_score, inference_tier, camera_mode, categories, frame_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    pid,
                    frame.frame_number,
                    frame.timestamp,
                    frame.zone,
                    frame.risk_score,
                    frame.inference_tier,
                    frame.telemetry.camera_mode.value,
                    categories,
                    frame.model_dump_json(),
                ),
            )
            searchable = " ".join(
                [
                    frame.raw_description,
                    frame.canonical_log,
                    frame.ai_caption,
                    frame.zone,
                    frame.timestamp,
                    frame.telemetry.camera_mode.value,
                    frame.telemetry.dock_status.value,
                    " ".join(f"{e.label} {e.category} {e.activity}" for e in frame.entities),
                    " ".join(frame.context_notes),
                ]
            )
            cur.execute(
                "INSERT INTO frames_fts (patrol_id, frame_number, timestamp, zone, searchable_text) VALUES (?, ?, ?, ?, ?)",
                (pid, frame.frame_number, frame.timestamp, frame.zone, searchable),
            )

        for alert in result.alerts:
            cur.execute(
                """
                INSERT INTO alerts (patrol_id, alert_id, severity, category, zone, timestamp, frame_number, acknowledged, alert_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    pid,
                    alert.alert_id,
                    alert.severity.value,
                    alert.category,
                    alert.zone,
                    alert.timestamp,
                    alert.frame_number,
                    1 if alert.acknowledged else 0,
                    alert.model_dump_json(),
                ),
            )

        self.conn.commit()

    def get_patrol(self, patrol_id: str) -> PatrolAnalysisResult | None:
        row = self.conn.execute(
            "SELECT payload_json FROM patrols WHERE patrol_id = ?", (patrol_id,)
        ).fetchone()
        if not row:
            return None
        return PatrolAnalysisResult.model_validate_json(row["payload_json"])

    def acknowledge_alert(self, patrol_id: str, alert_id: str) -> bool:
        patrol = self.get_patrol(patrol_id)
        if not patrol:
            return False
        updated = False
        for alert in patrol.alerts:
            if alert.alert_id == alert_id:
                alert.acknowledged = True
                updated = True
        if updated:
            self.conn.execute(
                "UPDATE alerts SET acknowledged = 1 WHERE patrol_id = ? AND alert_id = ?",
                (patrol_id, alert_id),
            )
            self.conn.execute(
                "UPDATE patrols SET payload_json = ? WHERE patrol_id = ?",
                (patrol.model_dump_json(), patrol_id),
            )
            self.conn.commit()
        return updated

    def execute_command(self, patrol_id: str, command_id: str) -> bool:
        patrol = self.get_patrol(patrol_id)
        if not patrol:
            return False
        updated = False
        for cmd in patrol.drone_commands:
            if cmd.command_id == command_id:
                cmd.status = "EXECUTED"
                updated = True
        for fr in patrol.indexed_frames:
            for cmd in fr.suggested_commands:
                if cmd.command_id == command_id:
                    cmd.status = "EXECUTED"
                    updated = True
        if updated:
            self.conn.execute(
                "UPDATE patrols SET payload_json = ? WHERE patrol_id = ?",
                (patrol.model_dump_json(), patrol_id),
            )
            self.conn.commit()
        return updated

    @staticmethod
    def expand_query_terms(query: str) -> list[str]:
        tokens = [t for t in re.findall(r"[a-z0-9:]+", query.lower()) if t not in STOP_WORDS]
        expanded: list[str] = []
        for tok in tokens:
            if tok not in expanded:
                expanded.append(tok)
            for key, syns in SYNONYM_MAP.items():
                if tok == key or tok.rstrip("s") == key or tok.rstrip("ing") == key:
                    for s in syns:
                        if s not in expanded:
                            expanded.append(s)
        return expanded

    def search_frames(self, patrol_id: str, query: SearchQuery) -> SearchResult:
        """Hybrid FTS5 + Synonym Expansion + Trigram Cosine RRF Search."""
        expanded = self.expand_query_terms(query.query)
        rows = self.conn.execute(
            "SELECT frame_json FROM frames WHERE patrol_id = ? ORDER BY frame_number ASC",
            (patrol_id,),
        ).fetchall()
        all_frames = [IndexedFrame.model_validate_json(r["frame_json"]) for r in rows]

        fts_ranks: dict[int, int] = {}
        cos_scores: dict[int, float] = {}
        match_reasons: dict[int, str] = {}

        if expanded:
            fts_tokens = [f'"{tok}"*' for tok in expanded if re.fullmatch(r"[a-z0-9_]+", tok)]
            if fts_tokens:
                fts_expr = " OR ".join(fts_tokens)
                fts_rows = self.conn.execute(
                    "SELECT frame_number FROM frames_fts WHERE patrol_id = ? AND frames_fts MATCH ? ORDER BY bm25(frames_fts)",
                    (patrol_id, fts_expr),
                ).fetchall()
                for idx, r in enumerate(fts_rows):
                    fts_ranks[int(r["frame_number"])] = idx + 1

            query_vec = _vector_tokens(" ".join(expanded))
            for fr in all_frames:
                blob = (
                    f"{fr.timestamp} {fr.zone} {fr.raw_description} {fr.canonical_log} "
                    f"{fr.ai_caption} {' '.join(e.label + ' ' + e.category + ' ' + e.activity for e in fr.entities)}"
                ).lower()
                if any(tok in blob for tok in expanded) and fr.frame_number not in fts_ranks:
                    fts_ranks[fr.frame_number] = len(fts_ranks) + 1
                cos = _cosine_similarity(query_vec, _vector_tokens(blob))
                if cos >= 0.14:
                    cos_scores[fr.frame_number] = round(cos, 2)

        cos_sorted = sorted(cos_scores.items(), key=lambda kv: -kv[1])
        cos_ranks = {fn: idx + 1 for idx, (fn, _) in enumerate(cos_sorted)}

        candidate_nums = set(fts_ranks.keys()) | set(cos_ranks.keys())

        filtered: list[tuple[float, IndexedFrame]] = []
        for fr in all_frames:
            if expanded and fr.frame_number not in candidate_nums:
                continue
            if query.zone and query.zone.lower() != "all" and fr.zone.lower() != query.zone.lower():
                continue
            if query.category and query.category.lower() != "all":
                cats = {e.category.lower() for e in fr.entities}
                if query.category.lower() not in cats:
                    continue
            if query.start_time and fr.timestamp < query.start_time:
                continue
            if query.end_time and fr.timestamp > query.end_time:
                continue
            if query.severity and query.severity.lower() != "all":
                if query.severity.lower() == "alerted" and not fr.alerts_triggered:
                    continue
                elif query.severity.lower() == "high_risk" and fr.risk_score < 0.6:
                    continue

            rrf = 0.0
            reasons: list[str] = []
            if fr.frame_number in fts_ranks:
                rrf += 1.0 / (60 + fts_ranks[fr.frame_number])
                reasons.append(f"FTS5 #{fts_ranks[fr.frame_number]}")
            if fr.frame_number in cos_ranks:
                rrf += 1.0 / (60 + cos_ranks[fr.frame_number])
                reasons.append(f"Cosine {cos_scores[fr.frame_number]:.2f}")
            if reasons:
                match_reasons[fr.frame_number] = " + ".join(reasons)
            filtered.append((rrf, fr))

        if expanded:
            filtered.sort(key=lambda pair: (-pair[0], pair[1].frame_number))

        matched_frames = [pair[1] for pair in filtered]
        return SearchResult(
            query=query.query,
            expanded_terms=expanded,
            total_matches=len(matched_frames),
            frames=matched_frames[: query.limit],
            match_reasons=match_reasons,
        )
