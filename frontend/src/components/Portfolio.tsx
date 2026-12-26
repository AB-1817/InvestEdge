import { useEffect, useMemo, useRef, useState } from "react";
import { isUnavailable } from "../api";
import { baseSymbol } from "../lib/symbol";
import {
  markPortfolioSeen, useDeletePortfolio, usePortfolioAnalysis, usePortfolioPerformance, usePortfolioUpdates, useSavedPortfolio, useSavePortfolio,
  type HoldingInput, type PortfolioResult,
} from "../queries";
import Disclaimer from "./Disclaimer";
import css from "./Portfolio.module.css";
import Commentary from "./portfolio/Commentary";
import HoldingDialog from "./portfolio/HoldingDialog";
import HoldingsEditor from "./portfolio/HoldingsEditor";
import HoldingsTable from "./portfolio/HoldingsTable";
import Performance from "./portfolio/Performance";
import { toCsv } from "./portfolio/holdings";
import { day, direction, inr, signedInr, signedPct } from "./portfolio/money";
import { ConfirmDialog } from "./ui/Dialog";
import { QueryBoundary } from "./ui/QueryBoundary";
import { ErrorState, Loading, Provenance } from "./ui/States";
import Tick from "./ui/Tick";

type Open = { kind: "add" } | { kind: "edit" | "remove"; symbol: string } | { kind: "delete" } | null;

