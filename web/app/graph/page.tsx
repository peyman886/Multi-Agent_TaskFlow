import type { Metadata } from "next";
import { GraphExplorer } from "@/components/GraphExplorer";
import { codeGraph, meta } from "@/lib/data";
import { int } from "@/lib/format";

export const metadata: Metadata = { title: "Code graph" };

export default function GraphPage() {
  const g = codeGraph();
  return (
    <>
      <div className="title-row">
        <div>
          <h1>Code graph</h1>
          <p className="sub">
            The cartographer parses target_repo into {int(g.nodes.length)} nodes and {int(g.edges.length)} edges (contains,
            calls, imports, inherits, tests). Type an issue and see which code the crew would put in the coder&apos;s context.
          </p>
        </div>
      </div>
      <GraphExplorer graph={g} issues={meta().issues} />
    </>
  );
}
