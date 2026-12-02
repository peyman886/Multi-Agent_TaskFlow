"""Graph retrieval: from issue terms to a compact, token-budgeted `<code_graph>` context block.

Seeds (symbols, file names, identifiers in the issue) → personalised PageRank over the code graph →
top-ranked functions/classes rendered with signature, location, callers/callees and tests.
"""

from __future__ import annotations

import re

import networkx as nx

from prcrew.context.codegraph import EDGE_WEIGHTS, CodeGraph

_IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*")
_STOP = {
    "the",
    "and",
    "for",
    "with",
    "that",
    "this",
    "when",
    "from",
    "into",
    "then",
    "true",
    "false",
    "none",
    "task",
    "tasks",
    "issue",
    "should",
    "must",
    "currently",
    "expected",
    "behavior",
    "behaviour",
    "value",
    "values",
    "file",
    "files",
    "line",
    "lines",
    "test",
    "tests",
    "bug",
    "feature",
    "run",
    "add",
    "use",
}


def approx_tokens(text: str) -> int:
    return max(1, len(text) // 4)


def personalized_pagerank(
    graph: nx.Graph, seeds: dict[str, float], alpha: float = 0.8, iterations: int = 50
) -> dict[str, float]:
    """Random walk with restart to the seed nodes (power iteration; the graph has ~150 nodes).

    score = (1 - alpha) * restart + alpha * Σ_neighbours score(n) * w(n, v) / strength(n)
    """
    total = sum(seeds.values())
    restart = {n: w / total for n, w in seeds.items()}
    strength = {n: sum(d.get("weight", 1.0) for _, _, d in graph.edges(n, data=True)) for n in graph}
    score = dict(restart)
    for _ in range(iterations):
        nxt = {n: (1 - alpha) * restart.get(n, 0.0) for n in graph}
        for n, s in score.items():
            if not s or not strength.get(n):
                continue
            for _, v, d in graph.edges(n, data=True):
                nxt[v] += alpha * s * d.get("weight", 1.0) / strength[n]
        score = nxt
    return score


class GraphRetriever:
    def __init__(self, graph: CodeGraph) -> None:
        self.graph = graph

    # ------------------------------------------------------------------ seeds
    def seeds(self, terms: list[str]) -> dict[str, float]:
        weights: dict[str, float] = {}
        for term in terms:
            for ident in _IDENT.findall(term):
                if ident.lower() in _STOP or len(ident) < 3:
                    continue
                for rank, node in enumerate(self.graph.resolve(ident)[:4]):
                    kind = self.graph.g.nodes[node]["kind"]
                    if kind == "note":
                        continue
                    w = 3.0 if kind in ("method", "function") else 2.0 if kind == "class" else 1.0
                    weights[node] = weights.get(node, 0.0) + w / (rank + 1)
            for path in re.findall(r"[\w/]+\.(?:py|tfw)", term):
                for node in self.graph.resolve(path)[:1]:
                    weights[node] = weights.get(node, 0.0) + 2.0
        return weights

    # ------------------------------------------------------------------ ranking
    def rank(self, seeds: dict[str, float], limit: int = 12) -> list[tuple[str, float]]:
        if not seeds:
            return []
        und = nx.Graph()
        for u, v, d in self.graph.g.edges(data=True):
            w = EDGE_WEIGHTS.get(d["relation"], 0.5)
            prev = und.get_edge_data(u, v, {}).get("weight", 0.0)
            und.add_edge(u, v, weight=max(prev, w))
        und.add_nodes_from(self.graph.g.nodes)
        pr = personalized_pagerank(und, seeds)
        ranked = [
            (n, s)
            for n, s in sorted(pr.items(), key=lambda kv: -kv[1])
            if self.graph.g.nodes[n]["kind"] in ("function", "method", "class")
        ]
        return ranked[:limit]

    # ------------------------------------------------------------------ rendering
    def context_block(self, terms: list[str], token_budget: int = 1800, limit: int = 12) -> str:
        ranked = self.rank(self.seeds(terms), limit=limit)
        if not ranked:
            return "<code_graph>\n(no graph seeds matched the issue)\n</code_graph>"
        lines = ["<code_graph>", "# Code ranked by graph relevance to the issue (personalised PageRank)"]
        used = approx_tokens("\n".join(lines))
        for i, (node, _score) in enumerate(ranked, start=1):
            entry = self.describe(node, index=i)
            cost = approx_tokens(entry)
            if used + cost > token_budget:
                break
            lines.append(entry)
            used += cost
        modules = sorted({self.graph.info(n).file for n, _ in ranked})
        imports = []
        for mod_file in modules:
            mod = next((m for m in self.graph.resolve(mod_file) if self.graph.g.nodes[m]["kind"] == "module"), None)
            if mod:
                deps = [
                    v.split(".")[-1] for _, v, d in self.graph.g.out_edges(mod, data=True) if d["relation"] == "imports"
                ]
                if deps:
                    imports.append(f"{mod.split('.')[-1]} → {', '.join(sorted(set(deps)))}")
        if imports:
            lines.append("# imports: " + " | ".join(imports))
        lines.append("</code_graph>")
        return "\n".join(lines)

    def describe(self, node: str, index: int | None = None) -> str:
        info = self.graph.info(node)
        head = f"{index}. " if index is not None else ""
        out = [f"{head}{info.kind} {node}  [{info.file}:{info.lineno}-{info.end_lineno}]"]
        if info.signature:
            out.append(f"   sig: {info.signature[:220]}")
        if info.doc:
            out.append(f"   doc: {info.doc}")
        rel = []
        callees = [c.split(".")[-1] for c in self.graph.callees(node)][:6]
        callers = [c.replace("taskflow.", "") for c in self.graph.callers(node)][:5]
        tests = [t.split("::")[-1] for t in self.graph.tests_for(node)][:4]
        if callers:
            rel.append("called by: " + ", ".join(callers))
        if callees:
            rel.append("calls: " + ", ".join(callees))
        if tests:
            rel.append("tests: " + ", ".join(tests))
        if rel:
            out.append("   " + " | ".join(rel))
        notes = self.graph.notes(about=node)
        for _, author, text in notes[-2:]:
            out.append(f"   memory[{author}]: {text[:200]}")
        return "\n".join(out)
