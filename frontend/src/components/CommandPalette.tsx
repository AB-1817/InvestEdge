import { useEffect, useId, useMemo, useRef, useState, type KeyboardEvent } from "react";
import { useNavigate } from "react-router-dom";
import { companyPath, recentCompanies, useSettled } from "../lib/symbol";
import { useFindSymbol, useSymbolSearch } from "../queries";
import { NAV_ITEMS } from "../routes";
import { useFundSearch } from "./funds/api";
import { fundPath } from "./funds/words";
import css from "./ui/search.module.css";

interface Item { key: string; group: "Companies" | "Funds" | "Recent" | "Pages"; title: string; sub: string; path: string }

/** Jump to any company or screen from the keyboard. */
export default function CommandPalette({ open, onClose }: { open: boolean; onClose: () => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  const list = useRef<HTMLUListElement>(null);
  const [value, setValue] = useState("");
  const [active, setActive] = useState(0);
  const navigate = useNavigate();
  const id = useId();
  const typed = value.trim();
  const settled = useSettled(typed);
  const search = useSymbolSearch(settled);
  const funds = useFundSearch(open ? settled : "");
  const find = useFindSymbol();
  const current = !typed || (settled === typed && !search.isPlaceholderData && !search.isFetching);

  useEffect(() => {
    const d = ref.current;
    if (!d) return;
    if (open && !d.open) {
      setValue("");
      setActive(0);
      d.showModal();
    } else if (!open && d.open) d.close();
  }, [open]);

  const items = useMemo<Item[]>(() => {
    const needle = typed.toLowerCase();
    const companies: Item[] = typed
      ? (search.data?.results ?? []).map((r) => ({ key: `c-${r.symbol}`, group: "Companies", title: r.symbol, sub: r.name ?? "", path: companyPath(r.symbol) }))
      : open ? recentCompanies().slice(0, 5).map((c) => ({ key: `r-${c}`, group: "Recent", title: c, sub: "Company page", path: companyPath(c) })) : [];
    const pages: Item[] = NAV_ITEMS.filter((n) => !needle || `${n.label} ${n.blurb}`.toLowerCase().includes(needle))
      .map((n) => ({ key: `p-${n.id}`, group: "Pages", title: n.label, sub: n.blurb, path: n.path }));
    const matches: Item[] = typed
      ? (funds.data?.results ?? []).slice(0, 5).map((f) => ({ key: `f-${f.code}`, group: "Funds", title: f.name, sub: f.category, path: fundPath(f.code) })) : [];
    return [...companies, ...matches, ...pages];
  }, [typed, search.data, funds.data, open]);

  function go(path: string | undefined) {
    if (!path) return;
    onClose();
    navigate(path);
  }
  async function enter() {
    // The list on screen can lag behind the typing, so only trust it once it is for this text.
    if (current && items[active]) return go(items[active].path);
    const page = items.find((i) => i.group === "Pages" && i.title.toLowerCase().startsWith(typed.toLowerCase()));
    if (page) return go(page.path);
    const symbol = await find(typed);
    if (symbol) go(companyPath(symbol));
  }
  function onKey(e: KeyboardEvent) {
    if (e.key === "Enter") {
      e.preventDefault();
      void enter();
    } else if ((e.key === "ArrowDown" || e.key === "ArrowUp") && items.length) {
      e.preventDefault();
      const next = (active + (e.key === "ArrowDown" ? 1 : -1) + items.length) % items.length;
      setActive(next);
      list.current?.querySelectorAll('[role="option"]')[next]?.scrollIntoView({ block: "nearest" });
    }
  }

  return (
    <dialog ref={ref} className={css.palette} aria-label="Go to a company, fund or page" onClose={onClose} onClick={(e) => { if (e.target === ref.current) onClose(); }}>
      <input className={css.paletteInput} autoFocus role="combobox" aria-expanded="true" aria-controls={`${id}-l`} aria-label="Search companies, funds and pages"
        aria-activedescendant={items[active] ? `${id}-${active}` : undefined} placeholder="Search companies, funds and pages" autoComplete="off" spellCheck={false}
        value={value} onChange={(e) => { setValue(e.target.value); setActive(0); }} onKeyDown={onKey} />
      <ul ref={list} id={`${id}-l`} role="listbox" aria-label="Results" className={css.paletteList}>
        {items.map((it, i) => (
          <li key={it.key} role="presentation">
            {it.group !== items[i - 1]?.group && <div className={css.groupName}>{it.group}</div>}
            <div id={`${id}-${i}`} role="option" aria-selected={i === active} className={css.option} onMouseMove={() => setActive(i)} onClick={() => go(it.path)}>
              <b>{it.title}</b><span>{it.sub}</span>
            </div>
          </li>
        ))}
      </ul>
      {items.length === 0 && !search.isFetching && (
        <p className={css.none}>{search.isError ? "Company search is unavailable. Type a full NSE symbol and press Enter." : `Nothing matches “${typed}”.`}</p>
      )}
      <p className={css.hint}>Arrow keys to move, Enter to open, Esc to close</p>
    </dialog>
  );
}
