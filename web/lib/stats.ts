import type { RunSummary } from "./data";

// 95% Wilson interval: honest error bars for n = 3..21 (same formula as prcrew.evaluation.report.wilson).
export function wilson(k: number, n: number, z = 1.96): [number, number] {
  if (n === 0) return [0, 0];
  const p = k / n;
  const d = 1 + (z * z) / n;
  const c = (p + (z * z) / (2 * n)) / d;
  const h = (z * Math.sqrt((p * (1 - p)) / n + (z * z) / (4 * n * n))) / d;
  return [Math.max(0, c - h), Math.min(1, c + h)];
}

export const median = (xs: number[]) => {
  if (!xs.length) return 0;
  const s = [...xs].sort((a, b) => a - b);
  const m = Math.floor(s.length / 2);
  return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2;
};

export type ArmStat = {
  arm: string;
  runs: number;
  solved: number;
  rate: number;
  ci: [number, number];
  issuesSolved: number;
  issues: number;
  tokens: number;
  seconds: number;
  cost: number;
};

export function armStats(runs: RunSummary[]): ArmStat[] {
  const by = new Map<string, RunSummary[]>();
  for (const r of runs.filter((r) => r.level !== null)) {
    const k = `${r.crew}@${r.profile}`;
    by.set(k, [...(by.get(k) ?? []), r]);
  }
  return [...by.entries()]
    .map(([arm, rs]) => {
      const solved = rs.filter((r) => r.level === 4).length;
      const issues = new Set(rs.map((r) => r.issue));
      const solvedIssues = new Set(rs.filter((r) => r.level === 4).map((r) => r.issue));
      return {
        arm,
        runs: rs.length,
        solved,
        rate: solved / rs.length,
        ci: wilson(solved, rs.length),
        issuesSolved: solvedIssues.size,
        issues: issues.size,
        tokens: median(rs.map((r) => r.tokens)),
        seconds: median(rs.map((r) => r.seconds)),
        cost: rs.reduce((a, r) => a + r.cost_usd, 0),
      };
    })
    .sort((a, b) => b.rate - a.rate || a.arm.localeCompare(b.arm));
}
