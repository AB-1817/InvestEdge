import { Link } from "react-router-dom";
import { LEGAL } from "../config";
import { renderMarkdown } from "./ChatUI";
import s from "./LegalPage.module.css";
import { Wordmark } from "./Wordmark";

const docs = import.meta.glob("../legal/*.md", { query: "?raw", import: "default", eager: true }) as Record<string, string>;

export const LEGAL_PAGES = [
  { path: "/terms", file: "terms", label: "Terms of Use" },
  { path: "/privacy", file: "privacy", label: "Privacy Notice" },
  { path: "/ai-disclosure", file: "ai-disclosure", label: "AI use disclosure" },
] as const;

/** Fill {{PLACEHOLDERS}}; return the filled text and the names that had no value. */
export function fillLegal(text: string, values: Record<string, string | undefined>): { text: string; missing: string[] } {
  const missing = new Set<string>();
  const out = text.replace(/\{\{([A-Z_]+)\}\}/g, (_m, key: string) => {
    const v = values[key]?.trim();
    if (v) return v;
    missing.add(key);
    return `[${key} not configured]`;
  });
  return { text: out, missing: [...missing] };
}

export function LegalLinks() {
  return (
    <nav aria-label="Legal" style={{ display: "flex", gap: 12, flexWrap: "wrap", fontSize: 11 }}>
      {LEGAL_PAGES.map((p) => (
        <Link key={p.path} to={p.path} style={{ color: "var(--text-muted)" }}>
          {p.label}
        </Link>
      ))}
    </nav>
  );
}

export default function LegalPage({ file }: { file: (typeof LEGAL_PAGES)[number]["file"] }) {
  const raw = docs[`../legal/${file}.md`] ?? "";
  const { text, missing } = fillLegal(raw, LEGAL);
  return (
    <div className={s.page}>
      <header className={s.header}>
        <div className={s.headerInner}>
          <Link to="/" className={s.brand} aria-label="InvestEdge home"><Wordmark /></Link>
          <Link to="/" className={s.back}>Back to InvestEdge</Link>
        </div>
      </header>
      <main id="main" className={s.main}>
        {missing.length > 0 && (
          <div role="alert" className={s.alert}>
            <strong>Draft.</strong> This document is incomplete: the operator has not configured {missing.join(", ")}.
          </div>
        )}
        <article className={`md ${s.doc}`}>{renderMarkdown(text)}</article>
        <footer className={s.foot}>
          <nav aria-label="Legal" className={s.footLinks}>
            {LEGAL_PAGES.map((p) => (
              <Link key={p.path} to={p.path} aria-current={p.file === file ? "page" : undefined}>{p.label}</Link>
            ))}
          </nav>
        </footer>
      </main>
    </div>
  );
}
