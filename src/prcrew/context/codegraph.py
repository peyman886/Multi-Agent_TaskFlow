"""Code knowledge graph of the workspace (Python `ast` + NetworkX) plus the team's memory notes.

Nodes:  module · class · function · method · test · fixture (.tfw) · note
Edges:  contains · imports · calls · inherits · tests (test → symbol) · parsed_by (fixture → parser)
        · about (note → symbol)
"""

from __future__ import annotations

import ast
import itertools
import re
from dataclasses import dataclass
from pathlib import Path

import networkx as nx

# attribute calls with these names are almost always dict/list/str methods, not repository code
GENERIC_CALLS = frozenset(
    {
        "get",
        "set",
        "items",
        "keys",
        "values",
        "append",
        "extend",
        "update",
        "pop",
        "copy",
        "format",
        "join",
        "split",
        "strip",
        "sort",
        "add",
        "remove",
        "clear",
        "read_text",
        "write_text",
        "exists",
        "lower",
        "upper",
        "replace",
        "startswith",
        "endswith",
    }
)

EDGE_WEIGHTS = {
    "contains": 1.0,
    "calls": 1.0,
    "inherits": 0.7,
    "tests": 0.6,
    "imports": 0.3,
    "parsed_by": 0.5,
    "about": 1.0,
}


@dataclass(frozen=True)
class NodeInfo:
    id: str
    kind: str
    name: str
    file: str
    lineno: int
    end_lineno: int
    signature: str
    doc: str


class CodeGraph:
    """Graph over the repository's Python code, tests, workflow fixtures and memory notes."""

    def __init__(self, graph: nx.MultiDiGraph, root: Path) -> None:
        self.g = graph
        self.root = root
        self._note_ids = itertools.count(1)

    # ================================================================== construction
    @classmethod
    def build(cls, root: Path, package_dir: str = "src", tests_dir: str = "tests") -> CodeGraph:
        g = nx.MultiDiGraph()
        builder = _Builder(g, root)
        for py in sorted((root / package_dir).rglob("*.py")):
            builder.add_module(py, package_root=root / package_dir)
        for py in sorted((root / tests_dir).glob("test_*.py")):
            builder.add_test_module(py)
        for tfw in sorted((root / "workflows").glob("*.tfw")) if (root / "workflows").exists() else []:
            builder.add_fixture(tfw)
        builder.resolve_calls()
        return cls(g, root)

    # ================================================================== lookup
    def info(self, node_id: str) -> NodeInfo:
        d = self.g.nodes[node_id]
        return NodeInfo(
            node_id,
            d["kind"],
            d.get("name", node_id),
            d.get("file", ""),
            d.get("lineno", 0),
            d.get("end_lineno", 0),
            d.get("signature", ""),
            d.get("doc", ""),
        )

    def resolve(self, ref: str) -> list[str]:
        """Map a user/LLM reference (path, dotted name, short name) to node ids, best first."""
        ref = ref.strip().strip("`()").replace("\\", "/")
        if not ref:
            return []
        if ref in self.g:
            return [ref]
        if ref.endswith(".py") or "/" in ref:
            return [
                n
                for n, d in self.g.nodes(data=True)
                if d["kind"] in ("module", "fixture") and d.get("file", "").endswith(ref.lstrip("./"))
            ]
        tail = ref.split("::")[-1]
        exact = [n for n in self.g if n.endswith("." + tail) or n == tail or n.endswith("::" + tail)]
        if exact:
            return sorted(exact, key=lambda n: (self.g.nodes[n]["kind"] == "test", len(n)))
        short = tail.split(".")[-1].lower()
        return sorted(
            (
                n
                for n, d in self.g.nodes(data=True)
                if d.get("name", "").lower() == short and d["kind"] not in ("note",)
            ),
            key=len,
        )

    def search(self, term: str, limit: int = 15) -> list[str]:
        term_l = term.lower()
        hits = [
            n
            for n, d in self.g.nodes(data=True)
            if d["kind"] != "note" and (term_l in n.lower() or term_l in d.get("doc", "").lower())
        ]
        return sorted(hits, key=lambda n: (term_l not in self.g.nodes[n].get("name", "").lower(), len(n)))[:limit]

    def _edges(self, node: str, relation: str, direction: str) -> list[str]:
        if direction == "out":
            items = ((v, d) for _, v, d in self.g.out_edges(node, data=True))
        else:
            items = ((u, d) for u, _, d in self.g.in_edges(node, data=True))
        return sorted({n for n, d in items if d["relation"] == relation})

    def callers(self, node: str) -> list[str]:
        return self._edges(node, "calls", "in")

    def callees(self, node: str) -> list[str]:
        return self._edges(node, "calls", "out")

    def tests_for(self, node: str, depth: int = 2) -> list[str]:
        """Tests that call `node`, its members, or a caller of it (up to `depth` call hops)."""
        frontier = {node, *self._edges(node, "contains", "out")}
        seen = set(frontier)
        found: set[str] = set()
        for _ in range(depth + 1):
            for n in frontier:
                found.update(self._edges(n, "tests", "in"))
            frontier = {c for n in frontier for c in self.callers(n)} - seen
            seen |= frontier
        return sorted(found)

    def members(self, node: str) -> list[str]:
        return self._edges(node, "contains", "out")

    def parent(self, node: str) -> str | None:
        parents = self._edges(node, "contains", "in")
        return parents[0] if parents else None

    def neighbors(self, node: str) -> dict[str, list[str]]:
        out: dict[str, list[str]] = {}
        for _, v, d in self.g.out_edges(node, data=True):
            out.setdefault(f"{d['relation']} →", []).append(v)
        for u, _, d in self.g.in_edges(node, data=True):
            out.setdefault(f"← {d['relation']}", []).append(u)
        return {k: sorted(set(v)) for k, v in sorted(out.items())}

    # ================================================================== team memory (Cartographer "write")
    def add_note(self, text: str, about: list[str], author: str) -> str:
        note_id = f"note:{next(self._note_ids)}"
        self.g.add_node(note_id, kind="note", name=note_id, doc=text, author=author, file="", lineno=0)
        for ref in about:
            for target in self.resolve(ref)[:2]:
                self.g.add_edge(note_id, target, relation="about")
        return note_id

    def notes(self, about: str | None = None) -> list[tuple[str, str, str]]:
        """(note id, author, text) — all notes, or those attached to `about` (and its members/parent)."""
        notes = [n for n, d in self.g.nodes(data=True) if d["kind"] == "note"]
        if about:
            scope = set(self.resolve(about)[:2])
            scope |= {m for s in list(scope) for m in self.members(s)}
            scope |= {p for s in list(scope) if (p := self.parent(s))}
            notes = [n for n in notes if any(v in scope for _, v in self.g.out_edges(n))]
        return [(n, self.g.nodes[n]["author"], self.g.nodes[n]["doc"]) for n in notes]

    # ================================================================== stats / export
    def stats(self) -> dict[str, int]:
        kinds: dict[str, int] = {}
        for _, d in self.g.nodes(data=True):
            kinds[d["kind"]] = kinds.get(d["kind"], 0) + 1
        rels: dict[str, int] = {}
        for _, _, d in self.g.edges(data=True):
            rels[d["relation"]] = rels.get(d["relation"], 0) + 1
        return {
            "nodes": self.g.number_of_nodes(),
            "edges": self.g.number_of_edges(),
            **{f"nodes.{k}": v for k, v in sorted(kinds.items())},
            **{f"edges.{k}": v for k, v in sorted(rels.items())},
        }

    def to_json(self) -> dict:
        nodes = [
            {"id": n, **{k: v for k, v in d.items() if k in ("kind", "name", "file", "lineno", "doc")}}
            for n, d in self.g.nodes(data=True)
        ]
        edges = [{"source": u, "target": v, "relation": d["relation"]} for u, v, d in self.g.edges(data=True)]
        return {"nodes": nodes, "edges": edges}


