import { useId, useState, type FormEvent } from "react";
import { baseSymbol, useSettled } from "../../lib/symbol";
import { useFindSymbol, useSymbolSearch, type HoldingInput } from "../../queries";
import Dialog from "../ui/Dialog";
import css from "../ui/dialog.module.css";
import { MAX_HOLDINGS } from "./holdings";

/** Add a holding, or change the quantity and average cost of one. */
export default function HoldingDialog({ holding, existing, busy, error, onSave, onClose }: {
  holding: HoldingInput | null; existing: HoldingInput[]; busy: boolean; error?: string | null;
  onSave: (next: HoldingInput[]) => void; onClose: () => void;
}) {
  const [symbol, setSymbol] = useState(holding ? baseSymbol(holding.symbol) : "");
  const [qty, setQty] = useState(holding ? String(holding.qty) : "");
  const [avg, setAvg] = useState(holding ? String(holding.avg_cost) : "");
  const [problem, setProblem] = useState<string | null>(null);
  const find = useFindSymbol();
  const options = useSymbolSearch(useSettled(holding ? "" : symbol.trim()));
  const id = useId();

  async function submit(e: FormEvent) {
    e.preventDefault();
    const q = Number(qty), a = Number(avg.replace(/[₹,\s]/g, ""));
    if (!Number.isInteger(q) || q <= 0) return setProblem("Quantity must be a whole number above zero.");
    if (!(a > 0)) return setProblem("Average cost must be above zero.");
    if (holding) return onSave(existing.map((h) => (h.symbol === holding.symbol ? { ...h, qty: q, avg_cost: a } : h)));
    const s = await find(symbol);
    if (!s) return setProblem(`No NSE company matches “${symbol.trim()}”.`);
    if (existing.some((h) => baseSymbol(h.symbol) === s)) return setProblem(`${s} is already in your portfolio. Edit it in the table instead.`);
    if (existing.length >= MAX_HOLDINGS) return setProblem(`You can save up to ${MAX_HOLDINGS} holdings.`);
    // Say which company the text was taken to mean before saving it.
    if (s !== baseSymbol(symbol)) {
      setSymbol(s);
      return setProblem(`Taken as ${s}. Check that it is the company you mean, then save.`);
    }
    onSave([...existing, { symbol: s, qty: q, avg_cost: a }]);
  }

  return (
    <Dialog title={holding ? `Edit ${baseSymbol(holding.symbol)}` : "Add a holding"} onClose={onClose}>
      <form onSubmit={submit}>
        <div className={css.fields}>
          {!holding && (
            <div className={css.wide}>
              <label htmlFor={`${id}s`} className={css.label}>Company or NSE symbol</label>
              <input id={`${id}s`} className="input" list={`${id}l`} value={symbol} onChange={(e) => { setSymbol(e.target.value); setProblem(null); }} autoComplete="off" autoFocus required />
              <datalist id={`${id}l`}>{(options.data?.results ?? []).map((r) => <option key={r.symbol} value={r.symbol}>{r.name}</option>)}</datalist>
            </div>
          )}
          <div>
            <label htmlFor={`${id}q`} className={css.label}>Quantity</label>
            <input id={`${id}q`} className="input" inputMode="numeric" value={qty} onChange={(e) => { setQty(e.target.value); setProblem(null); }} autoFocus={!!holding} required />
          </div>
          <div>
            <label htmlFor={`${id}a`} className={css.label}>Average cost (₹)</label>
            <input id={`${id}a`} className="input" inputMode="decimal" value={avg} onChange={(e) => { setAvg(e.target.value); setProblem(null); }} required />
          </div>
        </div>
        {(problem ?? error) && <p role="alert" className={css.error}>{problem ?? error}</p>}
        <div className={css.actions}>
          <button type="button" className="btn btn-secondary" onClick={onClose}>Cancel</button>
          <button type="submit" className="btn btn-primary" disabled={busy}>{busy ? "Saving…" : "Save holding"}</button>
        </div>
      </form>
    </Dialog>
  );
}
