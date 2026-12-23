"""Draw the learning path's diagrams (web/content/figures/*.svg).

    uv run python scripts/docs_figures.py

Plain SVG from the standard library. The docs inline each file into the page (web/lib/docs.ts), so the text
uses the site's fonts; opened on its own a file still renders with system fonts. Two figures read the project
itself and cannot drift from it: `modules` parses the imports of src/prcrew, `results` reads the experiments'
summary.json files.
"""

from __future__ import annotations

import ast
import html
import itertools
import json
import re
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "web" / "content" / "figures"

# fill, stroke, ink: one colour family per architectural layer, used the same way in every figure
LAYER = {
    "orch": ("#e2f0f3", "#1b6c80", "#124c5a"),  # orchestration
    "agent": ("#eee8fa", "#6a4fb3", "#46308a"),  # agents
    "svc": ("#e6eef8", "#3b6fa8", "#21497a"),  # services and adapters
    "srv": ("#e5f3e6", "#3f8a45", "#265a2b"),  # the tool-server process
    "base": ("#faf0da", "#b07d1a", "#664604"),  # foundation: data, rules, settings
    "edge": ("#f3f4f5", "#8a9096", "#454a50"),  # around the core: CLI, evaluation, reports, web
    "ext": ("#ffffff", "#98a2a8", "#30373b"),  # outside the system
    "danger": ("#fff0ee", "#c4242a", "#8b1a1f"),
    "note": ("#fffdf5", "#d9c48a", "#5c4a12"),
}
# the dashboard's agent colours (web/app/globals.css), so a role looks the same everywhere
AGENT = {
    "triage": ("#e9eefc", "#2c4a9a", "#2c4a9a"),
    "localizer": ("#e3f3f1", "#1b6c66", "#1b6c66"),
    "test_writer": ("#f3eddc", "#7a5a10", "#7a5a10"),
    "coder": ("#fbe9e4", "#9a3b22", "#9a3b22"),
    "applier": ("#eef0f2", "#4a4f55", "#4a4f55"),
    "tester": ("#e6f4e6", "#2f6a2f", "#2f6a2f"),
    "reviewer": ("#f6e6f0", "#8a2f63", "#8a2f63"),
    "publisher": ("#e5eef8", "#285d8f", "#285d8f"),
    "human": ("#f5f0e1", "#6a5420", "#6a5420"),
    "orchestrator": ("#eceeee", "#3d4446", "#3d4446"),
    "solo": ("#e3f3f1", "#1b6c66", "#1b6c66"),
}
COLORS = {**LAYER, **AGENT}
INK = "#25292c"
MUTED = "#5d6366"
LINE = "#6b7378"
# results chart: two categorical slots, checked with the dataviz validator (light surface #fcfdfd)
TEAM_C, SOLO_C = "#00809a", "#b8790f"

STYLE = """
.dg{font-family:var(--font-plex,"IBM Plex Sans"),var(--font-vazir,Vazirmatn),"Segoe UI",Tahoma,sans-serif}
.dg .dg-fa{font-family:var(--font-vazir,Vazirmatn),Tahoma,"Segoe UI",sans-serif}
.dg .dg-mono{font-family:var(--font-plex-mono,"IBM Plex Mono"),Consolas,monospace}
.dg .dg-halo{paint-order:stroke;stroke:#fcfdfd;stroke-width:4px;stroke-linejoin:round}
"""


def is_fa(s: str) -> bool:
    return any("\u0600" <= ch <= "\u06ff" for ch in s)


_LTR_RUN = re.compile(
    r"[\w\-./()<>\[\]:*=+@`'\"]*[\w)\]>`'\"*/](?: [\w\-./()<>\[\]:*=+@`'\"]*[\w)\]>`'\"*/])*", re.ASCII
)


def isolate_ltr(s: str) -> str:
    """Wrap Latin runs of a Persian label in LRI…PDI, so `build()` or `--open-pr` keep their shape in RTL text."""
    return _LTR_RUN.sub(
        lambda m: f"\u2066{m.group(0)}\u2069" if any(c in m.group(0) for c in "()[]<>-/.:_=") else m.group(0), s
    )


def text_width(s: str, font: str, size: float) -> float:
    """Rough advance width; good enough to size chips and to keep labels inside boxes."""
    per = {"mono": 0.6, "sans": 0.56, "fa": 0.5}[font]
    return len(s) * size * per


@dataclass
class Box:
    x: float
    y: float
    w: float
    h: float

    @property
    def cx(self) -> float:
        return self.x + self.w / 2

    @property
    def cy(self) -> float:
        return self.y + self.h / 2

    @property
    def bottom(self) -> float:
        return self.y + self.h

    @property
    def right(self) -> float:
        return self.x + self.w


class Fig:
    def __init__(self, name: str, w: int, h: int, title: str, desc: str, extra_style: str = "") -> None:
        self.name, self.w, self.h = name, w, h
        self.title, self.desc = title, desc
        self.extra_style = extra_style
        self.defs: list[str] = []
        self.body: list[str] = []
        self._markers: dict[tuple[str, str], str] = {}

    # ------------------------------------------------------------------ primitives
    def marker(self, color: str, shape: str = "arrow") -> str:
        key = (color, shape)
        if key not in self._markers:
            mid = f"{self.name}-m{len(self._markers)}"
            if shape == "arrow":
                d, fill, extra, size, ref = "M0,0 L10,5 L0,10 z", color, "", 7, 9
            else:  # hollow triangle: inheritance, drawn at the parent
                d, fill, extra, size, ref = (
                    "M0,0 L10,5 L0,10 z",
                    "#ffffff",
                    f' stroke="{color}" stroke-width="1.2"',
                    12,
                    9.5,
                )
            self.defs.append(
                f'<marker id="{mid}" viewBox="-1 -1 12 12" refX="{ref}" refY="5" markerWidth="{size}" '
                f'markerHeight="{size}" orient="auto-start-reverse" markerUnits="userSpaceOnUse">'
                f'<path d="{d}" fill="{fill}"{extra}/></marker>'
            )
            self._markers[key] = mid
        return self._markers[key]

    def raw(self, s: str) -> None:
        self.body.append(s)

    def rect(
        self,
        x: float,
        y: float,
        w: float,
        h: float,
        kind: str = "ext",
        *,
        rx: float = 10,
        dash: str | None = None,
        sw: float = 1.3,
        fill: str | None = None,
        stroke: str | None = None,
    ) -> Box:
        f, s, _ = COLORS[kind]
        da = f' stroke-dasharray="{dash}"' if dash else ""
        self.raw(
            f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{rx}" '
            f'fill="{fill or f}" stroke="{stroke or s}" stroke-width="{sw}"{da}/>'
        )
        return Box(x, y, w, h)

    def text(
        self,
        x: float,
        y: float,
        s: str,
        *,
        size: float = 13,
        weight: int = 400,
        color: str = INK,
        font: str | None = None,
        align: str = "middle",
        halo: bool = False,
        rotate: float = 0,
    ) -> None:
        """align is visual: 'right' puts the text's right edge at x, 'left' its left edge."""
        font = font or ("fa" if is_fa(s) else "sans")
        rtl = font == "fa"
        anchor = {"middle": "middle", "left": "end" if rtl else "start", "right": "start" if rtl else "end"}[align]
        cls = " ".join(c for c in (f"dg-{font}" if font != "sans" else "", "dg-halo" if halo else "") if c)
        attrs = f' class="{cls}"' if cls else ""
        attrs += ' direction="rtl"' if rtl else ""
        attrs += f' transform="rotate({rotate} {x:.1f} {y:.1f})"' if rotate else ""
        w = f' font-weight="{weight}"' if weight != 400 else ""
        self.raw(
            f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}"{w} fill="{color}" text-anchor="{anchor}"{attrs}>'
            f"{html.escape(isolate_ltr(s) if rtl else s)}</text>"
        )

    def box(
        self,
        x: float,
        y: float,
        w: float,
        h: float,
        kind: str,
        lines: list[tuple],
        *,
        rx: float = 10,
        dash: str | None = None,
        sw: float = 1.3,
        gap: float = 18,
    ) -> Box:
        """A rounded box with centred lines. Each line: (text, size[, weight[, color[, font]]])."""
        b = self.rect(x, y, w, h, kind, rx=rx, dash=dash, sw=sw)
        ink = COLORS[kind][2]
        y0 = y + h / 2 - gap * (len(lines) - 1) / 2 + 4.5
        for i, line in enumerate(lines):
            s, size = line[0], line[1]
            weight = line[2] if len(line) > 2 else 400
            font = line[4] if len(line) > 4 else None
            color = line[3] if len(line) > 3 and line[3] else (ink if weight >= 600 else INK)
            self.text(x + w / 2, y0 + i * gap, s, size=size, weight=weight, color=color, font=font)
        return b

    def path(
        self,
        d: str,
        color: str = LINE,
        width: float = 1.4,
        dash: str | None = None,
        end: str | None = "arrow",
        start: str | None = None,
    ) -> None:
        me = f' marker-end="url(#{self.marker(color, end)})"' if end else ""
        ms = f' marker-start="url(#{self.marker(color, start)})"' if start else ""
        da = f' stroke-dasharray="{dash}"' if dash else ""
        self.raw(
            f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{width}" '
            f'stroke-linecap="round" stroke-linejoin="round"{da}{me}{ms}/>'
        )

    def arrow(self, p1: tuple[float, float], p2: tuple[float, float], **kw) -> None:
        self.path(f"M{p1[0]:.1f},{p1[1]:.1f} L{p2[0]:.1f},{p2[1]:.1f}", **kw)

    def elbow(self, pts: list[tuple[float, float]], r: float = 9, **kw) -> None:
        """Polyline with rounded corners."""
        d = f"M{pts[0][0]:.1f},{pts[0][1]:.1f}"
        for i in range(1, len(pts) - 1):
            (x0, y0), (x1, y1), (x2, y2) = pts[i - 1], pts[i], pts[i + 1]
            l1 = max(abs(x1 - x0), abs(y1 - y0)) or 1
            l2 = max(abs(x2 - x1), abs(y2 - y1)) or 1
            rr = min(r, l1 / 2, l2 / 2)
            a = (x1 - (x1 - x0) / l1 * rr, y1 - (y1 - y0) / l1 * rr)
            b = (x1 + (x2 - x1) / l2 * rr, y1 + (y2 - y1) / l2 * rr)
            d += f" L{a[0]:.1f},{a[1]:.1f} Q{x1:.1f},{y1:.1f} {b[0]:.1f},{b[1]:.1f}"
        d += f" L{pts[-1][0]:.1f},{pts[-1][1]:.1f}"
        self.path(d, **kw)

    def pill(self, x: float, y: float, s: str, kind: str, *, size: float = 11, h: float = 20) -> Box:
        """A small chip sized to its text (x is the left edge)."""
        font = "fa" if is_fa(s) else "mono"
        w = text_width(s, font, size) + 14
        f, st, ink = COLORS[kind]
        self.raw(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h}" rx="{h / 2}" fill="{f}" stroke="{st}"/>')
        self.text(x + w / 2, y + h / 2 + size * 0.36, s, size=size, color=ink, font=font)
        return Box(x, y, w, h)

    def class_box(self, x: float, y: float, w: float, name: str, kind: str, members: list[str], note: str = "") -> Box:
        """A UML-like class card: coloured title band, members in mono, an optional Persian note."""
        h = 30 + len(members) * 16 + (20 if note else 0) + 6
        fl, st, ink = COLORS[kind]
        self.raw(
            f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="8" fill="#ffffff" stroke="{st}" stroke-width="1.4"/>'
        )
        self.raw(
            f'<path d="M{x},{y + 8} a8,8 0 0 1 8,-8 h{w - 16} a8,8 0 0 1 8,8 v18 h-{w} z" fill="{fl}" '
            f'stroke="{st}" stroke-width="1.4"/>'
        )
        self.text(x + w / 2, y + 18, name, size=12.5, weight=600, font="mono", color=ink)
        for i, m in enumerate(members):
            self.text(x + 10, y + 42 + i * 16, m, size=10.8, font="mono", color=INK, align="left")
        if note:
            self.text(x + w - 10, y + h - 9, note, size=11, color=MUTED, align="right")
        return Box(x, y, w, h)

    def save(self) -> None:
        OUT.mkdir(parents=True, exist_ok=True)
        svg = (
            f'<svg xmlns="http://www.w3.org/2000/svg" class="dg dg-{self.name}" viewBox="0 0 {self.w} {self.h}" '
            f'role="img" aria-labelledby="{self.name}-title {self.name}-desc">'
            f'<title id="{self.name}-title">{html.escape(self.title)}</title>'
            f'<desc id="{self.name}-desc">{html.escape(self.desc)}</desc>'
            f"<style>{STYLE}{self.extra_style}</style>"
            f"<defs>{''.join(self.defs)}</defs>\n" + "\n".join(self.body) + "</svg>\n"
        )
        (OUT / f"{self.name}.svg").write_text(svg, encoding="utf-8", newline="\n")


