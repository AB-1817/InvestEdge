export type NavId = "home" | "chat" | "stocks" | "chart" | "news" | "backtest" | "trackrecord" | "portfolio" | "regime" | "earnings" | "radar";

export interface NavItem {
  id: NavId;
  path: string;
  label: string;
  group: "main" | "innovation";
}

export const NAV_ITEMS: NavItem[] = [
  { id: "home", path: "/", label: "Dashboard", group: "main" },
  { id: "chat", path: "/chat", label: "Market Brain", group: "main" },
  { id: "stocks", path: "/stocks", label: "Stocks Analysis", group: "main" },
  { id: "chart", path: "/chart", label: "Chart Intelligence", group: "main" },
  { id: "news", path: "/news", label: "News RAG", group: "main" },
  { id: "backtest", path: "/backtest", label: "Strategy Backtester", group: "innovation" },
  { id: "radar", path: "/radar", label: "Opportunity Radar", group: "innovation" },
  { id: "trackrecord", path: "/track-record", label: "Signal Track Record", group: "innovation" },
  { id: "portfolio", path: "/portfolio", label: "Portfolio", group: "innovation" },
  { id: "regime", path: "/regime", label: "Market Regime", group: "innovation" },
  { id: "earnings", path: "/earnings", label: "Earnings Predictor", group: "innovation" },
];

export const pathFor = (id: string): string => NAV_ITEMS.find((n) => n.id === id)?.path ?? "/";
export const idForPath = (path: string): NavId =>
  NAV_ITEMS.find((n) => (n.path === "/" ? path === "/" : path.startsWith(n.path)))?.id ?? "home";
