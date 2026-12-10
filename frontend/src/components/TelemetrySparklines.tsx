import React from "react";
import { Activity } from "lucide-react";
import type { IndexedFrame } from "../types";

interface Props {
  frames: IndexedFrame[];
  currentIndex: number;
  onSelectFrame: (idx: number) => void;
}

function buildPolyline(
  values: number[],
  minVal: number,
  maxVal: number,
  width: number,
  height: number
): string {
  if (values.length === 0) return "";
  const span = maxVal - minVal || 1;
  return values
    .map((v, i) => {
      const x = values.length === 1 ? width / 2 : (i / (values.length - 1)) * (width - 12) + 6;
      const norm = Math.max(0, Math.min(1, (v - minVal) / span));
      const y = height - 6 - norm * (height - 12);
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(" ");
}

export const TelemetrySparklines: React.FC<Props> = ({ frames, currentIndex, onSelectFrame }) => {
  if (frames.length === 0) return null;

  const w = 240;
  const h = 48;
  const batVals = frames.map((f) => f.telemetry.battery_pct);
  const rfVals = frames.map((f) => f.telemetry.signal_dbm);
  const riskVals = frames.map((f) => Math.round(f.risk_score * 100));

  const cursorX =
    frames.length === 1 ? w / 2 : (currentIndex / (frames.length - 1)) * (w - 12) + 6;

  const cur = frames[currentIndex] ?? frames[0];

  const charts = [
    {
      label: "Battery %",
      value: `${cur.telemetry.battery_pct.toFixed(0)}%`,
      color: "#34d399",
      points: buildPolyline(batVals, 0, 100, w, h),
      thresholdY: h - 6 - 0.2 * (h - 12), // 20% RTH threshold
    },
    {
      label: "RF Link (dBm)",
      value: `${cur.telemetry.signal_dbm.toFixed(0)} dBm`,
      color: "#38bdf8",
      points: buildPolyline(rfVals, -100, -45, w, h),
      thresholdY: h - 6 - ((-85 - -100) / 55) * (h - 12),
    },
    {
      label: "Threat Risk %",
      value: `${Math.round(cur.risk_score * 100)}%`,
      color: "#fb7185",
      points: buildPolyline(riskVals, 0, 100, w, h),
      thresholdY: h - 6 - 0.7 * (h - 12),
    },
  ];

  return (
    <div className="rounded-xl border border-slate-800 bg-slate-900/80 p-3">
      <div className="flex items-center justify-between mb-2">
        <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-slate-300">
          <Activity className="w-3.5 h-3.5 text-cyan-400" />
          Synchronized Flight Telemetry & Threat Sparklines
        </div>
        <span className="text-[11px] font-mono text-slate-400">
          Playhead: F#{cur.frame_number} @ {cur.timestamp}
        </span>
      </div>
      <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
        {charts.map((c) => (
          <div
            key={c.label}
            className="rounded-lg bg-slate-950/90 border border-slate-800 px-3 py-2"
          >
            <div className="flex items-center justify-between text-[11px] mb-1">
              <span className="text-slate-400">{c.label}</span>
              <span className="font-mono font-bold" style={{ color: c.color }}>
                {c.value}
              </span>
            </div>
            <svg
              viewBox={`0 0 ${w} ${h}`}
              className="w-full h-12 cursor-pointer"
              onClick={(e) => {
                const rect = e.currentTarget.getBoundingClientRect();
                const ratio = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
                onSelectFrame(Math.round(ratio * (frames.length - 1)));
              }}
            >
              <line
                x1="0"
                y1={c.thresholdY}
                x2={w}
                y2={c.thresholdY}
                stroke="#475569"
                strokeWidth="0.8"
                strokeDasharray="3 3"
              />
              <polyline
                fill="none"
                stroke={c.color}
                strokeWidth="1.8"
                points={c.points}
              />
              <line
                x1={cursorX}
                y1="2"
                x2={cursorX}
                y2={h - 2}
                stroke="#f8fafc"
                strokeWidth="1.2"
                strokeOpacity="0.8"
              />
            </svg>
          </div>
        ))}
      </div>
    </div>
  );
};
