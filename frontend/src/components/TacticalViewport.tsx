import React from "react";
import {
  BatteryCharging,
  Compass,
  Navigation,
  Radio,
  ShieldAlert,
  Video,
} from "lucide-react";
import type { IndexedFrame } from "../types";

interface Props {
  frame: IndexedFrame;
  allFrames: IndexedFrame[];
  onSelectFrame: (idx: number) => void;
}

const ZONE_COORDS: Record<string, { x: number; y: number }> = {
  "helipad / dock": { x: 150, y: 120 },
  "main gate": { x: 255, y: 72 },
  "north perimeter": { x: 150, y: 34 },
  garage: { x: 235, y: 156 },
  "loading bay": { x: 64, y: 152 },
};

function getZonePos(zone: string): { x: number; y: number } {
  return ZONE_COORDS[zone.toLowerCase()] ?? { x: 150, y: 110 };
}

export const TacticalViewport: React.FC<Props> = ({ frame, allFrames }) => {
  const isIR = frame.telemetry.camera_mode === "IR_THERMAL_NIGHT";
  const dronePos = getZonePos(frame.zone);
  const pathPoints = allFrames
    .slice(0, frame.frame_number)
    .map((f) => {
      const p = getZonePos(f.zone);
      return `${p.x},${p.y}`;
    })
    .join(" ");

  const hasAlert = frame.alerts_triggered.length > 0 || frame.risk_score >= 0.7;

  return (
    <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
      {/* Left: Tactical Property Map & Drone Path */}
      <div className="rounded-xl border border-slate-800 bg-slate-900/80 p-4 flex flex-col justify-between">
        <div className="flex items-center justify-between mb-2">
          <div className="flex items-center gap-2">
            <Navigation className="w-4 h-4 text-cyan-400" />
            <span className="text-xs font-semibold uppercase tracking-wider text-slate-300">
              Property Tactical Map · Autonomous Patrol Path
            </span>
          </div>
          <span className="text-[11px] font-mono px-2 py-0.5 rounded bg-slate-800 text-cyan-300 border border-slate-700">
            {frame.telemetry.dock_status}
          </span>
        </div>

        <div className="relative rounded-lg bg-slate-950 border border-slate-800/90 overflow-hidden">
          <svg viewBox="0 0 320 200" className="w-full h-56 select-none">
            <defs>
              <pattern id="grid" width="20" height="20" patternUnits="userSpaceOnUse">
                <path
                  d="M 20 0 L 0 0 0 20"
                  fill="none"
                  stroke="rgba(51,65,85,0.35)"
                  strokeWidth="0.6"
                />
              </pattern>
            </defs>
            <rect width="320" height="200" fill="url(#grid)" />

            {/* Property Perimeter Fence */}
            <rect
              x="22"
              y="22"
              width="276"
              height="160"
              rx="6"
              fill="rgba(15,23,42,0.55)"
              stroke="#334155"
              strokeWidth="1.5"
              strokeDasharray="5 3"
            />

            {/* Zones */}
            {/* North Perimeter */}
            <rect x="75" y="25" width="150" height="20" rx="3" fill="rgba(30,41,59,0.8)" stroke="#475569" strokeWidth="0.8" />
            <text x="150" y="38" textAnchor="middle" fill="#94a3b8" fontSize="8" fontWeight="600">
              NORTH PERIMETER
            </text>

            {/* Main Gate */}
            <rect x="225" y="54" width="66" height="36" rx="4" fill="rgba(14,116,144,0.22)" stroke="#0891b2" strokeWidth="1" />
            <text x="258" y="75" textAnchor="middle" fill="#67e8f9" fontSize="8" fontWeight="700">
              MAIN GATE
            </text>

            {/* Helipad / Dock */}
            <circle cx="150" cy="120" r="22" fill="rgba(15,118,110,0.18)" stroke="#14b8a6" strokeWidth="1.2" />
            <text x="150" y="123" textAnchor="middle" fill="#5eead4" fontSize="8" fontWeight="700">
              DOCK (H)
            </text>

            {/* Loading Bay */}
            <rect x="32" y="132" width="68" height="40" rx="4" fill="rgba(30,41,59,0.85)" stroke="#475569" strokeWidth="1" />
            <text x="66" y="155" textAnchor="middle" fill="#cbd5e1" fontSize="8" fontWeight="600">
              LOADING BAY
            </text>

            {/* Garage */}
            <rect x="200" y="134" width="76" height="40" rx="4" fill="rgba(30,41,59,0.85)" stroke="#475569" strokeWidth="1" />
            <text x="238" y="157" textAnchor="middle" fill="#cbd5e1" fontSize="8" fontWeight="600">
              GARAGE
            </text>

            {/* Flight Path Polyline */}
            {pathPoints && (
              <polyline
                fill="none"
                stroke="#22d3ee"
                strokeWidth="1.8"
                strokeDasharray="3 3"
                strokeOpacity="0.65"
                points={pathPoints}
              />
            )}

            {/* Alert Ping */}
            {hasAlert && (
              <circle
                cx={dronePos.x}
                cy={dronePos.y}
                r="20"
                fill="rgba(239,68,68,0.20)"
                stroke="#ef4444"
                strokeWidth="1.5"
              />
            )}

            {/* Drone Marker + FOV Cone */}
            <g transform={`translate(${dronePos.x}, ${dronePos.y}) rotate(${frame.telemetry.heading_deg})`}>
              <polygon points="0,0 -14,-28 14,-28" fill="rgba(34,211,238,0.18)" />
              <circle cx="0" cy="0" r="6" fill={hasAlert ? "#ef4444" : "#22d3ee"} stroke="#0f172a" strokeWidth="2" />
              <line x1="-8" y1="-8" x2="8" y2="8" stroke="#e2e8f0" strokeWidth="1.5" />
              <line x1="8" y1="-8" x2="-8" y2="8" stroke="#e2e8f0" strokeWidth="1.5" />
            </g>
          </svg>
        </div>

        {/* Bottom Telemetry Strip */}
        <div className="grid grid-cols-4 gap-2 mt-3 text-xs font-mono">
          <div className="rounded bg-slate-950/90 border border-slate-800 px-2.5 py-1.5">
            <div className="text-[10px] text-slate-400">ALT / SPD</div>
            <div className="text-slate-100 font-semibold">
              {frame.telemetry.altitude_m.toFixed(0)}m · {frame.telemetry.speed_mps.toFixed(1)}m/s
            </div>
          </div>
          <div className="rounded bg-slate-950/90 border border-slate-800 px-2.5 py-1.5">
            <div className="text-[10px] text-slate-400 flex items-center gap-1">
              <BatteryCharging className="w-3 h-3" /> BATTERY
            </div>
            <div
              className={`font-semibold ${
                frame.telemetry.battery_pct <= 20 ? "text-rose-400" : "text-emerald-400"
              }`}
            >
              {frame.telemetry.battery_pct.toFixed(0)}%
            </div>
          </div>
          <div className="rounded bg-slate-950/90 border border-slate-800 px-2.5 py-1.5">
            <div className="text-[10px] text-slate-400 flex items-center gap-1">
              <Radio className="w-3 h-3" /> RF LINK
            </div>
            <div
              className={`font-semibold ${
                frame.telemetry.signal_dbm <= -85 ? "text-amber-400" : "text-cyan-300"
              }`}
            >
              {frame.telemetry.signal_dbm.toFixed(0)} dBm
            </div>
          </div>
          <div className="rounded bg-slate-950/90 border border-slate-800 px-2.5 py-1.5">
            <div className="text-[10px] text-slate-400 flex items-center gap-1">
              <Compass className="w-3 h-3" /> HDG
            </div>
            <div className="text-slate-100 font-semibold">{frame.telemetry.heading_deg.toFixed(0)}°</div>
          </div>
        </div>
      </div>

      {/* Right: Optical / IR Thermal Camera HUD with Detected Bounding Boxes */}
      <div className="rounded-xl border border-slate-800 bg-slate-900/80 p-4 flex flex-col justify-between">
        <div className="flex items-center justify-between mb-2">
          <div className="flex items-center gap-2">
            <Video className="w-4 h-4 text-emerald-400" />
            <span className="text-xs font-semibold uppercase tracking-wider text-slate-300">
              Drone Gimbal Feed · Frame #{frame.frame_number} ({frame.timestamp})
            </span>
          </div>
          <div className="flex items-center gap-1.5">
            <span
              className={`text-[10px] font-mono px-2 py-0.5 rounded border ${
                isIR
                  ? "bg-indigo-950/80 text-indigo-300 border-indigo-700"
                  : "bg-amber-950/40 text-amber-300 border-amber-700/60"
              }`}
            >
              {frame.telemetry.camera_mode}
            </span>
            <span
              className={`text-[10px] font-mono px-2 py-0.5 rounded border ${
                frame.inference_tier === "VLM_ESCALATED"
                  ? "bg-cyan-950/80 text-cyan-300 border-cyan-700"
                  : "bg-slate-800 text-emerald-300 border-slate-700"
              }`}
            >
              {frame.inference_tier}
            </span>
          </div>
        </div>

        {/* Simulated Camera Viewport */}
        <div
          className={`relative h-56 rounded-lg overflow-hidden border ${
            hasAlert ? "border-rose-500/80" : "border-slate-700"
          } ${
            isIR
              ? "bg-gradient-to-br from-slate-950 via-indigo-950/80 to-slate-900"
              : "bg-gradient-to-br from-slate-900 via-sky-950/50 to-slate-950"
          }`}
        >
          <div className="absolute inset-0 scanlines pointer-events-none" />

          {/* Crosshair Reticle */}
          <div className="absolute inset-0 flex items-center justify-center pointer-events-none opacity-25">
            <div className="w-24 h-24 rounded-full border border-cyan-400/60 flex items-center justify-center">
              <div className="w-2 h-2 rounded-full bg-cyan-400" />
            </div>
          </div>

          {/* Top HUD Overlay */}
          <div className="absolute top-2.5 left-3 right-3 flex justify-between items-center text-[11px] font-mono text-cyan-200/90">
            <span>ZONE: {frame.zone.toUpperCase()}</span>
            <span>
              GPS {frame.telemetry.lat.toFixed(4)}, {frame.telemetry.lon.toFixed(4)}
            </span>
          </div>

          {/* Entity Bounding Boxes */}
          {frame.entities.map((ent, idx) => {
            const [bx, by, bw, bh] = ent.bbox.length === 4 ? ent.bbox : [0.3, 0.4, 0.25, 0.22];
            const isDanger =
              ent.activity === "loitering" ||
              ent.activity === "tailgating" ||
              ent.activity === "forced_entry" ||
              ent.category === "hazard";
            return (
              <div
                key={`${ent.entity_id}-${idx}`}
                style={{
                  left: `${bx * 100}%`,
                  top: `${by * 100}%`,
                  width: `${bw * 100}%`,
                  height: `${bh * 100}%`,
                }}
                className={`absolute border-2 rounded ${
                  isDanger
                    ? "border-rose-400 bg-rose-500/15"
                    : ent.category === "vehicle"
                    ? "border-cyan-400 bg-cyan-500/15"
                    : "border-emerald-400 bg-emerald-500/15"
                }`}
              >
                <div
                  className={`-top-5 left-0 absolute whitespace-nowrap px-1.5 py-0.5 rounded text-[10px] font-mono font-semibold ${
                    isDanger
                      ? "bg-rose-500 text-white"
                      : ent.category === "vehicle"
                      ? "bg-cyan-500 text-slate-950"
                      : "bg-emerald-500 text-slate-950"
                  }`}
                >
                  {ent.label} · {Math.round(ent.confidence * 100)}% [{ent.activity}]
                </div>
              </div>
            );
          })}

          {frame.entities.length === 0 && (
            <div className="absolute inset-0 flex items-center justify-center">
              <span className="text-xs font-mono px-3 py-1 rounded bg-slate-900/80 border border-slate-700 text-slate-400">
                PERIMETER NOMINAL · NO FOREGROUND TARGETS
              </span>
            </div>
          )}

          {/* Alert Overlay Badge */}
          {hasAlert && (
            <div className="absolute bottom-2.5 right-3 flex items-center gap-1.5 px-2.5 py-1 rounded bg-rose-600/90 text-white text-[11px] font-semibold shadow-lg">
              <ShieldAlert className="w-3.5 h-3.5" />
              RISK SCORE {Math.round(frame.risk_score * 100)}%
            </div>
          )}
        </div>

        {/* AI Frame Caption & Context Notes */}
        <div className="mt-3 rounded-lg bg-slate-950/90 border border-slate-800 p-2.5">
          <div className="text-[11px] font-semibold text-cyan-400 uppercase tracking-wide mb-0.5">
            Agent Observation & Context
          </div>
          <p className="text-xs text-slate-200 leading-relaxed">{frame.ai_caption}</p>
        </div>
      </div>
    </div>
  );
};
