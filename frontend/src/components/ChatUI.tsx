import { useMutation } from "@tanstack/react-query";
import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent, type ReactNode } from "react";
import { ApiError, apiFetch } from "../api";
import type { ChatResponse, PatternResult } from "../queries";
import CandleChart from "./CandleChart";
import s from "./ChatUI.module.css";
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
    if (line.startsWith("### ")) return <h4 key={key} style={{ fontSize: 12, color: "var(--text-muted)", margin: "12px 0 6px" }}>{inline(line.slice(4), key)}</h4>;
    if (line.startsWith("## ")) return <h3 key={key} style={{ fontSize: 15, margin: "12px 0 6px" }}>{inline(line.slice(3), key)}</h3>;
    if (line.startsWith("- ")) return <div key={key} style={{ display: "flex", gap: 7, margin: "4px 0" }}><span aria-hidden="true" style={{ color: "var(--up)" }}>▪</span><span>{inline(line.slice(2), key)}</span></div>;
    if (!line.trim()) return <br key={key} />;
    return <div key={key}>{inline(line, key)}</div>;
  });
}

function Bubble({ msg }: { msg: Msg }) {
  if (msg.role === "user") {
    return (
      <div className={s.userRow}>
        <div className={s.user}>{msg.content}</div>
      </div>
    );
  }
  return (
    <div className={s.answer}>
      {msg.chart && <CandleChart data={msg.chart.chart_data} symbol={msg.chart.display} signals={msg.chart.signals ?? []} />}
      <div className={s.answerText}>{renderMarkdown(msg.content)}</div>
      {msg.traceId && <div className={s.trace}>Reference {msg.traceId}</div>}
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

  const empty = messages.length === 0;

  return (
    <div data-onboarding="market-brain" className={s.shell}>
      <header className={s.header}>
        <h1 className={s.title}>Market Brain</h1>
        <div className={s.headerSide}>
          {!empty && (
            <button
              type="button"
              className="btn btn-secondary"
              style={{ minHeight: 36, fontSize: 14 }}
              onClick={() => {
                setMessages([]);
                conversationId.current = null;
                chat.reset();
              }}
            >
              New conversation
            </button>
          )}
          <LLMMetricsPanel />
        </div>
      </header>

      <div className={s.log} role="log" aria-live="polite" aria-label="Conversation">
        {empty ? (
          <div className={s.empty}>
            <h2 className={s.emptyTitle}>Ask about Indian equities.</h2>
            <p className={s.emptyLead}>A ticker's chart, its fundamentals, or your portfolio. Each answer lists the data and tools it used, and says so when it has nothing to go on.</p>
            <div className={s.suggestions} aria-label="Example questions">
              {CHIPS.map((c) => (
                <button key={c} type="button" className={s.suggestion} onClick={() => send(c)}>
                  {c}
                </button>
              ))}
              <button type="button" className={s.suggestion} onClick={() => send(PORTFOLIO_EXAMPLE)}>
                Review a sample portfolio
              </button>
            </div>
            <Disclaimer style={{ marginTop: 40, textAlign: "left" }} />
          </div>
        ) : (
          <div className={s.thread}>
            {messages.map((m) => <Bubble key={m.id} msg={m} />)}
            {chat.isPending && (
              <div role="status" className={s.thinking}>
                <span className={s.dots} aria-hidden="true"><i /><i /><i /></span>
                Looking it up
              </div>
            )}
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
            <Disclaimer style={{ marginTop: 8 }} />
          </div>
        )}
      </div>

      <form onSubmit={onSubmit} className={s.composerWrap}>
        <div className={s.composer}>
          <label htmlFor="chat-input" className={s.srOnly}>Your question</label>
          <textarea
            id="chat-input"
            ref={inputRef}
            value={input}
            rows={1}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={onKey}
            maxLength={4000}
            placeholder="Ask about a stock, a sector or your holdings"
            className={s.textarea}
          />
          <button type="submit" className={s.send} disabled={!input.trim() || chat.isPending} aria-label="Send">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <path d="M12 19V5M5 12l7-7 7 7" />
            </svg>
          </button>
        </div>
        <div className={s.hint}>Enter to send, Shift+Enter for a new line. AI can be wrong: check the sources before relying on an answer.</div>
      </form>
    </div>
  );
}