# ============================================================================ 1. system context
def fig_context() -> None:
    f = Fig(
        "context",
        840,
        456,
        "PR Crew و دنیای بیرونش",
        "PR Crew در مرکز؛ issue، انسان، مدل‌های زبانی، GitHub، پوشهٔ اجرا، Phoenix، sandbox و داور بیرونی دور آن.",
    )
    red = COLORS["danger"][1]
    issue = f.box(
        14,
        16,
        216,
        104,
        "ext",
        [
            ("issue (شرح مسئله)", 15, 600, INK),
            ("issues/ISSUE-NN.md", 10.5, 400, MUTED, "mono"),
            ("دادهٔ غیرقابل‌اعتماد:", 11.5, 600, red),
            ("شاید prompt injection داشته باشد", 11.5, 400, COLORS["danger"][2]),
        ],
    )
    llm = f.box(
        286,
        16,
        268,
        104,
        "ext",
        [
            ("مدل‌های زبانی (LLM)", 15, 600, INK),
            ("محلی روی GPU لپ‌تاپ: Ollama · llama.cpp", 11.5),
            ("یا ابری از راه AvalAI", 11.5),
            ("DeepSeek · Haiku · GPT · Qwen", 10.5, 400, MUTED, "mono"),
        ],
    )
    gh = f.box(
        610,
        16,
        216,
        104,
        "ext",
        [
            ("GitHub", 15, 600, INK),
            ("branch و pull request واقعی", 11.5),
            ("فقط با تأیید انسان", 11.5),
            ("Action با برچسب crew-fix", 11.5),
        ],
    )
    human = f.box(
        14,
        178,
        216,
        112,
        "ext",
        [
            ("انسان", 15, 600, INK),
            ("پیش از push می‌پرسد:", 11.5),
            ("آیا PR باز شود؟ بله / نه", 11.5),
            ("(interrupt در LangGraph)", 11, 400, MUTED),
        ],
    )
    crew = f.rect(270, 160, 300, 146, "orch", rx=16, sw=2.2)
    ink = COLORS["orch"][2]
    f.text(crew.cx, 200, "PR Crew", size=24, weight=600, color=ink)
    f.text(crew.cx, 228, "تیم پنج‌عاملی روی LangGraph", size=13.5)
    f.text(crew.cx, 252, "ورودی: issue · خروجی: patch، تست و PR", size=12.5)
    f.text(crew.cx, 282, "src/prcrew/", size=11, font="mono", color=MUTED)
    runs = f.box(
        610,
        178,
        216,
        112,
        "ext",
        [
            ("runs/<id>/", 13, 600, INK, "mono"),
            ("هر اجرا یک پوشه", 11.5),
            ("trace.jsonl · result.json", 10.5, 400, MUTED, "mono"),
            ("changes.patch · pr.md", 10.5, 400, MUTED, "mono"),
        ],
    )
    phoenix = f.box(
        14,
        352,
        216,
        92,
        "ext",
        [
            ("Phoenix", 15, 600, INK),
            ("هر فراخوانی LLM و ابزار", 11.5),
            ("یک span (OpenTelemetry)", 11.5),
        ],
        gap=20,
    )
    sandbox = f.box(
        286,
        352,
        268,
        92,
        "danger",
        [
            ("Docker sandbox", 15, 600),
            ("تنها جایی که کد عامل‌ها اجرا می‌شود", 11.5),
            ("بدون شبکه · فقط‌خواندنی · سقف حافظه", 11.5),
        ],
        gap=20,
        dash="5 4",
    )
    oracle = f.box(
        610,
        352,
        216,
        92,
        "edge",
        [
            ("داور بیرونی (oracle)", 15, 600),
            ("بعد از اجرا: سطح L1 تا L4", 11.5),
            ("تست‌های مخفی فقط پیش اوست", 11.5),
        ],
        gap=20,
        dash="5 4",
    )
    # issue -> crew
    f.elbow([(issue.right, 68), (252, 68), (252, 176), (crew.x - 2, 176)], color=LINE)
    f.text(246, 146, "متن خام", size=11.5, color=MUTED, align="right")
    # crew <-> LLM
    f.arrow((392, crew.y - 2), (392, llm.bottom + 2), color=LINE)
    f.arrow((448, llm.bottom + 2), (448, crew.y - 2), color=LINE)
    f.text(385, 145, "پرامپت", size=11.5, color=MUTED, align="right")
    f.text(455, 145, "پاسخ", size=11.5, color=MUTED, align="left")
    # crew -> GitHub
    pub = COLORS["publisher"][1]
    f.elbow([(crew.right + 2, 176), (588, 176), (588, 68), (gh.x - 2, 68)], color=pub)
    f.text(594, 150, "push", size=11, font="mono", color=MUTED, align="left")
    # crew <-> human
    hc = COLORS["human"][1]
    f.arrow((crew.x - 2, 222), (human.right + 2, 222), color=hc)
    f.arrow((human.right + 2, 246), (crew.x - 2, 246), color=hc)
    # crew -> runs
    f.arrow((crew.right + 2, 234), (runs.x - 2, 234), color=LINE)
    # crew -> sandbox, crew -> Phoenix, oracle -> runs
    f.arrow((420, crew.bottom + 2), (420, sandbox.y - 2), color=red)
    f.text(428, 334, "run_tests", size=11, font="mono", color=MUTED, align="left")
    f.elbow(
        [(300, crew.bottom + 2), (300, 328), (phoenix.cx, 328), (phoenix.cx, phoenix.y - 2)], color=LINE, dash="4 3"
    )
    f.text(210, 321, "span‌ها", size=11.5, color=MUTED)
    f.arrow((oracle.cx, oracle.y - 2), (oracle.cx, runs.bottom + 2), color=COLORS["edge"][1], dash="4 3")
    f.text(oracle.cx + 8, 326, "نمره می‌دهد", size=11.5, color=MUTED, align="left")
    f.save()


