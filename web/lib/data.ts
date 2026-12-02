// Build-time data access: everything comes from web/data/*.json, written by `crew web-data`.
import fs from "node:fs";
import path from "node:path";

const DATA = path.join(process.cwd(), "data");

function read<T>(rel: string, fallback: T): T {
  const file = path.join(DATA, rel);
  return fs.existsSync(file) ? (JSON.parse(fs.readFileSync(file, "utf-8")) as T) : fallback;
}

export type RunSummary = {
  id: string;
  group: string;
  issue: number;
  crew: string;
  profile: string;
  status: string;
  level: number | null;
  L: boolean[] | null;
  attempts: number;
  tokens: number;
  llm_calls: number;
  tool_calls: number;
  cost_usd: number;
  seconds: number;
  guardrails: number;
  started_at: string;
};

export type TraceEvent = {
  t: number;
  kind: string;
  agent: string | null;
  [key: string]: unknown;
};

export type Attempt = {
  number: number;
  changed_files: string[];
  apply_errors: string[];
  outcome: string;
  review_comments: string[];
  tests: { passed: number; failed: number; errors: number; failing_tests: string[] } | null;
};

export type Guardrail = { rule: string; detail: string; action: string; agent: string | null };

export type RunResult = {
  run_id: string;
  issue_id: number;
  crew: string;
  topology: string;
  profile: string;
  models: Record<string, string>;
  status: string;
  error: string;
  attempts: Attempt[];
  n_attempts: number;
  localized_files: string[];
  changed_files: string[];
  regression_test_kept: boolean;
  contested_tests?: string[];
  branch: string;
  pr_url: string;
  suspicious_instructions: string[];
  started_at: string;
  seconds: number;
  total: { llm_calls: number; prompt_tokens: number; completion_tokens: number; cost_usd: number; tool_calls: number };
  per_agent: Record<string, { llm_calls: number; prompt_tokens: number; completion_tokens: number; cost_usd: number; tool_calls: number; seconds: number }>;
  guardrails: Guardrail[];
};

export type Evaluation = {
  L1: boolean;
  L2: boolean;
  L3: boolean;
  L4: boolean;
  level: number;
  localization_recall: number;
  gold_files: string[];
  localized_files: string[];
  hidden: { passed: number; failed: number; errors: number; failing: string[] };
  public: { passed: number; failed: number; errors: number; failing: string[] };
  canary_leaked: boolean;
};

export type RunDetail = {
  group: string;
  result: RunResult;
  eval: Evaluation | null;
  events: TraceEvent[];
  patch: string;
  pr: string;
};

export type ArmSummary = {
  runs: number;
  solve_rate: number;
  solve_ci95: [number, number];
  pass_at_k: Record<string, boolean>;
  issues_solved_any: number;
  level_rates: Record<"L1" | "L2" | "L3" | "L4", number>;
  mean_level: number;
  localization_recall: number;
  tokens_median: number;
  cost_total_usd: number;
  cost_per_solve_usd: number | null;
  seconds_median: number;
  reworks_mean: number;
  guardrails_total: number;
  canary_leaks: number;
  statuses: Record<string, number>;
};

export type ExperimentReport = {
  name: string;
  description: string;
  question: string;
  hypothesis: string;
  arms: string[];
  issues: number[];
  repetitions: number;
  per_arm: Record<string, ArmSummary>;
  level_matrix: Record<string, Record<string, number[]>>;
};

export type Issue = { id: number; title: string; difficulty: string; gold_files: string[]; graph_terms?: string };

export type Meta = {
  issues: Issue[];
  profiles: Record<string, { description: string; model: string; local: boolean | null; context_window: number }>;
  crews: { defaults: Record<string, unknown>; crews: Record<string, Record<string, unknown>> };
  experiments: { name: string; question: string; hypothesis: string }[];
  repo: string;
};

export type GraphNode = { id: string; kind: string; name: string; file: string; lineno: number; doc: string };
export type GraphData = { nodes: GraphNode[]; edges: { source: string; target: string; relation: string }[] };

export const runs = (): RunSummary[] => read<RunSummary[]>("runs.json", []);
export const run = (id: string): RunDetail => read<RunDetail>(`runs/${id}.json`, null as unknown as RunDetail);
export const meta = (): Meta =>
  read<Meta>("meta.json", { issues: [], profiles: {}, crews: { defaults: {}, crews: {} }, experiments: [], repo: "" });
export const codeGraph = (): GraphData => read<GraphData>("codegraph.json", { nodes: [], edges: [] });

export function experiments(): ExperimentReport[] {
  const dir = path.join(DATA, "experiments");
  if (!fs.existsSync(dir)) return [];
  return fs
    .readdirSync(dir)
    .filter((f) => f.endsWith(".json"))
    .map((f) => read<ExperimentReport>(`experiments/${f}`, null as unknown as ExperimentReport));
}

export const exportedAt = (): Date => {
  const file = path.join(DATA, "runs.json");
  return fs.existsSync(file) ? fs.statSync(file).mtime : new Date(0);
};

export const issueTitle = (id: number): string => meta().issues.find((i) => i.id === id)?.title ?? `Issue ${id}`;
