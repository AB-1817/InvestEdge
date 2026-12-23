import { useEffect, useRef, useState } from "react";
import { NavLink, useLocation } from "react-router-dom";
import { NAV_GROUPS, NAV_ITEMS, type NavId } from "../routes";
import { useTheme } from "../theme";
import s from "./Sidebar.module.css";

const ICONS: Record<NavId, string> = {
  home: "M4 11.5 12 5l8 6.5V20a1 1 0 0 1-1 1h-4.5v-6h-5v6H5a1 1 0 0 1-1-1z",
  chat: "M20 14.5a2 2 0 0 1-2 2H8.5L4 20V6a2 2 0 0 1 2-2h12a2 2 0 0 1 2 2z",
  stocks: "M4 20V10M10 20V4M16 20v-7M22 20H2",
  chart: "M3 17l5-6 4 3 5-7 4 4",
  news: "M5 4h11a1 1 0 0 1 1 1v14a2 2 0 0 0 2 2H6a2 2 0 0 1-2-2V5a1 1 0 0 1 1-1zM17 9h3v10a2 2 0 0 1-2 2M8 8h5M8 12h5M8 16h3",
  backtest: "M12 8v4l3 2M3.5 12a8.5 8.5 0 1 0 2.5-6M3 4v4h4",
  trackrecord: "M9 11l2.5 2.5L16 9M5 4h14v16H5z",
  portfolio: "M4 8h16v12H4zM9 8V5h6v3",
  regime: "M3 12h4l3-7 4 14 3-7h4",
  earnings: "M7 3v4M17 3v4M4 9h16M5 5h14v15H5zM9 14h2",
  radar: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM12 16a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM12 12l6-6",
};

function Icon({ d }: { d: string }) {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d={d} />
    </svg>
  );
}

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

interface Props {
  user: { name: string; email: string } | null;
  onSignOut: () => void;
}

export default function Sidebar({ user, onSignOut }: Props) {
  const { dark, toggle } = useTheme();
  const { pathname } = useLocation();
  const [open, setOpen] = useState(false);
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

  return (
    <>
      <div className={s.topbar}>
        <Wordmark />
        <button ref={menuRef} type="button" className={s.iconBtn} aria-label="Open navigation" aria-expanded={open} aria-controls="sidebar" onClick={() => setOpen(true)}>
          <Icon d="M4 7h16M4 12h16M4 17h16" />
        </button>
      </div>
      <div className={`${s.scrim} ${open ? s.open : ""}`} onClick={() => setOpen(false)} aria-hidden="true" />
      <aside id="sidebar" className={`${s.sidebar} ${open ? s.open : ""}`} aria-label="Primary">
        <div className={s.brand}>
          <Wordmark />
          {open && (
            <button type="button" className={s.iconBtn} aria-label="Close navigation" onClick={() => setOpen(false)}>
              <Icon d="M6 6l12 12M18 6 6 18" />
            </button>
          )}
        </div>
        <nav className={s.nav} aria-label="Sections">
          {NAV_GROUPS.map((g) => {
            const items = NAV_ITEMS.filter((n) => n.group === g.id);
            return (
              <div key={g.id} className={s.group} role="group" aria-label={g.label ?? "Overview"}>
                {g.label && <div className={s.groupLabel}>{g.label}</div>}
                {items.map((item) => (
                  <NavLink
                    key={item.id}
                    to={item.path}
                    end={item.path === "/"}
                    data-onboarding-nav={item.id}
                    className={({ isActive }) => `${s.link} ${isActive ? s.active : ""}`}
                  >
                    <Icon d={ICONS[item.id]} />
                    <span>{item.label}</span>
                  </NavLink>
                ))}
              </div>
            );
          })}
        </nav>
        <div className={s.footer}>
          <div className={s.footRow}>
            <button type="button" className={s.textBtn} onClick={() => window.startInvestEdgeOnboarding?.()}>
              Take the tour
            </button>
            <button type="button" className={s.iconBtn} role="switch" aria-checked={dark} aria-label="Dark mode" title={dark ? "Switch to light mode" : "Switch to dark mode"} onClick={toggle}>
              <Icon d={dark ? "M12 4V2M12 22v-2M4 12H2M22 12h-2M5.6 5.6 4.2 4.2M19.8 19.8l-1.4-1.4M5.6 18.4l-1.4 1.4M19.8 4.2l-1.4 1.4M12 16a4 4 0 1 0 0-8 4 4 0 0 0 0 8z" : "M20 14.5A8 8 0 0 1 9.5 4 8 8 0 1 0 20 14.5z"} />
            </button>
          </div>
          <div className={s.user}>
            <div className={s.avatar} aria-hidden="true">
              {(user?.name || "U").slice(0, 1).toUpperCase()}
            </div>
            <div className={s.who}>
              <div className={s.whoName} title={user?.email}>{user?.name || "Signed in"}</div>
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
