"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import type { RunSummary } from "@/lib/data";
import { int, kTokens, secs, shortId, STATUS_LABEL, STATUS_TONE, usd } from "@/lib/format";

function Ladder({ L }: { L: boolean[] | null }) {
  if (!L) return <span className="dash">–</span>;
  return (
    <span className="ladder" role="img" aria-label={`Oracle level ${L.filter(Boolean).length} of 4`}>
      {L.map((on, i) => <i key={i} className={on ? "on" : ""} />)}
    </span>
  );
}

export function RunsTable({ runs, filters = true, limit }: { runs: RunSummary[]; filters?: boolean; limit?: number }) {
  const [group, setGroup] = useState("all");
  const [crew, setCrew] = useState("all");
  const [issue, setIssue] = useState("all");
  const [status, setStatus] = useState("all");
  const groups = useMemo(() => [...new Set(runs.map((r) => r.group))], [runs]);
  const crews = useMemo(() => [...new Set(runs.map((r) => `${r.crew}@${r.profile}`))].sort(), [runs]);
  const issues = useMemo(() => [...new Set(runs.map((r) => r.issue))].sort((a, b) => a - b), [runs]);
  const statuses = useMemo(() => [...new Set(runs.map((r) => r.status))], [runs]);

  const shown = runs.filter(
    (r) =>
      (group === "all" || r.group === group) &&
      (crew === "all" || `${r.crew}@${r.profile}` === crew) &&
      (issue === "all" || String(r.issue) === issue) &&
      (status === "all" || r.status === status),
  );
  const rows = limit ? shown.slice(0, limit) : shown;
  const solved = shown.filter((r) => r.level === 4).length;

  return (
    <>
      {filters && (
        <div className="filters">
          <select aria-label="Group" value={group} onChange={(e) => setGroup(e.target.value)}>
            <option value="all">All groups</option>
            {groups.map((g) => <option key={g}>{g}</option>)}
          </select>
          <select aria-label="Crew and model" value={crew} onChange={(e) => setCrew(e.target.value)}>
            <option value="all">All crews and models</option>
            {crews.map((c) => <option key={c}>{c}</option>)}
          </select>
          <select aria-label="Issue" value={issue} onChange={(e) => setIssue(e.target.value)}>
            <option value="all">All issues</option>
            {issues.map((i) => <option key={i} value={i}>ISSUE-{String(i).padStart(2, "0")}</option>)}
          </select>
          <select aria-label="Status" value={status} onChange={(e) => setStatus(e.target.value)}>
            <option value="all">Any status</option>
            {statuses.map((s) => <option key={s} value={s}>{STATUS_LABEL[s] ?? s}</option>)}
          </select>
          <span className="count num">
            {int(shown.length)} runs · {int(solved)} pass the hidden tests
          </span>
        </div>
      )}
      <div className="scroll-x">
        <table className="data">
          <thead>
            <tr>
              <th>Run</th>
              <th>Issue</th>
              <th>Crew · model</th>
              <th>Status</th>
              <th>Oracle L1–L4</th>
              <th className="num">Attempts</th>
              <th className="num">Tokens</th>
              <th className="num">Cost</th>
              <th className="num">Time</th>
              <th className="num">Guardrails</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.id}>
                <td className="name"><Link href={`/runs/${r.id}/`} className="mono">{shortId(r.id)}</Link></td>
                <td className="num" style={{ textAlign: "left" }}>#{r.issue}</td>
                <td>{r.crew} <span className="muted">· {r.profile}</span></td>
                <td><span className={`pill ${STATUS_TONE[r.status] ?? "neutral"}`}>{STATUS_LABEL[r.status] ?? r.status}</span></td>
                <td><Ladder L={r.L} /></td>
                <td className="num">{r.attempts || <span className="dash">–</span>}</td>
                <td className="num">{kTokens(r.tokens)}</td>
                <td className="num">{usd(r.cost_usd)}</td>
                <td className="num">{secs(r.seconds)}</td>
                <td className="num">{r.guardrails}</td>
              </tr>
            ))}
            {rows.length === 0 && (
              <tr><td colSpan={10} className="muted">No runs match these filters.</td></tr>
            )}
          </tbody>
        </table>
      </div>
    </>
  );
}
