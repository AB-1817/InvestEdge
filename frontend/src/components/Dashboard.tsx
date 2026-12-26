import { Link } from "react-router-dom";
import { ApiError, isUnavailable } from "../api";
import { formatAsOf } from "../lib/format";
import { isIndexQuote, useFilings, useIndices, useNews, useNewsStream, type IndexResult } from "../queries";
import { NAV_GROUPS, NAV_ITEMS } from "../routes";
import s from "./Dashboard.module.css";
import Disclaimer from "./Disclaimer";
import { EmptyState, ErrorState, Loading, Provenance, UnavailableState } from "./ui/States";
import SymbolLink from "./ui/SymbolLink";
import Tick from "./ui/Tick";

const DEFAULT_FILINGS = { symbol: "", category: "", q: "", includeFunds: false };

function IndexCard({ label, quote, loading }: { label: string; quote: IndexResult | undefined; loading: boolean }) {
  if (loading) {
    return (
      <div className={s.index} aria-busy="true">
        <div className={s.indexLabel}>{label}</div>
        <div className={`${s.indexValue} ${s.dim}`}>—</div>
        <div className={s.indexMeta}>Loading…</div>
      </div>
    );
  }
  if (!isIndexQuote(quote)) {
    return (
      <div className={s.index}>
        <div className={s.indexLabel}>{label}</div>
        <div className={`${s.indexValue} ${s.dim}`}>—</div>
        <div className={s.onDarkState}>
          <UnavailableState info={isUnavailable(quote) ? quote : null} />
        </div>
      </div>
    );
  }
  const up = quote.change_pct >= 0;
  return (
    <div className={s.index}>
      <div className={s.indexLabel}>{label}</div>
      <div className={`${s.indexValue} num`}>
        <Tick value={quote.price} format={(n) => n.toLocaleString("en-IN", { maximumFractionDigits: 2 })} />
      </div>
      <div className={`${s.change} num ${up ? s.up : s.down}`}>
        <span aria-hidden="true">{up ? "▲" : "▼"}</span> {up ? "+" : ""}
        {quote.change_pct.toFixed(2)}%<span className={s.vs}> vs previous close</span>
      </div>
      <div className={s.indexMeta}>
        {quote.source}, {formatAsOf(quote.as_of)}
      </div>
    </div>
  );
}

function Summary() {
  const stream = useNewsStream();
  if (stream.isPending) return <p className={s.summary}>Loading today's summary…</p>;
  const text = stream.data && !isUnavailable(stream.data) ? stream.data.text : "";
  if (!text) return <p className={s.summary}>Today's summary is unavailable right now. Index levels below are fetched separately.</p>;
  return (
    <>
      <p className={s.summary}>{text}</p>
      {stream.data && (
        <p className={s.summaryMeta}>
          AI summary of recent headlines from {stream.data.source}, {formatAsOf(stream.data.as_of)}. Check the linked sources before acting on it.
        </p>
      )}
    </>
  );
}

function LatestFilings() {
  const q = useFilings(DEFAULT_FILINGS);
  if (q.isPending) return <Loading label="Loading filings" />;
  if (q.isError) return <ErrorState message={q.error.message} requestId={q.error instanceof ApiError ? q.error.requestId : null} onRetry={() => void q.refetch()} />;
  if (isUnavailable(q.data)) return <UnavailableState info={q.data} what="filings" />;
  const items = q.data.items.slice(0, 6);
  if (items.length === 0) return <EmptyState title="No filings in the feed right now" />;
  return (
    <>
      <ul className={s.rows}>
        {items.map((f) => (
          <li key={f.id} className={s.row}>
            <div className={s.rowMain}>
              <div className={s.rowTitle}>
                {f.company}
                {f.symbol && <SymbolLink symbol={f.symbol} className={s.ticker} />}
              </div>
              <div className={s.rowSub}>{f.headline}</div>
            </div>
            <div className={s.rowSide}>
              <span className={s.tag}>{f.category}</span>
              <span className={s.time}>{formatAsOf(f.published_at)}</span>
            </div>
          </li>
        ))}
      </ul>
      <Provenance source={q.data.source} asOf={q.data.as_of} />
    </>
  );
}

