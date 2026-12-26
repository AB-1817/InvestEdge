import { useState } from "react";
import { Link } from "react-router-dom";
import { direction, inr, signedInr, signedPct } from "../portfolio/money";
import p from "../Portfolio.module.css";
import { ConfirmDialog } from "../ui/Dialog";
import { QueryBoundary } from "../ui/QueryBoundary";
import { Provenance } from "../ui/States";
import Tick from "../ui/Tick";
import { savedList, useMyFunds, useSaveFunds, type FundInput, type MyFunds as Data, type Share } from "./api";
import FundDialog from "./FundDialog";
import css from "./funds.module.css";
import { fundPath, planName, standingText, YEARS } from "./words";

type Open = { kind: "add" } | { kind: "edit" | "remove"; code: number; name: string } | { kind: "clear" } | null;

function Mix({ title, items }: { title: string; items: Share[] }) {
  return (
    <div>
      <h3 className={p.h3}>{title}</h3>
      <ul className={p.sectors}>
        {items.slice(0, 6).map((m) => <li key={m.name}><span>{m.name}</span><span>{m.pct}%</span><i style={{ width: `${m.pct}%` }} /></li>)}
      </ul>
      {items.length > 6 && <p className={css.footnote}>and {items.length - 6} more</p>}
    </div>
  );
}

function Held({ d, show }: { d: Data; show: (o: Open) => void }) {
  const s = d.summary!;
  return (
    <>
      <div className={p.totals}>
        <div>
          <p className={p.totalLabel}>Value of {d.funds.length === s.count ? `${s.count} fund${s.count === 1 ? "" : "s"}` : `${d.funds.length} of ${s.count} funds`}</p>
          <p className={p.total}>{d.funds.length ? <Tick value={s.value} format={(n) => inr(n)} /> : "Unavailable"}</p>
          <Provenance source={d.source} asOf={d.as_of} />
        </div>
        {d.funds.length > 0 && (
          <dl className={p.totalFacts}>
            {s.day_change != null && <div><dt>Latest NAV change</dt><dd data-dir={direction(s.day_change)}>{signedInr(s.day_change)}</dd></div>}
            <div><dt>Since you invested</dt><dd data-dir={direction(s.gain)}>{signedInr(s.gain)}<small>{signedPct(s.gain_pct)}</small></dd></div>
            <div><dt>Invested</dt><dd>{inr(s.invested)}</dd></div>
          </dl>
        )}
      </div>
      <table className={`${p.holdings} ${css.held}`}>
        <thead><tr><th scope="col">Fund</th><th scope="col">Value</th><th scope="col">Profit or loss</th><th scope="col">Share</th><th scope="col"><span className={css.srOnly}>Actions</span></th></tr></thead>
        <tbody>
          {d.funds.map((f) => (
            <tr key={f.code}>
              <th scope="row">
                <Link to={fundPath(f.code)}>{f.name}</Link>
                <span className={p.reading}>{planName(f)}</span>
                {f.standing && <span className={p.reading}>{standingText(f.standing, f.category, f.standing.period)}</span>}
                {f.plan_gap && f.plan_gap.gap > 0 && <span className={p.reading}>Its Direct plan returned {f.plan_gap.gap.toFixed(2)} points more a year over {YEARS[f.plan_gap.period]} year{f.plan_gap.period === "1y" ? "" : "s"}</span>}
              </th>
              <td data-label="Value">{inr(f.value)}<small className={p.muted}>{f.units.toLocaleString("en-IN", { maximumFractionDigits: 3 })} units at {inr(f.nav, 4)}</small></td>
              <td data-label="Profit or loss" data-dir={direction(f.gain)}>{signedInr(f.gain)}<small>{signedPct(f.gain_pct)}</small></td>
              <td data-label="Share">{f.weight_pct}%</td>
              <td className={p.rowActions}>
                <button type="button" aria-label={`Edit ${f.name}`} onClick={() => show({ kind: "edit", code: f.code, name: f.name })}>Edit</button>
                <button type="button" aria-label={`Remove ${f.name}`} onClick={() => show({ kind: "remove", code: f.code, name: f.name })}>Remove</button>
              </td>
            </tr>
          ))}
          {(d.no_nav ?? []).map((f) => (
            <tr key={f.code}>
              <th scope="row">Scheme {f.code}<span className={p.reading}>AMFI no longer lists a NAV for this scheme, so it is left out of the totals. It may have merged or closed.</span></th>
              <td data-label="Value">Unavailable</td><td /><td />
              <td className={p.rowActions}><button type="button" aria-label={`Remove scheme ${f.code}`} onClick={() => show({ kind: "remove", code: f.code, name: `scheme ${f.code}` })}>Remove</button></td>
            </tr>
          ))}
        </tbody>
      </table>
      {d.mix && d.funds.length > 0 && (
        <div className={css.mix}>
          <Mix title="By type" items={d.mix.group} />
          <Mix title="By category" items={d.mix.category} />
          <Mix title="By fund house" items={d.mix.house} />
        </div>
      )}
      <p className={p.deleteRow}><button type="button" className={p.deleteAll} onClick={() => show({ kind: "clear" })}>Delete all saved funds</button></p>
    </>
  );
}

export default function MyFunds() {
  const mine = useMyFunds();
  const save = useSaveFunds();
  const [open, setOpen] = useState<Open>(null);
  const saved: FundInput[] = mine.data?.funds ? savedList(mine.data) : [];
  const show = (o: Open) => { save.reset(); setOpen(o); };
  const close = () => setOpen(null);
  const store = (next: FundInput[]) => save.mutate(next, { onSuccess: close });
  const error = save.isError ? `Couldn't save. ${save.error.message}` : null;
  const has = saved.length > 0;
  return (
    <section className={css.section} aria-labelledby="mine-title">
      <div className={p.sectionHead}>
        <h2 id="mine-title" className={css.h2}>Your funds</h2>
        {has && <button type="button" className="btn btn-secondary" onClick={() => show({ kind: "add" })}>Add a fund</button>}
      </div>
      <QueryBoundary query={mine} what="your funds" loadingLabel="Valuing your funds">
        {(d) => d.status === "ok" ? <Held d={d} show={show} /> : (
          <>
            <p className={css.lead}>Add the funds you hold to see what they are worth, how each compares with its category, and what your money is spread across. Only you can see them.</p>
            <button type="button" className="btn btn-primary" onClick={() => show({ kind: "add" })}>Add a fund</button>
          </>
        )}
      </QueryBoundary>
      {(open?.kind === "add" || open?.kind === "edit") && (
        <FundDialog code={open.kind === "edit" ? open.code : null} editing={open.kind === "edit" ? saved.find((f) => f.code === open.code) : undefined}
          saved={saved} busy={save.isPending} error={error} onSave={store} onClose={close} />
      )}
      {open?.kind === "remove" && (
        <ConfirmDialog title={`Remove ${open.name}?`} body="This takes it out of your saved funds here. It doesn't redeem anything." confirm="Remove" busy={save.isPending} error={error}
          onConfirm={() => store(saved.filter((f) => f.code !== open.code))} onClose={close} />
      )}
      {open?.kind === "clear" && (
        <ConfirmDialog title="Delete all saved funds?" body="This removes every fund from your InvestEdge account. It can't be undone, and it doesn't redeem anything." confirm="Delete funds" busy={save.isPending} error={error}
          onConfirm={() => store([])} onClose={close} />
      )}
    </section>
  );
}
