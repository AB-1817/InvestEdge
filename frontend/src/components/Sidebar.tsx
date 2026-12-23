import { useEffect, useRef, useState } from "react";
import { NavLink, useLocation } from "react-router-dom";
import { NAV_ITEMS, type NavId } from "../routes";
import { useTheme } from "../theme";
import s from "./Sidebar.module.css";

const ICONS: Record<NavId, string> = {
  home: "M3 3h7v7H3zM14 3h7v7h-7zM14 14h7v7h-7zM3 14h7v7H3z",
  chat: "M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z",
  stocks: "M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20zM12 18a6 6 0 1 0 0-12 6 6 0 0 0 0 12zM12 14a2 2 0 1 0 0-4 2 2 0 0 0 0 4z",
  chart: "M22 12h-4l-3 9L9 3l-3 9H2",
  news: "M4 19.5A2.5 2.5 0 0 1 6.5 17H20M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2zM10 10h6M10 14h6",
  backtest: "M22 12h-4l-3 9L9 3l-3 9H2M12 17v-4",
  trackrecord: "M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z",
  portfolio: "M4 7h16a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V9a2 2 0 0 1 2-2zM16 21V5a2 2 0 0 0-2-2h-4a2 2 0 0 0-2 2v16",
  regime: "M12 2L2 7l10 5 10-5-10-5zM2 17l10 5 10-5M2 12l10 5 10-5",
  earnings: "M18 20V10M12 20V4M6 20v-6",
  radar: "M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20zM12 12l6-6M12 2v2M2 12h2",
};

function Icon({ id }: { id: NavId }) {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d={ICONS[id]} />
    </svg>
  );
}

interface Props {
  user: { name: string; email: string } | null;
  onSignOut: () => void;
}

export default function Sidebar({ user, onSignOut }: Props) {
  const { dark, toggle } = useTheme();
  const { pathname } = useLocation();
  const [open, setOpen] = useState(false);
  const [innovOpen, setInnovOpen] = useState(true);
  const menuRef = useRef<HTMLButtonElement>(null);

  useEffect(() => setOpen(false), [pathname]);
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setOpen(false);
        menuRef.current?.focus();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open]);

  const link = (item: (typeof NAV_ITEMS)[number]) => (
    <NavLink
      key={item.id}
      to={item.path}
      end={item.path === "/"}
      data-onboarding-nav={item.id}
      className={({ isActive }) => `${s.link} ${isActive ? s.active : ""}`}
    >
      <Icon id={item.id} />
      <span>{item.label}</span>
    </NavLink>
  );

  return (
    <>
      <div className={s.topbar}>
        <button ref={menuRef} type="button" className={s.menu} aria-label="Open navigation" aria-expanded={open} aria-controls="sidebar" onClick={() => setOpen(true)}>
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
            <path d="M3 6h18M3 12h18M3 18h18" />
          </svg>
        </button>
        <span className={s.name}>InvestEdge</span>
      </div>
      <div className={`${s.scrim} ${open ? s.open : ""}`} onClick={() => setOpen(false)} aria-hidden="true" />
      <aside id="sidebar" className={`${s.sidebar} ${open ? s.open : ""}`} aria-label="Primary">
        <div className={s.brand}>
          <div>
            <div className={s.name}>InvestEdge</div>
            <div className={s.tag}>Research tools for Indian equities</div>
          </div>
          {open && (
            <button type="button" className={s.menu} aria-label="Close navigation" onClick={() => setOpen(false)}>
              ✕
            </button>
          )}
        </div>
        <nav className={s.nav} aria-label="Sections">
          {NAV_ITEMS.filter((n) => n.group === "main").map(link)}
          <button type="button" className={`${s.link} ${s.sectionBtn}`} aria-expanded={innovOpen} onClick={() => setInnovOpen((o) => !o)}>
            <span>Innovation</span>
            <span aria-hidden="true">{innovOpen ? "▾" : "▸"}</span>
          </button>
          {innovOpen && NAV_ITEMS.filter((n) => n.group === "innovation").map(link)}
        </nav>
        <div className={s.footer}>
          <button type="button" className={s.btn} onClick={() => window.startInvestEdgeOnboarding?.()}>
            <span>How to use</span>
            <span aria-hidden="true">Tour</span>
          </button>
          <button type="button" className={s.btn} role="switch" aria-checked={dark} onClick={toggle}>
            <span>{dark ? "Light mode" : "Dark mode"}</span>
          </button>
          <div className={s.user}>
            <div className={s.avatar} aria-hidden="true">
              {(user?.name || "U").slice(0, 2).toUpperCase()}
            </div>
            <div className={s.who}>
              <div>{user?.name || "Investor"}</div>
              <button type="button" className={s.signout} onClick={onSignOut}>
                Sign out
              </button>
            </div>
          </div>
        </div>
      </aside>
    </>
  );
}
