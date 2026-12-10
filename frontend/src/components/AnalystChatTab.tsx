import React, { useState } from "react";
import { Bot, ExternalLink, Send, Sparkles, User } from "lucide-react";
import { api } from "../api";
import type { ChatCitation, PatrolAnalysisResult } from "../types";

interface Props {
  patrol: PatrolAnalysisResult;
  apiKey: string;
  onJumpToFrame: (frameNumber: number) => void;
}

interface Message {
  role: "user" | "assistant";
  text: string;
  citations?: ChatCitation[];
  engine?: string;
}

const STARTER_PROMPTS = [
  "What objects were in the video?",
  "Why was an alert raised at midnight?",
  "How many times did the blue Ford F150 enter?",
  "What actions should security take right now?",
];

export const AnalystChatTab: React.FC<Props> = ({ patrol, apiKey, onJumpToFrame }) => {
  const [messages, setMessages] = useState<Message[]>([
    {
      role: "assistant",
      text: `I have indexed all ${patrol.frames_processed} frames from **${patrol.scenario_name}**. Ask me any follow-up question about detected objects, timestamps, repeat vehicles, or recommended actions.`,
      engine: apiKey ? "LLM Grounded RAG Ready" : "AEGIS Grounded Index Synthesizer",
    },
  ]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);

  const sendQuestion = async (q: string) => {
    const trimmed = q.trim();
    if (!trimmed || loading) return;
    setInput("");
    setMessages((prev) => [...prev, { role: "user", text: trimmed }]);
    setLoading(true);
    try {
      const res = await api.askQuestion(patrol.patrol_id, trimmed, apiKey);
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          text: res.answer,
          citations: res.citations,
          engine: res.engine_used,
        },
      ]);
    } catch (err) {
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          text: `Error querying agent: ${err instanceof Error ? err.message : String(err)}`,
        },
      ]);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="grid grid-cols-1 lg:grid-cols-4 gap-4">
      {/* Left Sidebar: Quick Prompts */}
      <div className="rounded-xl border border-slate-800 bg-slate-900/80 p-4 space-y-3 h-fit">
        <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-cyan-400">
          <Sparkles className="w-4 h-4" /> Suggested Follow-Ups
        </div>
        <p className="text-xs text-slate-400">
          Every answer is grounded in the SQLite FTS5 frame index and cross-frame entity memory with
          clickable frame citations.
        </p>
        <div className="space-y-2">
          {STARTER_PROMPTS.map((q) => (
            <button
              key={q}
              onClick={() => void sendQuestion(q)}
              className="w-full text-left text-xs px-3 py-2 rounded-lg bg-slate-950/90 hover:bg-slate-800 border border-slate-800 text-slate-200 transition"
            >
              {q}
            </button>
          ))}
        </div>
      </div>

      {/* Right Chat Stream */}
      <div className="lg:col-span-3 rounded-xl border border-slate-800 bg-slate-900/80 flex flex-col h-[560px]">
        <div className="flex-1 overflow-y-auto p-4 space-y-4">
          {messages.map((m, idx) => (
            <div
              key={idx}
              className={`flex gap-3 ${m.role === "user" ? "justify-end" : "justify-start"}`}
            >
              {m.role === "assistant" && (
                <div className="w-7 h-7 rounded-lg bg-cyan-500/20 border border-cyan-500/40 flex items-center justify-center shrink-0 mt-0.5">
                  <Bot className="w-4 h-4 text-cyan-400" />
                </div>
              )}
              <div
                className={`max-w-2xl rounded-xl px-4 py-3 text-xs leading-relaxed ${
                  m.role === "user"
                    ? "bg-cyan-500 text-slate-950 font-medium"
                    : "bg-slate-950/90 border border-slate-800 text-slate-200"
                }`}
              >
                <div className="whitespace-pre-wrap">{m.text}</div>

                {m.citations && m.citations.length > 0 && (
                  <div className="mt-3 pt-2 border-t border-slate-800 flex flex-wrap gap-1.5">
                    {m.citations.map((c) => (
                      <button
                        key={`${c.frame_number}-${c.timestamp}`}
                        onClick={() => onJumpToFrame(c.frame_number)}
                        className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-slate-900 hover:bg-cyan-500/20 border border-slate-700 text-cyan-300 text-[11px] font-mono"
                      >
                        <ExternalLink className="w-3 h-3" />
                        Frame #{c.frame_number} ({c.timestamp} · {c.zone})
                      </button>
                    ))}
                  </div>
                )}

                {m.engine && (
                  <div className="mt-1.5 text-[10px] text-slate-500 font-mono">
                    Engine: {m.engine}
                  </div>
                )}
              </div>
              {m.role === "user" && (
                <div className="w-7 h-7 rounded-lg bg-slate-800 border border-slate-700 flex items-center justify-center shrink-0 mt-0.5">
                  <User className="w-4 h-4 text-slate-300" />
                </div>
              )}
            </div>
          ))}
          {loading && (
            <div className="text-xs text-cyan-400 font-mono animate-pulse">
              AEGIS retrieving indexed frames & telemetry...
            </div>
          )}
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            void sendQuestion(input);
          }}
          className="p-3 border-t border-slate-800 flex gap-2"
        >
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder='Ask a follow-up question (e.g., "What objects were in the video?")...'
            className="flex-1 px-3.5 py-2 rounded-lg bg-slate-950 border border-slate-700 text-sm text-slate-100 placeholder-slate-500 focus:outline-none focus:border-cyan-500"
          />
          <button
            type="submit"
            disabled={loading || !input.trim()}
            className="px-4 py-2 rounded-lg bg-cyan-500 hover:bg-cyan-400 disabled:opacity-50 text-slate-950 font-semibold text-sm flex items-center gap-1.5"
          >
            <Send className="w-4 h-4" /> Ask
          </button>
        </form>
      </div>
    </div>
  );
};
