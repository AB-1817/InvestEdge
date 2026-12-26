import { useQuery } from "@tanstack/react-query";
import { apiFetch, isUnavailable, type Unavailable } from "./api";
import { baseSymbol, isSymbol } from "./lib/symbol";

export interface IndexQuote {
  price: number;
  change_pct: number;
  source: string;
  as_of: string;
}
export type IndexResult = IndexQuote | Unavailable;
export type NiftyRange = "1mo" | "6mo" | "1y";
export interface NiftyHistory {
  symbol: string;
  range: NiftyRange;
  points: { date: string; close: number }[];
  last_close: number;
  day_change_pct: number;
  range_change_pct: number;
  source: string;
  as_of: string;
}
/** Public: daily Nifty 50 closes for the landing page. */
export const useNiftyHistory = (range: NiftyRange) =>
  useQuery({
    queryKey: ["nifty-history", range],
    queryFn: ({ signal }) => apiFetch<NiftyHistory | Unavailable>(`/api/market/nifty-history?range=${range}`, { signal }),
    staleTime: 5 * 60_000,
  });

export interface Indices {
  nifty?: IndexResult;
  sensex?: IndexResult;
  banknifty?: IndexResult;
}

export interface NewsArticle {
  title: string;
  publisher?: string;
  symbol?: string;
  link?: string;
  time?: string;
  source?: string;
}
export interface NewsFeed {
  articles: NewsArticle[];
  total?: number;
  source?: string;
  as_of?: string;
}
export interface NewsStream {
  text?: string;
  source?: string;
  as_of?: string;
}

export const useIndices = () => useQuery({ queryKey: ["indices"], queryFn: ({ signal }) => apiFetch<Indices>("/api/market/indices", { signal }), refetchInterval: 60_000 });
export const useNews = (limit?: number) =>
  useQuery({ queryKey: ["news"], queryFn: ({ signal }) => apiFetch<NewsFeed>("/api/news", { signal }), select: (d: NewsFeed) => (limit && !isUnavailable(d) && Array.isArray(d.articles) ? { ...d, articles: d.articles.slice(0, limit) } : d) });
export const useNewsStream = () => useQuery({ queryKey: ["news-stream"], queryFn: ({ signal }) => apiFetch<NewsStream>("/api/news/stream", { signal }) });

export function isIndexQuote(d: IndexResult | undefined): d is IndexQuote {
  return !!d && !isUnavailable(d) && d.price != null;
}

export interface RegimeMetrics {
  nifty: number | null;
  ema20: number | null;
  ema50: number | null;
  rsi: number | null;
  atr: number | null;
  atr_pct: number | null;
  ret_20d: number | null;
  ret_60d: number | null;
}
export interface RegimeResult {
  regime: string;
  description: string;
  color: string;
  metrics: RegimeMetrics;
  ai_insight: string | null;
  generated_at: string;
  source: string;
  as_of: string;
}
export const useRegime = () =>
  useQuery({ queryKey: ["regime"], queryFn: ({ signal }) => apiFetch<RegimeResult>("/api/market/regime", { signal }), refetchInterval: 5 * 60_000 });

export interface EarningsFactor {
  pts: string;
  factor: string;
  desc: string;
}
export interface EarningsSetup {
  symbol: string;
  setup_score: number;
  base_score: number;
  verdict: string;
  signals: EarningsFactor[];
  metrics: { ret_10d: number; vol_ratio: number; news_sentiment: string };
  analyst?: AnalystView | null;
  ai_analysis: string | null;
  event_study?: { event_history: PastResult[] } | null;
  source: string;
  as_of: string;
}
export interface PastResult { earnings_date: string; reaction_pct: number }
/** `end` is the month the period closed, "2026-09". Newest first; a figure the source doesn't have is null. */
export interface ResultPeriod { end: string; revenue: number | null; profit: number | null; net_worth?: number | null; borrowings?: number | null }
export interface CompanyResults { symbol: string; currency: string; unit: string; quarters: ResultPeriod[]; years: ResultPeriod[]; source: string; as_of: string }
export const useCompanyResults = (symbol: string) =>
  useQuery({
    queryKey: ["company-results", symbol], staleTime: 60 * 60_000,
    queryFn: ({ signal }) => apiFetch<CompanyResults>(`/api/earnings/results/${encodeURIComponent(symbol)}`, { signal }),
  });
