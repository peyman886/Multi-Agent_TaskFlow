// Formatting rules: fixed decimals per metric, separators, units as a separate grey suffix.
export const int = (n: number) => Math.round(n).toLocaleString("en-US");
export const pct = (x: number, digits = 0) => `${(x * 100).toFixed(digits)}%`;
export const usd = (x: number) => (x === 0 ? "$0" : x < 0.01 ? `$${x.toFixed(4)}` : `$${x.toFixed(2)}`);
export const secs = (s: number) => (s < 90 ? `${s.toFixed(0)} s` : `${Math.floor(s / 60)} m ${Math.round(s % 60)} s`);
export const kTokens = (n: number) => (n >= 10_000 ? `${(n / 1000).toFixed(1)}k` : int(n));
export const shortId = (id: string) => `#${id.split("-").pop()}`;
export const stamp = (d: Date) =>
  d.toLocaleString("en-GB", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit", hour12: false });

// Agents are the crew's people: each keeps one pale identity tint everywhere (never a data colour).
export const AGENTS: readonly string[] = [
  "triage",
  "localizer",
  "test_writer",
  "coder",
  "applier",
  "tester",
  "reviewer",
  "publisher",
  "human",
  "orchestrator",
  "solo",
];

export const AGENT_LABEL: Record<string, string> = {
  triage: "Triage",
  localizer: "Localizer",
  test_writer: "Test writer",
  coder: "Coder",
  applier: "Applier",
  tester: "Tester",
  reviewer: "Reviewer",
  publisher: "Publisher",
  human: "Human",
  orchestrator: "Orchestrator",
  solo: "Solo agent",
};

export const STATUS_TONE: Record<string, "positive" | "negative" | "warning" | "neutral"> = {
  published: "positive",
  tests_failing: "negative",
  review_rejected: "warning",
  no_patch: "negative",
  budget_exceeded: "warning",
  step_limit: "warning",
  error: "negative",
};

export const STATUS_LABEL: Record<string, string> = {
  published: "Published",
  tests_failing: "Tests failing",
  review_rejected: "Review rejected",
  no_patch: "No patch",
  budget_exceeded: "Over budget",
  step_limit: "Step limit",
  error: "Error",
};

export const LEVELS = [
  { key: "L1", label: "Localised", hint: "named a gold file" },
  { key: "L2", label: "Valid patch", hint: "changed src/ and parses" },
  { key: "L3", label: "Public tests", hint: "original 20 tests pass" },
  { key: "L4", label: "Hidden tests", hint: "the issue's hidden tests pass" },
] as const;