# ====================================================================== AST → graph
class _Builder:
    def __init__(self, g: nx.MultiDiGraph, root: Path) -> None:
        self.g = g
        self.root = root
        self.pending_calls: list[tuple[str, str, str | None, str]] = []  # caller, callee, class ctx, module
        self.pending_bases: list[tuple[str, str]] = []

    def _rel(self, path: Path) -> str:
        return path.relative_to(self.root).as_posix()

    def add_module(self, path: Path, package_root: Path) -> None:
        rel_mod = path.relative_to(package_root).with_suffix("")
        module = ".".join(rel_mod.parts)
        file = self._rel(path)
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=file)
        self.g.add_node(
            module,
            kind="module",
            name=module.split(".")[-1],
            file=file,
            lineno=1,
            end_lineno=len(tree.body) and getattr(tree.body[-1], "end_lineno", 1),
            signature="",
            doc=_first_doc_line(tree),
        )
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.ImportFrom)
                and node.module
                and node.module != module
                and node.module.split(".")[0] == module.split(".")[0]
            ):
                self.g.add_edge(module, node.module, relation="imports")
        for node in tree.body:
            if isinstance(node, ast.ClassDef):
                self._add_class(node, module, file)
            elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                self._add_function(node, module, file, parent=module, cls=None, kind="function")

    def _add_class(self, node: ast.ClassDef, module: str, file: str) -> None:
        cid = f"{module}.{node.name}"
        bases = ", ".join(ast.unparse(b) for b in node.bases)
        self.g.add_node(
            cid,
            kind="class",
            name=node.name,
            file=file,
            lineno=node.lineno,
            end_lineno=node.end_lineno or node.lineno,
            signature=f"class {node.name}({bases})",
            doc=_first_doc_line(node),
        )
        self.g.add_edge(module, cid, relation="contains")
        for base in node.bases:
            self.pending_bases.append((cid, ast.unparse(base).split(".")[-1]))
        for item in node.body:
            if isinstance(item, ast.FunctionDef | ast.AsyncFunctionDef):
                self._add_function(item, module, file, parent=cid, cls=cid, kind="method")
            elif isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name):
                # dataclass fields are useful context for the coder (e.g. TaskSpec.when)
                fields = self.g.nodes[cid].setdefault("fields", [])
                fields.append(ast.unparse(item).split("=")[0].strip())
        if self.g.nodes[cid].get("fields"):
            self.g.nodes[cid]["signature"] += "  fields: " + "; ".join(self.g.nodes[cid]["fields"])

    def _add_function(
        self,
        node: ast.FunctionDef | ast.AsyncFunctionDef,
        module: str,
        file: str,
        parent: str,
        cls: str | None,
        kind: str,
    ) -> None:
        fid = f"{parent}.{node.name}"
        sig = f"def {node.name}({ast.unparse(node.args)})"
        if node.returns is not None:
            sig += f" -> {ast.unparse(node.returns)}"
        self.g.add_node(
            fid,
            kind=kind,
            name=node.name,
            file=file,
            lineno=node.lineno,
            end_lineno=node.end_lineno or node.lineno,
            signature=sig,
            doc=_first_doc_line(node),
        )
        self.g.add_edge(parent, fid, relation="contains")
        for callee, is_self in _calls_in(node):
            self.pending_calls.append((fid, callee, cls if is_self else None, module))

    def add_test_module(self, path: Path) -> None:
        file = self._rel(path)
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=file)
        for node in tree.body:
            if isinstance(node, ast.FunctionDef) and node.name.startswith("test"):
                tid = f"{file}::{node.name}"
                self.g.add_node(
                    tid,
                    kind="test",
                    name=node.name,
                    file=file,
                    lineno=node.lineno,
                    end_lineno=node.end_lineno or node.lineno,
                    signature="",
                    doc=_first_doc_line(node),
                )
                for callee, _ in _calls_in(node):
                    self.pending_calls.append((tid, callee, None, "__tests__"))

    def add_fixture(self, path: Path) -> None:
        file = self._rel(path)
        fid = f"fixture:{file}"
        first = next((ln for ln in path.read_text(encoding="utf-8").splitlines() if ln.startswith("workflow:")), "")
        self.g.add_node(
            fid,
            kind="fixture",
            name=path.name,
            file=file,
            lineno=1,
            end_lineno=1,
            signature=first.strip(),
            doc="TaskFlow .tfw workflow fixture",
        )
        for parser_fn in ("taskflow.parser.parse_workflow_file", "taskflow.parser.parse_workflow"):
            if parser_fn in self.g:
                self.g.add_edge(fid, parser_fn, relation="parsed_by")

    def resolve_calls(self) -> None:
        by_name: dict[str, list[str]] = {}
        for n, d in self.g.nodes(data=True):
            if d["kind"] in ("function", "method", "class"):
                by_name.setdefault(d["name"], []).append(n)
        for child, base in self.pending_bases:
            for target in by_name.get(base, [])[:1]:
                self.g.add_edge(child, target, relation="inherits")
        for caller, callee, cls, module in self.pending_calls:
            if callee in GENERIC_CALLS and not cls:
                continue
            candidates = by_name.get(callee, [])
            if not candidates:
                continue
            if cls and f"{cls}.{callee}" in self.g:
                targets = [f"{cls}.{callee}"]
            else:
                same_module = [c for c in candidates if c.startswith(module + ".")]
                targets = same_module or (candidates if len(candidates) <= 3 else [])
            relation = "tests" if self.g.nodes[caller]["kind"] == "test" else "calls"
            for t in targets:
                if t != caller and not self.g.has_edge(caller, t):
                    self.g.add_edge(caller, t, relation=relation)


def _calls_in(node: ast.AST) -> list[tuple[str, bool]]:
    out = []
    for child in ast.walk(node):
        if isinstance(child, ast.Call):
            f = child.func
            if isinstance(f, ast.Name):
                out.append((f.id, False))
            elif isinstance(f, ast.Attribute):
                is_self = isinstance(f.value, ast.Name) and f.value.id == "self"
                if f.attr in GENERIC_CALLS and not is_self:
                    continue
                out.append((f.attr, is_self))
    return out


def _first_doc_line(node: ast.AST) -> str:
    doc = (
        ast.get_docstring(node)
        if isinstance(node, ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef)
        else None
    )
    return re.split(r"\n\s*\n", doc.strip())[0].replace("\n", " ")[:160] if doc else ""
