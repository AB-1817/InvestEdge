import { useEffect, useId, useLayoutEffect, useRef, useState, type CSSProperties } from "react";
import { Link, NavLink, useLocation } from "react-router-dom";
import { NAV_GROUPS, NAV_ITEMS, type NavGroup, type NavId } from "../routes";
import { useTheme } from "../theme";
import CommandPalette from "./CommandPalette";
import s from "./TopNav.module.css";
import { Wordmark } from "./Wordmark";

export const ICONS: Record<NavId, string> = {
  home: "M4 11.5 12 5l8 6.5V20a1 1 0 0 1-1 1h-4.5v-6h-5v6H5a1 1 0 0 1-1-1z",
  chat: "M20 14.5a2 2 0 0 1-2 2H8.5L4 20V6a2 2 0 0 1 2-2h12a2 2 0 0 1 2 2z",
  company: "M3 17l5-6 4 3 5-7 4 4",
  funds: "M12 3v9h9M20 15.5A9 9 0 1 1 8.5 4",
  ipos: "M5 21V4M5 5h13l-3 4 3 4H5",
  news: "M5 4h11a1 1 0 0 1 1 1v14a2 2 0 0 0 2 2H6a2 2 0 0 1-2-2V5a1 1 0 0 1 1-1zM17 9h3v10a2 2 0 0 1-2 2M8 8h5M8 12h5M8 16h3",
  backtest: "M12 8v4l3 2M3.5 12a8.5 8.5 0 1 0 2.5-6M3 4v4h4",
  trackrecord: "M9 11l2.5 2.5L16 9M5 4h14v16H5z",
  portfolio: "M4 8h16v12H4zM9 8V5h6v3",
  regime: "M3 12h4l3-7 4 14 3-7h4",
  earnings: "M7 3v4M17 3v4M4 9h16M5 5h14v15H5zM9 14h2",
  radar: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM12 16a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM12 12l6-6",
};

export function Icon({ d, size = 18 }: { d: string; size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d={d} />
    </svg>
  );
}

const SUN = "M12 4V2M12 22v-2M4 12H2M22 12h-2M5.6 5.6 4.2 4.2M19.8 19.8l-1.4-1.4M5.6 18.4l-1.4 1.4M19.8 4.2l-1.4 1.4M12 16a4 4 0 1 0 0-8 4 4 0 0 0 0 8z";
const MOON = "M20 14.5A8 8 0 0 1 9.5 4 8 8 0 1 0 20 14.5z";
const CHEVRON = "M6 9l6 6 6-6";

/** Groups with one screen are links in the bar; groups with several open a panel. */
const BAR = NAV_GROUPS.map((g) => ({ ...g, items: NAV_ITEMS.filter((n) => n.group === g.id) }));

interface Props {
  user: { name: string; email: string } | null;
  onSignOut: () => void;
}

function useDismiss(open: boolean, close: () => void, ref: React.RefObject<HTMLElement | null>) {
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && close();
    const onDown = (e: PointerEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) close();
    };
    window.addEventListener("keydown", onKey);
    window.addEventListener("pointerdown", onDown);
    return () => {
      window.removeEventListener("keydown", onKey);
      window.removeEventListener("pointerdown", onDown);
    };
  }, [open, close, ref]);
}

/** Where the active tab sits inside the pill, so one highlight can travel between destinations. */
function useActiveMark(pathname: string) {
  const ref = useRef<HTMLUListElement>(null);
  const [mark, setMark] = useState<{ x: number; y: number; w: number; h: number } | null>(null);
  const [ready, setReady] = useState(false);
  useLayoutEffect(() => {
    const ul = ref.current;
    if (!ul) return;
    const measure = () => {
      const a = ul.querySelector<HTMLElement>(`.${s.tabActive}`);
      const base = ul.parentElement?.getBoundingClientRect();
      if (!a || !base) return setMark(null);
      const r = a.getBoundingClientRect();
      setMark(r.width ? { x: r.left - base.left, y: r.top - base.top, w: r.width, h: r.height } : null);
    };
    measure();
    // Slide only after the first placement, so the highlight doesn't fly in from the edge on load.
    const raf = requestAnimationFrame(() => setReady(true));
    const ro = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(measure);
    ro?.observe(ul);
    void document.fonts?.ready.then(measure);
    return () => {
      cancelAnimationFrame(raf);
      ro?.disconnect();
    };
  }, [pathname]);
  return { ref, mark, ready };
}

