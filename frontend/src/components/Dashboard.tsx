import { isUnavailable } from "../api";
import { formatAsOf } from "../lib/format";
import { isIndexQuote, useIndices, useNews, useNewsStream, type IndexResult } from "../queries";
import s from "./Dashboard.module.css";
import Disclaimer from "./Disclaimer";
import { EmptyState, ErrorState, Loading, Provenance, UnavailableState } from "./ui/States";
import { ApiError } from "../api";

const MODULES = [
  { link: "chat", title: "Market Brain", desc: "Ask questions about Indian markets and get answers from retrieved sources." },
  { link: "chart", title: "Chart Intelligence", desc: "Technical indicators and chart-pattern detection with historical evidence." },
  { link: "portfolio", title: "Portfolio Engine", desc: "Track your holdings and review portfolio health metrics." },
  { link: "news", title: "News RAG", desc: "AI synthesis of recent financial headlines for any stock or sector." },
];

function IndexCard({ label, quote, loading }: { label: string; quote: IndexResult | undefined; loading: boolean }) {
  if (loading) {
    return (
      <div className={s.card} aria-busy="true">
        <div className={s.cardLabel}>{label}</div>
        <div className={s.value}>—</div>
        <div className={s.sub}>Loading…</div>
      </div>
    );
  }
  if (!isIndexQuote(quote)) {
    return (
      <div className={s.card}>
        <div className={s.cardLabel}>{label}</div>
        <div className={s.value}>—</div>
        <UnavailableState info={isUnavailable(quote) ? quote : null} />
      </div>
    );
  }
  const up = quote.change_pct >= 0;
  return (
    <div className={s.card}>
      <div className={s.cardLabel}>{label}</div>
      <div className={s.value}>{quote.price.toLocaleString("en-IN")}</div>
      <div className={`${s.sub} ${up ? s.up : s.down}`}>
        {up ? "▲ +" : "▼ "}
        {quote.change_pct}% vs prev. close
      </div>
      <Provenance source={quote.source} asOf={quote.as_of} />
    </div>
  );
}

export default function Dashboard({ onNav }: { onNav: (id: string) => void }) {
  const indices = useIndices();
  const news = useNews(4);
  const stream = useNewsStream();

  return (
    <div className={s.page}>
      <div className={s.body}>
        <Disclaimer style={{ marginBottom: 16 }} />
        <section className={s.stats} aria-label="Market indices" data-onboarding="dashboard">
          {indices.isError ? (
            <div style={{ gridColumn: "1 / -1" }}>
              <ErrorState message={indices.error.message} requestId={indices.error instanceof ApiError ? indices.error.requestId : null} onRetry={() => void indices.refetch()} />
            </div>
          ) : (
            <>
              <IndexCard label="Nifty 50" quote={indices.data?.nifty} loading={indices.isPending} />
              <IndexCard label="Sensex" quote={indices.data?.sensex} loading={indices.isPending} />
              <IndexCard label="Bank Nifty" quote={indices.data?.banknifty} loading={indices.isPending} />
            </>
          )}
        </section>

        <section className={s.banner} data-onboarding="welcome" aria-label="Market summary">
          <h1>Market summary</h1>
          <p>
            {stream.isPending && "Loading market summary…"}
            {stream.isError && "Market summary unavailable right now."}
            {stream.data && !isUnavailable(stream.data) && (stream.data.text || "Market summary unavailable right now.")}
            {stream.data && isUnavailable(stream.data) && "Market summary unavailable right now."}
            {stream.data?.text && (
              <span className={s.meta}>
                AI summary of recent headlines · {stream.data.source} · as of {formatAsOf(stream.data.as_of)}
              </span>
            )}
          </p>
          <button type="button" className={s.cta} onClick={() => onNav("portfolio")}>
            View portfolio
          </button>
        </section>

        <div className={s.cols}>
          <section aria-labelledby="mods">
            <h2 id="mods" className={s.h2}>
              Intelligence modules
            </h2>
            <div className={s.mods}>
              {MODULES.map((m) => (
                <button key={m.link} type="button" className={s.mod} onClick={() => onNav(m.link)}>
                  <div className={s.modTitle}>{m.title}</div>
                  <div className={s.modDesc}>{m.desc}</div>
                </button>
              ))}
            </div>
          </section>

          <section aria-labelledby="newsfeed">
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <h2 id="newsfeed" className={s.h2}>
                Recent headlines
              </h2>
              <button type="button" className={s.link} onClick={() => onNav("news")}>
                View all →
              </button>
            </div>
            {news.isPending && <Loading label="Loading headlines" />}
            {news.isError && <ErrorState message={news.error.message} onRetry={() => void news.refetch()} />}
            {news.data && isUnavailable(news.data) && <UnavailableState info={news.data} what="headlines" />}
            {news.data && !isUnavailable(news.data) && news.data.articles.length === 0 && <EmptyState title="No headlines right now" />}
            {news.data && !isUnavailable(news.data) && news.data.articles.length > 0 && (
              <ul className={s.news}>
                {news.data.articles.map((a, i) => (
                  <li key={`${a.title}-${i}`} className={s.item}>
                    <div className={s.itemMeta}>
                      <span>{a.publisher || a.symbol}</span>
                      <span>{a.time ? formatAsOf(a.time) : ""}</span>
                    </div>
                    <div className={s.itemTitle}>
                      {a.link ? (
                        <a href={a.link} target="_blank" rel="noopener noreferrer">
                          {a.title}
                        </a>
                      ) : (
                        a.title
                      )}
                    </div>
                  </li>
                ))}
              </ul>
            )}
            {news.data && <Provenance source={news.data.source} asOf={news.data.as_of} />}
          </section>
        </div>

        <footer className={s.foot}>Prices and headlines come from the data sources shown on each card. AI summaries are generated by Groq-hosted language models.</footer>
      </div>
    </div>
  );
}