function Totals({ data, newCount }: { data: PortfolioResult; newCount: number }) {
  const s = data.summary;
  const perf = usePortfolioPerformance("6mo", true).data;
  const today = perf && !isUnavailable(perf) ? perf.day : null;
  const priced = s.priced_count ?? s.count;
  return (
    <section className={css.totals} aria-label="Totals">
      <div>
        <p className={css.totalLabel}>Value of {priced === s.count ? `${s.count} holding${s.count === 1 ? "" : "s"}` : `${priced} of ${s.count} holdings`}</p>
        <p className={css.total}>{priced ? <Tick value={s.total_current} format={(n) => inr(n)} /> : "Unavailable"}</p>
        <Provenance source={data.source} asOf={data.as_of} />
      </div>
      {priced > 0 && (
        <dl className={css.totalFacts}>
          {today && (
            <div>
              <dt>Latest session, {day(today.session)}</dt>
              <dd data-dir={direction(today.change)}>{signedInr(today.change)}<small>{signedPct(today.change_pct)}</small></dd>
            </div>
          )}
          <div><dt>Since you bought</dt><dd data-dir={direction(s.total_pnl)}>{signedInr(s.total_pnl)}<small>{signedPct(s.total_pnl_pct)}</small></dd></div>
          <div><dt>Invested</dt><dd>{inr(s.total_invested)}</dd></div>
        </dl>
      )}
      {(!!s.unpriced?.length || !!today?.left_out.length || newCount > 0) && (
        <div className={css.notes}>
          {newCount > 0 && <span className={css.newCount}>{newCount} new since your last visit</span>}
          {!!s.unpriced?.length && <p className={css.quiet}>No price is available for {s.unpriced.join(", ")}, so {s.unpriced.length === 1 ? "it is" : "they are"} left out of the totals.</p>}
          {!!today?.left_out.length && <p className={css.quiet}>Not in the latest session's change: {today.left_out.join(", ")}, whose last price is from an earlier day.</p>}
        </div>
      )}
    </section>
  );
}

function download(name: string, text: string) {
  const url = URL.createObjectURL(new Blob(["\uFEFF", text], { type: "text/csv;charset=utf-8" }));
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export default function Portfolio() {
  const saved = useSavedPortfolio();
  const save = useSavePortfolio();
  const remove = useDeletePortfolio();
  const holdings = useMemo<HoldingInput[]>(() => saved.data?.holdings ?? [], [saved.data]);
  const hasSaved = holdings.length > 0;
  const analysis = usePortfolioAnalysis(holdings);
  const updates = usePortfolioUpdates(hasSaved);
  const [bulk, setBulk] = useState(false);
  const [open, setOpen] = useState<Open>(null);
  const seenSent = useRef(false);
  const newCount = (updates.data?.holdings ?? []).reduce((n, u) => n + u.news.filter((x) => x.new).length + u.filings.filter((x) => x.new).length, 0);

  // Record the visit after this view's updates are on screen, so they count as seen next time.
  useEffect(() => {
    if (updates.data && !seenSent.current) {
      seenSent.current = true;
      markPortfolioSeen().catch(() => { seenSent.current = false; });
    }
  }, [updates.data]);

  function show(next: Open) {
    save.reset();
    remove.reset();
    setOpen(next);
  }
  const close = () => setOpen(null);
  const store = (next: HoldingInput[], done: () => void) => save.mutate(next.map(({ symbol, qty, avg_cost }) => ({ symbol, qty, avg_cost })), { onSuccess: done });
  const deleteAll = () => remove.mutate(undefined, { onSuccess: () => { seenSent.current = false; close(); } });
  function removeOne(symbol: string) {
    const next = holdings.filter((h) => baseSymbol(h.symbol) !== symbol);
    if (next.length) store(next, close);
    else deleteAll();
  }
  const saveError = save.isError ? `Couldn't save your portfolio. ${save.error.message}` : null;
  const removeError = remove.isError ? `Couldn't delete your saved portfolio. ${remove.error.message}` : null;
  const data = analysis.data && !isUnavailable(analysis.data) ? analysis.data : null;

  return (
    <div className="page-frame">
      <header className={css.header} data-onboarding="portfolio-doctor">
        <div>
          <h1 className="page-title">Portfolio</h1>
          <p className="page-lead">{hasSaved ? "Stored in your account. Only you can see it." : "Save your holdings to see what they are worth, how they have moved, and the news and filings behind them."}</p>
        </div>
        {hasSaved && !bulk && (
          <div className={css.actions}>
            <button type="button" className="btn btn-primary" onClick={() => show({ kind: "add" })}>Add a holding</button>
            <button type="button" className="btn btn-secondary" onClick={() => { save.reset(); setBulk(true); }}>Edit all</button>
            <button type="button" className="btn btn-secondary" disabled={!data} onClick={() => data && download(`investedge-portfolio-${new Date().toLocaleDateString("en-CA")}.csv`, toCsv(data.holdings, data.source, data.as_of))}>Export CSV</button>
          </div>
        )}
      </header>

      {saved.isLoading && <Loading label="Loading your saved portfolio" />}
      {saved.isError && <ErrorState message={`Couldn't load your saved portfolio. ${saved.error.message}`} onRetry={() => void saved.refetch()} />}
      {saved.isSuccess && (!hasSaved || bulk) && (
        <HoldingsEditor saved={holdings} busy={save.isPending} error={saveError} onSave={(h) => store(h, () => setBulk(false))} onCancel={hasSaved ? () => setBulk(false) : undefined} />
      )}

      {hasSaved && !bulk && (
        <>
          <QueryBoundary query={analysis} what="portfolio prices" loadingLabel="Fetching prices for your holdings">
            {(d) => (
              <>
                <Totals data={d} newCount={newCount} />
                <Performance rows={d.holdings} />
                <section className={css.section} aria-labelledby="holdings-title">
                  <h2 id="holdings-title" className={css.h2}>Holdings</h2>
                  <HoldingsTable rows={d.holdings} updates={updates.data} updatesLoading={updates.isLoading} onEdit={(symbol) => show({ kind: "edit", symbol })} onRemove={(symbol) => show({ kind: "remove", symbol })} />
                  <p className={css.sources}>
                    {updates.data && <Provenance source={updates.data.news_source} asOf={updates.data.as_of} />}
                    {updates.data?.filings && <Provenance source={updates.data.filings.source} asOf={updates.data.filings.as_of} />}
                    {updates.isError && <span className={css.quiet}>Couldn't load headlines and filings. {updates.error.message}</span>}
                  </p>
                </section>
              </>
            )}
          </QueryBoundary>
          <Commentary key={JSON.stringify(holdings.map((h) => [h.symbol, h.qty, h.avg_cost]))} holdings={holdings} />
          <p className={css.deleteRow}><button type="button" className={css.deleteAll} onClick={() => show({ kind: "delete" })}>Delete saved portfolio</button></p>
        </>
      )}
      <Disclaimer />

      {(open?.kind === "add" || open?.kind === "edit") && (
        <HoldingDialog holding={open.kind === "edit" ? (holdings.find((h) => baseSymbol(h.symbol) === open.symbol) ?? null) : null} existing={holdings}
          busy={save.isPending} error={saveError} onSave={(next) => store(next, close)} onClose={close} />
      )}
      {open?.kind === "remove" && (
        <ConfirmDialog title={`Remove ${open.symbol}?`} body="This takes it out of your saved portfolio here. It doesn't touch your broker account." confirm="Remove" busy={save.isPending || remove.isPending}
          error={saveError ?? removeError} onConfirm={() => removeOne(open.symbol)} onClose={close} />
      )}
      {open?.kind === "delete" && (
        <ConfirmDialog title="Delete your saved portfolio?" body="This removes every holding from your InvestEdge account. It can't be undone." confirm="Delete portfolio" busy={remove.isPending}
          error={removeError} onConfirm={deleteAll} onClose={close} />
      )}
    </div>
  );
}