export default function TopNav({ user, onSignOut }: Props) {
  const { dark, toggle } = useTheme();
  const { pathname } = useLocation();
  const [menu, setMenu] = useState<NavGroup | "account" | "mobile" | null>(null);
  const [searching, setSearching] = useState(false);
  const barRef = useRef<HTMLElement>(null);
  const panelId = useId();
  const close = () => setMenu(null);

  const active = useActiveMark(pathname);

  useEffect(() => setMenu(null), [pathname]);
  useEffect(() => {
    const onKey = (e: globalThis.KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && !e.altKey && !e.shiftKey && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setMenu(null);
        setSearching((o) => !o);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);
  useDismiss(menu !== null, close, barRef);

  const groupActive = (items: typeof NAV_ITEMS) => items.some((n) => (n.path === "/" ? pathname === "/" : pathname.startsWith(n.path)));
  const initial = (user?.name || "U").slice(0, 1).toUpperCase();

  return (
    <header ref={barRef} className={s.header}>
      <div className={s.bar}>
        <Link to="/" className={s.brand} aria-label="InvestEdge dashboard">
          <Wordmark />
        </Link>

        <nav className={s.center} aria-label="Primary">
          <span
            aria-hidden="true"
            className={`${s.mark} ${active.ready ? s.markReady : ""}`}
            style={
              active.mark
                ? ({ "--x": `${active.mark.x}px`, "--y": `${active.mark.y}px`, width: active.mark.w, height: active.mark.h } as CSSProperties)
                : { opacity: 0 }
            }
          />
          <ul ref={active.ref} className={s.pill}>
            {BAR.map((g) =>
              g.items.length === 1 ? (
                <li key={g.id}>
                  <NavLink
                    to={g.items[0]!.path}
                    end={g.items[0]!.path === "/"}
                    data-onboarding-nav={g.items[0]!.id}
                    className={({ isActive }) => `${s.tab} ${isActive ? s.tabActive : ""}`}
                  >
                    {g.items[0]!.label}
                  </NavLink>
                </li>
              ) : (
                <li key={g.id} className={s.dropWrap}>
                  <button
                    type="button"
                    className={`${s.tab} ${groupActive(g.items) ? s.tabActive : ""} ${menu === g.id ? s.tabOpen : ""}`}
                    aria-expanded={menu === g.id}
                    aria-controls={`${panelId}-${g.id}`}
                    data-onboarding-holds={g.items.map((i) => i.id).join(" ")}
                    onClick={() => setMenu(menu === g.id ? null : g.id)}
                  >
                    {g.label}
                    <span className={s.chev}><Icon d={CHEVRON} size={14} /></span>
                  </button>
                  <div id={`${panelId}-${g.id}`} className={`${s.panel} ${menu === g.id ? s.panelOpen : ""}`} hidden={menu !== g.id}>
                    <ul className={s.panelGrid}>
                      {g.items.map((item) => (
                        <li key={item.id}>
                          <NavLink to={item.path} data-onboarding-nav={item.id} className={({ isActive }) => `${s.item} ${isActive ? s.itemActive : ""}`}>
                            <span className={s.itemIcon}><Icon d={ICONS[item.id]} /></span>
                            <span>
                              <span className={s.itemLabel}>{item.label}</span>
                              <span className={s.itemBlurb}>{item.blurb}</span>
                            </span>
                          </NavLink>
                        </li>
                      ))}
                    </ul>
                  </div>
                </li>
              ),
            )}
          </ul>
        </nav>

        <div className={s.right}>
          <button type="button" className={s.search} aria-label="Search companies, funds and pages" aria-keyshortcuts="Control+K Meta+K" onClick={() => { close(); setSearching(true); }}>
            <Icon d="M11 18a7 7 0 1 0 0-14 7 7 0 0 0 0 14zM20 20l-4-4" />
            <span>Search</span>
            <kbd>Ctrl K</kbd>
          </button>
          <button type="button" className={s.iconBtn} role="switch" aria-checked={dark} aria-label="Dark mode" title={dark ? "Switch to light mode" : "Switch to dark mode"} onClick={toggle}>
            <Icon d={dark ? SUN : MOON} />
          </button>
          <div className={s.dropWrap}>
            <button type="button" className={s.avatar} aria-label="Account" aria-expanded={menu === "account"} aria-controls={`${panelId}-account`} onClick={() => setMenu(menu === "account" ? null : "account")}>
              {initial}
            </button>
            <div id={`${panelId}-account`} className={`${s.panel} ${s.accountPanel} ${menu === "account" ? s.panelOpen : ""}`} hidden={menu !== "account"}>
              <div className={s.who}>
                <div className={s.whoName}>{user?.name || "Signed in"}</div>
                {user?.email && <div className={s.whoEmail}>{user.email}</div>}
              </div>
              <button type="button" className={s.menuRow} onClick={() => { close(); window.startInvestEdgeOnboarding?.(); }}>Take the tour</button>
              <Link to="/terms" className={s.menuRow}>Terms and privacy</Link>
              <button type="button" className={s.menuRow} onClick={onSignOut}>Sign out</button>
            </div>
          </div>
          <button type="button" className={`${s.iconBtn} ${s.burger}`} aria-label={menu === "mobile" ? "Close navigation" : "Open navigation"} aria-expanded={menu === "mobile"} aria-controls={`${panelId}-mobile`} onClick={() => setMenu(menu === "mobile" ? null : "mobile")}>
            <Icon d={menu === "mobile" ? "M6 6l12 12M18 6 6 18" : "M4 7h16M4 12h16M4 17h16"} />
          </button>
        </div>
      </div>

      <div id={`${panelId}-mobile`} className={s.sheet} hidden={menu !== "mobile"}>
        <nav aria-label="All sections">
          {BAR.map((g) => (
            <div key={g.id} className={s.sheetGroup}>
              {g.label && <div className={s.sheetLabel}>{g.label}</div>}
              {g.items.map((item) => (
                <NavLink key={item.id} to={item.path} end={item.path === "/"} className={({ isActive }) => `${s.sheetLink} ${isActive ? s.itemActive : ""}`}>
                  <Icon d={ICONS[item.id]} />
                  {item.label}
                </NavLink>
              ))}
            </div>
          ))}
        </nav>
      </div>
      <CommandPalette open={searching} onClose={() => setSearching(false)} />
    </header>
  );
}
