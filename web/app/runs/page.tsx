import type { Metadata } from "next";
import { RunsTable } from "@/components/RunsTable";
import { runs } from "@/lib/data";

export const metadata: Metadata = { title: "Runs" };

export default function RunsPage() {
  const all = runs();
  return (
    <>
      <div className="title-row">
        <div>
          <h1>Runs</h1>
          <p className="sub">Every crew run with its oracle score. Open one to see who did what, when, and the patch it produced.</p>
        </div>
      </div>
      <RunsTable runs={all} />
    </>
  );
}
