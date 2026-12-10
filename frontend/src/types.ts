export type DockStatus =
  | "DOCKED_IDLE"
  | "LAUNCHING"
  | "AIRBORNE_PATROL"
  | "HOVER_INVESTIGATE"
  | "RETURNING_TO_DOCK"
  | "CHARGING";

export type CameraMode = "RGB_DAY" | "IR_THERMAL_NIGHT";

export type AlertSeverity = "INFO" | "LOW" | "MEDIUM" | "HIGH" | "CRITICAL";

export interface TelemetryPoint {
  timestamp: string;
  zone: string;
  lat: number;
  lon: number;
  altitude_m: number;
  speed_mps: number;
  heading_deg: number;
  battery_pct: number;
  signal_dbm: number;
  dock_status: DockStatus;
  camera_mode: CameraMode;
}

export interface DetectedEntity {
  entity_id: string;
  category: "vehicle" | "person" | "wildlife" | "package" | "structure" | "hazard" | "unknown";
  label: string;
  color?: string | null;
  make_model?: string | null;
  activity: string;
  confidence: number;
  bbox: number[];
}

export interface SecurityAlert {
  alert_id: string;
  rule_id: string;
  title: string;
  message: string;
  severity: AlertSeverity;
  category: "SECURITY" | "SAFETY" | "PATTERN" | "TELEMETRY";
  timestamp: string;
  frame_number: number;
  zone: string;
  recommendation: string;
  evidence_frames: number[];
  acknowledged: boolean;
}

export interface ReasoningStep {
  step: number;
  tool: string;
  input_summary: string;
  output_summary: string;
  decision: string;
}

export interface DroneCommand {
  command_id: string;
  command_type: string;
  target_zone: string;
  frame_number: number;
  timestamp: string;
  parameters: Record<string, string | number | boolean>;
  reason: string;
  status: "QUEUED" | "EXECUTED";
}

export interface IndexedFrame {
  frame_number: number;
  timestamp: string;
  zone: string;
  raw_description: string;
  canonical_log: string;
  ai_caption: string;
  telemetry: TelemetryPoint;
  entities: DetectedEntity[];
  inference_tier: "SKIPPED_CACHED" | "EDGE_TIER1" | "VLM_ESCALATED";
  novelty_score: number;
  risk_score: number;
  alerts_triggered: string[];
  context_notes: string[];
  reasoning_trace: ReasoningStep[];
  suggested_commands: DroneCommand[];
}

export interface EntityTrack {
  entity_key: string;
  display_name: string;
  category: string;
  total_sightings: number;
  first_seen: string;
  last_seen: string;
  zones_visited: string[];
  frame_numbers: number[];
  activities: string[];
  dwell_ticks: number;
  is_repeat_visitor: boolean;
}

export interface RuleConfig {
  rule_id: string;
  name: string;
  description: string;
  enabled: boolean;
  severity: AlertSeverity;
  category: "SECURITY" | "SAFETY" | "PATTERN" | "TELEMETRY";
  threshold_value: number;
  threshold_unit: string;
}

export interface ScenarioInfo {
  scenario_id: string;
  name: string;
  description: string;
  duration_label: string;
  frame_count: number;
  highlights: string[];
}

export interface PatrolAnalysisResult {
  patrol_id: string;
  scenario_name: string;
  one_sentence_summary: string;
  executive_brief: string;
  frames_processed: number;
  edge_only_frames: number;
  vlm_escalated_frames: number;
  token_savings_pct: number;
  logs: string[];
  indexed_frames: IndexedFrame[];
  alerts: SecurityAlert[];
  entity_tracks: EntityTrack[];
  recommendations: string[];
  drone_commands: DroneCommand[];
}

export interface SearchResult {
  query: string;
  expanded_terms: listLike;
  total_matches: intLike;
  frames: IndexedFrame[];
  match_reasons: Record<number, string>;
}

type listLike = string[];

type intLike = number;

export interface ChatCitation {
  frame_number: number;
  timestamp: string;
  zone: string;
  snippet: string;
}

export interface ChatResponse {
  question: string;
  answer: string;
  citations: ChatCitation[];
  suggested_followups: string[];
  engine_used: string;
}

export interface StrategyMetrics {
  strategy_name: string;
  description: string;
  precision: number;
  recall: number;
  f1_score: number;
  repeat_entity_accuracy: number;
  vlm_calls: number;
  total_frames: number;
  estimated_cost_usd_per_1k_frames: number;
  avg_latency_ms: number;
}

export interface BenchmarkResponse {
  scenario_id: string;
  strategies: StrategyMetrics[];
  winner: string;
  key_takeaway: string;
}
