import { useState } from "react";
import type { HoldingInput } from "../../queries";
import css from "../Portfolio.module.css";
import { MAX_HOLDINGS, parseHoldings, toText } from "./holdings";

/** Format example only: these are the user's inputs, not market data. */
const SAMPLE = "RELIANCE 50 2800\nHDFCBANK 30 1650\nINFY 100 1420\nTCS 20 3800";

/** Paste a whole portfolio, or retype it. */
export default function HoldingsEditor({ saved, busy, error, onSave, onCancel }: {
  saved: HoldingInput[]; busy: boolean; error?: string | null; onSave: (h: HoldingInput[]) => void; onCancel?: () => void;
}) {
  const [raw, setRaw] = useState(toText(saved));
  const [problem, setProblem] = useState<string | null>(null);
  function submit() {
    const holdings = parseHoldings(raw);
    if (!holdings.length) return setProblem("Could not read any holdings. Use one per line: symbol, whole-number quantity, average price. Or paste a holdings CSV with symbol, quantity and average price columns.");
    if (holdings.length > MAX_HOLDINGS) return setProblem(`You can save up to ${MAX_HOLDINGS} holdings; this has ${holdings.length}.`);
    setProblem(null);
    onSave(holdings);
  }
  return (
    <section className={css.editor}>
      <label htmlFor="holdings" className={css.h3}>Your holdings</label>
      <p id="holdings-help" className={css.quiet}>
        One per line: symbol, quantity, average buy price. For example <span className="mono">INFY 100 1420</span>. You can also paste a holdings CSV exported from your broker.
      </p>
      <textarea id="holdings" className={`input mono ${css.textarea}`} value={raw} onChange={(e) => setRaw(e.target.value)} rows={6} placeholder={"RELIANCE 50 2800\nINFY 100 1420"} aria-describedby="holdings-help" />
      <p className={css.quiet}>Saving stores these holdings in your account so this page opens on them next time. You can delete them at any time.</p>
      {(problem ?? error) && <p role="alert" className={css.problem}>{problem ?? error}</p>}
      <div className={css.actions}>
        <button type="button" className="btn btn-primary" onClick={submit} disabled={!raw.trim() || busy}>{busy ? "Saving…" : saved.length ? "Save changes" : "Save and analyse"}</button>
        {onCancel
          ? <button type="button" className="btn btn-secondary" onClick={onCancel}>Cancel</button>
          : <button type="button" className="btn btn-secondary" onClick={() => setRaw(SAMPLE)}>Fill in a sample</button>}
      </div>
    </section>
  );
}
