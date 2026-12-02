"use client";

import { useState } from "react";
import type { TraceEvent } from "@/lib/data";
import { describe, QUIET } from "@/lib/events";
import { AGENT_LABEL } from "@/lib/format";

export function EventLog({ events }: { events: TraceEvent[] }) {
  const [all, setAll] = useState(false);
  const shown = all ? events : events.filter((e) => !QUIET.has(e.kind));
  return (
    <>
      <div className="filters" style={{ padding: "0 20px 12px" }}>
        <div className="seg" role="group" aria-label="Which events">
          <button type="button" aria-pressed={!all} onClick={() => setAll(false)}>Key events</button>
          <button type="button" aria-pressed={all} onClick={() => setAll(true)}>Every call</button>
        </div>
        <span className="count num">{shown.length} of {events.length} events</span>
      </div>
      <ol className="events">
        {shown.map((e, i) => (
          <li key={i} className={e.kind === "guardrail" || (e.kind === "tool_call" && e.ok === false) ? "guard" : ""}>
            <span className="t">{e.t.toFixed(1)} s</span>
            <span className="who">{e.agent ? (AGENT_LABEL[e.agent] ?? e.agent) : "Run"}</span>
            <span className="what">{describe(e)}</span>
          </li>
        ))}
      </ol>
    </>
  );
}
