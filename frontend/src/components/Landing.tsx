import { Link } from "react-router-dom";
import { NAV_GROUPS, NAV_ITEMS } from "../routes";
import { useTheme } from "../theme";
import { DISCLAIMER_TEXT } from "./Disclaimer";
import s from "./Landing.module.css";
import { ICONS, Icon } from "./TopNav";
import { SkipLink } from "./ui/States";
import { Wordmark } from "./Wordmark";

/** The research loop, in the order people actually use the tools. */
const STEPS = [
  { tool: "Opportunity Radar", path: "/radar", title: "See what companies filed", body: "Results, buybacks, dividends and board meetings, straight from NSE's feeds and linked to the exchange's document." },
  { tool: "Stocks and Charts", path: "/stocks", title: "Read the company", body: "Fundamentals and analyst targets next to RSI, MACD, moving averages and volume." },
  { tool: "Market Brain", path: "/chat", title: "Ask a question", body: "Plain-language answers that list the sources they used, and say so when there are none." },
  { tool: "Strategy Backtester", path: "/backtest", title: "Test the idea", body: "Run a trading rule over past prices with fees and slippage included, limitations shown." },
  { tool: "Track record", path: "/track-record", title: "Keep score", body: "Every signal the app has shown is logged, with what the stock did next against the Nifty 50." },
];

const PRINCIPLES = [
  { title: "No made-up numbers", body: "If a source doesn't answer, the screen says “Data unavailable” and names the source it tried. Nothing is estimated to fill the gap." },
  { title: "No buy or sell calls", body: "You get data, indicators and summaries for your own research. InvestEdge is not a SEBI-registered adviser and doesn't pretend to be one." },
  { title: "No probabilities that haven't been earned", body: "A score is only called a probability once it has been checked against what actually happened. Until then it's labelled as a score." },
  { title: "No hiding the misses", body: "The track record keeps every signal, including the ones that didn't work, and flags samples too small to mean much." },
];

const SOURCES = [
  { what: "Company filings", from: "NSE's corporate-filing RSS feeds, each item linked to the exchange's own document." },
  { what: "Headlines", from: "Public market feeds from The Economic Times, Mint, Business Standard and BusinessLine, newest first." },
  { what: "Prices", from: "The configured market-data provider. Each figure carries the time it was fetched." },
  { what: "AI summaries", from: "Open models hosted by Groq, with Google Gemini as a fallback. They can be wrong, so sources sit beside them." },
];

const FAQ = [
  { q: "Is this investment advice?", a: "No. InvestEdge is not registered with SEBI as a Research Analyst or Investment Adviser. It shows data, indicators and summaries to support your own decisions." },
  { q: "Can the AI get things wrong?", a: "Yes. Summaries are written by a language model from the sources shown next to them. Check anything important against the source before relying on it." },
  { q: "What happens when data is missing?", a: "You see “Data unavailable” with the source that was tried and when. The app never fills the gap with an estimate or an old cached figure presented as current." },
  { q: "Do you keep my portfolio?", a: "Holdings typed into the Portfolio tool are processed for that request and not saved to a portfolio table. Chat messages are stored so a conversation keeps its context." },
];

function Anatomy() {
  return (
    <figure className={s.anatomy} aria-labelledby="anatomy-cap">
      <div className={s.specimen}>
        <div className={s.specHead}>
          <span>Nifty 50</span>
          <span className={s.marker} data-n="1">1</span>
        </div>
        <div className={s.specValue} aria-hidden="true">
          <span className={s.ghost} />
          <span className={s.marker} data-n="2">2</span>
        </div>
        <div className={s.specMeta}>
          <span className="mono">source: market-data provider</span>
          <span className="mono">as of: time fetched, IST</span>
          <span className={s.marker} data-n="3">3</span>
        </div>
        <div className={s.specState}>
          <span className={s.stateChip}>Data unavailable</span>
          <span className={s.marker} data-n="4">4</span>
        </div>
      </div>
      <ol className={s.notes}>
        <li><b>What it is.</b> The instrument or company, by its exchange name.</li>
        <li><b>The figure.</b> Shown only when a source actually answered.</li>
        <li><b>Where and when.</b> The provider and the moment it was fetched.</li>
        <li><b>Or, honestly, nothing.</b> What you see instead of a guess.</li>
      </ol>
      <figcaption id="anatomy-cap" className={s.cap}>How every number in InvestEdge is presented. This page shows no market data on purpose.</figcaption>
    </figure>
  );
}