export const useEarningsSetup = (symbol: string | null) =>
  useQuery({
    queryKey: ["earnings", symbol],
    enabled: !!symbol,
    queryFn: ({ signal }) => apiFetch<EarningsSetup>(`/api/earnings/predict/${encodeURIComponent(symbol ?? "")}`, { signal }),
  });

export interface FundamentalSignal {
  category: string;
  headline: string;
  detail: string;
  sentiment: "positive" | "caution" | string;
}
export interface AnalystView {
  recommendation: string | null;
  counts?: Record<"strong_buy" | "buy" | "hold" | "sell" | "strong_sell", number> | null;
  num_analysts: number | null;
  target_mean: number | null;
  target_high?: number | null;
  target_low?: number | null;
  price?: number | null;
  upside_pct: number | null;
  collected_by: string;
}
export interface Opportunity {
  display: string;
  name?: string | null;
  sector?: string | null;
  industry?: string | null;
  current_price?: number | null;
  market_cap?: string | null;
  analyst?: AnalystView | null;
  fundamentals?: { pe?: number | null; roe?: string | null; revenue_growth?: string | null; debt_equity?: string | null; dividend_yield?: string | null };
  signals?: FundamentalSignal[];
  source?: string;
  as_of?: string;
}
export const useOpportunity = (symbol: string) =>
  useQuery({ queryKey: ["opportunity", symbol], queryFn: ({ signal }) => apiFetch<Opportunity>("/api/opportunity", { method: "POST", body: { symbol }, signal }) });

export interface SymbolMatch {
  symbol: string;
  name: string | null;
}
const symbolSearch = (q: string) => ({
  queryKey: ["symbol-search", q.toLowerCase()],
  retry: false,
  staleTime: 60 * 60_000,
  queryFn: ({ signal }: { signal: AbortSignal }) => apiFetch<{ results?: SymbolMatch[] }>(`/api/symbols/search?q=${encodeURIComponent(q)}`, { signal }),
});
export const useSymbolSearch = (q: string) =>
  useQuery({ ...symbolSearch(q), enabled: q.length > 0, placeholderData: (prev: { results?: SymbolMatch[] } | undefined) => prev });

/** Turns typed text into a symbol. It asks for exactly that text, because the list on screen may still be for
 *  the previous keystroke. An exact symbol wins; if the list is down, a well-formed symbol is taken as typed. */
export function useFindSymbol() {
  const client = useQueryClient();
  return async (text: string): Promise<string | null> => {
    const typed = baseSymbol(text);
    if (!typed) return null;
    const found = await client.fetchQuery(symbolSearch(text.trim())).then((d) => d.results ?? [], () => []);
    if (found.some((r) => r.symbol === typed)) return typed;
    return found[0]?.symbol ?? (isSymbol(typed) ? typed : null);
  };
}

interface AgentCard {
  badge?: string;
  highlight?: string;
  backtest?: string;
  recommendation?: string | null;
  headlines?: string[];
}
export interface Explanation {
  net_signal: string;
  signal_color?: string;
  synthesis?: string | null;
  agreement?: { agents_agreeing: number; of: number; total_weighted_score: number };
  agent_contributions?: { chart_agent?: AgentCard; fundamental_agent?: AgentCard; news_agent?: AgentCard; regime_agent?: AgentCard };
  risk_factors?: string[];
  source?: string;
  as_of?: string;
}
export const useExplanation = (symbol: string, enabled: boolean) =>
  useQuery({ queryKey: ["explain", symbol], enabled, staleTime: 10 * 60_000, queryFn: ({ signal }) => apiFetch<Explanation>(`/api/orchestrate/explain/${encodeURIComponent(symbol)}`, { signal }) });

