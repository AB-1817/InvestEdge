import type { PortfolioUpdates } from "../../queries";
import css from "../Portfolio.module.css";

function ago(iso: string | null): string | null {
  if (!iso) return null;
  const t = new Date(iso).getTime();
  if (Number.isNaN(t)) return null;
  const mins = Math.max(0, Math.round((Date.now() - t) / 60_000));
  if (mins < 60) return `${mins} min ago`;
  const hours = Math.round(mins / 60);
  if (hours < 48) return `${hours} h ago`;
  return new Date(t).toLocaleDateString("en-IN", { day: "numeric", month: "short" });
}

function NewBadge() {
  return <span className={css.newBadge}>New</span>;
}

export default function HoldingUpdates({ symbol, updates, loading, filingsDown }: {
  symbol: string;
  updates: PortfolioUpdates["holdings"][number] | undefined;
  loading: boolean;
  filingsDown: boolean;
}) {
  if (loading) return <div className={css.updates}><span className={css.quiet}>Loading headlines and filings for {symbol}…</span></div>;
  if (!updates) return null;
  return (
    <div className={css.updates}>
      <section>
        <h3 className={css.updatesTitle}>Headlines naming {symbol}</h3>
        {updates.news.length === 0
          ? <p className={css.quiet}>No recent headlines name {symbol}.</p>
          : <ul className={css.items}>
              {updates.news.map((n, i) => (
                <li key={i}>
                  {n.link ? <a href={n.link} target="_blank" rel="noopener noreferrer">{n.title}</a> : <span>{n.title}</span>}
                  <span className={css.meta}>{[n.publisher, ago(n.time)].filter(Boolean).join(", ")}</span>
                  {n.new && <NewBadge />}
                </li>
              ))}
            </ul>}
      </section>
      <section>
        <h3 className={css.updatesTitle}>NSE filings</h3>
        {filingsDown
          ? <p className={css.quiet}>NSE filings are unavailable right now.</p>
          : updates.filings.length === 0
            ? <p className={css.quiet}>No filings from {symbol} in NSE's recent feeds.</p>
            : <ul className={css.items}>
                {updates.filings.map((f, i) => (
                  <li key={i}>
                    {f.url ? <a href={f.url} target="_blank" rel="noopener noreferrer">{f.headline}</a> : <span>{f.headline}</span>}
                    <span className={css.meta}>{[f.category, ago(f.published_at)].filter(Boolean).join(", ")}</span>
                    {f.new && <NewBadge />}
                  </li>
                ))}
              </ul>}
      </section>
    </div>
  );
}