# ============================================================================ 2. processes at run time
def fig_processes() -> None:
    f = Fig(
        "processes",
        840,
        540,
        "یک اجرا، چند فرایند",
        "فرایند crew با دو سرور MCP از راه stdio حرف می‌زند؛ تست‌ها در کانتینری بدون شبکه اجرا می‌شوند.",
    )
    f.rect(8, 8, 824, 524, "ext", rx=16, dash="6 5", sw=1.2)
    f.text(
        820,
        30,
        "یک کامپیوتر: لپ‌تاپ (Windows + Docker) یا runner در GitHub Actions",
        size=12,
        color=MUTED,
        align="right",
    )
    # the crew process
    crew = f.rect(24, 44, 330, 316, "orch", rx=14, sw=1.8)
    f.text(crew.right - 14, 68, "فرایند اصلی: crew run", size=14, weight=600, color=COLORS["orch"][2], align="right")
    f.text(crew.x + 14, 68, "python", size=11, font="mono", color=MUTED, align="left")
    chain = [
        ("cli.py", "فرمان را می‌خواند", "edge"),
        ("CrewRunner", "همه‌چیز را سیم‌کشی می‌کند", "orch"),
        ("TeamCrew · LangGraph", "گراف گره‌ها و یال‌ها", "orch"),
        ("5 agents (LLMAgent)", "هر نقش یک کلاس", "agent"),
        ("ToolHub", "اتصال به سرورهای MCP", "svc"),
    ]
    boxes = []
    for i, (name, fa, kind) in enumerate(chain):
        y = 84 + i * 54
        b = f.rect(40, y, 298, 40, kind, rx=9)
        f.text(b.x + 12, y + 25, name, size=12.5, font="mono", weight=600, color=COLORS[kind][2], align="left")
        f.text(b.right - 12, y + 25, fa, size=12, align="right")
        boxes.append(b)
    for a, b in itertools.pairwise(boxes):
        f.arrow((a.cx, a.bottom + 1), (b.cx, b.y - 1), color=LINE, width=1.2)
    hub = boxes[-1]
    # the two MCP servers and the workspace
    tt = f.rect(470, 44, 330, 140, "srv", rx=14, sw=1.6)
    f.text(
        tt.right - 14, 68, "taskflow-tools — سرور MCP ما", size=13.5, weight=600, color=COLORS["srv"][2], align="right"
    )
    f.text(tt.x + 14, 68, "child process", size=10.5, font="mono", color=MUTED, align="left")
    x, y = tt.x + 14, 82
    for tool in ("list_files", "read_file", "search_code", "graph_query", "graph_context", "remember", "run_tests"):
        w = text_width(tool, "mono", 11) + 14
        if x + w > tt.right - 12:
            x, y = tt.x + 14, y + 27
        f.pill(x, y, tool, "srv")
        x += w + 6
    f.text(tt.right - 14, 174, "گراف کد (CodeGraph) را در حافظه نگه می‌دارد", size=11.5, align="right")
    ws = f.box(
        470,
        208,
        330,
        58,
        "base",
        [
            ("runs/<id>/workspace/", 12.5, 600, None, "mono"),
            ("کپی یک‌بارمصرف target_repo با git خودش", 11.5),
        ],
        gap=20,
    )
    git = f.rect(470, 288, 330, 82, "ext", rx=14, sw=1.4)
    f.text(git.right - 14, 310, "mcp-server-git — سرور MCP آماده", size=13.5, weight=600, align="right")
    x = git.x + 14
    for tool in ("git_add", "git_diff_staged", "git_commit"):
        x += f.pill(x, 320, tool, "ext").w + 6
    f.text(git.right - 14, 360, "و ۴ ابزار دیگر · برای Reviewer و Publisher", size=11, color=MUTED, align="right")
    # ToolHub <-> servers (MCP = JSON-RPC over the child's stdin/stdout)
    green = COLORS["srv"][1]
    f.elbow([(hub.right + 1, 314), (378, 314), (378, 114), (tt.x - 1, 114)], color=green, start="arrow", width=1.6)
    f.arrow((hub.right + 1, 326), (git.x - 1, 326), color=LINE, start="arrow", width=1.6)
    f.text(424, 107, "MCP · stdio", size=10.5, weight=600, font="mono", color=COLORS["srv"][2])
    f.text(424, 319, "MCP · stdio", size=10.5, weight=600, font="mono", color=MUTED)
    f.arrow((560, tt.bottom + 1), (560, ws.y - 1), color=green)
    f.text(568, 201, "می‌خواند", size=10.5, color=MUTED, align="left")
    f.arrow((720, git.y - 1), (720, ws.bottom + 1), color=LINE)
    f.text(728, 281, "commit", size=10.5, font="mono", color=MUTED, align="left")
    # bottom row
    llm = f.box(
        24,
        404,
        258,
        112,
        "ext",
        [
            ("Ollama / llama.cpp", 13, 600, INK, "mono"),
            ("مدل محلی روی GPU", 12),
            ("یا API ابری (AvalAI) از راه اینترنت", 11.5, 400, MUTED),
            ("OpenAI-compatible HTTP", 10.5, 400, MUTED, "mono"),
        ],
        gap=21,
    )
    ph = f.box(
        298,
        404,
        258,
        112,
        "ext",
        [
            ("Phoenix", 14, 600, INK),
            ("هر فراخوانی LLM یک span", 12),
            ("localhost:6006", 10.5, 400, MUTED, "mono"),
        ],
        gap=22,
    )
    sb = f.rect(572, 404, 228, 112, "danger", rx=14, dash="5 4", sw=1.5)
    f.text(
        sb.right - 12,
        428,
        "pr-crew-sandbox",
        size=13,
        weight=600,
        font="mono",
        color=COLORS["danger"][2],
        align="right",
    )
    f.text(sb.right - 12, 447, "کانتینر تازه برای هر اجرای pytest", size=11.5, align="right")
    x = sb.x + 12
    for chip in ("--network=none", "--read-only"):
        x += f.pill(x, 458, chip, "danger", size=10.5).w + 6
    x = sb.x + 12
    for chip in ("512 MB", "cap-drop ALL"):
        x += f.pill(x, 485, chip, "danger", size=10.5).w + 6
    f.arrow((153, crew.bottom + 1), (153, llm.y - 1), color=LINE)
    f.text(161, 386, "HTTP", size=10.5, font="mono", color=MUTED, align="left")
    f.elbow([(320, crew.bottom + 1), (320, 382), (ph.cx, 382), (ph.cx, ph.y - 1)], color=LINE, dash="4 3")
    f.text(373, 376, "OTLP", size=10.5, font="mono", color=MUTED)
    red = COLORS["danger"][1]
    f.elbow([(tt.right + 1, 150), (814, 150), (814, 386), (700, 386), (700, sb.y - 1)], color=red, dash="5 4")
    f.text(827, 270, "docker run (run_tests)", size=10.5, font="mono", color=COLORS["danger"][2], rotate=-90)
    f.save()


# ============================================================================ 3. layers
def fig_layers() -> None:
    f = Fig(
        "layers",
        840,
        640,
        "لایه‌های معماری PR Crew",
        "چهار لایهٔ هسته (هماهنگی، عامل‌ها، سرویس‌ها، پایه) و سرور ابزار در فرایندی جدا؛ وابستگی فقط رو به پایین.",
    )
    top = f.rect(14, 14, 812, 70, "edge", rx=12, dash="5 4")
    f.text(
        top.right - 14,
        38,
        "کنار کار — ورودی، ارزیابی، گزارش و وب (از هسته استفاده می‌کنند)",
        size=12.5,
        weight=600,
        color=COLORS["edge"][2],
        align="right",
    )
    x = top.x + 14
    for chip in (
        "cli.py",
        "evaluation/ (Oracle, ExperimentRunner, report)",
        "webdata.py",
        "artefacts.py",
        "web/ (Next.js)",
    ):
        x += f.pill(x, 50, chip, "edge").w + 8
    f.arrow((300, 86), (300, 110), color=COLORS["edge"][1], width=1.6)
    f.rect(14, 104, 594, 520, "ext", rx=14, sw=1.2, fill="#fdfefe")
    f.text(596, 128, "هستهٔ اصلی — فرایند crew", size=13, weight=600, align="right")
    f.text(28, 128, "پیکان = import؛ همیشه رو به پایین", size=11, color=MUTED, align="left")
    bands = [
        (
            "orch",
            "۱. هماهنگی — چه کسی، کی، به چه ترتیب",
            "orchestration/",
            [
                ("runner.py", "CrewRunner"),
                ("team.py", "TeamCrew"),
                ("solo.py", "SoloCrew"),
                ("state.py", "CrewState"),
                ("config.py", "CrewConfig"),
            ],
        ),
        (
            "agent",
            "۲. عامل‌ها — هر نقش یک کلاس با پرامپت خودش",
            "agents/",
            [
                ("base.py", "LLMAgent"),
                ("team.py", "Triage … Reviewer"),
                ("solo.py", "SoloAgent"),
                ("prompts/*.md", "متن پرامپت‌ها"),
            ],
        ),
        (
            "svc",
            "۳. سرویس‌ها — اتصال به LLM، git، فایل و ابزار",
            "",
            [
                ("llm.py", "ChatOpenAI"),
                ("publishing.py", "Publisher"),
                ("workspace.py", "Workspace"),
                ("editing.py", "PatchApplier"),
                ("tools.py", "ToolHub"),
            ],
        ),
        (
            "base",
            "۴. پایه — داده، قانون، تنظیمات، ثبت رویداد؛ بدون import داخلی",
            "",
            [
                ("domain.py", "IssueSpec, Review"),
                ("guardrails.py", "Budget, PathPolicy"),
                ("settings.py", "Settings"),
                ("tracing.py", "RunRecorder"),
            ],
        ),
    ]
    band_boxes, tools_chip = [], None
    for i, (kind, label, pkg, chips) in enumerate(bands):
        y = 140 + i * 120
        b = f.rect(30, y, 562, 108, kind, rx=12, sw=1.5)
        f.text(b.right - 14, y + 26, label, size=13, weight=600, color=COLORS[kind][2], align="right")
        if pkg:
            f.text(b.x + 14, y + 26, pkg, size=11.5, font="mono", color=COLORS[kind][2], align="left")
        n = len(chips)
        cw = (b.w - 28 - (n - 1) * 8) / n
        for j, (file, cls) in enumerate(chips):
            cx = b.x + 14 + j * (cw + 8)
            f.rect(cx, y + 42, cw, 52, "ext", rx=8, sw=1, stroke=COLORS[kind][1])
            f.text(cx + cw / 2, y + 63, file, size=11.5, weight=600, font="mono", color=COLORS[kind][2])
            f.text(cx + cw / 2, y + 82, cls, size=10.5, font="fa" if is_fa(cls) else "mono", color=MUTED)
            if file == "tools.py":
                tools_chip = Box(cx, y + 42, cw, 52)
        band_boxes.append(b)
    for a, b in itertools.pairwise(band_boxes):
        for dx in (-120, 120):
            f.arrow((a.cx + dx, a.bottom + 1), (b.cx + dx, b.y - 1), color=INK, width=1.4)
    # the tool server, across the process boundary
    f.path("M622,300 L622,626", color=COLORS["srv"][1], width=1.6, dash="2 5", end=None)
    f.text(731, 318, "مرز فرایند", size=12, weight=600, color=COLORS["srv"][2])
    srv = f.rect(636, 330, 190, 294, "srv", rx=14, sw=1.6)
    f.text(srv.cx, 354, "سرور ابزار", size=13.5, weight=600, color=COLORS["srv"][2])
    f.text(srv.cx, 372, "فرایند جدا · mcp_server/", size=11)
    for i, (file, cls) in enumerate(
        (("server.py", "TaskflowTools"), ("context/", "CodeGraph, Retriever"), ("sandbox.py", "DockerSandbox"))
    ):
        yy = 388 + i * 64
        f.rect(648, yy, 166, 54, "ext", rx=8, sw=1, stroke=COLORS["srv"][1])
        f.text(731, yy + 22, file, size=11.5, weight=600, font="mono", color=COLORS["srv"][2])
        f.text(731, yy + 41, cls, size=10.5, font="mono", color=MUTED)
    f.text(srv.cx, 594, "crew فقط با پروتکل MCP صدایش", size=11)
    f.text(srv.cx, 610, "می‌زند، نه با import", size=11)
    assert tools_chip is not None
    f.arrow((tools_chip.right, tools_chip.cy), (srv.x - 1, tools_chip.cy), color=COLORS["srv"][1], width=1.8)
    f.text(614, tools_chip.cy - 7, "MCP", size=10.5, weight=600, font="mono", color=COLORS["srv"][2], halo=True)
    f.text(614, tools_chip.cy + 15, "stdio", size=10, font="mono", color=MUTED, halo=True)
    f.arrow((srv.x - 1, 572), (594, 572), color=COLORS["base"][1], width=1.3, dash="4 3")
    f.text(614, 566, "import", size=10, font="mono", color=MUTED, halo=True)
    f.save()


