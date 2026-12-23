import s from "./Wordmark.module.css";

export function Wordmark({ onDark = false }: { onDark?: boolean }) {
  return (
    <span className={`${s.wordmark} ${onDark ? s.onDark : ""}`}>
      <svg width="22" height="22" viewBox="0 0 22 22" aria-hidden="true">
        <rect width="22" height="22" rx="7" fill="var(--primary)" />
        <path d="M5.5 15.5h4v-4h3v-4h4" fill="none" stroke="#fff" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
      InvestEdge
    </span>
  );
}
