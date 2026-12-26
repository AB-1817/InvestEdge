import { useId, useState, type FormEvent } from "react";
import Dialog from "../ui/Dialog";
import dlg from "../ui/dialog.module.css";
import { useFund, type FundInput } from "./api";
import css from "./funds.module.css";
import FundSearch from "./FundSearch";
import { planName } from "./words";

const number = (s: string) => Number(s.replace(/[₹,\s]/g, ""));

/** Add a fund, or change the units and amount of one already saved. */
export default function FundDialog({ code, editing, saved, busy, error, onSave, onClose }: {
  code: number | null; editing?: FundInput; saved: FundInput[]; busy: boolean; error?: string | null;
  onSave: (next: FundInput[]) => void; onClose: () => void;
}) {
  const [picked, setPicked] = useState(code);
  const [units, setUnits] = useState(editing ? String(editing.units) : "");
  const [amount, setAmount] = useState(editing ? (editing.units * editing.avg_nav).toFixed(2) : "");
  const [problem, setProblem] = useState<string | null>(null);
  const fund = useFund(picked);
  const id = useId();

  function submit(e: FormEvent) {
    e.preventDefault();
    const u = number(units), a = number(amount);
    if (picked == null || (!editing && !fund.data)) return setProblem("Choose a fund first.");
    if (!(u > 0)) return setProblem("Units must be above zero.");
    if (!(a > 0)) return setProblem("Amount invested must be above zero.");
    const row = { code: picked, units: u, avg_nav: a / u };
    if (editing) return onSave(saved.map((f) => (f.code === picked ? row : f)));
    if (saved.some((f) => f.code === picked)) return setProblem("This plan is already in your funds. Edit it there instead.");
    if (saved.length >= 50) return setProblem("You can save up to 50 funds.");
    onSave([...saved, row]);
  }
  const edit = (set: (v: string) => void) => (v: string) => { set(v); setProblem(null); };

  return (
    <Dialog title={editing ? "Edit fund" : "Add a fund you hold"} onClose={onClose}>
      {picked == null ? <FundSearch inline autoFocus onPick={(f) => setPicked(f.code)} /> : (
        <form onSubmit={submit}>
          <p className={css.pickedName}>{fund.data?.name ?? (fund.isError ? `Scheme ${picked}` : "Loading the fund…")}</p>
          {fund.isError && !editing && <p role="alert" className={dlg.error}>{fund.error.message}</p>}
          <div className={dlg.fields}>
            {!editing && fund.data && (
              <div className={dlg.wide}>
                <label htmlFor={`${id}p`} className={dlg.label}>Plan and option, as on your statement</label>
                <select id={`${id}p`} className="input" value={picked} onChange={(e) => { setPicked(Number(e.target.value)); setProblem(null); }}>
                  {fund.data.variants.map((v) => <option key={v.code} value={v.code}>{planName(v)}</option>)}
                </select>
              </div>
            )}
            <div>
              <label htmlFor={`${id}u`} className={dlg.label}>Units</label>
              <input id={`${id}u`} className="input" inputMode="decimal" value={units} onChange={(e) => edit(setUnits)(e.target.value)} autoFocus required />
            </div>
            <div>
              <label htmlFor={`${id}a`} className={dlg.label}>Total amount invested (₹)</label>
              <input id={`${id}a`} className="input" inputMode="decimal" value={amount} onChange={(e) => edit(setAmount)(e.target.value)} required />
            </div>
          </div>
          {(problem ?? error) && <p role="alert" className={dlg.error}>{problem ?? error}</p>}
          <div className={dlg.actions}>
            <button type="button" className="btn btn-secondary" onClick={onClose}>Cancel</button>
            <button type="submit" className="btn btn-primary" disabled={busy}>{busy ? "Saving…" : "Save fund"}</button>
          </div>
        </form>
      )}
    </Dialog>
  );
}
