import React, { useState } from "react";
import { ImagePlus, PlayCircle, Plus, Trash2 } from "lucide-react";
import { api } from "../api";
import type { PatrolAnalysisResult, RuleConfig } from "../types";

interface Props {
  rules: RuleConfig[];
  apiKey: string;
  onPatrolLoaded: (res: PatrolAnalysisResult) => void;
}

interface DraftRow {
  timestamp: string;
  zone: string;
  altitude_m: number;
  battery_pct: number;
  description: string;
}

const DEFAULT_ROWS: DraftRow[] = [
  {
    timestamp: "00:01",
    zone: "Main Gate",
    altitude_m: 20,
    battery_pct: 92,
    description: "Person loitering near main gate keypad in dark jacket.",
  },
  {
    timestamp: "12:00",
    zone: "Garage",
    altitude_m: 22,
    battery_pct: 78,
    description: "Blue Ford F150 pickup truck spotted arriving at garage.",
  },
  {
    timestamp: "16:30",
    zone: "Main Gate",
    altitude_m: 21,
    battery_pct: 17,
    description: "Blue Ford F150 entering main gate again while drone battery drops.",
  },
];

export const SimulatorUploadTab: React.FC<Props> = ({ rules, apiKey, onPatrolLoaded }) => {
  const [scenarioName, setScenarioName] = useState("Custom Property Patrol");
  const [rows, setRows] = useState<DraftRow[]>(DEFAULT_ROWS);
  const [runningCustom, setRunningCustom] = useState(false);

  // Image Upload state
  const [imgPreview, setImgPreview] = useState<string>("");
  const [imgName, setImgName] = useState<string>("drone_frame.png");
  const [imgZone, setImgZone] = useState("Main Gate");
  const [imgTime, setImgTime] = useState("00:05");
  const [imgHint, setImgHint] = useState("Person standing near gate entrance");
  const [imgBat, setImgBat] = useState(84);
  const [runningImg, setRunningImg] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");

  const handleRunCustom = async () => {
    setErrorMsg("");
    setRunningCustom(true);
    try {
      const frames = rows.map((r, i) => {
        const isNight = /^(22|23|00|01|02|03|04|05):/.test(r.timestamp.trim());
        return {
          frame_number: i + 1,
          frame_description: r.description,
          telemetry: {
            timestamp: r.timestamp,
            zone: r.zone,
            altitude_m: Number(r.altitude_m) || 20,
            battery_pct: Number(r.battery_pct) || 80,
            dock_status: r.battery_pct <= 20 ? "RETURNING_TO_DOCK" : "AIRBORNE_PATROL",
            camera_mode: isNight ? "IR_THERMAL_NIGHT" : "RGB_DAY",
          },
        };
      });
      const res = await api.runCustomStream(scenarioName, frames, rules, apiKey);
      onPatrolLoaded(res);
    } catch (e) {
      setErrorMsg(e instanceof Error ? e.message : String(e));
    } finally {
      setRunningCustom(false);
    }
  };

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setImgName(file.name);
    const reader = new FileReader();
    reader.onload = () => {
      if (typeof reader.result === "string") {
        setImgPreview(reader.result);
      }
    };
    reader.readAsDataURL(file);
  };

  const handleAnalyzeImage = async () => {
    if (!imgPreview) return;
    setErrorMsg("");
    setRunningImg(true);
    try {
      const res = await api.analyzeImage({
        filename: imgName,
        image_base64: imgPreview,
        timestamp: imgTime,
        zone: imgZone,
        altitude_m: 22,
        battery_pct: imgBat,
        hint_description: imgHint,
        api_key: apiKey,
      });
      onPatrolLoaded(res);
    } catch (e) {
      setErrorMsg(e instanceof Error ? e.message : String(e));
    } finally {
      setRunningImg(false);
    }
  };

  return (
    <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
      {/* Left: Dynamic Telemetry + Frame Stream Simulator */}
      <div className="rounded-xl border border-slate-800 bg-slate-900/80 p-4 space-y-3">
        <div className="flex items-center justify-between">
          <div>
            <h3 className="text-sm font-semibold text-slate-100">
              Dynamic Frame & Telemetry Stream Injector
            </h3>
            <p className="text-xs text-slate-400">
              Test custom inputs, edge cases, or emergency telemetry conditions live.
            </p>
          </div>
          <button
            onClick={() =>
              setRows((prev) => [
                ...prev,
                {
                  timestamp: "23:45",
                  zone: "North Perimeter",
                  altitude_m: 24,
                  battery_pct: 65,
                  description: "Person climbing perimeter fence",
                },
              ])
            }
            className="px-2.5 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs text-cyan-300 border border-slate-700 flex items-center gap-1"
          >
            <Plus className="w-3.5 h-3.5" /> Add Frame
          </button>
        </div>

        <input
          type="text"
          value={scenarioName}
          onChange={(e) => setScenarioName(e.target.value)}
          className="w-full px-3 py-1.5 rounded-lg bg-slate-950 border border-slate-700 text-xs text-slate-100"
          placeholder="Patrol Scenario Name"
        />

        <div className="space-y-2 max-h-80 overflow-y-auto pr-1">
          {rows.map((row, idx) => (
            <div
              key={idx}
              className="rounded-lg bg-slate-950/90 border border-slate-800 p-2.5 space-y-2 text-xs"
            >
              <div className="flex items-center gap-2">
                <span className="font-mono text-cyan-400 font-semibold">F#{idx + 1}</span>
                <input
                  value={row.timestamp}
                  onChange={(e) =>
                    setRows((prev) =>
                      prev.map((r, i) => (i === idx ? { ...r, timestamp: e.target.value } : r))
                    )
                  }
                  className="w-20 px-2 py-1 rounded bg-slate-900 border border-slate-700 font-mono"
                  placeholder="HH:MM"
                />
                <select
                  value={row.zone}
                  onChange={(e) =>
                    setRows((prev) =>
                      prev.map((r, i) => (i === idx ? { ...r, zone: e.target.value } : r))
                    )
                  }
                  className="flex-1 px-2 py-1 rounded bg-slate-900 border border-slate-700"
                >
                  <option>Main Gate</option>
                  <option>Garage</option>
                  <option>Loading Bay</option>
                  <option>North Perimeter</option>
                  <option>Helipad / Dock</option>
                </select>
                <input
                  type="number"
                  value={row.battery_pct}
                  onChange={(e) =>
                    setRows((prev) =>
                      prev.map((r, i) =>
                        i === idx ? { ...r, battery_pct: Number(e.target.value) } : r
                      )
                    )
                  }
                  className="w-16 px-2 py-1 rounded bg-slate-900 border border-slate-700 font-mono"
                  title="Battery %"
                />
                <span className="text-[10px] text-slate-400">%</span>
                {rows.length > 1 && (
                  <button
                    onClick={() => setRows((prev) => prev.filter((_, i) => i !== idx))}
                    className="p-1 text-slate-500 hover:text-rose-400"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                )}
              </div>
              <input
                value={row.description}
                onChange={(e) =>
                  setRows((prev) =>
                    prev.map((r, i) => (i === idx ? { ...r, description: e.target.value } : r))
                  )
                }
                className="w-full px-2.5 py-1.5 rounded bg-slate-900 border border-slate-700 text-slate-200"
                placeholder="Simulated frame description..."
              />
            </div>
          ))}
        </div>

        <button
          onClick={() => void handleRunCustom()}
          disabled={runningCustom}
          className="w-full py-2 rounded-lg bg-cyan-500 hover:bg-cyan-400 text-slate-950 font-semibold text-xs flex items-center justify-center gap-2"
        >
          <PlayCircle className="w-4 h-4" />
          {runningCustom ? "Running Agent Pipeline..." : "Run Agent on Custom Stream"}
        </button>
      </div>

      {/* Right: Real Image Frame Analyzer */}
      <div className="rounded-xl border border-slate-800 bg-slate-900/80 p-4 space-y-3">
        <div>
          <h3 className="text-sm font-semibold text-slate-100">
            Real Image Frame Analyzer (Optional VLM / Local Fallback)
          </h3>
          <p className="text-xs text-slate-400">
            Upload a real drone/CCTV frame. Uses Gemini/OpenAI Vision if an API key is configured,
            or PIL luminance/color + rule engine locally.
          </p>
        </div>

        <label className="flex flex-col items-center justify-center h-40 rounded-lg border-2 border-dashed border-slate-700 hover:border-cyan-500/70 bg-slate-950/70 cursor-pointer overflow-hidden">
          {imgPreview ? (
            <img src={imgPreview} alt="Preview" className="h-full w-full object-contain" />
          ) : (
            <div className="text-center space-y-1 text-slate-400">
              <ImagePlus className="w-7 h-7 mx-auto text-cyan-400" />
              <div className="text-xs font-medium">Click to upload PNG / JPG frame</div>
            </div>
          )}
          <input type="file" accept="image/*" onChange={handleFileChange} className="hidden" />
        </label>

        <div className="grid grid-cols-3 gap-2 text-xs">
          <div>
            <label className="text-[10px] text-slate-400 block mb-1">Timestamp</label>
            <input
              value={imgTime}
              onChange={(e) => setImgTime(e.target.value)}
              className="w-full px-2.5 py-1.5 rounded bg-slate-950 border border-slate-700 font-mono"
            />
          </div>
          <div>
            <label className="text-[10px] text-slate-400 block mb-1">Zone</label>
            <select
              value={imgZone}
              onChange={(e) => setImgZone(e.target.value)}
              className="w-full px-2.5 py-1.5 rounded bg-slate-950 border border-slate-700"
            >
              <option>Main Gate</option>
              <option>Garage</option>
              <option>Loading Bay</option>
              <option>North Perimeter</option>
            </select>
          </div>
          <div>
            <label className="text-[10px] text-slate-400 block mb-1">Battery %</label>
            <input
              type="number"
              value={imgBat}
              onChange={(e) => setImgBat(Number(e.target.value))}
              className="w-full px-2.5 py-1.5 rounded bg-slate-950 border border-slate-700 font-mono"
            />
          </div>
        </div>

        <div>
          <label className="text-[10px] text-slate-400 block mb-1">
            Scene Context / Sensor Note (optional if VLM key set)
          </label>
          <input
            value={imgHint}
            onChange={(e) => setImgHint(e.target.value)}
            className="w-full px-2.5 py-1.5 rounded bg-slate-950 border border-slate-700 text-xs"
          />
        </div>

        <button
          onClick={() => void handleAnalyzeImage()}
          disabled={!imgPreview || runningImg}
          className="w-full py-2 rounded-lg bg-emerald-500 hover:bg-emerald-400 disabled:opacity-40 text-slate-950 font-semibold text-xs"
        >
          {runningImg ? "Analyzing Uploaded Frame..." : "Analyze & Index Image Frame"}
        </button>

        {errorMsg && (
          <div className="text-xs text-rose-400 bg-rose-950/40 border border-rose-800 rounded px-3 py-2">
            {errorMsg}
          </div>
        )}
      </div>
    </div>
  );
};
