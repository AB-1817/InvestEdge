export const DISCLAIMER_TEXT =
  "For research and education only. Not investment advice. InvestEdge is not a SEBI-registered Research Analyst or Investment Adviser. AI tools are used to generate this content.";

export default function Disclaimer({ style }) {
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
      {DISCLAIMER_TEXT}
    </div>
  );
}

export function formatAsOf(iso) {
  if (!iso) return null;
  const d = new Date(iso);
  if (isNaN(d.getTime())) return null;
  return d.toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" });
}

export function Unavailable({ source, asOf }) {
  return (
    <span style={{ color: "var(--text-muted)", fontSize: 12, fontFamily: "Inter, sans-serif" }}>
      Data unavailable{source ? ` (${source})` : ""}{asOf ? ` · checked ${formatAsOf(asOf)}` : ""}
    </span>
  );
}
