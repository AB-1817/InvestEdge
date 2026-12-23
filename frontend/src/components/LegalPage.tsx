import { Link } from "react-router-dom";
import { LEGAL } from "../config";
import { renderMarkdown } from "./ChatUI";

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
    <main id="main" style={{ maxWidth: 760, margin: "0 auto", padding: "24px 20px 64px", color: "var(--text-primary)", lineHeight: 1.7, fontSize: 14 }}>
      <p><Link to="/" style={{ color: "var(--text-muted)", fontSize: 12 }}>← Back to InvestEdge</Link></p>
      {missing.length > 0 && (
        <div role="alert" style={{ border: "1px solid var(--warn)", borderRadius: 8, padding: 12, marginBottom: 16, fontSize: 12 }}>
          This document is incomplete: the operator has not configured {missing.join(", ")}.
        </div>
      )}
      {renderMarkdown(text)}
      <hr style={{ margin: "32px 0 12px", borderColor: "var(--border)" }} />
      <LegalLinks />
    </main>
  );
}
