import { useState } from "react";
import { ApiError } from "../api";
import { useLlmMetrics, useLlmRecent } from "../queries";

/** Admin-only operator telemetry. Renders nothing for users who are not allowed to see it. */
export default function LLMMetricsPanel() {
  const q = useLlmMetrics();
  const [showRecent, setShowRecent] = useState(false);
  const recent = useLlmRecent(showRecent && q.isSuccess);

  if (q.isError && q.error instanceof ApiError && (q.error.status === 403 || q.error.status === 401)) return null;

  const box = { background: "var(--bg-surface)", border: "1px solid var(--border)", borderRadius: 8, padding: "8px 14px", fontSize: 12, color: "var(--text-secondary)" } as const;
  if (q.isPending) return <div style={box} role="status">Loading LLM telemetry…</div>;
  if (q.isError) return <div style={box} role="alert">LLM telemetry failed to load: {q.error.message}</div>;
  const m = q.data;
  // Operator-only: anything other than a full metrics payload (e.g. an "unavailable" reply) shows nothing.
  if (!m || typeof m !== "object" || !m.latency_ms || !m.tokens || !m.costs) return null;
  return (
    <section style={box} aria-label="LLM telemetry, last 24 hours">
      <div style={{ display: "flex", gap: 16, alignItems: "center", flexWrap: "wrap" }}>
        <strong style={{ color: "var(--text-primary)" }}>LLM telemetry (24h)</strong>
        <span>Calls: <strong>{m.total_calls}</strong></span>
        <span>p50 / p95: <strong>{m.latency_ms.p50} / {m.latency_ms.p95} ms</strong></span>
        <span>Tokens: <strong>{m.tokens.total.toLocaleString()}</strong></span>
        <span>Est. cost: <strong>${m.costs.total_cost_usd.toFixed(4)}</strong></span>
        <span>Errors: <strong>{m.error_rate_pct}%</strong></span>
        <button type="button" onClick={() => setShowRecent((v) => !v)} aria-expanded={showRecent} style={{ background: "none", border: 0, color: "var(--accent-green)", textDecoration: "underline", cursor: "pointer", minHeight: 24 }}>
          {showRecent ? "Hide traces" : "Show traces"}
        </button>
        <button type="button" onClick={() => void q.refetch()} disabled={q.isFetching} style={{ background: "none", border: 0, color: "var(--accent-green)", textDecoration: "underline", cursor: "pointer", minHeight: 24 }}>
          {q.isFetching ? "…" : "Refresh"}
        </button>
      </div>
      {showRecent && recent.data && (
        <ul style={{ listStyle: "none", padding: 0, marginTop: 8, display: "grid", gap: 4, fontFamily: "var(--font-mono)", fontSize: 11 }}>
          {recent.data.records.map((r) => (
            <li key={r.trace_id}>{r.trace_id} · {r.model} · {r.latency_ms} ms · ${r.estimated_cost_usd}</li>
          ))}
        </ul>
      )}
    </section>
  );
}
