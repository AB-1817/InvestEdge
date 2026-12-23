import { useId, useState, type FormEvent } from "react";
import s from "./ui.module.css";

interface Props {
  onSubmit: (symbol: string) => void;
  busy?: boolean;
  picks?: readonly string[];
  placeholder?: string;
  submitLabel?: string;
}

/** Symbol entry with optional quick picks. Normalises to upper case, trims, ignores empty input. */
export default function SymbolSearch({ onSubmit, busy, picks = [], placeholder = "Enter NSE symbol (e.g. RELIANCE)", submitLabel = "Analyze" }: Props) {
  const [value, setValue] = useState("");
  const id = useId();
  const submit = (e: FormEvent) => {
    e.preventDefault();
    const v = value.trim().toUpperCase();
    if (v) onSubmit(v);
  };
  return (
    <div style={{ marginBottom: 20 }}>
      <form onSubmit={submit} style={{ display: "flex", gap: 12, flexWrap: "wrap" }}>
        <label htmlFor={id} className={s.srOnly}>
          NSE symbol
        </label>
        <input
          id={id}
          value={value}
          onChange={(e) => setValue(e.target.value.toUpperCase())}
          placeholder={placeholder}
          autoComplete="off"
          style={{ flex: "1 1 220px", padding: "11px 16px", minHeight: 44, borderRadius: 10, border: "1px solid var(--border)", background: "var(--bg-elevated)", color: "var(--text-primary)", fontSize: 14 }}
        />
        <button type="submit" disabled={!value.trim() || busy} style={{ padding: "11px 24px", minHeight: 44, borderRadius: 10, border: "none", background: "var(--primary)", color: "#fff", fontSize: 14, fontWeight: 600, cursor: "pointer" }}>
          {busy ? "Working…" : submitLabel}
        </button>
      </form>
      {picks.length > 0 && (
        <div style={{ display: "flex", flexWrap: "wrap", gap: 8, marginTop: 12 }} role="group" aria-label="Quick picks">
          {picks.map((p) => (
            <button
              key={p}
              type="button"
              onClick={() => {
                setValue(p);
                onSubmit(p);
              }}
              style={{ padding: "6px 14px", minHeight: 36, borderRadius: 20, border: "1px solid var(--border)", background: "var(--bg-elevated)", color: "var(--text-secondary)", fontSize: 12, cursor: "pointer" }}
            >
              {p}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