export interface Candle {
  time?: string;
  open?: number | null;
  high?: number | null;
  low?: number | null;
  close?: number | null;
  ema20?: number | null;
  ema50?: number | null;
  ema200?: number | null;
  volume?: number | null;
}
export interface PatternSignal {
  type: string;
  direction: "bullish" | "bearish" | "neutral" | string;
  strength?: string;
  detail: string;
}
export interface PatternResult {
  display: string;
  name?: string | null;
  bias: string;
  bias_counts?: { bullish: number; bearish: number };
  price: {
    current: number;
    open?: number;
    high?: number;
    low?: number;
    change_pct?: number | null;
    rsi?: number | null;
    ema20?: number | null;
    ema50?: number | null;
    ema200?: number | null;
    atr?: number | null;
    "52w_high"?: number | null;
    "52w_low"?: number | null;
  };
  chart_data: Candle[];
  signals: PatternSignal[];
  backtest?: string | null;
  source?: string;
  as_of?: string;
}
export const usePatterns = (symbol: string | null, period: "3mo" | "6mo" | "1y") =>
  useQuery({
    queryKey: ["patterns", symbol, period],
    enabled: !!symbol,
    // Changing the period keeps the current chart on screen until the new one arrives.
    placeholderData: (prev: PatternResult | undefined) => prev,
    queryFn: ({ signal }) => apiFetch<PatternResult>("/api/patterns", { method: "POST", body: { symbol, period }, signal }),
  });

import { useMutation, useQueryClient } from "@tanstack/react-query";

export interface HoldingInput {
  symbol: string;
  qty: number;
  avg_cost: number;
}
export interface HoldingRow {
  symbol: string;
  error?: string;
  qty?: number;
  avg_cost?: number;
  current_price?: number | null;
  pnl?: number | null;
  pnl_pct?: number | null;
  weight_pct?: number | null;
  signal?: "oversold" | "neutral" | "overbought" | "below_trend" | null;
  signal_reason?: string;
}
export interface PortfolioResult {
  holdings: HoldingRow[];
  summary: { total_invested: number; total_current: number; total_pnl: number; total_pnl_pct: number; count: number; priced_count?: number; unpriced?: string[] };
  source?: string;
  as_of?: string;
}
export interface RiskFlag {
  flag: string;
  agent: string;
  severity: string;
  detail: string;
}
export interface DoctorResult {
  score: number;
  grade: string;
  issues: string[];
  observations: string[];
  sector_allocation: Record<string, number>;
  regime: { regime?: string | null; description?: string; color?: string } & Partial<Unavailable>;
  allocation_summary?: string;
  relevant_news: { title: string; symbol?: string }[];
  risk_flags: RiskFlag[];
  commentary?: string;
  source?: string;
  as_of?: string;
}
/** Prices, P&L and indicator readings. No AI provider is involved. */
export const usePortfolioAnalysis = (holdings: HoldingInput[]) =>
  useQuery({
    queryKey: ["portfolio-analysis", holdings.map((h) => [h.symbol, h.qty, h.avg_cost])],
    enabled: holdings.length > 0,
    staleTime: 60_000,
    // Editing one holding keeps the rest of the table on screen while prices reload.
    placeholderData: (prev: PortfolioResult | undefined) => prev,
    queryFn: ({ signal }) => apiFetch<PortfolioResult>("/api/portfolio", { method: "POST", body: { holdings: holdings.map(({ symbol, qty, avg_cost }) => ({ symbol, qty, avg_cost })) }, signal }),
  });

