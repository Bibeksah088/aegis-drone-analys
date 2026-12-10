import type {
  BenchmarkResponse,
  ChatResponse,
  PatrolAnalysisResult,
  RuleConfig,
  ScenarioInfo,
  SearchResult,
} from "./types";

async function jsonFetch<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(text || `HTTP ${res.status}`);
  }
  return res.json() as Promise<T>;
}

export const api = {
  listScenarios: () => jsonFetch<ScenarioInfo[]>("/api/scenarios"),
  getDefaultRules: () => jsonFetch<RuleConfig[]>("/api/rules"),
  runScenario: (scenario_id: string, rules?: RuleConfig[], api_key?: string) =>
    jsonFetch<PatrolAnalysisResult>("/api/patrol/run", {
      method: "POST",
      body: JSON.stringify({ scenario_id, rules, api_key: api_key || null }),
    }),
  runCustomStream: (
    scenario_name: string,
    frames: unknown[],
    rules?: RuleConfig[],
    api_key?: string
  ) =>
    jsonFetch<PatrolAnalysisResult>("/api/patrol/custom", {
      method: "POST",
      body: JSON.stringify({ scenario_name, frames, rules, api_key: api_key || null }),
    }),
  analyzeImage: (payload: {
    filename: string;
    image_base64: string;
    timestamp: string;
    zone: string;
    altitude_m: number;
    battery_pct: number;
    hint_description: string;
    api_key?: string;
  }) =>
    jsonFetch<PatrolAnalysisResult>("/api/patrol/analyze-image", {
      method: "POST",
      body: JSON.stringify({ ...payload, api_key: payload.api_key || null }),
    }),
  searchFrames: (
    patrol_id: string,
    params: {
      query: string;
      zone?: string;
      category?: string;
      severity?: string;
      start_time?: string;
      end_time?: string;
    }
  ) =>
    jsonFetch<SearchResult>(`/api/patrol/${patrol_id}/search`, {
      method: "POST",
      body: JSON.stringify(params),
    }),
  askQuestion: (patrol_id: string, question: string, api_key?: string) =>
    jsonFetch<ChatResponse>(`/api/patrol/${patrol_id}/chat`, {
      method: "POST",
      body: JSON.stringify({ question, patrol_id, api_key: api_key || null }),
    }),
  ackAlert: (patrol_id: string, alert_id: string) =>
    jsonFetch<{ acknowledged: boolean }>(`/api/patrol/${patrol_id}/alerts/${alert_id}/ack`, {
      method: "POST",
    }),
  executeCommand: (patrol_id: string, command_id: string) =>
    jsonFetch<{ executed: boolean }>(`/api/patrol/${patrol_id}/commands/${command_id}/execute`, {
      method: "POST",
    }),
  exportDossier: (patrol_id: string) =>
    jsonFetch<{ filename: string; markdown: string }>(`/api/patrol/${patrol_id}/export`),
  runBenchmark: (scenario_id: string) =>
    jsonFetch<BenchmarkResponse>(`/api/benchmark/${scenario_id}`),
};
