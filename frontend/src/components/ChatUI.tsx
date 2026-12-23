import { useMutation } from "@tanstack/react-query";
import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent, type ReactNode } from "react";
import { ApiError, apiFetch } from "../api";
import type { ChatResponse, PatternResult } from "../queries";
import CandleChart from "./CandleChart";
import Disclaimer from "./Disclaimer";
import LLMMetricsPanel from "./LLMMetricsPanel";
import { ErrorState } from "./ui/States";

interface Msg {
  id: number;
  role: "user" | "assistant";
  content: string;
  chart?: PatternResult;
  traceId?: string;
}

const CHIPS = [
  "What do the technical indicators show for RELIANCE?",
  "Analyze HDFCBANK chart patterns",
  "Summarize INFY fundamentals",
  "How is TCS valued against its own history?",
  "BAJFINANCE technical analysis",
  "Full analysis of ICICIBANK",
];

const PORTFOLIO_EXAMPLE = `Analyze my portfolio:
RELIANCE — 50 shares at ₹2800
HDFCBANK — 30 shares at ₹1650
INFY — 100 shares at ₹1420
TCS — 20 shares at ₹3800`;

/** Minimal, safe markdown: **bold**, *italic*, `code`, ## / ### headings, - bullets. Never injects HTML. */
export function renderMarkdown(text: string): ReactNode[] {
  const inline = (line: string, key: string): ReactNode[] => {
    const parts: ReactNode[] = [];
    const re = /(\*\*[^*]+\*\*|\*[^*]+\*|`[^`]+`)/g;
    let last = 0;
    let m: RegExpExecArray | null;
    let n = 0;
    while ((m = re.exec(line))) {
      if (m.index > last) parts.push(line.slice(last, m.index));
      const tok = m[0];
      const k = `${key}-${n++}`;
      if (tok.startsWith("**")) parts.push(<strong key={k}>{tok.slice(2, -2)}</strong>);
      else if (tok.startsWith("`")) parts.push(<code key={k} style={{ background: "var(--bg-elevated)", padding: "1px 6px", borderRadius: 3, fontSize: 12 }}>{tok.slice(1, -1)}</code>);
      else parts.push(<em key={k}>{tok.slice(1, -1)}</em>);
      last = m.index + tok.length;
    }
    if (last < line.length) parts.push(line.slice(last));
    return parts;
  };
  return text.split("\n").map((line, i) => {
    const key = `l${i}`;
    if (line.startsWith("### ")) return <h4 key={key} style={{ fontSize: 12, textTransform: "uppercase", letterSpacing: "0.06em", color: "var(--text-muted)", margin: "12px 0 6px" }}>{inline(line.slice(4), key)}</h4>;
    if (line.startsWith("## ")) return <h3 key={key} style={{ fontSize: 15, margin: "12px 0 6px" }}>{inline(line.slice(3), key)}</h3>;
    if (line.startsWith("- ")) return <div key={key} style={{ display: "flex", gap: 7, margin: "4px 0" }}><span aria-hidden="true" style={{ color: "#16a34a" }}>▪</span><span>{inline(line.slice(2), key)}</span></div>;
    if (!line.trim()) return <br key={key} />;
    return <div key={key}>{inline(line, key)}</div>;
  });
}

function Bubble({ msg }: { msg: Msg }) {
  if (msg.role === "user") {
    return (
      <div style={{ display: "flex", justifyContent: "flex-end", marginBottom: 18 }}>
        <div style={{ maxWidth: "85%", background: "#047857", borderRadius: "16px 16px 4px 16px", padding: "10px 16px", fontSize: 14, color: "#fff", lineHeight: 1.6, whiteSpace: "pre-wrap" }}>{msg.content}</div>
      </div>
    );
  }
  return (
    <div style={{ marginBottom: 22 }}>
      {msg.chart && <CandleChart data={msg.chart.chart_data} symbol={msg.chart.display} signals={msg.chart.signals ?? []} />}
      <div style={{ fontSize: 13.5, lineHeight: 1.8, color: "var(--text-primary)" }}>{renderMarkdown(msg.content)}</div>
      {msg.traceId && <div style={{ marginTop: 6, fontSize: 10, color: "var(--text-muted)", fontFamily: "monospace" }}>trace: {msg.traceId}</div>}
    </div>
  );
}

