export type NavId = "home" | "chat" | "company" | "funds" | "ipos" | "news" | "backtest" | "trackrecord" | "portfolio" | "regime" | "earnings" | "radar";

export interface NavItem {
  id: NavId;
  path: string;
  label: string;
  group: NavGroup;
  /** One line on what the screen is for; used on the dashboard. */
  blurb: string;
}

/** Grouped by what someone is doing, not by how the feature was built. */
export type NavGroup = "home" | "research" | "test" | "own";
export const NAV_GROUPS: { id: NavGroup; label: string | null }[] = [
  { id: "home", label: null },
  { id: "research", label: "Research" },
  { id: "test", label: "Test an idea" },
  { id: "own", label: "Your holdings" },
];

export const NAV_ITEMS: NavItem[] = [
  { id: "home", path: "/", label: "Dashboard", group: "home", blurb: "Indices, today's summary and the latest filings." },
  { id: "chat", path: "/chat", label: "Market Brain", group: "research", blurb: "Ask a question; answers cite the sources they used." },
  { id: "radar", path: "/radar", label: "Opportunity Radar", group: "research", blurb: "What listed companies just told the exchange." },
  { id: "company", path: "/company", label: "Companies", group: "research", blurb: "Price, indicators, fundamentals, headlines and filings for one company." },
  { id: "funds", path: "/funds", label: "Mutual funds", group: "research", blurb: "Every open fund, how it compares with its category, and the ones you hold." },
  { id: "ipos", path: "/ipos", label: "IPOs", group: "research", blurb: "Issues opening soon and drafts filed with SEBI, read from the documents." },
  { id: "news", path: "/news", label: "News", group: "research", blurb: "Recent headlines and questions answered from them." },
  { id: "backtest", path: "/backtest", label: "Strategy Backtester", group: "test", blurb: "Run a trading rule over past prices, costs included." },
  { id: "trackrecord", path: "/track-record", label: "Track record", group: "test", blurb: "Every signal this app has shown, and what happened next." },
  { id: "earnings", path: "/earnings", label: "Earnings setup", group: "test", blurb: "A rule-based score of the setup before results. Not a forecast." },
  { id: "regime", path: "/regime", label: "Market regime", group: "test", blurb: "The Nifty 50's phase from moving averages, RSI and ATR." },
  { id: "portfolio", path: "/portfolio", label: "Portfolio", group: "own", blurb: "P&L, risk and indicator readings for holdings you enter." },
];

export const pathFor = (id: string): string => NAV_ITEMS.find((n) => n.id === id)?.path ?? "/";
export const idForPath = (path: string): NavId =>
  NAV_ITEMS.find((n) => (n.path === "/" ? path === "/" : path.startsWith(n.path)))?.id ?? "home";
