import { useId, useRef, useState, type KeyboardEvent } from "react";
import { useSettled } from "../../lib/symbol";
import s from "../ui/ui.module.css";
import search from "../ui/search.module.css";
import { useFundSearch, type FundBrief } from "./api";
import css from "./funds.module.css";

/** Find a fund by name. Unlike a stock symbol, free text never opens a fund by itself: one has to be picked. */
export default function FundSearch({ onPick, inline, autoFocus }: { onPick: (f: FundBrief) => void; inline?: boolean; autoFocus?: boolean }) {
  const [value, setValue] = useState("");
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const box = useRef<HTMLDivElement>(null);
  const id = useId();
  const typed = value.trim();
  const settled = useSettled(typed);
  const q = useFundSearch(settled);
  const current = settled === typed && !q.isFetching;
  const results = open && typed.length > 1 ? (q.data?.results ?? []) : [];

  function choose(f: FundBrief | undefined) {
    if (!f) return;
    setOpen(false);
    setValue("");
    onPick(f);
  }
  function onKey(e: KeyboardEvent) {
    if (e.key === "Enter") {
      e.preventDefault();
      if (current) choose(results[active]);
    } else if (e.key === "Escape" && results.length) {
      e.preventDefault();       // close the list, not the dialog around it
      setOpen(false);
    } else if ((e.key === "ArrowDown" || e.key === "ArrowUp") && results.length) {
      e.preventDefault();
      setActive((a) => (a + (e.key === "ArrowDown" ? 1 : -1) + results.length) % results.length);
    }
  }
  return (
    <div className={css.search} ref={box} onBlur={(e) => { if (!box.current?.contains(e.relatedTarget)) setOpen(false); }}>
      <label htmlFor={id} className={s.srOnly}>Fund name</label>
      <input id={id} className="input" role="combobox" aria-expanded={results.length > 0} aria-controls={`${id}-list`} aria-autocomplete="list" autoFocus={autoFocus}
        aria-activedescendant={results[active] ? `${id}-${active}` : undefined} placeholder="Fund name, such as Parag Parikh Flexi Cap" autoComplete="off" spellCheck={false}
        value={value} onChange={(e) => { setValue(e.target.value); setOpen(true); setActive(0); }} onFocus={() => setOpen(true)} onKeyDown={onKey} />
      <ul id={`${id}-list`} role="listbox" aria-label="Matching funds" className={`${search.list} ${inline ? css.inlineList : ""}`} hidden={!results.length}>
        {results.map((r, i) => (
          <li key={r.code} id={`${id}-${i}`} role="option" aria-selected={i === active} className={css.option}
            onMouseEnter={() => setActive(i)} onMouseDown={(e) => { e.preventDefault(); choose(r); }}>
            <b>{r.name}</b><span>{r.category}</span>
          </li>
        ))}
      </ul>
      {typed.length > 1 && current && q.isSuccess && !q.data.results?.length && <p role="status" className={css.searchNote}>No fund matches “{typed}”.</p>}
      {q.isError && <p role="alert" className={css.searchNote}>Fund search isn't available right now. {q.error.message}</p>}
    </div>
  );
}
