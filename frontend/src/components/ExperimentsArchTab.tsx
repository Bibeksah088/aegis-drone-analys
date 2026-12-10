import React, { useEffect, useState } from "react";
import { Award, Cpu, FlaskConical, RefreshCw, Sliders } from "lucide-react";
import { api } from "../api";
import type { BenchmarkResponse, RuleConfig } from "../types";

interface Props {
  scenarioId: string;
  rules: RuleConfig[];
  setRules: (rules: RuleConfig[]) => void;
  onApplyRules: () => void;
}

export const ExperimentsArchTab: React.FC<Props> = ({
  scenarioId,
  rules,
  setRules,
  onApplyRules,
}) => {
  const [bench, setBench] = useState<BenchmarkResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [dockCount, setDockCount] = useState(25);

  const loadBench = async () => {
    setLoading(true);
    try {
      const res = await api.runBenchmark(scenarioId);
      setBench(res);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadBench();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [scenarioId]);

  // Scalability math: 1 patrol/hr * 120 sampled frames/patrol * 24h = 2,880 candidate frames/dock/day
  const dailyCandidateFrames = dockCount * 2880;
  const gatedVlmCalls = Math.round(dailyCandidateFrames * 0.28); // ~72% filtered at edge
  const naiveDailyCost = (dailyCandidateFrames * 0.0025).toFixed(2);
  const aegisDailyCost = (gatedVlmCalls * 0.0025).toFixed(2);

  return (
    <div className="space-y-4">
      {/* Ablation Benchmark Card */}
      <div className="rounded-xl border border-slate-800 bg-slate-900/80 p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <FlaskConical className="w-4 h-4 text-cyan-400" />
            <h3 className="text-sm font-semibold text-slate-100">
              Experimentation & Ablation Study (Live Benchmark)
            </h3>
          </div>
          <button
            onClick={() => void loadBench()}
            disabled={loading}
            className="px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs text-slate-200 border border-slate-700 flex items-center gap-1.5"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`} />
            Re-run Benchmark
          </button>
        </div>

        {bench && (
          <>
            <div className="rounded-lg bg-emerald-950/30 border border-emerald-700/50 px-3 py-2 text-xs text-emerald-200 flex items-center gap-2">
              <Award className="w-4 h-4 text-emerald-400 shrink-0" />
              <span>{bench.key_takeaway}</span>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-950/90 text-slate-400 uppercase text-[11px] border-b border-slate-800">
                  <tr>
                    <th className="px-3 py-2.5">Agent Strategy</th>
                    <th className="px-3 py-2.5">Precision</th>
                    <th className="px-3 py-2.5">Recall</th>
                    <th className="px-3 py-2.5">F1 Score</th>
                    <th className="px-3 py-2.5">Repeat Re-ID</th>
                    <th className="px-3 py-2.5">VLM Calls</th>
                    <th className="px-3 py-2.5">Est. $/1k Frames</th>
                    <th className="px-3 py-2.5">Avg Latency</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800">
                  {bench.strategies.map((s) => {
                    const isWinner = s.strategy_name === bench.winner;
                    return (
                      <tr
                        key={s.strategy_name}
                        className={isWinner ? "bg-cyan-950/25" : "bg-transparent"}
                      >
                        <td className="px-3 py-2.5">
                          <div className="font-semibold text-slate-100">{s.strategy_name}</div>
                          <div className="text-[11px] text-slate-400">{s.description}</div>
                        </td>
                        <td className="px-3 py-2.5 font-mono">{(s.precision * 100).toFixed(0)}%</td>
                        <td className="px-3 py-2.5 font-mono">{(s.recall * 100).toFixed(0)}%</td>
                        <td className="px-3 py-2.5 font-mono font-bold text-cyan-300">
                          {s.f1_score.toFixed(2)}
                        </td>
                        <td className="px-3 py-2.5 font-mono">
                          {(s.repeat_entity_accuracy * 100).toFixed(0)}%
                        </td>
                        <td className="px-3 py-2.5 font-mono">
                          {s.vlm_calls}/{s.total_frames}
                        </td>
                        <td className="px-3 py-2.5 font-mono text-emerald-300">
                          ${s.estimated_cost_usd_per_1k_frames.toFixed(2)}
                        </td>
                        <td className="px-3 py-2.5 font-mono">{s.avg_latency_ms} ms</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </>
        )}
      </div>

      {/* Bottom Grid: Configurable Rules + Fleet Scalability Calculator */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        {/* Rules Editor */}
        <div className="rounded-xl border border-slate-800 bg-slate-900/80 p-4 space-y-3">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Sliders className="w-4 h-4 text-amber-400" />
              <h3 className="text-sm font-semibold text-slate-100">
                Configurable Security & Safety Rules
              </h3>
            </div>
            <button
              onClick={onApplyRules}
              className="px-3 py-1.5 rounded-lg bg-cyan-500 hover:bg-cyan-400 text-slate-950 font-semibold text-xs"
            >
              Apply & Re-run Patrol
            </button>
          </div>
          <div className="space-y-2 max-h-72 overflow-y-auto pr-1">
            {rules.map((rule, idx) => (
              <div
                key={rule.rule_id}
                className="rounded-lg border border-slate-800 bg-slate-950/80 p-2.5 text-xs space-y-1.5"
              >
                <div className="flex items-center justify-between gap-2">
                  <label className="flex items-center gap-2 font-semibold text-slate-100 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={rule.enabled}
                      onChange={(e) =>
                        setRules(
                          rules.map((r, i) =>
                            i === idx ? { ...r, enabled: e.target.checked } : r
                          )
                        )
                      }
                      className="accent-cyan-500"
                    />
                    {rule.name}
                  </label>
                  <div className="flex items-center gap-1.5">
                    <input
                      type="number"
                      value={rule.threshold_value}
                      onChange={(e) =>
                        setRules(
                          rules.map((r, i) =>
                            i === idx ? { ...r, threshold_value: Number(e.target.value) } : r
                          )
                        )
                      }
                      className="w-16 px-2 py-0.5 rounded bg-slate-900 border border-slate-700 font-mono text-right"
                    />
                    <span className="text-[10px] text-slate-400">{rule.threshold_unit}</span>
                  </div>
                </div>
                <p className="text-[11px] text-slate-400">{rule.description}</p>
              </div>
            ))}
          </div>
        </div>

        {/* Fleet Scalability Model */}
        <div className="rounded-xl border border-slate-800 bg-slate-900/80 p-4 space-y-3">
          <div className="flex items-center gap-2">
            <Cpu className="w-4 h-4 text-emerald-400" />
            <h3 className="text-sm font-semibold text-slate-100">
              Fleet Scalability & Cost Simulator
            </h3>
          </div>
          <p className="text-xs text-slate-400">
            Estimate daily inference volume when scaling from 1 FlytBase Dock to an enterprise fleet
            using Edge Tier-1 keyframe gating + FTS5/Vector partitioned indexing.
          </p>

          <div className="space-y-1">
            <div className="flex justify-between text-xs">
              <span className="text-slate-300">Active Docked Drones</span>
              <span className="font-mono font-bold text-cyan-300">{dockCount} Docks</span>
            </div>
            <input
              type="range"
              min={1}
              max={500}
              value={dockCount}
              onChange={(e) => setDockCount(Number(e.target.value))}
              className="w-full accent-cyan-500"
            />
          </div>

          <div className="grid grid-cols-2 gap-2.5 text-xs">
            <div className="rounded-lg bg-slate-950 border border-slate-800 p-3">
              <div className="text-[10px] text-slate-400 uppercase">Candidate Frames / Day</div>
              <div className="text-lg font-mono font-bold text-slate-100">
                {dailyCandidateFrames.toLocaleString()}
              </div>
              <div className="text-[11px] text-slate-500">Naive VLM Cost: ${naiveDailyCost}/day</div>
            </div>
            <div className="rounded-lg bg-slate-950 border border-emerald-800/60 p-3">
              <div className="text-[10px] text-emerald-400 uppercase">AEGIS VLM Escalations / Day</div>
              <div className="text-lg font-mono font-bold text-emerald-300">
                {gatedVlmCalls.toLocaleString()}
              </div>
              <div className="text-[11px] text-emerald-400/90">
                Tiered Cost: ${aegisDailyCost}/day (~72% saved)
              </div>
            </div>
          </div>

          <div className="rounded-lg bg-slate-950/90 border border-slate-800 p-3 text-[11px] text-slate-300 space-y-1 leading-relaxed">
            <div className="font-semibold text-cyan-300">Production Scaling Architecture:</div>
            <div>1. <strong>Edge Dock Pre-Filter:</strong> Optical-flow/SSIM motion + lightweight YOLO runs on the Dock compute box; static frames stay local.</div>
            <div>2. <strong>Async Telemetry Bus:</strong> MQTT / Kafka partitions streams by <code>site_id</code> and <code>dock_id</code> for horizontal stateless consumers.</div>
            <div>3. <strong>Tiered Storage:</strong> Hot FTS5 + pgvector index (30d retention) + cold object storage (S3) for raw video clips.</div>
          </div>
        </div>
      </div>
    </div>
  );
};