# ============================================================================ 4. module dependencies (from the code)
MODULE_NOTES = {
    "orchestration.runner": "یک اجرا را از صفر سیم‌کشی و اجرا می‌کند",
    "orchestration.team": "گراف LangGraph تیم: گره‌ها، یال‌ها، حلقهٔ خوداصلاحی",
    "orchestration.solo": "گراف تک‌عاملی: solo ← final_check ← publish",
    "orchestration.config": "CrewConfig: هر crew یک مدخل YAML",
    "orchestration.state": "CrewState: تختهٔ مشترک گراف",
    "agents.team": "پنج عامل تیم",
    "agents.solo": "عامل تکی با همهٔ ابزارها",
    "agents.base": "LLMAgent: chat، structured، tool_loop",
    "publishing": "branch، commit و PR",
    "mcp_server.server": "سرور MCP ما: هفت ابزار",
    "llm": "پروفایل مدل‌ها و ساخت ChatOpenAI",
    "tools": "ToolHub: اتصال MCP و allowlist نقش‌ها",
    "workspace": "کپی یک‌بارمصرف مخزن با git",
    "editing": "SEARCH/REPLACE: خواندن و اعمال اتمی",
    "sandbox": "اجرای pytest در Docker بدون شبکه",
    "context.retrieval": "PageRank شخصی‌سازی‌شده ← بلوک code_graph",
    "context.codegraph": "گراف کد با ast و NetworkX",
    "settings": "تنظیمات از .env",
    "tracing": "RunRecorder و Phoenix",
    "guardrails": "بودجه، PathPolicy، فیلتر injection",
    "domain": "مدل‌های Pydantic که عامل‌ها رد و بدل می‌کنند",
}
SIDE_MODULES = {"cli", "artefacts", "webdata", "evaluation.experiment", "evaluation.oracle", "evaluation.report"}


def core_imports() -> dict[str, set[str]]:
    src = ROOT / "src" / "prcrew"
    graph: dict[str, set[str]] = {}
    for py in sorted(src.rglob("*.py")):
        if py.name in ("__init__.py", "__main__.py"):
            continue
        mod = ".".join(py.relative_to(src).with_suffix("").parts)
        if mod in SIDE_MODULES:
            continue
        deps = set()
        for node in ast.walk(ast.parse(py.read_text(encoding="utf-8"))):
            if isinstance(node, ast.ImportFrom) and node.module and node.module.startswith("prcrew."):
                dep = node.module.removeprefix("prcrew.")
                if dep not in SIDE_MODULES:
                    deps.add(dep)
        graph[mod] = deps
    return graph


def reachable(graph: dict[str, set[str]], start: str) -> set[str]:
    seen, stack = set(), [start]
    while stack:
        for nxt in graph.get(stack.pop(), ()):
            if nxt not in seen:
                seen.add(nxt)
                stack.append(nxt)
    return seen


def fig_modules() -> None:
    graph = core_imports()
    rows = [
        (34, [("orchestration.runner", 300)]),
        (110, [("orchestration.team", 210), ("orchestration.solo", 400)]),
        (186, [("agents.team", 210), ("agents.solo", 400)]),
        (262, [("agents.base", 170), ("publishing", 420), ("mcp_server.server", 735)]),
        (
            352,
            [
                ("orchestration.config", 52),
                ("llm", 152),
                ("tools", 252),
                ("workspace", 352),
                ("editing", 452),
                ("orchestration.state", 552),
                ("sandbox", 680),
                ("context.retrieval", 788),
            ],
        ),
        (452, [("settings", 110), ("tracing", 250), ("guardrails", 390), ("domain", 530), ("context.codegraph", 735)]),
    ]
    pos = {m: (x, y) for y, mods in rows for m, x in mods}
    if set(graph) != set(pos):
        raise SystemExit(
            f"modules figure out of date: add {sorted(set(graph) - set(pos))}, drop {sorted(set(pos) - set(graph))}"
        )
    kind = {"orchestration": "orch", "agents": "agent", "mcp_server": "srv", "context": "srv"}
    kind_of = {m: kind.get(m.split(".")[0], "svc") for m in pos}
    kind_of.update({"sandbox": "srv", "domain": "base", "guardrails": "base", "settings": "base", "tracing": "base"})
    label = {
        m: m.replace("orchestration.", "orch/").replace("agents.", "agents/").replace("context.", "ctx/") for m in pos
    }
    label["mcp_server.server"] = "mcp_server"
    # an import is "direct-only" when the target is also reachable through another import (transitive reduction)
    essential = {
        (a, b) for a, deps in graph.items() for b in deps if not any(b in reachable(graph, c) for c in deps - {b})
    }
    f = Fig(
        "modules",
        840,
        580,
        "وابستگی ماژول‌های هسته",
        "هر پیکان یعنی ماژول بالایی ماژول پایینی را import می‌کند. گراف "
        "دور ندارد. روی هر ماژول بروید تا همهٔ import‌هایش را ببینید.",
    )
    out_m, in_m, dim_m = f.marker("#1b6c80"), f.marker("#b07d1a"), f.marker("#8d969b")
    f.extra_style = (
        ".dg-modules .e{fill:none;stroke:#8d969b;stroke-width:1.2;opacity:.55;marker-end:url(#" + dim_m + ")}"
        ".dg-modules .ein{fill:none;stroke:#b07d1a;stroke-width:1.8;opacity:0;marker-end:url(#" + in_m + ")}"
        ".dg-modules:hover .e{opacity:.12}"
        ".dg-modules .e.x{opacity:0}"
        ".dg-modules .mod:hover .e{opacity:1;stroke:#1b6c80;stroke-width:1.8;marker-end:url(#" + out_m + ")}"
        ".dg-modules .mod:hover .ein{opacity:.95}"
        ".dg-modules .mod:hover rect{stroke-width:2.6}"
        ".dg-modules .mod{cursor:default}"
    )
    bw, bh = 92, 28
    f.path("M612,240 L612,476", color=COLORS["srv"][1], width=1.2, dash="2 5", end=None)
    f.text(735, 232, "فرایند سرور ابزار", size=11.5, weight=600, color=COLORS["srv"][2])
    f.text(420, 494, "ردیف پایین هیچ import داخلی ندارد", size=11.5, color=COLORS["base"][2])

    def curve(a: str, b: str) -> str:
        (x1, y1), (x2, y2) = pos[a], pos[b]
        y1, y2 = y1 + bh / 2, y2 - bh / 2 - 2
        dy = (y2 - y1) * 0.5
        return f"M{x1:.1f},{y1:.1f} C{x1:.1f},{y1 + dy:.1f} {x2:.1f},{y2 - dy:.1f} {x2:.1f},{y2:.1f}"

    for m, (x, y) in sorted(pos.items(), key=lambda kv: kv[1][1]):
        fl, st, ink = COLORS[kind_of[m]]
        parts = [f'<g class="mod"><title>{html.escape(m)} — {html.escape(MODULE_NOTES[m])}</title>']
        for dep in sorted(graph[m]):
            cls = "e" if (m, dep) in essential else "e x"
            parts.append(f'<path class="{cls}" d="{curve(m, dep)}"/>')
        for src in sorted(s for s, deps in graph.items() if m in deps):
            parts.append(f'<path class="ein" d="{curve(src, m)}"/>')
        parts.append(
            f'<rect x="{x - bw / 2:.1f}" y="{y - bh / 2:.1f}" width="{bw}" height="{bh}" rx="7" fill="{fl}" '
            f'stroke="{st}" stroke-width="1.3"/>'
            f'<text x="{x:.1f}" y="{y + 4:.1f}" font-size="11" font-weight="600" fill="{ink}" text-anchor="middle" '
            f'class="dg-mono">{html.escape(label[m])}</text></g>'
        )
        f.raw("".join(parts))
    ly = 548
    f.text(826, ly, "روی هر ماژول بروید:", size=11.5, align="right")
    f.path(f"M700,{ly - 4} L724,{ly - 4}", color="#1b6c80", width=2)
    f.text(694, ly, "همهٔ import‌هایش", size=11.5, align="right")
    f.path(f"M556,{ly - 4} L580,{ly - 4}", color="#b07d1a", width=2)
    f.text(550, ly, "چه کسی آن را import می‌کند", size=11.5, align="right")
    f.text(14, ly, "orch = orchestration · ctx = context", size=10.5, font="mono", color=MUTED, align="left")
    f.text(14, ly + 20, "خطوط خاکستری: فقط وابستگی‌هایی که از راه دیگری نمی‌آیند", size=10.5, color=MUTED, align="left")
    f.save()


