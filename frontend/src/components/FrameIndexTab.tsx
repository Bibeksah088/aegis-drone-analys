import React, { useEffect, useState } from "react";
import { Database, Filter, Search, Sparkles } from "lucide-react";
import { api } from "../api";
import type { IndexedFrame, PatrolAnalysisResult, SearchResult } from "../types";

interface Props {
  patrol: PatrolAnalysisResult;
  onJumpToFrame: (frameNumber: number) => void;
}

const QUICK_QUERIES = [
  "show all truck events",
  "midnight",
  "loitering",
  "garage",
  "battery",
  "wildlife",
];

export const FrameIndexTab: React.FC<Props> = ({ patrol, onJumpToFrame }) => {
  const [query, setQuery] = useState("");
  const [zone, setZone] = useState("all");
  const [category, setCategory] = useState("all");
  const [severity, setSeverity] = useState("all");
  const [result, setResult] = useState<SearchResult | null>(null);
  const [loading, setLoading] = useState(false);

  const zones = Array.from(new Set(patrol.indexed_frames.map((f) => f.zone)));

  const runSearch = async (overrideQuery?: string) => {
    setLoading(true);
    try {
      const q = overrideQuery !== undefined ? overrideQuery : query;
      const res = await api.searchFrames(patrol.patrol_id, {
        query: q,
        zone,
        category,
        severity,
      });
      setResult(res);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void runSearch();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [patrol.patrol_id, zone, category, severity]);

  const frames: IndexedFrame[] = result ? result.frames : patrol.indexed_frames;

  return (
    <div className="space-y-4">
      {/* Search Bar & Filters */}
      <div className="rounded-xl border border-slate-800 bg-slate-900/80 p-4 space-y-3">
        <div className="flex flex-col md:flex-row gap-2.5">
          <div className="relative flex-1">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && void runSearch()}
              placeholder='Query SQLite FTS5 index (e.g. "show all truck events", "12:00", "loitering")...'
              className="w-full pl-9 pr-4 py-2 rounded-lg bg-slate-950 border border-slate-700 text-sm text-slate-100 placeholder-slate-500 focus:outline-none focus:border-cyan-500"
            />
          </div>
          <button
            onClick={() => void runSearch()}
            disabled={loading}
            className="px-4 py-2 rounded-lg bg-cyan-500 hover:bg-cyan-400 text-slate-950 font-semibold text-sm transition"
          >
            {loading ? "Searching..." : "Query Index"}
          </button>
        </div>

        {/* Quick Query Chips & Structured Filters */}
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="text-[11px] text-slate-400 mr-1 flex items-center gap-1">
              <Sparkles className="w-3 h-3 text-cyan-400" /> Try:
            </span>
            {QUICK_QUERIES.map((q) => (
              <button
                key={q}
                onClick={() => {
                  setQuery(q);
                  void runSearch(q);
                }}
                className="px-2.5 py-1 rounded-full bg-slate-800 hover:bg-slate-700 text-slate-300 text-xs border border-slate-700"
              >
                {q}
              </button>
            ))}
          </div>

          <div className="flex flex-wrap items-center gap-2 text-xs">
            <Filter className="w-3.5 h-3.5 text-slate-400" />
            <select
              value={zone}
              onChange={(e) => setZone(e.target.value)}
              className="bg-slate-950 border border-slate-700 rounded-lg px-2.5 py-1.5 text-slate-200"
            >
              <option value="all">All Zones</option>
              {zones.map((z) => (
                <option key={z} value={z}>
                  {z}
                </option>
              ))}
            </select>
            <select
              value={category}
              onChange={(e) => setCategory(e.target.value)}
              className="bg-slate-950 border border-slate-700 rounded-lg px-2.5 py-1.5 text-slate-200"
            >
              <option value="all">All Objects</option>
              <option value="vehicle">Vehicles</option>
              <option value="person">Persons</option>
              <option value="wildlife">Wildlife</option>
              <option value="package">Packages</option>
              <option value="hazard">Hazards</option>
            </select>
            <select
              value={severity}
              onChange={(e) => setSeverity(e.target.value)}
              className="bg-slate-950 border border-slate-700 rounded-lg px-2.5 py-1.5 text-slate-200"
            >
              <option value="all">All Risk Levels</option>
              <option value="alerted">Alerted Frames Only</option>
              <option value="high_risk">High Risk (&ge;60%)</option>
            </select>
          </div>
        </div>

        {/* Synonym Expansion Trace */}
        {result && (
          <div className="flex flex-wrap items-center justify-between text-xs text-slate-400 pt-1 border-t border-slate-800/80">
            <div className="flex items-center gap-1.5">
              <Database className="w-3.5 h-3.5 text-emerald-400" />
              <span>
                Matched <strong className="text-slate-100">{result.total_matches}</strong> frame(s)
              </span>
            </div>
            {result.expanded_terms.length > 0 && (
              <div className="font-mono text-[11px] text-cyan-300">
                FTS5 Synonym Expansion: [{result.expanded_terms.join(", ")}]
              </div>
            )}
          </div>
        )}
      </div>

      {/* Results Table */}
      <div className="rounded-xl border border-slate-800 bg-slate-900/80 overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-950/90 text-slate-400 uppercase text-[11px] border-b border-slate-800">
              <tr>
                <th className="px-4 py-3">Frame</th>
                <th className="px-4 py-3">Time & Zone</th>
                <th className="px-4 py-3">Canonical Log & AI Context</th>
                <th className="px-4 py-3">Entities</th>
                <th className="px-4 py-3">Telemetry & Tier</th>
                <th className="px-4 py-3 text-right">Risk</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/80">
              {frames.map((fr) => (
                <tr
                  key={fr.frame_number}
                  onClick={() => onJumpToFrame(fr.frame_number)}
                  className="hover:bg-slate-800/40 cursor-pointer transition"
                >
                  <td className="px-4 py-3 font-mono font-semibold text-cyan-300">
                    #{fr.frame_number}
                  </td>
                  <td className="px-4 py-3 whitespace-nowrap">
                    <div className="font-mono text-slate-100">{fr.timestamp}</div>
                    <div className="text-slate-400">{fr.zone}</div>
                  </td>
                  <td className="px-4 py-3 max-w-md">
                    <div className="font-medium text-slate-100">{fr.canonical_log}</div>
                    <div className="text-slate-400 text-[11px] mt-0.5">{fr.raw_description}</div>
                    {result?.match_reasons?.[fr.frame_number] && (
                      <div className="inline-block mt-1 px-1.5 py-0.5 rounded bg-cyan-950/70 border border-cyan-700/50 text-cyan-300 font-mono text-[10px]">
                        RRF Match: {result.match_reasons[fr.frame_number]}
                      </div>
                    )}
                    {fr.context_notes.length > 0 && (
                      <div className="text-amber-300/90 text-[11px] mt-1">
                        {fr.context_notes.join(" · ")}
                      </div>
                    )}
                  </td>
                  <td className="px-4 py-3">
                    <div className="flex flex-wrap gap-1">
                      {fr.entities.length === 0 ? (
                        <span className="text-slate-500">—</span>
                      ) : (
                        fr.entities.map((e, i) => (
                          <span
                            key={i}
                            className="px-2 py-0.5 rounded bg-slate-800 border border-slate-700 text-slate-200 text-[11px]"
                          >
                            {e.label}
                          </span>
                        ))
                      )}
                    </div>
                  </td>
                  <td className="px-4 py-3 font-mono text-[11px] text-slate-300 whitespace-nowrap">
                    <div>
                      {fr.telemetry.altitude_m}m · {fr.telemetry.battery_pct}% ·{" "}
                      {fr.telemetry.signal_dbm}dBm
                    </div>
                    <div className="text-[10px] text-cyan-400 mt-0.5">{fr.inference_tier}</div>
                  </td>
                  <td className="px-4 py-3 text-right font-mono">
                    <span
                      className={`px-2 py-0.5 rounded text-[11px] font-bold ${
                        fr.risk_score >= 0.7
                          ? "bg-rose-500/20 text-rose-300 border border-rose-500/40"
                          : fr.risk_score >= 0.4
                          ? "bg-amber-500/20 text-amber-300 border border-amber-500/40"
                          : "bg-emerald-500/15 text-emerald-300 border border-emerald-500/30"
                      }`}
                    >
                      {Math.round(fr.risk_score * 100)}%
                    </span>
                  </td>
                </tr>
              ))}
              {frames.length === 0 && (
                <tr>
                  <td colSpan={6} className="px-4 py-10 text-center text-slate-400">
                    No frames matched your index query.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
