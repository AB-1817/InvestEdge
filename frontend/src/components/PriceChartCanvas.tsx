import { CandlestickSeries, ColorType, CrosshairMode, HistogramSeries, LineSeries, LineStyle, createChart, type IChartApi, type ISeriesApi } from "lightweight-charts";
import { useEffect, useRef } from "react";
import type { Candle } from "../queries";
import { useTheme } from "../theme";

export interface Overlays { ema20: boolean; ema50: boolean; ema200: boolean; volume: boolean }
export const EMA_COLOR = { ema20: "--primary", ema50: "--warn", ema200: "--muted" } as const;
type EmaKey = keyof typeof EMA_COLOR;
const EMAS = Object.keys(EMA_COLOR) as EmaKey[];

interface Props { data: Candle[]; overlays: Overlays; avgCost?: number | null; onHover: (c: Candle | null) => void; label: string }

/** The drawing surface. Loaded on demand, because the chart library is only needed on screens with a chart. */
export default function PriceChartCanvas({ data, overlays, avgCost, onHover, label }: Props) {
  const host = useRef<HTMLDivElement>(null);
  const chart = useRef<IChartApi | null>(null);
  const lines = useRef<Partial<Record<EmaKey | "volume", ISeriesApi<"Line"> | ISeriesApi<"Histogram">>>>({});
  const hover = useRef(onHover);
  hover.current = onHover;
  const shown = useRef(overlays);
  shown.current = overlays;
  const { dark } = useTheme();

  useEffect(() => {
    const el = host.current;
    if (!el) return;
    const css = getComputedStyle(document.documentElement);
    const v = (name: string) => css.getPropertyValue(name).trim();
    const c = createChart(el, {
      autoSize: true,
      layout: { background: { type: ColorType.Solid, color: "transparent" }, textColor: v("--muted"), fontFamily: v("--font-mono"), fontSize: 11 },
      grid: { vertLines: { visible: false }, horzLines: { color: v("--hairline-soft") } },
      rightPriceScale: { borderVisible: false, scaleMargins: { top: 0.08, bottom: 0.24 } },
      timeScale: { borderColor: v("--hairline"), fixLeftEdge: true, fixRightEdge: true },
      crosshair: { mode: CrosshairMode.Normal },
      localization: { priceFormatter: (p: number) => p.toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 }) },
      handleScroll: { vertTouchDrag: false },
    });
    chart.current = c;
    const up = v("--up"), down = v("--down");
    const bars = data.filter((d) => d.time && d.open != null && d.high != null && d.low != null && d.close != null);
    const candles = c.addSeries(CandlestickSeries, { upColor: up, downColor: down, borderVisible: false, wickUpColor: up, wickDownColor: down, priceLineStyle: LineStyle.Dotted });
    candles.setData(bars.map((d) => ({ time: d.time!, open: d.open!, high: d.high!, low: d.low!, close: d.close! })));
    const volume = c.addSeries(HistogramSeries, { priceScaleId: "", priceFormat: { type: "volume" }, lastValueVisible: false, priceLineVisible: false, visible: shown.current.volume });
    volume.priceScale().applyOptions({ scaleMargins: { top: 0.82, bottom: 0 } });
    volume.setData(bars.filter((d) => d.volume).map((d) => ({ time: d.time!, value: d.volume!, color: `${d.close! >= d.open! ? up : down}55` })));
    lines.current = { volume };
    for (const k of EMAS) {
      const l = c.addSeries(LineSeries, { color: v(EMA_COLOR[k]), lineWidth: 2, lastValueVisible: false, priceLineVisible: false, crosshairMarkerVisible: false, visible: shown.current[k] });
      l.setData(bars.filter((d) => d[k] != null).map((d) => ({ time: d.time!, value: d[k]! })));
      lines.current[k] = l;
    }
    if (avgCost) candles.createPriceLine({ price: avgCost, color: v("--ink"), lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: true, title: "Your average" });
    const byTime = new Map(bars.map((d) => [d.time, d]));
    c.subscribeCrosshairMove((p) => hover.current(p.time ? (byTime.get(p.time as string) ?? null) : null));
    c.timeScale().fitContent();
    return () => {
      chart.current = null;
      lines.current = {};
      c.remove();
    };
  }, [data, avgCost, dark]);

  useEffect(() => {
    for (const k of [...EMAS, "volume"] as const) lines.current[k]?.applyOptions({ visible: overlays[k] });
  }, [overlays]);

  return <div ref={host} role="img" aria-label={label} style={{ width: "100%", height: "100%" }} />;
}