export type PerformanceRange = "1mo" | "6mo" | "1y";
export interface Mover { symbol: string; change: number; change_pct: number | null }
export interface PortfolioPerformance {
  status: "ok" | "empty";
  range: PerformanceRange;
  basis: string;
  day: { session: string; change: number; change_pct: number | null; holdings: Mover[]; left_out: string[] } | null;
  period: {
    from: string; to: string; change: number; change_pct: number | null; benchmark_change_pct: number | null;
    holdings: Mover[]; left_out: string[];
    series: { time: string; portfolio: number; benchmark: number | null }[];
    volatility_pct: number | null;
    worst_fall: { pct: number; from: string; to: string } | null;
  } | null;
  concentration: { largest: { symbol: string; pct: number }; top3_pct: number; count: number } | null;
  no_price: string[];
  source?: string;
  as_of?: string;
}
export const usePortfolioPerformance = (range: PerformanceRange, enabled: boolean) =>
  useQuery({
    queryKey: ["portfolio-performance", range],
    enabled,
    staleTime: 60_000,
    placeholderData: (prev: PortfolioPerformance | undefined) => prev,
    queryFn: ({ signal }) => apiFetch<PortfolioPerformance>(`/api/me/portfolio/performance?range=${range}`, { signal }),
  });
export interface PortfolioSectors { sectors: Record<string, string>; unknown: string[]; source?: string; as_of?: string }
export const usePortfolioSectors = (enabled: boolean) =>
  useQuery({ queryKey: ["portfolio-sectors"], enabled, retry: false, staleTime: 60 * 60_000, queryFn: ({ signal }) => apiFetch<PortfolioSectors>("/api/me/portfolio/sectors", { signal }) });

/** Health score and AI commentary. Sends the holdings to the AI provider, so it runs only when asked. */
export const usePortfolioDoctor = () =>
  useMutation({
    mutationFn: (holdings: HoldingInput[]) => apiFetch<DoctorResult>("/api/portfolio/doctor", { method: "POST", body: { holdings } }),
  });

export interface SavedHolding extends HoldingInput {
  updated_at: string;
}
export interface SavedPortfolio {
  holdings: SavedHolding[];
  last_seen_at: string | null;
}
export interface HoldingNews { title: string; link: string | null; publisher: string | null; time: string | null; new: boolean }
export interface HoldingFiling { headline: string; category: string; url: string | null; published_at: string | null; new: boolean }
export interface PortfolioUpdates {
  holdings: { symbol: string; news: HoldingNews[]; filings: HoldingFiling[] }[];
  news_source?: string;
  filings?: { status: "ok" | "unavailable"; source: string; as_of?: string };
  last_seen_at: string | null;
  as_of: string;
}

export const useSavedPortfolio = () =>
  useQuery({ queryKey: ["saved-portfolio"], queryFn: ({ signal }) => apiFetch<SavedPortfolio>("/api/me/portfolio", { signal }) });

export const usePortfolioUpdates = (enabled: boolean) =>
  useQuery({
    queryKey: ["portfolio-updates"],
    enabled,
    staleTime: 5 * 60_000,
    queryFn: ({ signal }) => apiFetch<PortfolioUpdates>("/api/me/portfolio/updates", { signal }),
  });

/** Everything worked out from the saved holdings, so all of it is refreshed when they change. */
const PORTFOLIO_VIEWS = ["saved-portfolio", "portfolio-updates", "portfolio-performance", "portfolio-sectors"];

export const useSavePortfolio = () => {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (holdings: HoldingInput[]) => apiFetch<SavedPortfolio>("/api/me/portfolio", { method: "PUT", body: { holdings } }),
    onSuccess: () => {
      for (const key of PORTFOLIO_VIEWS) void qc.invalidateQueries({ queryKey: [key] });
    },
  });
};

export const useDeletePortfolio = () => {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => apiFetch<null>("/api/me/portfolio", { method: "DELETE" }),
    onSuccess: () => {
      for (const key of PORTFOLIO_VIEWS.slice(1)) qc.removeQueries({ queryKey: [key] });
      void qc.invalidateQueries({ queryKey: ["saved-portfolio"] });
    },
  });
};