# ============================================================================ 5. objects of one run (composition)
def fig_objects() -> None:
    f = Fig(
        "objects",
        840,
        592,
        "اشیای یک اجرا و این‌که چه کسی چه چیزی را دارد",
        "CrewRunner برای هر اجرا اشیای سرویس را می‌سازد؛ AgentRuntime همان سرویس‌ها را به همهٔ عامل‌ها می‌دهد.",
    )
    teal, purple = COLORS["orch"][1], COLORS["agent"][1]
    runner = f.class_box(
        300,
        12,
        240,
        "CrewRunner",
        "orch",
        ["profiles: ProfileCatalog", "crews: CrewCatalog", "ledger: CostLedger"],
        "یک بار ساخته می‌شود",
    )
    f.text(24, 130, "در هر اجرا، متد run این‌ها را می‌سازد:", size=12, weight=600, color=COLORS["orch"][2], align="left")
    services = [
        ("Workspace", "svc", ["root: Path", "git(), read()"], "کپی مخزن"),
        ("RunRecorder", "svc", ["event(), node()", "llm_call() …"], "trace.jsonl"),
        ("Budget", "base", ["max_tokens, max_usd", "ensure_available()"], "سقف هزینه"),
        ("ToolHub", "svc", ["specs: 2 servers", "tools_for(), call()"], "اتصال MCP"),
        ("Publisher", "svc", ["hub, ws, rec", "commit_branch()"], "انتشار"),
    ]
    sb: dict[str, Box] = {}
    for i, (name, kind, members, note) in enumerate(services):
        sb[name] = f.class_box(14 + i * 165, 148, 152, name, kind, members, note)
    for b in sb.values():
        f.elbow([(runner.cx, runner.bottom), (runner.cx, 138), (b.cx, 138), (b.cx, b.y - 1)], color=teal, width=1.2)
    rt = f.class_box(
        120,
        300,
        230,
        "AgentRuntime",
        "agent",
        ["recorder: RunRecorder", "budget: Budget", "hub: ToolHub", "run_id: str"],
        "جعبه‌ابزار مشترک همهٔ عامل‌ها",
    )
    for name, tx in (("RunRecorder", rt.cx - 40), ("Budget", rt.cx), ("ToolHub", rt.cx + 40)):
        b = sb[name]
        f.elbow([(b.cx, b.bottom + 1), (b.cx, 284), (tx, 284), (tx, rt.y - 1)], color=purple, width=1.2, dash="4 3")
    crew = f.class_box(
        470,
        300,
        250,
        "TeamCrew",
        "orch",
        [
            "cfg: CrewConfig",
            "a: TeamAgents",
            "rt: AgentRuntime",
            "ws: Workspace",
            "applier: PatchApplier",
            "publisher: Publisher",
        ],
        "build() ← گراف LangGraph",
    )
    f.elbow(
        [(runner.right, 40), (800, 40), (800, 288), (crew.cx + 60, 288), (crew.cx + 60, crew.y - 1)],
        color=teal,
        width=1.2,
    )
    f.arrow((rt.right + 1, rt.y + 74), (crew.x - 1, rt.y + 74), color=purple, width=1.2, dash="4 3")
    # the five agents
    f.raw(
        f'<rect x="10" y="476" width="820" height="106" rx="12" fill="none" stroke="{purple}" stroke-dasharray="5 4"/>'
    )
    f.text(
        820,
        494,
        "TeamAgents: پنج عامل؛ هر کدام مدل و پروفایل خودش را دارد و همان rt مشترک را",
        size=11.5,
        color=COLORS["agent"][2],
        align="right",
    )
    for i, (n, k) in enumerate(
        (
            ("TriageAgent", "triage"),
            ("LocalizerAgent", "localizer"),
            ("TestWriterAgent", "test_writer"),
            ("CoderAgent", "coder"),
            ("ReviewerAgent", "reviewer"),
        )
    ):
        f.class_box(20 + i * 162, 504, 150, n, k, ["llm: ChatOpenAI", "profile: LLMProfile"])
    f.arrow((crew.cx, crew.bottom + 1), (crew.cx, 474), color=teal, width=1.2)
    f.text(crew.cx + 8, 468, "a", size=11, font="mono", color=COLORS["orch"][2], align="left")
    f.arrow((rt.cx, rt.bottom + 1), (rt.cx, 474), color=purple, width=1.2, dash="4 3")
    f.text(rt.cx + 8, 456, "rt", size=11, font="mono", color=COLORS["agent"][2], align="left")
    # legend
    f.path("M14,26 L44,26", color=teal, width=1.2)
    f.text(50, 30, "می‌سازد و نگه می‌دارد", size=11, align="left")
    f.path("M14,50 L44,50", color=purple, width=1.2, dash="4 3")
    f.text(50, 54, "همان شیء را به دیگری هم می‌دهد", size=11, align="left")
    f.save()


# ============================================================================ 6. agent family (inheritance)
def fig_agents() -> None:
    f = Fig(
        "agents",
        840,
        490,
        "خانوادهٔ عامل‌ها",
        "LLMAgent کارهای مشترک را دارد؛ هر عامل فرزند فقط نقش و متد run خودش را تعریف می‌کند.",
    )
    method_kind = {"chat": "ext", "structured": "svc", "tool_loop": "srv"}
    purple = COLORS["agent"][1]
    f.raw(
        f'<rect x="200" y="12" width="440" height="196" rx="12" fill="#ffffff" stroke="{purple}" stroke-width="1.8"/>'
    )
    f.raw(
        f'<path d="M200,24 a12,12 0 0 1 12,-12 h416 a12,12 0 0 1 12,12 v20 h-440 z" fill="{COLORS["agent"][0]}" '
        f'stroke="{purple}" stroke-width="1.8"/>'
    )
    f.text(420, 37, "LLMAgent   (agents/base.py)", size=14, weight=600, font="mono", color=COLORS["agent"][2])
    f.text(214, 64, "llm · profile · rt · role", size=11.5, font="mono", color=MUTED, align="left")
    f.text(626, 64, "داده‌های هر عامل", size=11.5, color=MUTED, align="right")
    methods = [
        ("chat()", "chat", "یک پیام می‌فرستد و پاسخ متنی می‌گیرد"),
        ("structured(Schema)", "structured", "پاسخ JSON معتبر طبق یک مدل Pydantic"),
        ("tool_loop(tools)", "tool_loop", "حلقهٔ فکر ← ابزار ← نتیجه، تا N قدم"),
        ("_charge()  _compact()", "", "شمارش هزینه، خلاصه کردن نتیجه‌های قدیمی"),
    ]
    for i, (sig, k, fa) in enumerate(methods):
        yy = 82 + i * 30
        if k:
            fl, st, ink = COLORS[method_kind[k]]
            f.raw(f'<rect x="212" y="{yy}" width="166" height="22" rx="6" fill="{fl}" stroke="{st}"/>')
            f.text(295, yy + 15.5, sig, size=11.5, weight=600, font="mono", color=ink)
        else:
            f.text(295, yy + 15.5, sig, size=11.5, font="mono", color=MUTED)
        f.text(626, yy + 15.5, fa, size=12, align="right")
    kids = [
        ("TriageAgent", "triage", "issue_text", "IssueSpec", ["structured"]),
        ("LocalizerAgent", "localizer", "spec, graph", "Localization", ["tool_loop", "structured"]),
        ("TestWriterAgent", "test_writer", "spec, sources", "test code", ["chat"]),
        ("CoderAgent", "coder", "spec, sources…", "list[FileEdit]", ["chat"]),
        ("ReviewerAgent", "reviewer", "spec, diff", "Review", ["structured"]),
        ("SoloAgent", "solo", "issue_text", "SoloResult", ["tool_loop"]),
    ]
    kw, gap, ky, kh = 128, 6, 290, 186
    bar_y = ky - 30
    left, right = 14 + kw / 2, 14 + 5 * (kw + gap) + kw / 2
    f.path(f"M{left},{bar_y} L{right},{bar_y}", color=purple, width=1.4, end=None)
    f.path(f"M420,{bar_y} L420,210", color=purple, width=1.4, end="triangle")
    for i, (name, k, inp, out, uses) in enumerate(kids):
        x = 14 + i * (kw + gap)
        fl, st, ink = COLORS[k]
        f.path(f"M{x + kw / 2},{bar_y} L{x + kw / 2},{ky}", color=purple, width=1.4, end=None)
        f.raw(
            f'<rect x="{x}" y="{ky}" width="{kw}" height="{kh}" rx="10" '
            f'fill="#ffffff" stroke="{st}" stroke-width="1.5"/>'
        )
        f.raw(
            f'<path d="M{x},{ky + 10} a10,10 0 0 1 10,-10 h{kw - 20} a10,10 0 0 1 10,10 v18 h-{kw} z" '
            f'fill="{fl}" stroke="{st}" stroke-width="1.5"/>'
        )
        f.text(x + kw / 2, ky + 19, name, size=11.2, weight=600, font="mono", color=ink)
        f.text(x + kw / 2, ky + 46, f'role="{k}"', size=10.5, font="mono", color=MUTED)
        f.text(x + kw / 2, ky + 70, "run(...)", size=11, weight=600, font="mono")
        f.text(x + kw / 2, ky + 86, inp, size=10, font="mono", color=MUTED)
        f.text(x + kw / 2, ky + 101, "↓", size=12, color=MUTED)
        f.text(x + kw / 2, ky + 117, out, size=10.8, weight=600, font="mono", color=ink)
        for j, u in enumerate(uses):
            fl2, st2, ink2 = COLORS[method_kind[u]]
            w = text_width(u, "mono", 10) + 14
            yy = ky + 132 + j * 24
            f.raw(
                f'<rect x="{x + kw / 2 - w / 2:.1f}" y="{yy}" width="{w:.1f}" '
                f'height="19" rx="9.5" fill="{fl2}" stroke="{st2}"/>'
            )
            f.text(x + kw / 2, yy + 13.5, u, size=10, font="mono", color=ink2)
    f.text(
        826,
        244,
        "همه از LLMAgent ارث می‌برند («هر کدام یک نوع LLMAgent است»)",
        size=12,
        color=COLORS["agent"][2],
        align="right",
    )
    f.text(14, 244, "برچسب پایین هر کارت = متد پدر که آن عامل صدا می‌زند", size=11.5, color=MUTED, align="left")
    f.save()


