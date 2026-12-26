import { useId, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import { useSettled } from "../../lib/symbol";
import { useFindSymbol, useSymbolSearch } from "../../queries";
import css from "./search.module.css";
import s from "./ui.module.css";

interface Props {
  onSubmit: (symbol: string) => void;
  busy?: boolean;
  picks?: readonly string[];
  picksLabel?: string;
  placeholder?: string;
  submitLabel?: string;
}

/** Find a company by symbol or name. Typing a full symbol and pressing Enter always works, even if the list is down. */
export default function SymbolSearch({ onSubmit, busy, picks = [], picksLabel = "Quick picks", placeholder = "Company name or NSE symbol", submitLabel = "Analyze" }: Props) {
  const [value, setValue] = useState("");
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(-1);
  const [missing, setMissing] = useState(false);
  const find = useFindSymbol();
  const id = useId();
  const box = useRef<HTMLDivElement>(null);
  const q = useSymbolSearch(useSettled(value.trim()));
  const results = open && value.trim() ? (q.data?.results ?? []) : [];
  const expanded = results.length > 0;

  function choose(symbol: string) {
    setValue(symbol);
    setOpen(false);
    setActive(-1);
    onSubmit(symbol);
  }
  async function submit(e: FormEvent) {
    e.preventDefault();
    const symbol = results[active]?.symbol ?? (await find(value));
    if (symbol) choose(symbol);
    else setMissing(value.trim() !== "");
  }
  function onKey(e: KeyboardEvent) {
    if (e.key === "Escape") setOpen(false);
    if (!expanded || (e.key !== "ArrowDown" && e.key !== "ArrowUp")) return;
    e.preventDefault();
    const step = e.key === "ArrowDown" ? 1 : -1;
    setActive((a) => (a + step + results.length + (a < 0 && step < 0 ? 1 : 0)) % results.length);
  }

  return (
    <div className={css.wrap} ref={box} onBlur={(e) => { if (!box.current?.contains(e.relatedTarget)) setOpen(false); }}>
      <form onSubmit={submit} className={css.form} role="search">
        <label htmlFor={id} className={s.srOnly}>Company name or NSE symbol</label>
        <div className={css.field}>
          <input
            id={id}
            className="input"
            role="combobox"
            aria-expanded={expanded}
            aria-controls={`${id}-list`}
            aria-autocomplete="list"
            aria-activedescendant={active >= 0 && expanded ? `${id}-${active}` : undefined}
            value={value}
            onChange={(e) => { setValue(e.target.value); setOpen(true); setActive(-1); setMissing(false); }}
            onFocus={() => setOpen(true)}
            onKeyDown={onKey}
            placeholder={placeholder}
            autoComplete="off"
            spellCheck={false}
          />
          <ul id={`${id}-list`} role="listbox" aria-label="Matching companies" className={css.list} hidden={!expanded}>
            {results.map((r, i) => (
              <li key={r.symbol} id={`${id}-${i}`} role="option" aria-selected={i === active} className={css.option}
                onMouseEnter={() => setActive(i)} onMouseDown={(e) => { e.preventDefault(); choose(r.symbol); }}>
                <b>{r.symbol}</b><span>{r.name}</span>
              </li>
            ))}
          </ul>
        </div>
        <button type="submit" className="btn btn-primary" disabled={!value.trim() || busy}>{busy ? "Loading…" : submitLabel}</button>
      </form>
      {missing && <p role="alert" className={css.none}>No NSE company matches “{value.trim()}”.</p>}
      {picks.length > 0 && (
        <div className={css.picks} role="group" aria-label={picksLabel}>
          {picks.map((p) => <button key={p} type="button" className={css.pick} onClick={() => choose(p)}>{p}</button>)}
        </div>
      )}
    </div>
  );
}