export default function ChatUI() {
  const [messages, setMessages] = useState<Msg[]>([]);
  const [input, setInput] = useState("");
  const conversationId = useRef<string | null>(null);
  const nextId = useRef(1);
  const endRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);

  const chat = useMutation({
    mutationFn: (message: string) => apiFetch<ChatResponse>("/api/chat", { method: "POST", body: { message, conversation_id: conversationId.current } }),
    onSuccess: (data) => {
      conversationId.current = data.conversation_id;
      setMessages((m) => [...m, { id: nextId.current++, role: "assistant", content: data.reply || "", chart: data.charts?.[0], traceId: data.trace_id }]);
    },
    onSettled: () => setTimeout(() => inputRef.current?.focus(), 50),
  });

  useEffect(() => {
    endRef.current?.scrollIntoView?.({ behavior: "smooth" });
  }, [messages, chat.isPending]);

  function send(text: string) {
    const q = text.trim();
    if (!q || chat.isPending) return;
    setInput("");
    setMessages((m) => [...m, { id: nextId.current++, role: "user", content: q }]);
    chat.mutate(q);
  }

  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    send(input);
  };
  const onKey = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      send(input);
    }
  };
  const lastUser = [...messages].reverse().find((m) => m.role === "user")?.content;

  return (
    <div data-onboarding="market-brain" style={{ display: "flex", flexDirection: "column", height: "100%", minHeight: 0, background: "var(--bg-primary)" }}>
      <header style={{ background: "var(--bg-surface)", borderBottom: "1px solid var(--border)", padding: "12px 24px", display: "flex", alignItems: "center", justifyContent: "space-between", gap: 12, flexWrap: "wrap" }}>
        <h1 style={{ fontSize: 20, fontWeight: 600 }}>Market Brain</h1>
        <LLMMetricsPanel />
      </header>
      <Disclaimer style={{ margin: "8px 24px 0" }} />

      <div style={{ flex: 1, overflowY: "auto", padding: "24px 24px 0" }} role="log" aria-live="polite" aria-label="Conversation">
        {messages.length === 0 ? (
          <div style={{ maxWidth: 900, margin: "0 auto", textAlign: "center" }}>
            <h2 style={{ fontSize: 30, fontWeight: 600, marginBottom: 12 }}>Ask about Indian equities</h2>
            <p style={{ fontSize: 15, color: "var(--text-secondary)", marginBottom: 32 }}>Ask about a ticker's chart, its fundamentals, or your portfolio. Answers use the data sources and tools shown with each reply.</p>
            <div style={{ display: "flex", flexWrap: "wrap", gap: 12, justifyContent: "center", marginBottom: 24 }}>
              {CHIPS.map((c) => (
                <button key={c} type="button" onClick={() => send(c)} style={{ padding: "10px 18px", minHeight: 44, borderRadius: 8, border: "1px solid var(--border)", background: "var(--bg-elevated)", color: "var(--text-secondary)", fontSize: 13, cursor: "pointer" }}>{c}</button>
              ))}
            </div>
            <button type="button" onClick={() => send(PORTFOLIO_EXAMPLE)} style={{ padding: "12px 24px", minHeight: 44, borderRadius: 8, border: "1px solid #047857", background: "#047857", color: "#fff", fontSize: 14, fontWeight: 500, cursor: "pointer" }}>Try a sample portfolio question</button>
          </div>
        ) : (
          <div style={{ maxWidth: 900, margin: "0 auto" }}>
            {messages.map((m) => <Bubble key={m.id} msg={m} />)}
            {chat.isPending && <div role="status" style={{ color: "var(--text-muted)", fontSize: 13, marginBottom: 18 }}>Thinking…</div>}
            {chat.isError && (
              <div style={{ marginBottom: 18 }}>
                <ErrorState
                  message={chat.error.message}
                  requestId={chat.error instanceof ApiError ? chat.error.requestId : null}
                  onRetry={lastUser ? () => chat.mutate(lastUser) : undefined}
                />
              </div>
            )}
            <div ref={endRef} />
          </div>
        )}
      </div>

      <form onSubmit={onSubmit} style={{ padding: "16px 24px 20px", background: "var(--bg-surface)", borderTop: "1px solid var(--border)" }}>
        <div style={{ maxWidth: 900, margin: "0 auto", display: "flex", gap: 12, alignItems: "flex-end", background: "var(--bg-elevated)", borderRadius: 12, border: "1px solid var(--border)", padding: "10px 14px" }}>
          <label htmlFor="chat-input" style={{ position: "absolute", width: 1, height: 1, overflow: "hidden", clip: "rect(0 0 0 0)" }}>Your question</label>
          <textarea id="chat-input" ref={inputRef} value={input} rows={1} onChange={(e) => setInput(e.target.value)} onKeyDown={onKey} maxLength={4000} placeholder="Describe the analysis you need…" style={{ flex: 1, background: "transparent", border: "none", outline: "none", color: "var(--text-primary)", fontSize: 14, resize: "none", fontFamily: "inherit" }} />
          <button type="submit" disabled={!input.trim() || chat.isPending} aria-label="Send" style={{ minWidth: 44, height: 44, borderRadius: 8, background: input.trim() && !chat.isPending ? "#047857" : "#9ca3af", border: "none", color: "#fff", cursor: input.trim() && !chat.isPending ? "pointer" : "not-allowed" }}>Send</button>
        </div>
        <div style={{ textAlign: "center", marginTop: 10, fontSize: 11, color: "var(--text-muted)" }}>AI can make mistakes. Verify anything you rely on.</div>
      </form>
    </div>
  );
}
