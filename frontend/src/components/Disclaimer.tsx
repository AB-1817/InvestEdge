import type { CSSProperties } from "react";

const LEGAL_LINKS = [
  ["/terms", "Terms"],
  ["/privacy", "Privacy"],
  ["/ai-disclosure", "AI use"],
] as const;

export const DISCLAIMER_TEXT =
  "For research and education only. Not investment advice. InvestEdge is not a SEBI-registered Research Analyst or Investment Adviser. AI tools are used to generate this content.";

export default function Disclaimer({ style }: { style?: CSSProperties }) {
  return (
    <div
      role="note"
      style={{
        display: "flex",
        gap: 10,
        alignItems: "flex-start",
        fontSize: 13,
        lineHeight: 1.5,
        color: "var(--muted)",
        padding: "10px 14px",
        borderRadius: 12,
        background: "var(--surface-soft)",
        ...style,
      }}
    >
      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" aria-hidden="true" style={{ flexShrink: 0, marginTop: 2 }}>
        <circle cx="12" cy="12" r="9" />
        <path d="M12 11v5M12 8h.01" />
      </svg>
      <span>
        {DISCLAIMER_TEXT}{" "}
        {LEGAL_LINKS.map(([href, label]) => (
          <a key={href} href={href} style={{ color: "inherit", marginRight: 10, textUnderlineOffset: 3 }}>
            {label}
          </a>
        ))}
      </span>
    </div>
  );
}

export { formatAsOf } from "../lib/format";
