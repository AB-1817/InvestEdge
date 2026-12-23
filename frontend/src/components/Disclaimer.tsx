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
        fontSize: 11,
        lineHeight: 1.5,
        color: "var(--text-muted)",
        fontFamily: "Inter, sans-serif",
        padding: "8px 12px",
        border: "1px solid var(--border)",
        borderRadius: 8,
        background: "var(--bg-surface)",
        ...style,
      }}
    >
      {DISCLAIMER_TEXT}{" "}
      {LEGAL_LINKS.map(([href, label]) => (
        <a key={href} href={href} style={{ color: "inherit", marginRight: 8 }}>{label}</a>
      ))}
    </div>
  );
}

export { formatAsOf } from "../lib/format";