# ============================================================================ 7. the team graph and its state
def fig_graph() -> None:
    f = Fig(
        "graph",
        840,
        716,
        "گراف تیم در LangGraph",
        "گره‌ها از بالا به پایین اجرا می‌شوند؛ شکست در apply، test یا "
        "review به code برمی‌گردد؛ هر گره بخشی از CrewState را می‌نویسد.",
    )
    nodes = [
        ("triage", "triage", "LLM، بدون ابزار", "spec"),
        ("localize", "localizer", "LLM + ابزار خواندن", "localization, graph_block"),
        ("write_test", "test_writer", "LLM، تست را sandbox اجرا می‌کند", "regression_test"),
        ("code", "coder", "LLM", "pending_edits, attempts (+1)"),
        ("apply", "applier", "کد قطعی", "attempts, feedback"),
        ("test", "tester", "کد قطعی، در Docker", "last_tests, feedback"),
        ("review", "reviewer", "قانون، بعد LLM", "review, feedback"),
        ("publish", "publisher", "کد قطعی، git MCP", "branch"),
        ("approve", "human", "انسان (interrupt)", "approved"),
        ("github_pr", "publisher", "کد قطعی، gh", "pr_url"),
        ("finalize", "orchestrator", "کد قطعی", "status"),
    ]
    x0, w, h, step, y0 = 320, 210, 42, 56, 58
    f.text(x0 + w / 2, 30, "START", size=11, weight=600, font="mono", color=MUTED)
    f.arrow((x0 + w / 2, 36), (x0 + w / 2, y0 - 2), color=LINE)
    f.text(826, 30, "روی تختهٔ CrewState می‌نویسد", size=12.5, weight=600, align="right")
    ys = {}
    for i, (name, k, kind, writes) in enumerate(nodes):
        y = y0 + i * step
        fl, st, ink = COLORS[k]
        dash = ' stroke-dasharray="5 4"' if name in ("write_test", "approve", "github_pr") else ""
        f.raw(
            f'<rect x="{x0}" y="{y}" width="{w}" height="{h}" rx="12" '
            f'fill="{fl}" stroke="{st}" stroke-width="1.6"{dash}/>'
        )
        f.text(x0 + w / 2, y + 18, name, size=13, weight=600, font="mono", color=ink)
        f.text(x0 + w / 2, y + 34, kind, size=10.5, color=MUTED)
        f.path(f"M{x0 + w + 4},{y + h / 2} L{x0 + w + 30},{y + h / 2}", color="#c3c8cb", width=1, dash="2 3", end=None)
        f.text(x0 + w + 36, y + h / 2 + 4, writes, size=11.5, font="mono", align="left")
        ys[name] = y + h / 2
        if i:
            f.arrow((x0 + w / 2, y - step + h + 1), (x0 + w / 2, y - 1), color=LINE)
    end_y = y0 + (len(nodes) - 1) * step + h
    f.arrow((x0 + w / 2, end_y + 1), (x0 + w / 2, end_y + 18), color=LINE)
    f.text(x0 + w / 2, end_y + 32, "END", size=11, weight=600, font="mono", color=MUTED)
    # the rework loop
    red = COLORS["coder"][1]
    for name, lx in (("apply", 300), ("test", 286), ("review", 272)):
        f.elbow([(x0 - 1, ys[name]), (lx, ys[name]), (lx, ys["code"]), (x0 - 1, ys["code"])], color=red, width=1.5, r=7)
    tx = 258
    f.text(tx, ys["apply"] - 8, "حلقهٔ خوداصلاحی", size=12.5, weight=600, color=COLORS["coder"][2], align="right")
    for i, s in enumerate(
        (
            "اگر patch اعمال نشد، تست قرمز ماند",
            "یا reviewer رد کرد: بازخورد",
            "به code برمی‌گردد",
            "حداکثر ۴ تلاش (max_attempts)",
        )
    ):
        f.text(tx, ys["apply"] + 12 + i * 18, s, size=11.5, color=COLORS["coder"][2] if i < 3 else MUTED, align="right")
    # rules of the graph
    note = f.rect(14, ys["publish"] - 18, 270, 206, "note", rx=10)
    rules = [
        ("قاعده‌های یال‌ها", 600),
        ("اگر گره‌ای status را پر کند (بودجه", 400),
        ("تمام شد، خروجی نامعتبر)، مستقیم", 400),
        ("به finalize می‌رود.", 400),
        ("گره‌های خط‌چین اختیاری‌اند: write_test", 400),
        ("با تنظیم write_test، و approve و github_pr", 400),
        ("فقط وقتی PR واقعی خواسته شده باشد.", 400),
        ("هر گره فقط کلیدهایی را برمی‌گرداند", 400),
        ("که عوض کرده؛ LangGraph ادغامشان می‌کند.", 400),
    ]
    for i, (s, wt) in enumerate(rules):
        f.text(note.right - 12, note.y + 24 + i * 20, s, size=11.5, weight=wt, color=COLORS["note"][2], align="right")
    f.save()


# ============================================================================ 8. journey of one tool call
def fig_toolcall() -> None:
    f = Fig(
        "toolcall",
        840,
        650,
        "سفر یک فراخوانی ابزار",
        "از تصمیم مدل تا اجرای read_file در سرور MCP و برگشت نتیجه، با چهار نقطهٔ کنترل.",
    )
    lanes = [
        ("LocalizerAgent", "tool_loop()", "agent", 75),
        ("LLM", "ChatOpenAI", "ext", 210),
        ("ToolHub", "tools.py", "svc", 345),
        ("taskflow-tools", "فرایند MCP", "srv", 490),
        ("workspace", "فایل‌ها", "base", 630),
        ("trace", "RunRecorder", "svc", 765),
    ]
    xs = {}
    for name, sub, kind, x in lanes:
        fl, st, ink = COLORS[kind]
        f.raw(
            f'<rect x="{x - 61}" y="10" width="122" height="44" rx="9" fill="{fl}" stroke="{st}" stroke-width="1.4"/>'
        )
        f.text(x, 29, name, size=11.5, weight=600, font="mono", color=ink)
        f.text(x, 46, sub, size=10.5, font=None if is_fa(sub) else "mono", color=MUTED)
        f.path(f"M{x},56 L{x},640", color="#c9ced1", width=1.2, dash="3 4", end=None)
        xs[name] = x
    state = {"y": 84}

    def msg(
        a: str, b: str, s: str, font: str | None = None, color: str = LINE, dash: str | None = None, at: float = 0
    ) -> None:
        y, x1, x2 = state["y"], xs[a], xs[b]
        f.arrow((x1, y), (x2 + (-4 if x2 > x1 else 4), y), color=color, dash=dash, width=1.4)
        if at:
            f.text(at, y - 7, s, size=11.3, font=font, halo=True, align="left")
        else:
            f.text((x1 + x2) / 2, y - 7, s, size=11.3, font=font, halo=True)
        state["y"] += 40

    def tag(at: str, s: str, kind: str) -> None:
        y, x = state["y"], xs[at]
        w = text_width(s, "fa", 11.3) + 28
        bx = min(max(x - w / 2, 6), 834 - w)
        fl, st, ink = COLORS[kind]
        f.raw(f'<rect x="{bx:.1f}" y="{y - 15}" width="{w:.1f}" height="24" rx="7" fill="{fl}" stroke="{st}"/>')
        f.text(bx + w / 2, y + 2, s, size=11.3, color=ink)
        state["y"] += 36

    msg("LocalizerAgent", "LLM", "پیام‌ها + شرح ابزارهای مجاز (bind_tools)")
    msg(
        "LLM",
        "LocalizerAgent",
        'tool_call: read_file("src/taskflow/runner.py")',
        font="mono",
        color=COLORS["agent"][1],
        at=84,
    )
    tag("LocalizerAgent", "۱. سومین بار همین فراخوانی؟ اجرا نمی‌شود", "danger")
    msg("LocalizerAgent", "ToolHub", 'hub.call("localizer", "read_file", args)', font="mono")
    tag("ToolHub", "۲. allowlist: آیا نقش localizer این ابزار را دارد؟", "danger")
    msg("ToolHub", "taskflow-tools", "درخواست JSON-RPC روی stdio")
    tag("taskflow-tools", "۳. PathPolicy: فایل پنهان یا بیرون از مخزن؟", "danger")
    msg("taskflow-tools", "workspace", "خواندن متن فایل")
    tag("taskflow-tools", "۴. InjectionScanner: خط‌های مشکوک حذف می‌شوند", "danger")
    tag("taskflow-tools", "ثبت در mcp_audit.jsonl", "note")
    msg("taskflow-tools", "ToolHub", "متن با شمارهٔ خط", color=COLORS["srv"][1])
    msg("ToolHub", "trace", "رویداد tool_call در trace.jsonl", dash="4 3")
    msg("ToolHub", "LocalizerAgent", "متن نتیجه", color=COLORS["svc"][1])
    tag("LocalizerAgent", "بریده تا ۶۰۰۰ نویسه ← ToolMessage در گفتگو", "note")
    tag("LocalizerAgent", "قدم بعد: فقط ۴ نتیجهٔ آخر کامل می‌مانند (_compact)", "note")
    f.save()


