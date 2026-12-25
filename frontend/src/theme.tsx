import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { flushSync } from "react-dom";

interface ThemeValue {
  dark: boolean;
  toggle: () => void;
}

export const ThemeContext = createContext<ThemeValue>({ dark: false, toggle: () => {} });
export const useTheme = () => useContext(ThemeContext);

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [dark, setDark] = useState(() => localStorage.getItem("theme") === "dark");
  useEffect(() => {
    document.documentElement.setAttribute("data-theme", dark ? "dark" : "light");
    localStorage.setItem("theme", dark ? "dark" : "light");
  }, [dark]);
  const value = useMemo(() => {
    const toggle = () => {
      const next = !dark;
      const apply = () => {
        document.documentElement.setAttribute("data-theme", next ? "dark" : "light");
        flushSync(() => setDark(next));
      };
      // Crossfade the switch where the browser supports it and the reader hasn't asked for less motion.
      const doc = document as Document & { startViewTransition?: (cb: () => void) => unknown };
      const still = typeof window.matchMedia === "function" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      if (doc.startViewTransition && !still) doc.startViewTransition(apply);
      else apply();
    };
    return { dark, toggle };
  }, [dark]);
  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>;
}
