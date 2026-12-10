import React, { useEffect, useState } from "react";
import {
  Activity,
  Bot,
  Database,
  Download,
  FlaskConical,
  KeyRound,
  Radar,
  ShieldAlert,
  Sparkles,
  Upload,
  Zap,
} from "lucide-react";
import { api } from "./api";
import { AnalystChatTab } from "./components/AnalystChatTab";
import { ExperimentsArchTab } from "./components/ExperimentsArchTab";
import { FrameIndexTab } from "./components/FrameIndexTab";
import { MissionControlTab } from "./components/MissionControlTab";
import { SimulatorUploadTab } from "./components/SimulatorUploadTab";
import type { PatrolAnalysisResult, RuleConfig, ScenarioInfo } from "./types";

type TabId = "mission" | "index" | "chat" | "simulate" | "experiments";

export function App() {
  const [scenarios, setScenarios] = useState<ScenarioInfo[]>([]);
  const [selectedScenario, setSelectedScenario] = useState<string>("patrol_24h");
  const [rules, setRules] = useState<RuleConfig[]>([]);
  const [patrol, setPatrol] = useState<PatrolAnalysisResult | null>(null);
  const [activeTab, setActiveTab] = useState<TabId>("mission");
  const [currentIndex, setCurrentIndex] = useState(0);
  const [isPlaying, setIsPlaying] = useState(false);
  const [loading, setLoading] = useState(true);
  const [apiKey, setApiKey] = useState("");
  const [showKeyModal, setShowKeyModal] = useState(false);

  const loadScenario = async (scenarioId: string, customRules?: RuleConfig[]) => {
    setLoading(true);
    setIsPlaying(false);
    try {
      const res = await api.runScenario(scenarioId, customRules, apiKey);
      setPatrol(res);
      setCurrentIndex(0);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void (async () => {
      const [scList, defaultRules] = await Promise.all([
        api.listScenarios(),
        api.getDefaultRules(),
      ]);
      setScenarios(scList);
      setRules(defaultRules);
      await loadScenario("patrol_24h", defaultRules);
    })();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Playback timer
  useEffect(() => {
    if (!isPlaying || !patrol) return;
    const timer = window.setInterval(() => {
      setCurrentIndex((prev) => {
        if (prev >= patrol.indexed_frames.length - 1) {
          setIsPlaying(false);
          return prev;
        }
        return prev + 1;
      });
    }, 1700);
    return () => window.clearInterval(timer);
  }, [isPlaying, patrol]);

  const handleAckAlert = async (alertId: string) => {
    if (!patrol) return;
    await api.ackAlert(patrol.patrol_id, alertId);
    setPatrol({
      ...patrol,
      alerts: patrol.alerts.map((a) =>
        a.alert_id === alertId ? { ...a, acknowledged: true } : a
      ),
    });
  };

  const handleExecuteCommand = async (commandId: string) => {
    if (!patrol) return;
    await api.executeCommand(patrol.patrol_id, commandId);
    setPatrol({
      ...patrol,
      drone_commands: patrol.drone_commands.map((c) =>
        c.command_id === commandId ? { ...c, status: "EXECUTED" } : c
      ),
    });
  };

  const handleDownloadDossier = async () => {
    if (!patrol) return;
    const data = await api.exportDossier(patrol.patrol_id);
    const blob = new Blob([data.markdown], { type: "text/markdown;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = data.filename;
    a.click();
    URL.revokeObjectURL(url);
  };

  const jumpToFrame = (frameNumber: number) => {
    if (!patrol) return;
    const idx = patrol.indexed_frames.findIndex((f) => f.frame_number === frameNumber);
    if (idx >= 0) {
      setIsPlaying(false);
      setCurrentIndex(idx);
      setActiveTab("mission");
    }
  };

  const criticalCount =
    patrol?.alerts.filter((a) => a.severity === "CRITICAL" || a.severity === "HIGH").length ?? 0;

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex flex-col">
      {/* Top Navigation Header */}
      <header className="border-b border-slate-800/90 bg-slate-950/95 backdrop-blur sticky top-0 z-30">
        <div className="max-w-7xl mx-auto px-4 py-3 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="w-9 h-9 rounded-xl bg-gradient-to-br from-cyan-400 to-teal-500 flex items-center justify-center text-slate-950 shadow-lg shadow-cyan-500/20">
              <Radar className="w-5 h-5" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h1 className="text-base font-bold tracking-tight text-white">
                  AEGIS-Drone
                </h1>
                <span className="text-[10px] font-mono uppercase px-2 py-0.5 rounded-full bg-cyan-500/15 text-cyan-300 border border-cyan-500/30">
                  FlytBase Security Analyst Agent
                </span>
              </div>
              <p className="text-[11px] text-slate-400">
                Docked Drone Telemetry Fusion · FTS5 Frame Indexing · Spatio-Temporal Re-ID
              </p>
            </div>
          </div>

          {/* Scenario Switcher & Optional API Key */}
          <div className="flex flex-wrap items-center gap-2">
            <select
              value={selectedScenario}
              onChange={(e) => {
                setSelectedScenario(e.target.value);
                void loadScenario(e.target.value, rules);
              }}
              className="px-3 py-1.5 rounded-lg bg-slate-900 border border-slate-700 text-xs text-slate-100 focus:outline-none focus:border-cyan-500"
            >
              {scenarios.map((s) => (
                <option key={s.scenario_id} value={s.scenario_id}>
                  {s.name} ({s.duration_label})
                </option>
              ))}
            </select>

            <button
              onClick={() => void handleDownloadDossier()}
              disabled={!patrol}
              className="px-3 py-1.5 rounded-lg bg-slate-900 border border-slate-700 hover:border-cyan-500/60 text-xs text-cyan-300 flex items-center gap-1.5 transition"
              title="Download structured Markdown forensic shift report"
            >
              <Download className="w-3.5 h-3.5" />
              Export Dossier
            </button>

            <button
              onClick={() => setShowKeyModal(!showKeyModal)}
              className={`px-3 py-1.5 rounded-lg border text-xs flex items-center gap-1.5 transition ${
                apiKey
                  ? "bg-emerald-500/15 border-emerald-500/40 text-emerald-300"
                  : "bg-slate-900 border-slate-700 text-slate-300 hover:border-slate-500"
              }`}
            >
              <KeyRound className="w-3.5 h-3.5" />
              {apiKey ? "Live VLM Key Active" : "Optional VLM Key"}
            </button>
          </div>
        </div>

        {/* Optional VLM API Key Drawer */}
        {showKeyModal && (
          <div className="border-t border-slate-800 bg-slate-900/95 px-4 py-2.5">
            <div className="max-w-7xl mx-auto flex flex-wrap items-center gap-2 text-xs">
              <span className="text-slate-300">
                Optional Gemini (`AIza...`) or OpenAI (`sk-...`) key for live VLM captioning & RAG
                (leave empty for zero-key deterministic mode):
              </span>
              <input
                type="password"
                value={apiKey}
                onChange={(e) => setApiKey(e.target.value)}
                placeholder="Paste API key (kept in memory only)..."
                className="flex-1 min-w-[240px] px-3 py-1 rounded bg-slate-950 border border-slate-700 text-slate-100"
              />
              <button
                onClick={() => {
                  setShowKeyModal(false);
                  void loadScenario(selectedScenario, rules);
                }}
                className="px-3 py-1 rounded bg-cyan-500 text-slate-950 font-semibold"
              >
                Save & Re-run
              </button>
            </div>
          </div>
        )}
      </header>

      {/* Main Content */}
      <main className="flex-1 max-w-7xl w-full mx-auto px-4 py-5 space-y-4">
        {/* Top KPI Strip */}
        {patrol && (
          <>
            <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
              <div className="rounded-xl border border-slate-800 bg-slate-900/80 p-3.5">
                <div className="text-[11px] text-slate-400 flex items-center gap-1.5">
                  <Activity className="w-3.5 h-3.5 text-cyan-400" /> FRAMES INDEXED
                </div>
                <div className="text-2xl font-bold font-mono mt-1 text-white">
                  {patrol.frames_processed}
                </div>
                <div className="text-[11px] text-slate-400 mt-0.5">
                  {patrol.vlm_escalated_frames} escalated · {patrol.edge_only_frames} edge-gated
                </div>
              </div>

              <div className="rounded-xl border border-slate-800 bg-slate-900/80 p-3.5">
                <div className="text-[11px] text-slate-400 flex items-center gap-1.5">
                  <ShieldAlert className="w-3.5 h-3.5 text-rose-400" /> ACTIVE ALERTS
                </div>
                <div className="text-2xl font-bold font-mono mt-1 text-rose-400">
                  {patrol.alerts.length}
                </div>
                <div className="text-[11px] text-slate-400 mt-0.5">
                  {criticalCount} Critical / High severity
                </div>
              </div>

              <div className="rounded-xl border border-slate-800 bg-slate-900/80 p-3.5">
                <div className="text-[11px] text-slate-400 flex items-center gap-1.5">
                  <Database className="w-3.5 h-3.5 text-emerald-400" /> ENTITIES TRACKED
                </div>
                <div className="text-2xl font-bold font-mono mt-1 text-emerald-300">
                  {patrol.entity_tracks.length}
                </div>
                <div className="text-[11px] text-slate-400 mt-0.5">
                  {patrol.entity_tracks.filter((t) => t.is_repeat_visitor).length} repeat Re-ID
                  match(es)
                </div>
              </div>

              <div className="rounded-xl border border-slate-800 bg-slate-900/80 p-3.5">
                <div className="text-[11px] text-slate-400 flex items-center gap-1.5">
                  <Zap className="w-3.5 h-3.5 text-amber-400" /> VLM COST SAVINGS
                </div>
                <div className="text-2xl font-bold font-mono mt-1 text-amber-300">
                  {patrol.token_savings_pct.toFixed(0)}%
                </div>
                <div className="text-[11px] text-slate-400 mt-0.5">
                  Edge Tier-1 keyframe gating
                </div>
              </div>
            </div>

            {/* One-Sentence AI Summary Banner (Brownie Point!) */}
            <div className="rounded-xl border border-cyan-500/30 bg-gradient-to-r from-cyan-950/40 via-slate-900/90 to-slate-900/90 px-4 py-3 flex items-start gap-3">
              <Sparkles className="w-4 h-4 text-cyan-400 shrink-0 mt-0.5" />
              <div className="text-xs leading-relaxed">
                <span className="font-semibold uppercase tracking-wider text-cyan-300 mr-2">
                  One-Sentence AI Video Summary:
                </span>
                <span className="text-slate-100">{patrol.one_sentence_summary}</span>
              </div>
            </div>
          </>
        )}

        {/* Navigation Tabs */}
        <div className="flex flex-wrap gap-2 border-b border-slate-800 pb-2">
          {[
            { id: "mission", label: "Mission Control", icon: Radar },
            { id: "index", label: "Frame-by-Frame Index", icon: Database },
            { id: "chat", label: "Analyst Q&A", icon: Bot },
            { id: "simulate", label: "Custom Stream & Image Upload", icon: Upload },
            { id: "experiments", label: "Experiments, Rules & Scale", icon: FlaskConical },
          ].map((tab) => {
            const Icon = tab.icon;
            const active = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                onClick={() => setActiveTab(tab.id as TabId)}
                className={`px-3.5 py-2 rounded-lg text-xs font-semibold flex items-center gap-2 transition ${
                  active
                    ? "bg-cyan-500 text-slate-950 shadow-md shadow-cyan-500/20"
                    : "bg-slate-900 text-slate-300 hover:bg-slate-800 border border-slate-800"
                }`}
              >
                <Icon className="w-3.5 h-3.5" />
                {tab.label}
              </button>
            );
          })}
        </div>

        {/* Active Tab View */}
        {loading || !patrol ? (
          <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-12 text-center text-sm text-cyan-300 font-mono">
            Initializing AEGIS-Drone Spatio-Temporal Agent...
          </div>
        ) : (
          <>
            {activeTab === "mission" && (
              <MissionControlTab
                patrol={patrol}
                currentIndex={currentIndex}
                setCurrentIndex={setCurrentIndex}
                isPlaying={isPlaying}
                setIsPlaying={setIsPlaying}
                onAckAlert={handleAckAlert}
                onExecuteCommand={handleExecuteCommand}
              />
            )}
            {activeTab === "index" && (
              <FrameIndexTab patrol={patrol} onJumpToFrame={jumpToFrame} />
            )}
            {activeTab === "chat" && (
              <AnalystChatTab patrol={patrol} apiKey={apiKey} onJumpToFrame={jumpToFrame} />
            )}
            {activeTab === "simulate" && (
              <SimulatorUploadTab
                rules={rules}
                apiKey={apiKey}
                onPatrolLoaded={(res) => {
                  setPatrol(res);
                  setCurrentIndex(0);
                  setActiveTab("mission");
                }}
              />
            )}
            {activeTab === "experiments" && (
              <ExperimentsArchTab
                scenarioId={selectedScenario}
                rules={rules}
                setRules={setRules}
                onApplyRules={() => {
                  void loadScenario(selectedScenario, rules);
                  setActiveTab("mission");
                }}
              />
            )}
          </>
        )}
      </main>
    </div>
  );
}

export default App;