# ============================================================================ 9. around the core
def fig_around() -> None:
    f = Fig(
        "around",
        840,
        424,
        "کنار هسته: از آزمایش تا داشبورد",
        "ExperimentRunner بارها CrewRunner را صدا می‌زند؛ oracle نمره "
        "می‌دهد؛ report آمار می‌سازد؛ web-data و Next.js داشبورد را.",
    )
    r1 = [
        ("ExperimentRunner", "experiment.py", "edge", "بازو × issue × تکرار"),
        ("CrewRunner.run()", "هستهٔ اصلی", "orch", "یک اجرای کامل"),
        ("runs/…/rep-K/", "پوشهٔ هر اجرا", "base", "result · trace · patch"),
        ("Oracle.evaluate()", "oracle.py", "edge", "تست‌های مخفی در sandbox"),
        ("eval.json", "L1 … L4", "base", "نمرهٔ هر اجرا"),
    ]
    r2 = [
        ("crew report", "report.py", "edge", "Wilson CI · pass@k"),
        ("summary.json", "results.csv", "base", "جدول بازوها"),
        ("crew web-data", "webdata.py", "edge", "اجراها و آزمایش‌ها"),
        ("web/data/*.json", "دادهٔ داشبورد", "base", ""),
        ("pnpm build", "Next.js، خروجی ایستا", "edge", "داشبورد + همین راهنما"),
    ]

    def row(items: list, y: float) -> list[Box]:
        out, n, gap = [], len(items), 18
        w = (812 - (n - 1) * gap) / n
        for i, (name, sub, kind, fa) in enumerate(items):
            lines = [(name, 12, 600, None, "mono"), (sub, 10.8, 400, MUTED, None if is_fa(sub) else "mono")]
            if fa:
                lines.append((fa, 11.3))
            out.append(
                f.box(
                    14 + i * (w + gap),
                    y,
                    w,
                    92,
                    kind,
                    lines,
                    gap=21,
                    dash="5 4" if kind == "edge" else None,
                    sw=1.6 if kind == "orch" else 1.3,
                )
            )
        for a, b in itertools.pairwise(out):
            f.arrow((a.right + 1, a.cy), (b.x - 1, b.cy), color=LINE)
        return out

    f.text(826, 26, "ردیف ۱ — اجرای یک آزمایش", size=12.5, weight=600, align="right")
    f.text(14, 26, "crew experiment local-crew", size=11.5, font="mono", color=MUTED, align="left")
    top = row(r1, 40)
    f.text(826, 182, "ردیف ۲ — گزارش و انتشار", size=12.5, weight=600, align="right")
    f.text(200, 182, "crew report · crew web-data · pnpm build", size=11.5, font="mono", color=MUTED, align="left")
    bottom = row(r2, 196)
    f.elbow(
        [(top[-1].cx, top[-1].bottom + 1), (top[-1].cx, 160), (bottom[0].cx, 160), (bottom[0].cx, bottom[0].y - 1)],
        color=LINE,
    )
    side = f.rect(14, 316, 812, 94, "edge", rx=12, dash="5 4")
    f.text(
        side.right - 14, 340, "مسیرهای دیگر کنار هسته", size=12.5, weight=600, color=COLORS["edge"][2], align="right"
    )
    for i, (cmd, fa) in enumerate(
        (
            ("crew run --issue N", "یک اجرای تکی، اگر بخواهید با PR واقعی"),
            ("crew export-traces", "اجراها و span‌های Phoenix برای تحویل"),
            ("crew doctor", "بررسی Docker، sandbox، Phoenix و کلیدها"),
        )
    ):
        x = 812 - i * 270
        f.text(x, 368, cmd, size=11.5, weight=600, font="mono", color=COLORS["edge"][2], align="right")
        f.text(x, 390, fa, size=11.3, align="right")
    f.save()