export const markPortfolioSeen = () => apiFetch<{ last_seen_at: string }>("/api/me/portfolio/seen", { method: "POST" });

export interface LlmMetrics {
  total_calls: number;
  latency_ms: { p50: number; p95: number };
  tokens: { total: number };
  costs: { total_cost_usd: number };
  error_rate_pct: number;
}
export interface LlmCall {
  trace_id: string;
  model: string;
  latency_ms: number;
  estimated_cost_usd: number;
}
/** Operator telemetry. Non-admin users get 403, which the panel treats as "not for you", not as an error. */
export const useLlmMetrics = () =>
  useQuery({ queryKey: ["llm-metrics"], retry: false, queryFn: ({ signal }) => apiFetch<LlmMetrics>("/api/v2/metrics/llm?hours=24", { signal }) });
export const useLlmRecent = (enabled: boolean) =>
  useQuery({ queryKey: ["llm-recent"], enabled, retry: false, queryFn: ({ signal }) => apiFetch<{ records: LlmCall[] }>("/api/v2/metrics/llm/recent?limit=10", { signal }) });

export interface ChatResponse {
  reply: string;
  conversation_id: string;
  trace_id?: string;
  charts?: PatternResult[];
}

export interface Synthesis {
  status?: "answered" | "refused";
  summary: string | null;
  refusal_reason?: string | null;
  citations?: { source?: string; url?: string | null; published_at?: string | null }[];
  sources?: unknown[];
  analyzed_stocks?: string[];
  disclaimer?: string;
  source?: string;
  as_of?: string;
  trace_id?: string;
}
export const useSynthesize = () =>
  useMutation({ mutationFn: (query: string) => apiFetch<Synthesis>("/api/news/synthesize", { method: "POST", body: { query } }) });
export const useNewsFeed = (filter: { symbol?: string; q?: string }) =>
  useQuery({
    queryKey: ["news-feed", filter],
    queryFn: ({ signal }) => {
      const p = new URLSearchParams();
      if (filter.symbol) p.set("symbol", filter.symbol);
      else if (filter.q) p.set("query", filter.q);
      const qs = p.toString();
      return apiFetch<NewsFeed>(`/api/news${qs ? `?${qs}` : ""}`, { signal });
    },
  });

export interface TrackSummary {
  win_rate_pct: number | null;
  sample_size: number;
  avg_return_pct: number | null;
  median_return_pct: number | null;
  avg_alpha_pct: number | null;
  resolved_signals: number;
  pending_signals: number;
}
export interface TrackSignal {
  signal_id: string;
  signal_timestamp?: string;
  symbol: string;
  signal_type: string;
  signal_price: number;
  evaluation_date?: string | null;
  outcome_price?: number | null;
  return_pct?: number | null;
  alpha_pct?: number | null;
  status: "RESOLVED" | "PENDING" | string;
  result?: string | null;
}
export interface TrackDetail extends TrackSignal {
  market_regime?: string;
  strategy_name?: string;
  engine_version?: string;
  source_data_snapshot?: unknown;
  outcomes?: { horizon_days: number; status: string; return_pct?: number | null; alpha_pct?: number | null }[];
}
export const useTrackSummary = (horizon: number) =>
  useQuery({ queryKey: ["track-summary", horizon], queryFn: ({ signal }) => apiFetch<TrackSummary>(`/api/track-record/summary?horizon_days=${horizon}`, { signal }) });
export const useTrackSignals = (horizon: number, result: string) =>
  useQuery({
    queryKey: ["track-signals", horizon, result],
    queryFn: ({ signal }) => apiFetch<{ signals: TrackSignal[] }>(`/api/track-record/signals?horizon_days=${horizon}&limit=200${result !== "ALL" ? `&result=${result}` : ""}`, { signal }),
  });
