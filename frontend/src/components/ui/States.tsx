import type { ReactNode } from "react";
import { type Unavailable } from "../../api";
import { formatAsOf } from "../../lib/format";
import s from "./ui.module.css";

export function Loading({ label = "Loading" }: { label?: string }) {
  return (
    <div className={s.state} role="status" aria-live="polite">
      <div className={s.spinner} aria-hidden="true" />
      <span>{label}…</span>
    </div>
  );
}

export function ErrorState({ message, requestId, onRetry }: { message: string; requestId?: string | null; onRetry?: () => void }) {
  return (
    <div className={`${s.state} ${s.error}`} role="alert">
      <span className={s.title}>Something went wrong</span>
      <span>{message}</span>
      {requestId && <span className={s.muted}>Reference: {requestId}</span>}
      {onRetry && (
        <button type="button" className={s.retry} onClick={onRetry}>
          Try again
        </button>
      )}
    </div>
  );
}

export function UnavailableState({ info, what }: { info?: Pick<Unavailable, "source" | "as_of" | "reason"> | null; what?: string }) {
  const checked = formatAsOf(info?.as_of);
  return (
    <div className={s.state} role="status" data-testid="unavailable">
      <span className={s.title}>Data unavailable{what ? `: ${what}` : ""}</span>
      {info?.reason && <span>{info.reason}</span>}
      <span className={s.muted}>
        {info?.source ? `Source: ${info.source}` : "No data source responded"}
        {checked ? ` · checked ${checked}` : ""}
      </span>
    </div>
  );
}

export function EmptyState({ title, hint }: { title: string; hint?: string }) {
  return (
    <div className={s.state} role="status" data-testid="empty">
      <span className={s.title}>{title}</span>
      {hint && <span className={s.muted}>{hint}</span>}
    </div>
  );
}

export function Provenance({ source, asOf }: { source?: string | null; asOf?: string | null }) {
  const t = formatAsOf(asOf);
  if (!source && !t) return null;
  return (
    <span className={s.provenance}>
      {source ? `Source: ${source}` : ""}
      {source && t ? " · " : ""}
      {t ? `as of ${t}` : ""}
    </span>
  );
}

export function SkipLink({ target }: { target: string }) {
  return (
    <a className={s.skip} href={`#${target}`}>
      Skip to main content
    </a>
  );
}

export function VisuallyHidden({ children }: { children: ReactNode }) {
  return <span className={s.srOnly}>{children}</span>;
}