function Headlines() {
  const news = useNews(5);
  if (news.isPending) return <Loading label="Loading headlines" />;
  if (news.isError) return <ErrorState message={news.error.message} onRetry={() => void news.refetch()} />;
  if (isUnavailable(news.data)) return <UnavailableState info={news.data} what="headlines" />;
  if (news.data.articles.length === 0) return <EmptyState title="No headlines right now" />;
  return (
    <>
      <ul className={s.rows}>
        {news.data.articles.map((a, i) => (
          <li key={`${a.title}-${i}`} className={s.row}>
            <div className={s.rowMain}>
              <div className={s.rowTitle}>
                {a.link ? (
                  <a href={a.link} target="_blank" rel="noopener noreferrer">
                    {a.title}
                  </a>
                ) : (
                  a.title
                )}
              </div>
              <div className={s.rowSub}>
                {a.publisher || a.symbol}
                {a.time ? `, ${formatAsOf(a.time)}` : ""}
              </div>
            </div>
          </li>
        ))}
      </ul>
      <Provenance source={news.data.source} asOf={news.data.as_of} />
    </>
  );
}

export default function Dashboard({ onNav }: { onNav: (id: string) => void }) {
  const indices = useIndices();

  return (
    <div className={s.page}>
      <section className={`${s.hero} band`} data-onboarding="welcome" aria-labelledby="today">
        <div className={s.heroInner}>
          <div className={s.heroText}>
            <h1 id="today" className={s.heroTitle}>
              Markets today
            </h1>
            <Summary />
            <div className={s.heroActions}>
              <button type="button" className="btn btn-primary" onClick={() => onNav("chat")}>
                Ask Market Brain
              </button>
              <button type="button" className={`btn ${s.outline}`} onClick={() => onNav("radar")}>
                See today's filings
              </button>
            </div>
          </div>
          <div className={s.indices} aria-label="Market indices" data-onboarding="dashboard">
            {indices.isError ? (
              <div className={`${s.index} ${s.onDarkState}`}>
                <ErrorState
                  message={indices.error.message}
                  requestId={indices.error instanceof ApiError ? indices.error.requestId : null}
                  onRetry={() => void indices.refetch()}
                />
              </div>
            ) : (
              <>
                <IndexCard label="Nifty 50" quote={indices.data?.nifty} loading={indices.isPending} />
                <IndexCard label="Sensex" quote={indices.data?.sensex} loading={indices.isPending} />
                <IndexCard label="Bank Nifty" quote={indices.data?.banknifty} loading={indices.isPending} />
              </>
            )}
          </div>
        </div>
      </section>

      <div className={s.body}>
        <div className={s.cols}>
          <section aria-labelledby="filings">
            <div className={s.head}>
              <h2 id="filings" className={s.h2}>
                Latest company filings
              </h2>
              <Link to="/radar" className="btn btn-ghost">
                Open Opportunity Radar
              </Link>
            </div>
            <LatestFilings />
          </section>
          <section aria-labelledby="newsfeed">
            <div className={s.head}>
              <h2 id="newsfeed" className={s.h2}>
                Recent headlines
              </h2>
              <Link to="/news" className="btn btn-ghost">
                All news
              </Link>
            </div>
            <Headlines />
          </section>
        </div>

        <section className={s.tools} aria-labelledby="tools">
          <h2 id="tools" className={s.toolsTitle}>
            What you can do here
          </h2>
          <div className={s.groups}>
            {NAV_GROUPS.filter((g) => g.label).map((g) => (
              <div key={g.id} className={s.groupCol}>
                <h3 className={s.groupName}>{g.label}</h3>
                <ul className={s.toolList}>
                  {NAV_ITEMS.filter((n) => n.group === g.id).map((n) => (
                    <li key={n.id}>
                      <Link to={n.path} className={s.tool}>
                        <span className={s.toolName}>{n.label}</span>
                        <span className={s.toolBlurb}>{n.blurb}</span>
                      </Link>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
        </section>

        <Disclaimer />
        <footer className={s.foot}>
          Every figure shows its source and the time it was fetched. AI summaries are written by language models (Groq, with Gemini as a fallback) and can be wrong.
        </footer>
      </div>
    </div>
  );
}