export const useTrackDetail = (id: string | null) =>
  useQuery({ queryKey: ["track-detail", id], enabled: !!id, queryFn: ({ signal }) => apiFetch<TrackDetail>(`/api/track-record/signal/${encodeURIComponent(id ?? "")}`, { signal }) });

// ── Backtesting ─────────────────────────────────────────────────────────────
export interface BacktestStrategy {
  id: string;
  name: string;
  description: string;
}
export const useBacktestStrategies = () =>
  useQuery({
    queryKey: ["backtest", "strategies"],
    queryFn: () => apiFetch<{ strategies: BacktestStrategy[] }>("/api/backtest/strategies"),
    staleTime: Infinity,
  });

export interface BacktestRequest {
  symbol: string;
  period: string;
  strategy_name: string;
  initial_capital: number;
  fee_pct: number;
  slippage_pct: number;
  stop_loss_pct: number | null;
  take_profit_pct: number | null;
  risk_free_rate_pct: number;
  execution_mode: "next_open";
  holding_days: number;
}
export interface BacktestTrade {
  trade_id: number;
  entry_date: string;
  entry_price: number;
  exit_date: string;
  exit_price: number;
  holding_days: number;
  net_return_pct: number;
  pnl_amount: number;
  exit_reason: string;
}
export interface BacktestSummary {
  total_return_pct: number;
  benchmark_return_pct: number;
  alpha_pct: number;
  cagr_pct: number | null;
  win_rate_pct: number;
  profit_factor: number;
  max_drawdown_pct: number;
  total_trades: number;
  winning_trades: number;
  losing_trades: number;
  avg_trade_return_pct: number;
  best_trade_pct: number;
  worst_trade_pct: number;
  sharpe_ratio: number | null;
  sortino_ratio: number | null;
}
export interface BacktestResult {
  symbol: string;
  display_name: string;
  strategy_name: string;
  period: string;
  summary: BacktestSummary;
  trades: BacktestTrade[];
  equity_curve: { date: string; strategy_equity: number; benchmark_equity: number }[];
  parameters: Record<string, string | number | boolean | null>;
  generated_at: string;
  disclosure: string;
  limitations: string[];
}
export const useRunBacktest = () =>
  useMutation({
    mutationFn: (req: BacktestRequest) => apiFetch<BacktestResult>("/api/backtest/run", { method: "POST", body: req }),
  });

// ── Opportunity Radar (NSE filings) ─────────────────────────────────────────
export interface Filing {
  id: string;
  company: string;
  symbol: string | null;
  category: string;
  headline: string;
  published_at: string;
  url: string | null;
  /** pdf, xbrl (machine-readable XML data), zip, or page; null when there is no link. */
  document_type?: "pdf" | "xbrl" | "zip" | "page" | null;
  feed: string;
}
export interface FilingsResponse {
  items: Filing[];
  total: number;
  hidden_fund_notices: number;
  categories: Record<string, number>;
  active_companies: { company: string; filings: number }[];
  feeds: Record<string, { label: string; ok: boolean; count: number; error?: string }>;
  all_categories: string[];
  note: string;
  source: string;
  as_of: string;
}
export interface FilingsFilter {
  symbol: string;
  category: string;
  q: string;
  includeFunds: boolean;
}
export const useFilings = (f: FilingsFilter) =>
  useQuery({
    queryKey: ["radar-filings", f],
    refetchInterval: 5 * 60_000,
    queryFn: ({ signal }) => {
      const p = new URLSearchParams({ limit: "100" });
      if (f.symbol) p.set("symbol", f.symbol);
      if (f.category) p.set("category", f.category);
      if (f.q) p.set("q", f.q);
      if (f.includeFunds) p.set("include_funds", "true");
      return apiFetch<FilingsResponse>(`/api/radar/filings?${p}`, { signal });
    },
  });
