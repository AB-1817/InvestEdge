import type { AnalystView } from "../queries";
import css from "./AnalystRatings.module.css";

const RATINGS = [["strong_buy", "Strong buy"], ["buy", "Buy"], ["hold", "Hold"], ["sell", "Sell"], ["strong_sell", "Strong sell"]] as const;
const rupees = (n: number) => `₹${n.toLocaleString("en-IN", { maximumFractionDigits: n < 100 ? 2 : 0 })}`;

/** Other people's buy, hold and sell ratings: how many gave each one, and who collected them. */
export default function AnalystRatings({ symbol, a }: { symbol: string; a?: AnalystView | null }) {
  const c = a?.counts;
  const total = c ? RATINGS.reduce((n, [k]) => n + c[k], 0) : 0;
  if (!a || (!total && !a.recommendation && a.target_mean == null)) return <p className={css.about}>No analyst ratings are available for {symbol} from the current data source.</p>;
  return (
    <div className={css.wrap}>
      {c && total > 0 ? (
        <>
          <p className={css.lead}>{total === 1 ? "One analyst rates" : `${total} analysts rate`} {symbol}</p>
          <div className={css.bar} aria-hidden="true">{RATINGS.map(([k]) => c[k] > 0 && <i key={k} data-rating={k} style={{ flexGrow: c[k] }} />)}</div>
          <dl className={css.counts}>{RATINGS.map(([k, name]) => <div key={k} data-rating={k}><dt>{name}</dt><dd>{c[k]}</dd></div>)}</dl>
        </>
      ) : a.recommendation && <p className={css.lead}>Average rating: {a.recommendation.replace("_", " ")}{a.num_analysts ? `, from ${a.num_analysts} analysts` : ""}</p>}
      {a.target_mean != null && (
        <p className={css.targets}>
          Their price targets average {rupees(a.target_mean)}
          {a.target_low != null && a.target_high != null && a.target_low < a.target_high ? `, from ${rupees(a.target_low)} to ${rupees(a.target_high)}` : ""}
          {a.upside_pct != null && a.price != null ? `. The average is ${Math.abs(a.upside_pct).toFixed(1)}% ${a.upside_pct >= 0 ? "above" : "below"} the price of ${rupees(a.price)}.` : "."}
        </p>
      )}
      <p className={css.about}>Source: {a.collected_by}, which collects ratings from many analysts but doesn't name them here. These are their opinions. InvestEdge doesn't rate stocks.</p>
    </div>
  );
}
