# 5-Minute Video Walkthrough Script (FlytBase Portal Recording)

**Split:** ~4:00 Demo (80%) · ~1:00 Engineering Process & Prompts (20%)

---

### [0:00 – 0:30] Hook & Problem Context (Demo Intro)
- Show the live deployed **AEGIS-Drone Mission Control** dashboard (`24h Property Patrol` loaded).
- **Say:** *"Hi FlytBase team! I built AEGIS-Drone—an autonomous Drone Security Analyst Agent for docked drones. A docked drone sends continuous telemetry and video every day, so the challenge isn't just describing one frame—it's keeping context across the whole patrol, suppressing false alarms like wildlife, catching repeat visitors, and indexing everything for instant search."*
- Point out the **Top KPI Strip** (14 frames indexed, 4 alerts, 6 tracked entities, 36% VLM cost savings via edge keyframe gating) and the **One-Sentence AI Video Summary** banner.

### [0:30 – 2:00] Live Mission Control Walkthrough (80% Demo — Core)
- Click **Play Patrol** (or step through Frames #1 -> #2 -> #3):
  - At **Frame #2 (`00:01`, Main Gate, `IR_THERMAL_NIGHT`)**: Show the drone moving on the Tactical Property Map and the IR camera HUD detecting `Person`. Explain that on tick 1, AEGIS opens a dwell watch instead of panicking on a transient shadow.
  - At **Frame #3 (`00:02`, `HOVER_INVESTIGATE`)**: Show the **CRITICAL Alert** firing (`"Person loitering at main gate, 00:01."`), the **4-Step Agent Reasoning Trace** (`edge_novelty_gate` -> `entity_reid_memory` -> `dwell_fsm` -> `telemetry_correlator`), and click **Execute Command** on `HOVER_AND_TRACK` in the **Closed-Loop Drone Dispatch** panel!
  - Point out the **Synchronized Flight Telemetry & Threat Sparklines** showing battery, RF signal, and threat risk across the patrol.
  - Jump to **Frame #5 (`06:15`, North Perimeter)**: Point out the deer wildlife crossing—logged cleanly with low risk (`15%`) so operators don't get woken up by false alarms.
  - Jump to **Frame #8 (`12:00`, Garage)** and **Frame #11 (`16:40`, Main Gate)**: Show canonical log `"Blue Ford F150 spotted at garage, 12:00."` and **Cross-Frame Entity Memory** catching the repeat visit (`Blue Ford F150 · REPEAT 3x`).
  - Jump to **Frame #14 (`23:50`)**: Show telemetry-fused **Safety & RF Alerts** (Battery 16% -> Auto-RTH, Signal -87 dBm).

### [2:00 – 3:00] Frame-by-Frame Index & Grounded Follow-Up Q&A
- Click **Frame-by-Frame Index** tab:
  - Click `"show all truck events"` -> highlight the **FTS5 Synonym Expansion** (`truck -> f150, ford, pickup...`) returning Frames #8, #11, #12 instantly.
- Click **Analyst Q&A** tab:
  - Click `"What objects were in the video?"` -> show the grounded inventory of all 6 entities and click one of the **Frame citations** to jump straight back to that frame.
- Briefly flash **Custom Stream & Image Upload** tab to show dynamic input & real image analysis support.

### [3:00 – 4:00] Experimentation, Rules & Scalability
- Click **Experiments, Rules & Scale** tab:
  - Walk through the **Ablation Benchmark**: compare `Stateless Per-Frame VLM` (`F1=0.29`, `0%` Re-ID, `14/14` VLM calls) vs `AEGIS Tiered Spatio-Temporal` (`F1=1.00`, `100%` Re-ID, `9/14` VLM calls — 35.7% cost reduction).
  - Slide the **Active Docked Drones** slider to `100 Docks` (~288k frames/day) and briefly explain Edge Dock pre-filtering + Kafka partitioned by `site_id` + hot FTS5/pgvector & cold S3 storage.

### [4:00 – 5:00] Engineering Process & AI Direction (20% Process)
- Switch to your IDE / terminal showing `backend/models.py`, `tests/test_agent_pipeline.py`, and `scripts/generate_report.py`.
- **Say:** *"Briefly on how I directed AI tools to build this: Before prompting any UI or agent logic, I defined strict Pydantic data contracts in `models.py`—telemetry, indexed frames, alerts, and entity tracks. Then I guided AI step-by-step across the Tier-1 parser, spatio-temporal dwell/Re-ID engine, SQLite FTS5 index, and a 7-test pytest suite."*
- **Highlight a real iteration:** *"Automated tests caught two subtle bugs I fixed directly: first, the word 'arriving' overrode 'spotted' in canonical truck logs; second, the one-sentence summary repeated 'safety alert' when the rule title already included it. Everything is verified with 7/7 passing tests, built into a single Dockerized FastAPI + React app, and documented in the PDF report. Thanks for watching!"*
