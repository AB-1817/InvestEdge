import { ApiError } from "../../api";
import { Markdown } from "../../lib/markdown";
import { usePortfolioDoctor, type HoldingInput } from "../../queries";
import css from "../Portfolio.module.css";
import { ErrorState, Provenance } from "../ui/States";

/** Health score and AI-written summary. Nothing is sent until the button is pressed. */
export default function Commentary({ holdings }: { holdings: HoldingInput[] }) {
  const run = usePortfolioDoctor();
  const d = run.data;
  return (
    <section className={css.section} aria-labelledby="commentary">
      <h2 id="commentary" className={css.h2}>Health score and AI commentary</h2>
      {!d && (
        <>
          <p className={`${css.quiet} ${css.lead}`}>Sends your holdings to the AI provider (Groq) to score diversification and write a summary. It can be wrong, and it is not a recommendation.</p>
          <button type="button" className="btn btn-secondary" disabled={run.isPending || !holdings.length} onClick={() => run.mutate(holdings.map(({ symbol, qty, avg_cost }) => ({ symbol, qty, avg_cost })))}>
            {run.isPending ? "Writing commentary…" : "Get AI commentary"}
          </button>
        </>
      )}
      {run.isError && <ErrorState message={`Couldn't get AI commentary. ${run.error.message}`} requestId={run.error instanceof ApiError ? run.error.requestId : null} />}
      {d && (
        <div className={css.commentary}>
          <div>
            <p className={css.score}>{d.score}<span> out of 100, grade {d.grade}</span></p>
            <p className={css.quiet}>A fixed formula that takes points off for concentration, volatility and losses. It isn't a forecast.</p>
            <dl className={css.facts}>
              <div><dt>Market regime</dt><dd>{d.regime?.regime ?? "Unavailable"}</dd>{d.regime?.description && <dd className={css.factNote}>{d.regime.description}</dd>}</div>
              <div><dt>Headlines read</dt><dd>{d.relevant_news?.length ?? 0}</dd></div>
            </dl>
          </div>
          <div>
            <Markdown text={d.commentary || "AI commentary is unavailable right now. The checks below don't depend on it."} />
            {(d.issues.length > 0 || d.risk_flags?.length > 0) && (
              <>
                <h3 className={css.h3}>What the checks flagged</h3>
                <ul className={css.flags}>
                  {d.issues.map((x) => <li key={x}>{x}</li>)}
                  {d.risk_flags?.map((f) => <li key={f.flag + f.detail}><b>{f.flag}</b> {f.detail}</li>)}
                </ul>
              </>
            )}
            {d.observations?.length > 0 && (
              <>
                <h3 className={css.h3}>What the numbers show</h3>
                <ul className={css.flags}>{d.observations.map((x) => <li key={x}>{x}</li>)}</ul>
              </>
            )}
            <Provenance source={d.source} asOf={d.as_of} />
          </div>
        </div>
      )}
    </section>
  );
}
