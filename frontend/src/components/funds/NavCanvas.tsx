import { ColorType, LineSeries, createChart } from "lightweight-charts";
import { useEffect, useRef } from "react";
import { useTheme } from "../../theme";
import type { NavPoint } from "./api";

export default function NavCanvas({ data, label, onHover }: { data: NavPoint[]; label: string; onHover: (p: NavPoint | null) => void }) {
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
      handleScroll: false,
      handleScale: false,
    });
    const line = c.addSeries(LineSeries, { color: v("--primary"), lineWidth: 2, priceLineVisible: false });
    line.setData(data.map((d) => ({ time: d.time, value: d.nav })));
    const byTime = new Map(data.map((d) => [d.time, d]));
    c.subscribeCrosshairMove((p) => hover.current(p.time ? (byTime.get(p.time as string) ?? null) : null));
    c.timeScale().fitContent();
    return () => c.remove();
  }, [data, dark]);
  return <div ref={host} role="img" aria-label={label} style={{ width: "100%", height: "100%" }} />;
}
