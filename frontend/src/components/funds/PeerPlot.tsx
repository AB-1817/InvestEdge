import { useState } from "react";
import type { FundBrief, Period } from "./api";
import css from "./funds.module.css";
import { pct } from "./words";

const COLUMNS = 30;

/** Every fund in the category as one dot, left to right by return, with this one picked out. */
export default function PeerPlot({ funds, code, period, median, label }: { funds: FundBrief[]; code: number; period: Period; median: number; label: string }) {
  const [over, setOver] = useState<FundBrief | null>(null);
  const values = funds.map((f) => f.returns[period] ?? 0);
  const lo = Math.min(...values), hi = Math.max(...values), span = hi - lo || 1;
  const at = (v: number) => (v - lo) / span;
  const stack = new Array<number>(COLUMNS).fill(0);
  // This fund goes first so it sits on the baseline of its column.
  const dots = [...funds].sort((a, b) => Number(b.code === code) - Number(a.code === code)).map((f) => {
    const col = Math.min(COLUMNS - 1, Math.floor(at(f.returns[period] ?? 0) * COLUMNS));
    return { f, col, row: stack[col]++ };
  });
  const shown = over ?? funds.find((f) => f.code === code);
  return (
    <figure className={css.plot} onMouseLeave={() => setOver(null)}>
      <figcaption className={css.plotRead}><span>{shown?.name}</span><b>{pct(shown?.returns[period])}</b></figcaption>
      <div className={css.dots} role="img" aria-label={label} style={{ height: `${Math.max(...stack) * 13 + 8}px` }}>
        <i className={css.median} style={{ left: `${at(median) * 100}%` }} />
        {dots.map(({ f, col, row }) => (
          <span key={f.code} data-me={f.code === code} style={{ left: `${((col + 0.5) / COLUMNS) * 100}%`, bottom: `${row * 13}px` }} onMouseEnter={() => setOver(f)} />
        ))}
      </div>
      <div className={css.axis} aria-hidden="true"><span>{pct(lo)}</span><span style={{ left: `${Math.min(74, Math.max(26, at(median) * 100))}%` }}>Median {pct(median)}</span><span>{pct(hi)}</span></div>
    </figure>
  );
}
