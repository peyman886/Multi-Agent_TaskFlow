"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState } from "react";
import { Icon, type IconName } from "./Icon";

const NAV: { href: string; label: string; icon: IconName }[] = [
  { href: "/", label: "Overview", icon: "home" },
  { href: "/runs/", label: "Runs", icon: "runs" },
  { href: "/experiments/", label: "Experiments", icon: "flask" },
  { href: "/graph/", label: "Code graph", icon: "graph" },
];

const CRUMB: Record<string, string> = { runs: "Runs", experiments: "Experiments", graph: "Code graph", docs: "مستندات" };

export function Mark() {
  // three crew members whose work merges into one branch: the product's own symbol
  return (
    <svg width="26" height="26" viewBox="0 0 26 26" aria-hidden="true">
      <rect width="26" height="26" rx="7" fill="#1b6c80" />
      <path d="M8 7v12M8 11c0 4 10 2 10 8" stroke="#fff" strokeWidth="1.8" fill="none" strokeLinecap="round" />
      <circle cx="8" cy="7" r="2.2" fill="#fff" />
      <circle cx="8" cy="19" r="2.2" fill="#fff" />
      <circle cx="18" cy="19" r="2.2" fill="#fff" />
    </svg>
  );
}

export function Shell({ children, repo, exported }: { children: React.ReactNode; repo: string; exported: string }) {
  const path = usePathname() || "/";
  const [open, setOpen] = useState(false);
  const isActive = (href: string) => (href === "/" ? path === "/" : path.startsWith(href.replace(/\/$/, "")));
  const parts = path.split("/").filter(Boolean);

  return (
    <div className={`shell${open ? " open" : ""}`}>
      <aside className="sidebar" aria-label="Main">
        <Link href="/" className="brand" onClick={() => setOpen(false)}>
          <Mark />
          <span>
            <span className="brand-name">PR Crew</span>
            <span className="brand-scope">{repo || "multi-agent team"}</span>
          </span>
        </Link>
        <nav className="nav">
          {NAV.map((n) => (
            <Link key={n.href} href={n.href} aria-current={isActive(n.href) ? "page" : undefined} onClick={() => setOpen(false)}>
              <Icon name={n.icon} />
              {n.label}
            </Link>
          ))}
          <div className="nav-group">Oral exam</div>
          <Link href="/docs/" aria-current={isActive("/docs/") ? "page" : undefined} onClick={() => setOpen(false)}>
            <Icon name="book" />
            <span className="rtl" dir="rtl">مستندات فارسی</span>
          </Link>
        </nav>
        <div className="sidebar-foot">
          HW3 · Multi-Agent Systems
          <br />
          Data exported {exported}
        </div>
      </aside>

      <header className="topbar">
        <div className="crumbs">
          <button className="btn menu-toggle" aria-expanded={open} aria-label="Menu" onClick={() => setOpen(!open)}>
            <Icon name="menu" />
          </button>
          <Link href="/">PR Crew</Link>
          {parts.slice(0, 1).map((p) => (
            <span key={p} style={{ display: "contents" }}>
              <span className="sep">/</span>
              <Link href={`/${p}/`}>{CRUMB[p] ?? p}</Link>
            </span>
          ))}
        </div>
        <div className="topbar-right">
          <a className="opt" href="http://localhost:6006" target="_blank" rel="noreferrer">
            Phoenix traces
          </a>
          {repo && (
            <a href={`https://github.com/${repo}`} target="_blank" rel="noreferrer">
              GitHub
            </a>
          )}
        </div>
      </header>

      <main className="sheet">{children}</main>
    </div>
  );
}
