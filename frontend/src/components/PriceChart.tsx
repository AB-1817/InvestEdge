import { lazy, Suspense, useState, type ReactNode } from "react";
import type { Candle } from "../queries";
import type { Overlays } from "./PriceChartCanvas";
import css from "./PriceChart.module.css";

const Canvas = lazy(() => import("./PriceChartCanvas"));
const money = (n?: number | null) => (n == null ? "—" : n.toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 }));
const day = (iso?: string) => (iso ? new Date(`${iso}T00:00:00`).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" }) : "");
const compact = new Intl.NumberFormat("en-IN", { notation: "compact", maximumFractionDigits: 1 });

const TOGGLES: { key: keyof Overlays; label: string }[] = [
  { key: "ema20", label: "EMA 20" },
  { key: "ema50", label: "EMA 50" },
  { key: "ema200", label: "EMA 200" },
  { key: "volume", label: "Volume" },
];

/** Daily candles with a readout that follows the pointer. `controls` sits at the right of the header (e.g. a period switch). */
export default function PriceChart({ data, symbol, avgCost, controls }: { data: Candle[]; symbol: string; avgCost?: number | null; controls?: ReactNode }) {
  const [overlays, setOverlays] = useState<Overlays>({ ema20: true, ema50: true, ema200: false, volume: true });
  const [hover, setHover] = useState<Candle | null>(null);
  const last = data[data.length - 1];
  const c = hover ?? last;
  const available = (k: keyof Overlays) => data.some((d) => d[k] != null);

  return (
    <figure className={css.card}>
      <div className={css.head}>
        <dl className={css.readout}>
          <div className={css.date}><dt>Day</dt><dd>{day(c?.time)}</dd></div>
          <div><dt>Open</dt><dd>{money(c?.open)}</dd></div>
          <div><dt>High</dt><dd>{money(c?.high)}</dd></div>
          <div><dt>Low</dt><dd>{money(c?.low)}</dd></div>
          <div><dt>Close</dt><dd>{money(c?.close)}</dd></div>
          <div><dt>Volume</dt><dd>{c?.volume ? compact.format(c.volume) : "—"}</dd></div>
        </dl>
        {controls}
      </div>
      <div className={css.canvas}>
        <Suspense fallback={<div className={css.skeleton} aria-hidden="true" />}>
          <Canvas data={data} overlays={overlays} avgCost={avgCost} onHover={setHover}
            label={`${symbol} daily prices from ${day(data[0]?.time)} to ${day(last?.time)}, last close ₹${money(last?.close)}`} />
        </Suspense>
      </div>
      <div className={css.toggles} role="group" aria-label="Show on chart">
        {TOGGLES.map((t) => (
          <button key={t.key} type="button" aria-pressed={overlays[t.key] && available(t.key)} disabled={!available(t.key)} data-line={t.key} className={css.toggle}
            title={available(t.key) ? undefined : "Not enough price history"} onClick={() => setOverlays((o) => ({ ...o, [t.key]: !o[t.key] }))}>
            {t.label}
          </button>
        ))}
      </div>
    </figure>
  );
}
