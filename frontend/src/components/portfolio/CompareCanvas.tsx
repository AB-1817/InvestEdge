import { ColorType, LineSeries, LineStyle, createChart } from "lightweight-charts";
import { useEffect, useRef } from "react";
import { useTheme } from "../../theme";

export interface Point { time: string; portfolio: number; benchmark: number | null }

/** Two lines on one scale, both starting at 100. */
export default function CompareCanvas({ data, label, onHover }: { data: Point[]; label: string; onHover: (p: Point | null) => void }) {
  const host = useRef<HTMLDivElement>(null);
  const hover = useRef(onHover);
  hover.current = onHover;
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
      rightPriceScale: { borderVisible: false },
      timeScale: { borderColor: v("--hairline"), fixLeftEdge: true, fixRightEdge: true },
      localization: { priceFormatter: (p: number) => p.toFixed(1) },
      handleScroll: false,
      handleScale: false,
    });
    const benchmark = c.addSeries(LineSeries, { color: v("--muted-soft"), lineWidth: 2, priceLineVisible: false, lastValueVisible: false });
    benchmark.setData(data.filter((d) => d.benchmark != null).map((d) => ({ time: d.time, value: d.benchmark! })));
    const portfolio = c.addSeries(LineSeries, { color: v("--primary"), lineWidth: 3, priceLineVisible: false });
    portfolio.setData(data.map((d) => ({ time: d.time, value: d.portfolio })));
    portfolio.createPriceLine({ price: 100, color: v("--hairline"), lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: false, title: "" });
    const byTime = new Map(data.map((d) => [d.time, d]));
    c.subscribeCrosshairMove((p) => hover.current(p.time ? (byTime.get(p.time as string) ?? null) : null));
    c.timeScale().fitContent();
    return () => c.remove();
  }, [data, dark]);
  return <div ref={host} role="img" aria-label={label} style={{ width: "100%", height: "100%" }} />;
}
