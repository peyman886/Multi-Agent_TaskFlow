import type { ArmStat } from "@/lib/stats";
import { int, kTokens, pct, secs } from "@/lib/format";

// Solve rate per crew (hidden tests pass) with its 95% Wilson interval drawn as a whisker on the bar.
export function ArmBars({ arms }: { arms: ArmStat[] }) {
  if (!arms.length) return <p className="muted" style={{ margin: 0 }}>No evaluated runs yet.</p>;
  return (
    <div className="barlist">
      {arms.map((a, i) => (
        <div key={a.arm}>
          <div className="barrow-head">
            <span>
              <strong style={{ fontWeight: 500 }}>{a.arm.split("@")[0]}</strong>
              <span className="muted"> · {a.arm.split("@")[1]}</span>
            </span>
            <span className="v">
              {pct(a.rate)} <span className="muted">({int(a.solved)} of {int(a.runs)} runs · {a.issuesSolved}/{a.issues} issues)</span>
            </span>
          </div>
          <div className="track" role="img" aria-label={`${pct(a.rate)}, 95% interval ${pct(a.ci[0])} to ${pct(a.ci[1])}`}>
            <div className={`fill${i === 0 ? "" : " second"}`} style={{ width: `${a.rate * 100}%` }} />
            <div className="ci" style={{ left: `${a.ci[0] * 100}%`, width: `${(a.ci[1] - a.ci[0]) * 100}%` }} />
          </div>
          <div className="kpi-note num" style={{ marginTop: 6 }}>
            median {kTokens(a.tokens)} tokens · {secs(a.seconds)} per run · 95% CI {pct(a.ci[0])}–{pct(a.ci[1])}
          </div>
        </div>
      ))}
    </div>
  );
}
