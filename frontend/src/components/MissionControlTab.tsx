import React from "react";
import {
  AlertTriangle,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Clock,
  Cpu,
  Eye,
  Pause,
  Play,
  RadioTower,
  Repeat,
  ShieldAlert,
  Terminal,
} from "lucide-react";
import type { PatrolAnalysisResult } from "../types";
import { TacticalViewport } from "./TacticalViewport";
import { TelemetrySparklines } from "./TelemetrySparklines";

interface Props {
  patrol: PatrolAnalysisResult;
  currentIndex: number;
  setCurrentIndex: (idx: number) => void;
  isPlaying: boolean;
  setIsPlaying: (playing: boolean) => void;
  onAckAlert: (alertId: string) => void;
  onExecuteCommand: (commandId: string) => void;
}

const SEVERITY_STYLE: Record<string, string> = {
  CRITICAL: "bg-rose-500/15 text-rose-300 border-rose-500/40",
  HIGH: "bg-orange-500/15 text-orange-300 border-orange-500/40",
  MEDIUM: "bg-amber-500/15 text-amber-300 border-amber-500/40",
  LOW: "bg-sky-500/15 text-sky-300 border-sky-500/40",
  INFO: "bg-slate-700/40 text-slate-300 border-slate-600",
};

export const MissionControlTab: React.FC<Props> = ({
  patrol,
  currentIndex,
  setCurrentIndex,
  isPlaying,
  setIsPlaying,
  onAckAlert,
  onExecuteCommand,
}) => {
  const frames = patrol.indexed_frames;
  const activeFrame = frames[currentIndex] ?? frames[0];

  if (!activeFrame) return null;

  return (
    <div className="space-y-4">
      {/* Timeline Scrubber & Playback Controls */}
      <div className="rounded-xl border border-slate-800 bg-slate-900/80 p-3 flex flex-wrap items-center gap-3">
        <div className="flex items-center gap-1.5">
          <button
            onClick={() => setCurrentIndex(Math.max(0, currentIndex - 1))}
            className="p-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-700"
            title="Previous frame"
          >
            <ChevronLeft className="w-4 h-4" />
          </button>
          <button
            onClick={() => setIsPlaying(!isPlaying)}
            className="px-3 py-1.5 rounded-lg bg-cyan-500 hover:bg-cyan-400 text-slate-950 font-semibold text-xs flex items-center gap-1.5 transition"
          >
            {isPlaying ? <Pause className="w-3.5 h-3.5" /> : <Play className="w-3.5 h-3.5" />}
            {isPlaying ? "Pause Patrol" : "Play Patrol"}
          </button>
          <button
            onClick={() => setCurrentIndex(Math.min(frames.length - 1, currentIndex + 1))}
            className="p-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-700"
            title="Next frame"
          >
            <ChevronRight className="w-4 h-4" />
          </button>
        </div>

        {/* Clickable Timeline Dots */}
        <div className="flex-1 flex items-center gap-1.5 overflow-x-auto py-1">
          {frames.map((fr, idx) => {
            const isCurrent = idx === currentIndex;
            const hasAlert = fr.alerts_triggered.length > 0;
            return (
              <button
                key={fr.frame_number}
                onClick={() => {
                  setIsPlaying(false);
                  setCurrentIndex(idx);
                }}
                className={`flex-1 min-w-[54px] px-2 py-1.5 rounded-lg border text-left transition ${
                  isCurrent
                    ? "bg-cyan-500/20 border-cyan-400 text-cyan-200"
                    : hasAlert
                    ? "bg-rose-950/40 border-rose-700/60 text-rose-200 hover:bg-rose-900/40"
                    : "bg-slate-950/70 border-slate-800 text-slate-400 hover:border-slate-600"
                }`}
              >
                <div className="flex items-center justify-between text-[10px] font-mono">
                  <span>#{fr.frame_number}</span>
                  {hasAlert && <span className="w-2 h-2 rounded-full bg-rose-500 animate-pulse" />}
                </div>
                <div className="text-[11px] font-semibold truncate">{fr.timestamp}</div>
              </button>
            );
          })}
        </div>
      </div>

      {/* Tactical Map + Optical/IR Feed */}
      <TacticalViewport frame={activeFrame} allFrames={frames} onSelectFrame={setCurrentIndex} />

      {/* Synchronized Telemetry & Risk Sparklines */}
      <TelemetrySparklines
        frames={frames}
        currentIndex={currentIndex}
        onSelectFrame={(idx) => {
          setIsPlaying(false);
          setCurrentIndex(idx);
        }}
      />

      {/* Agentic Reasoning Trace + Closed-Loop Drone Command Dispatch */}
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
        {/* Left: 4-Step Tool-Call Reasoning Trace */}
        <div className="rounded-xl border border-slate-800 bg-slate-900/80 p-4">
          <div className="flex items-center justify-between mb-3">
            <div className="flex items-center gap-2">
              <Cpu className="w-4 h-4 text-cyan-400" />
              <h3 className="text-sm font-semibold text-slate-100">
                Agent Reasoning Trace · Frame #{activeFrame.frame_number} ({activeFrame.timestamp})
              </h3>
            </div>
            <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-slate-800 text-cyan-300 border border-slate-700">
              Novelty {activeFrame.novelty_score.toFixed(2)}
            </span>
          </div>
          <div className="space-y-2">
            {activeFrame.reasoning_trace.map((step) => (
              <div
                key={step.step}
                className="rounded-lg bg-slate-950/90 border border-slate-800 px-3 py-2 text-xs flex items-start gap-2.5"
              >
                <span className="w-5 h-5 rounded-full bg-cyan-500/15 border border-cyan-500/40 text-cyan-300 font-mono text-[10px] flex items-center justify-center shrink-0 mt-0.5">
                  {step.step}
                </span>
                <div className="flex-1 min-w-0">
                  <div className="flex flex-wrap items-center justify-between gap-1">
                    <span className="font-mono font-semibold text-cyan-300">{step.tool}()</span>
                    <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-slate-800 text-emerald-300">
                      {step.decision}
                    </span>
                  </div>
                  <div className="text-[11px] text-slate-400 mt-0.5">
                    <span className="text-slate-500">In:</span> {step.input_summary} →{" "}
                    <span className="text-slate-200">{step.output_summary}</span>
                  </div>
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* Right: Closed-Loop Autonomous Drone Dispatch Queue */}
        <div className="rounded-xl border border-slate-800 bg-slate-900/80 p-4">
          <div className="flex items-center justify-between mb-3">
            <div className="flex items-center gap-2">
              <RadioTower className="w-4 h-4 text-amber-400" />
              <h3 className="text-sm font-semibold text-slate-100">
                Closed-Loop Drone Dispatch Commands ({patrol.drone_commands.length})
              </h3>
            </div>
            <span className="text-[10px] font-mono text-slate-400">FlytBase Dock API Payload</span>
          </div>
          <div className="space-y-2 max-h-64 overflow-y-auto pr-1">
            {patrol.drone_commands.length === 0 ? (
              <div className="text-xs text-slate-400 py-8 text-center">
                No autonomous mission overrides required; nominal dock schedule active.
              </div>
            ) : (
              patrol.drone_commands.map((cmd) => (
                <div
                  key={cmd.command_id}
                  className="rounded-lg bg-slate-950/90 border border-slate-800 p-2.5 text-xs space-y-1.5"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono font-bold text-amber-300">{cmd.command_type}</span>
                    <div className="flex items-center gap-2">
                      <span className="text-[10px] font-mono text-slate-400">
                        F#{cmd.frame_number} · {cmd.timestamp} · {cmd.target_zone}
                      </span>
                      {cmd.status === "EXECUTED" ? (
                        <span className="px-2 py-0.5 rounded bg-emerald-500/20 text-emerald-300 border border-emerald-500/40 text-[10px] font-semibold">
                          EXECUTED
                        </span>
                      ) : (
                        <button
                          onClick={() => onExecuteCommand(cmd.command_id)}
                          className="px-2 py-0.5 rounded bg-cyan-500 hover:bg-cyan-400 text-slate-950 font-semibold text-[10px]"
                        >
                          Execute Command
                        </button>
                      )}
                    </div>
                  </div>
                  <div className="text-[11px] text-slate-300">{cmd.reason}</div>
                  <div className="font-mono text-[10px] text-slate-400 bg-slate-900 rounded px-2 py-1 truncate">
                    params: {JSON.stringify(cmd.parameters)}
                  </div>
                </div>
              ))
            )}
          </div>
        </div>
      </div>

      {/* Bottom 3-Column Operational Panels */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        {/* Panel 1: Security & Safety Alerts */}
        <div className="rounded-xl border border-slate-800 bg-slate-900/80 p-4 flex flex-col">
          <div className="flex items-center justify-between mb-3">
            <div className="flex items-center gap-2">
              <ShieldAlert className="w-4 h-4 text-rose-400" />
              <h3 className="text-sm font-semibold text-slate-100">
                Security & Safety Alerts ({patrol.alerts.length})
              </h3>
            </div>
          </div>
          <div className="space-y-2.5 max-h-80 overflow-y-auto pr-1">
            {patrol.alerts.length === 0 ? (
              <div className="text-xs text-slate-400 py-8 text-center">
                No security or safety alerts triggered.
              </div>
            ) : (
              patrol.alerts.map((al) => (
                <div
                  key={al.alert_id}
                  className={`rounded-lg border p-3 text-xs transition ${
                    al.acknowledged
                      ? "bg-slate-950/50 border-slate-800 opacity-65"
                      : "bg-slate-950/90 border-slate-700"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2 mb-1">
                    <span
                      className={`px-2 py-0.5 rounded border text-[10px] font-bold ${
                        SEVERITY_STYLE[al.severity] ?? SEVERITY_STYLE.INFO
                      }`}
                    >
                      {al.severity} · {al.category}
                    </span>
                    <button
                      onClick={() => {
                        const idx = frames.findIndex((f) => f.frame_number === al.frame_number);
                        if (idx >= 0) setCurrentIndex(idx);
                      }}
                      className="text-[11px] font-mono text-cyan-400 hover:underline flex items-center gap-1"
                    >
                      <Clock className="w-3 h-3" /> {al.timestamp} · F#{al.frame_number}
                    </button>
                  </div>
                  <div className="font-semibold text-slate-100 mb-1">{al.message}</div>
                  <div className="text-[11px] text-amber-300/90 bg-amber-950/25 border border-amber-800/40 rounded px-2 py-1 mb-2">
                    <span className="font-semibold">Action:</span> {al.recommendation}
                  </div>
                  <div className="flex items-center justify-between">
                    <span className="text-[10px] text-slate-500 font-mono">{al.rule_id}</span>
                    {al.acknowledged ? (
                      <span className="text-[11px] text-emerald-400 flex items-center gap-1">
                        <CheckCircle2 className="w-3.5 h-3.5" /> Acknowledged
                      </span>
                    ) : (
                      <button
                        onClick={() => onAckAlert(al.alert_id)}
                        className="px-2 py-0.5 rounded bg-slate-800 hover:bg-slate-700 text-slate-200 text-[11px] border border-slate-700"
                      >
                        Acknowledge
                      </button>
                    )}
                  </div>
                </div>
              ))
            )}
          </div>
        </div>

        {/* Panel 2: Cross-Frame Entity Memory (Re-ID) */}
        <div className="rounded-xl border border-slate-800 bg-slate-900/80 p-4 flex flex-col">
          <div className="flex items-center gap-2 mb-3">
            <Repeat className="w-4 h-4 text-cyan-400" />
            <h3 className="text-sm font-semibold text-slate-100">
              Cross-Frame Entity Memory ({patrol.entity_tracks.length})
            </h3>
          </div>
          <div className="space-y-2.5 max-h-80 overflow-y-auto pr-1">
            {patrol.entity_tracks.map((tr) => (
              <div
                key={tr.entity_key}
                className="rounded-lg border border-slate-800 bg-slate-950/80 p-3 text-xs"
              >
                <div className="flex items-center justify-between gap-2 mb-1">
                  <span className="font-semibold text-slate-100">{tr.display_name}</span>
                  <div className="flex items-center gap-1.5">
                    {tr.is_repeat_visitor && (
                      <span className="px-1.5 py-0.5 rounded bg-amber-500/20 text-amber-300 border border-amber-500/40 text-[10px] font-semibold">
                        REPEAT ({tr.total_sightings}x)
                      </span>
                    )}
                    <span className="px-1.5 py-0.5 rounded bg-slate-800 text-slate-300 text-[10px] uppercase">
                      {tr.category}
                    </span>
                  </div>
                </div>
                <div className="text-slate-400 text-[11px] mb-1.5">
                  Window: <span className="text-slate-200 font-mono">{tr.first_seen}</span> →{" "}
                  <span className="text-slate-200 font-mono">{tr.last_seen}</span> · Zones:{" "}
                  <span className="text-cyan-300">{tr.zones_visited.join(", ")}</span>
                </div>
                <div className="flex flex-wrap gap-1">
                  {tr.frame_numbers.map((fn) => (
                    <button
                      key={fn}
                      onClick={() => {
                        const idx = frames.findIndex((f) => f.frame_number === fn);
                        if (idx >= 0) setCurrentIndex(idx);
                      }}
                      className="px-1.5 py-0.5 rounded bg-slate-800 hover:bg-cyan-500/20 text-cyan-300 border border-slate-700 font-mono text-[10px]"
                    >
                      Frame #{fn}
                    </button>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* Panel 3: Canonical Event Stream Logs */}
        <div className="rounded-xl border border-slate-800 bg-slate-900/80 p-4 flex flex-col">
          <div className="flex items-center gap-2 mb-3">
            <Terminal className="w-4 h-4 text-emerald-400" />
            <h3 className="text-sm font-semibold text-slate-100">
              Canonical Event Log Stream ({frames.length})
            </h3>
          </div>
          <div className="space-y-1.5 max-h-80 overflow-y-auto pr-1 font-mono text-xs">
            {frames.map((fr, idx) => {
              const isCurrent = idx === currentIndex;
              const isAlert = fr.alerts_triggered.length > 0;
              return (
                <button
                  key={fr.frame_number}
                  onClick={() => setCurrentIndex(idx)}
                  className={`w-full text-left px-2.5 py-2 rounded-lg border transition flex items-start gap-2 ${
                    isCurrent
                      ? "bg-cyan-500/15 border-cyan-500/60 text-cyan-100"
                      : "bg-slate-950/75 border-slate-800/80 text-slate-300 hover:border-slate-700"
                  }`}
                >
                  <span className="text-[10px] text-slate-500 shrink-0 mt-0.5">
                    F{String(fr.frame_number).padStart(2, "0")}
                  </span>
                  <span className="flex-1 leading-snug">{fr.canonical_log}</span>
                  {isAlert ? (
                    <AlertTriangle className="w-3.5 h-3.5 text-rose-400 shrink-0 mt-0.5" />
                  ) : (
                    <Eye className="w-3.5 h-3.5 text-slate-600 shrink-0 mt-0.5" />
                  )}
                </button>
              );
            })}
          </div>
        </div>
      </div>
    </div>
  );
};