export default function Landing() {
  const { dark, toggle } = useTheme();
  const groups = NAV_GROUPS.filter((g) => g.id !== "home").map((g) => ({ ...g, items: NAV_ITEMS.filter((n) => n.group === g.id) }));

  return (
    <div className={s.page}>
      <SkipLink target="top" />
      <header className={s.nav}>
        <div className={s.navInner}>
          <Link to="/" className={s.brand}><Wordmark /></Link>
          <nav aria-label="On this page" className={s.navLinks}>
            <a href="#how">How it works</a>
            <a href="#tools">Tools</a>
            <a href="#principles">Principles</a>
            <a href="#data">Data</a>
            <a href="#faq">FAQ</a>
          </nav>
          <div className={s.navRight}>
            <button type="button" className={s.iconBtn} role="switch" aria-checked={dark} aria-label="Dark mode" onClick={toggle}>
              <Icon d={dark ? "M12 4V2M12 22v-2M4 12H2M22 12h-2M5.6 5.6 4.2 4.2M19.8 19.8l-1.4-1.4M5.6 18.4l-1.4 1.4M19.8 4.2l-1.4 1.4M12 16a4 4 0 1 0 0-8 4 4 0 0 0 0 8z" : "M20 14.5A8 8 0 0 1 9.5 4 8 8 0 1 0 20 14.5z"} />
            </button>
            <Link to="/signin" className={s.signin}>Sign in</Link>
            <Link to="/signup" className="btn btn-primary">Create an account</Link>
          </div>
        </div>
      </header>

      <main id="top" tabIndex={-1} className={s.main}>
        <section className={s.hero}>
          <div className={s.heroText}>
            <h1 className={s.h1}>Research Indian stocks with the sources showing.</h1>
            <p className={s.lead}>
              Exchange filings, market headlines, prices and backtests in one workspace. Every figure says where it came from and when, or
              says plainly that no source answered.
            </p>
            <div className={s.ctas}>
              <Link to="/signup" className="btn btn-primary">Create an account</Link>
              <a href="#how" className="btn btn-secondary">See how it works</a>
            </div>
            <p className={s.fine}>For research and education. Not investment advice.</p>
          </div>
          <Anatomy />
        </section>

        <section id="how" className={s.section} aria-labelledby="how-h">
          <div className={s.sectionHead}>
            <h2 id="how-h" className={s.h2}>A research session, start to finish</h2>
            <p className={s.sub}>Five tools, used in the order most people reach for them.</p>
          </div>
          <ol className={s.steps}>
            {STEPS.map((st, i) => (
              <li key={st.title} className={s.step}>
                <span className={s.stepNo}>{i + 1}</span>
                <h3 className={s.stepTitle}>{st.title}</h3>
                <p className={s.stepBody}>{st.body}</p>
                <Link to={st.path} className={s.stepTool}>{st.tool}</Link>
              </li>
            ))}
          </ol>
        </section>

        <section id="tools" className={`${s.section} ${s.cream}`} aria-labelledby="tools-h">
          <div className={s.sectionInner}>
            <div className={s.sectionHead}>
              <h2 id="tools-h" className={s.h2}>Every tool, grouped by what you're doing</h2>
            </div>
            <div className={s.toolCols}>
              {groups.map((g) => (
                <div key={g.id}>
                  <h3 className={s.colHead}>{g.label}</h3>
                  <ul className={s.toolList}>
                    {g.items.map((t) => (
                      <li key={t.id}>
                        <Link to={t.path} className={s.tool}>
                          <span className={s.toolIcon}><Icon d={ICONS[t.id]} /></span>
                          <span>
                            <span className={s.toolName}>{t.label}</span>
                            <span className={s.toolBlurb}>{t.blurb}</span>
                          </span>
                        </Link>
                      </li>
                    ))}
                  </ul>
                </div>
              ))}
            </div>
          </div>
        </section>

        <section id="principles" className={s.ink} aria-labelledby="pr-h">
          <div className={s.sectionInner}>
            <h2 id="pr-h" className={s.inkTitle}>What InvestEdge won't do</h2>
            <div className={s.principles}>
              {PRINCIPLES.map((p) => (
                <div key={p.title} className={s.principle}>
                  <h3>{p.title}</h3>
                  <p>{p.body}</p>
                </div>
              ))}
            </div>
          </div>
        </section>

        <section id="data" className={s.section} aria-labelledby="data-h">
          <div className={s.split}>
            <div>
              <h2 id="data-h" className={s.h2}>Where the data comes from</h2>
              <p className={s.sub}>Named sources, not “proprietary data”. If one of them is down, the screens that use it say so.</p>
            </div>
            <dl className={s.sources}>
              {SOURCES.map((x) => (
                <div key={x.what} className={s.sourceRow}>
                  <dt>{x.what}</dt>
                  <dd>{x.from}</dd>
                </div>
              ))}
            </dl>
          </div>
        </section>

        <section id="faq" className={s.section} aria-labelledby="faq-h">
          <div className={s.split}>
            <h2 id="faq-h" className={s.h2}>Questions people ask first</h2>
            <div className={s.faq}>
              {FAQ.map((f) => (
                <details key={f.q} className={s.qa}>
                  <summary>{f.q}</summary>
                  <p>{f.a}</p>
                </details>
              ))}
            </div>
          </div>
        </section>

        <section className={s.final} aria-labelledby="final-h">
          <h2 id="final-h" className={s.finalTitle}>Start with today's filings.</h2>
          <p className={s.sub}>An account takes an email and a password.</p>
          <div className={s.ctas}>
            <Link to="/signup" className="btn btn-primary">Create an account</Link>
            <Link to="/signin" className="btn btn-secondary">Sign in</Link>
          </div>
        </section>
      </main>

      <footer className={s.footer}>
        <div className={s.footInner}>
          <div className={s.footTop}>
            <Wordmark />
            <nav aria-label="Legal" className={s.footLinks}>
              <Link to="/terms">Terms</Link>
              <Link to="/privacy">Privacy</Link>
              <Link to="/ai-disclosure">AI use</Link>
            </nav>
          </div>
          <p className={s.disclaimer}>{DISCLAIMER_TEXT}</p>
        </div>
      </footer>
    </div>
  );
}