# ============================================================================ 10. zoom levels (bottom-up)
def fig_zoom() -> None:
    f = Fig(
        "zoom",
        840,
        390,
        "از آجر تا ساختمان",
        "سطح‌های تودرتو از یک تابع ساده تا یک آزمایش کامل؛ هر سطح یک مفهوم پایتون را اضافه می‌کند.",
    )
    levels = [
        ("ExperimentRunner", "۸. آزمایش: تکرار و آمار", "edge"),
        ("CrewRunner.run()", "۷. اجرا: سیم‌کشی همهٔ قطعه‌ها (async with)", "orch"),
        ("TeamCrew.build()", "۶. گراف: StateGraph و یال‌های شرطی", "orch"),
        ('@guarded("coder") code()', "۵. گره: decorator و async", "orch"),
        ("CoderAgent(LLMAgent)", "۴. عامل: ارث‌بری", "agent"),
        ("PatchApplier", "۳. کلاس: داده + رفتار", "svc"),
        ("FileEdit(BaseModel)", "۲. دادهٔ تایپ‌دار: Pydantic", "base"),
        ("parse_edit_blocks()", "۱. تابع: متن ← لیست", "base"),
    ]
    for i, (code, fa, kind) in enumerate(levels):
        x, y = 10 + i * 22, 10 + i * 34
        w, h = 820 - 44 * i, 370 - 46 * i
        fl, st, ink = COLORS[kind]
        f.raw(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="12" fill="{fl}" stroke="{st}" stroke-width="1.4"/>')
        f.text(x + 12, y + 22, code, size=12, weight=600, font="mono", color=ink, align="left")
        f.text(x + w - 12, y + 22, fa, size=12, align="right")
    f.save()


# ============================================================================ 11. two topologies
def fig_topologies() -> None:
    f = Fig(
        "topologies",
        840,
        404,
        "دو توپولوژی: تیم و تک‌عامل",
        "تیم: پنج عامل پشت سر هم، هر کدام با ورودی کوچک و تایپ‌دار. "
        "تک‌عامل: یک عامل با همهٔ ابزارها و یک گفتگوی رو به رشد.",
    )
    # team
    f.rect(14, 14, 400, 376, "orch", rx=14, sw=1.4, fill="#f6fbfc")
    f.text(400, 40, "تیم (team) — خط تولید", size=14, weight=600, color=COLORS["orch"][2], align="right")
    f.text(400, 60, "هر عامل فقط ورودی خودش را می‌بیند", size=11.5, color=MUTED, align="right")
    steps = [
        ("triage", "Triage", "متن خام issue (قرنطینه)", "IssueSpec"),
        ("localizer", "Localizer", "spec + بلوک گراف + ابزار خواندن", "Localization"),
        ("test_writer", "TestWriter", "spec + کد مربوط", "test file"),
        ("coder", "Coder", "spec + کد + تست + بازخورد", "FileEdit[]"),
        ("reviewer", "Reviewer", "spec + diff + نتیجهٔ تست", "Review"),
    ]
    for i, (k, name, sees, out) in enumerate(steps):
        y = 78 + i * 62
        fl, st, ink = COLORS[k]
        f.raw(f'<rect x="276" y="{y}" width="124" height="34" rx="17" fill="{fl}" stroke="{st}" stroke-width="1.5"/>')
        f.text(338, y + 22, name, size=12.5, weight=600, font="mono", color=ink)
        f.text(266, y + 22, sees, size=11.3, align="right")
        if i < len(steps) - 1:
            f.arrow((338, y + 35), (338, y + 61), color=st, width=1.4)
            f.text(330, y + 52, out, size=10.5, font="mono", color=MUTED, align="right")
        else:
            f.text(338, y + 52, "↓ Review", size=10.5, font="mono", color=MUTED)
    # solo
    f.rect(426, 14, 400, 376, "agent", rx=14, sw=1.4, fill="#faf8fe")
    f.text(812, 40, "تک‌عامل (solo) — یک حلقهٔ بزرگ", size=14, weight=600, color=COLORS["agent"][2], align="right")
    f.text(812, 60, "همهٔ ابزارها + edit_file + finish، تا ۳۰ قدم", size=11.5, color=MUTED, align="right")
    fl, st, ink = COLORS["solo"]
    f.raw(f'<rect x="440" y="78" width="130" height="34" rx="17" fill="{fl}" stroke="{st}" stroke-width="1.5"/>')
    f.text(505, 100, "SoloAgent", size=12.5, weight=600, font="mono", color=ink)
    f.elbow([(570, 95), (600, 95), (600, 130), (505, 130), (505, 114)], color=st, width=1.4)
    f.text(608, 118, "فکر ← ابزار ← نتیجه ← فکر …", size=11, color=MUTED, align="left")
    f.text(812, 152, "گفتگوی عامل (هر قدم بلندتر می‌شود):", size=11.5, weight=600, align="right")
    convo = [
        ("system", "نقش و قواعد", "ext", False),
        ("user", "متن خام issue", "ext", False),
        ("ai", "read_file(...)", "agent", False),
        ("tool", "[compacted] یک خط خلاصه", "edge", True),
        ("ai", "search_code(...)", "agent", False),
        ("tool", "[compacted] یک خط خلاصه", "edge", True),
        ("ai", "read_file(...)", "agent", False),
        ("tool", "متن کامل (۴ نتیجهٔ آخر)", "srv", False),
        ("ai", "edit_file(...)", "agent", False),
        ("tool", "ok", "srv", False),
    ]
    for i, (tag, desc, k, faded) in enumerate(convo):
        y = 162 + i * 21
        fl2, st2, _ = COLORS[k]
        op = ' opacity=".55"' if faded else ""
        f.raw(
            f'<rect x="452" y="{y}" width="360" height="17" rx="4" fill="{fl2}" stroke="{st2}" stroke-width="0.8"{op}/>'
        )
        f.text(462, y + 12.5, tag, size=10.5, font="mono", weight=600, color=MUTED if faded else INK, align="left")
        f.text(802, y + 12.5, desc, size=10.5, color=MUTED if faded else INK, align="right")
    f.text(
        812,
        382,
        "در solo فقط ۴ نتیجهٔ آخر کامل می‌ماند؛ در solo-wide ۱۶ تا",
        size=11.3,
        color=COLORS["agent"][2],
        align="right",
    )
    f.save()


# ============================================================================ 12. L1..L4
def fig_levels() -> None:
    f = Fig(
        "levels",
        840,
        150,
        "چهار سطح oracle",
        "L1 محل‌یابی، L2 patch معتبر، L3 تست‌های عمومی، L4 تست‌های مخفی؛ «حل شده» یعنی L4.",
    )
    steps = [
        ("L1", "محل‌یابی", "فایل درست پیدا شد", "#e9eefc", "#2c4a9a"),
        ("L2", "تغییر معتبر", "کد عوض شد و parse می‌شود", "#e3f3f1", "#1b6c66"),
        ("L3", "تست‌های عمومی", "۲۰ تست اصلی هنوز سبزند", "#f3eddc", "#7a5a10"),
        ("L4", "تست‌های مخفی", "مسئله واقعاً حل شد", "#e6f4e6", "#2f6a2f"),
    ]
    w, gap = 196, 12
    for i, (lv, name, cond, fl, st) in enumerate(steps):
        x = 826 - (i + 1) * w - i * gap + 0  # right to left, like the page
        tip = 14
        d = (
            (f"M{x + w},{20} L{x + tip},{20} L{x},{70} L{x + tip},{120} L{x + w},{120} L{x + w - tip},{70} Z")
            if i < 3
            else f"M{x + w},{20} L{x},{20} L{x},{120} L{x + w},{120} L{x + w - tip},{70} Z"
        )
        f.raw(f'<path d="{d}" fill="{fl}" stroke="{st}" stroke-width="1.5" stroke-linejoin="round"/>')
        cx = x + w / 2 + 4
        f.text(cx, 46, lv, size=16, weight=700, font="mono", color=st)
        f.text(cx, 68, name, size=12.5, weight=600, color=st)
        f.text(cx, 90, cond, size=11.3)
        if i == 3:
            f.text(cx, 109, "«حل شده» یعنی همین", size=11, weight=600, color=st)
    f.text(
        826,
        142,
        "جهت خواندن: از راست به چپ؛ هر شکست نشان می‌دهد کار در کدام مرحله گیر کرد",
        size=11,
        color=MUTED,
        align="right",
    )
    f.save()


# ============================================================================ 13. results (real data)
RESULT_ROWS = [
    (
        "local-crew",
        "محلی: Qwen3-8B روی Ollama",
        [
            ("team@local-qwen3-8b", "team"),
            ("team-nograph@local-qwen3-8b", "team-nograph"),
            ("solo@local-qwen3-8b", "solo"),
        ],
    ),
    ("local-models", "محلی: Qwen3.5-9B روی llama.cpp", [("team@local-qwen35-9b", "team")]),
    (
        "api-crew",
        "ابری: DeepSeek V4.1 Flash",
        [
            ("team@avalai-deepseek-flash", "team"),
            ("solo-wide@avalai-deepseek-flash", "solo-wide"),
            ("solo@avalai-deepseek-flash", "solo"),
        ],
    ),
    (
        "api-models",
        "ابری: تیم روی سه مدل دیگر",
        [
            ("team@avalai-claude-haiku", "team · Haiku 5.5"),
            ("team@avalai-gpt-luna", "team · GPT-5.6 Luna"),
            ("team@avalai-qwen35-27b", "team · Qwen3.5-27B"),
        ],
    ),
    ("hybrid", "ترکیبی: دو نقش محلی، سه نقش ابری", [("hybrid@avalai-deepseek-flash", "hybrid")]),
]


def fig_results() -> None:
    rows: list[tuple[str, str, dict] | tuple[str, str]] = []
    for exp, header, arms in RESULT_ROWS:
        summary = json.loads((ROOT / "runs" / "experiments" / exp / "summary.json").read_text(encoding="utf-8"))
        rows.append(("header", header))
        for arm, label in arms:
            rows.append(("arm", label, summary["per_arm"][arm]))
    row_h, top = 25, 46
    height = top + len(rows) * row_h + 44
    f = Fig(
        "results",
        840,
        height,
        "نرخ حل (L4) در آزمایش‌های اصلی",
        "هر نقطه نرخ حل یک بازو در ۲۱ اجرا (۷ issue × ۳ تکرار) است؛ خط افقی بازهٔ اطمینان ۹۵٪ ویلسون.",
    )
    px0, px1 = 270, 740

    def X(v: float) -> float:
        return px0 + (px1 - px0) * v

    plot_bottom = top + len(rows) * row_h
    for t in (0, 0.25, 0.5, 0.75, 1.0):
        f.path(f"M{X(t):.1f},{top - 6} L{X(t):.1f},{plot_bottom}", color="#e3e6e8", width=1, end=None)
        f.text(X(t), plot_bottom + 18, f"{int(t * 100)}%", size=11, color=MUTED)
    f.text(X(0.5), plot_bottom + 38, "نرخ حل (L4) با بازهٔ اطمینان ۹۵٪ ویلسون", size=11.5, color=MUTED)
    f.text(800, top - 16, "حل‌شده", size=11, color=MUTED)
    # legend
    f.raw(f'<circle cx="{px0 + 6}" cy="{top - 20}" r="5" fill="{TEAM_C}"/>')
    f.text(px0 + 16, top - 16, "تیم", size=11.5, align="left")
    f.raw(f'<path d="M{px0 + 70},{top - 26} l6,6 l-6,6 l-6,-6 z" fill="{SOLO_C}"/>')
    f.text(px0 + 82, top - 16, "تک‌عامل", size=11.5, align="left")
    for i, row in enumerate(rows):
        cy = top + i * row_h + row_h / 2
        if row[0] == "header":
            f.text(14, cy + 4, row[1], size=12, weight=600, align="left")
            continue
        _, label, s = row
        n = s["runs"]
        k = round(s["solve_rate"] * n)
        lo, hi = s["solve_ci95"]
        solo = label.startswith("solo")
        c = SOLO_C if solo else TEAM_C
        tip = f"{label}: {k}/{n} حل · بازهٔ ۹۵٪ {lo:.0%}–{hi:.0%} · میانهٔ توکن {s['tokens_median']:,}" + (
            f" · هزینه برای هر حل ${s['cost_per_solve_usd']:.3f}" if s["cost_total_usd"] else " · هزینهٔ API صفر"
        )
        f.raw(
            f"<g><title>{html.escape(tip)}</title>"
            f'<rect x="10" y="{cy - row_h / 2:.1f}" width="820" height="{row_h}" fill="transparent"/>'
        )
        f.text(250, cy + 4, label, size=11.5, font="mono", align="right")
        f.path(f"M{X(lo):.1f},{cy:.1f} L{X(hi):.1f},{cy:.1f}", color=c, width=2, end=None)
        for v in (lo, hi):
            f.path(f"M{X(v):.1f},{cy - 4:.1f} L{X(v):.1f},{cy + 4:.1f}", color=c, width=2, end=None)
        if solo:
            f.raw(
                f'<path d="M{X(s["solve_rate"]):.1f},{cy - 6.5:.1f} l6.5,6.5 l-6.5,6.5 l-6.5,-6.5 z" fill="{c}" '
                f'stroke="#fcfdfd" stroke-width="2"/>'
            )
        else:
            f.raw(
                f'<circle cx="{X(s["solve_rate"]):.1f}" cy="{cy:.1f}" '
                f'r="5.5" fill="{c}" stroke="#fcfdfd" stroke-width="2"/>'
            )
        f.text(826, cy + 4, f"{k} از {n}", size=11.5, align="right")
        f.raw("</g>")
    f.save()


def main() -> None:
    for draw in (
        fig_context,
        fig_processes,
        fig_layers,
        fig_modules,
        fig_objects,
        fig_agents,
        fig_graph,
        fig_toolcall,
        fig_around,
        fig_zoom,
        fig_topologies,
        fig_levels,
        fig_results,
    ):
        draw()
    print(f"wrote {len(list(OUT.glob('*.svg')))} figures to {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
