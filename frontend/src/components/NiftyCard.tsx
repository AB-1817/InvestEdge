import { useId, useMemo, useState } from "react";
import { isUnavailable } from "../api";
import { formatAsOf } from "../lib/format";
import { useNiftyHistory, type NiftyHistory, type NiftyRange } from "../queries";
import s from "./NiftyCard.module.css";
import Tick from "./ui/Tick";

const RANGES: { id: NiftyRange; label: string }[] = [
  { id: "1mo", label: "1M" },
  { id: "6mo", label: "6M" },
  { id: "1y", label: "1Y" },
];

const W = 600;
const H = 220;
const PAD = { top: 12, right: 64, bottom: 28, left: 0 };
const inr = (n: number) => n.toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const short = (n: number) => n.toLocaleString("en-IN", { maximumFractionDigits: 0 });

function dateLabel(iso: string, range: NiftyRange) {
  const d = new Date(`${iso}T00:00:00`);
  return range === "1mo"
    ? d.toLocaleDateString("en-IN", { day: "numeric", month: "short" })
    : d.toLocaleDateString("en-IN", { month: "short", year: "2-digit" });
}

/** Rounded gridline values that cover [min, max]. */
function ticks(min: number, max: number, count = 4) {
  const raw = (max - min) / count;
  const mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((x) => x >= raw) ?? raw;
  const lo = Math.floor(min / step) * step;
  const out: number[] = [];
  for (let v = lo; v <= max + step * 0.01; v += step) out.push(v);
  return out;
}

function Chart({ data, range }: { data: NiftyHistory; range: NiftyRange }) {
  const gid = useId();
  const [hover, setHover] = useState<number | null>(null);
  const geo = useMemo(() => {
    const closes = data.points.map((p) => p.close);
    let min = Math.min(...closes);
    let max = Math.max(...closes);
    const pad = (max - min) * 0.08 || max * 0.01;
    min -= pad;
    max += pad;
    const grid = ticks(min, max).filter((v) => v >= min && v <= max);
    const iw = W - PAD.left - PAD.right;
    const ih = H - PAD.top - PAD.bottom;
    const x = (i: number) => PAD.left + (i / Math.max(1, closes.length - 1)) * iw;
    const y = (v: number) => PAD.top + (1 - (v - min) / (max - min)) * ih;
    const line = closes.map((c, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(c).toFixed(1)}`).join("");
    const area = `${line}L${x(closes.length - 1).toFixed(1)},${PAD.top + ih}L${x(0).toFixed(1)},${PAD.top + ih}Z`;
    const xTicks = [0, 0.25, 0.5, 0.75, 1].map((f) => Math.round(f * (closes.length - 1)));
    return { x, y, line, area, grid, xTicks, ih };
  }, [data]);

  const last = data.points.length - 1;
  const hp = hover === null ? null : data.points[hover];

  function onMove(e: React.PointerEvent<SVGSVGElement>) {
    const box = e.currentTarget.getBoundingClientRect();
    const px = ((e.clientX - box.left) / box.width) * W;
    const iw = W - PAD.left - PAD.right;
    const i = Math.round(((px - PAD.left) / iw) * last);
    setHover(Math.max(0, Math.min(last, i)));
  }

  return (
    <div className={s.chartWrap}>
      <svg
        viewBox={`0 0 ${W} ${H}`}
        className={s.chart}
        role="img"
        aria-label={`Nifty 50 daily closes, ${data.points[0]?.date} to ${data.points[last]?.date}, from ${short(Math.min(...data.points.map((p) => p.close)))} to ${short(Math.max(...data.points.map((p) => p.close)))}`}
        onPointerMove={onMove}
        onPointerLeave={() => setHover(null)}
      >
        <defs>
          <linearGradient id={gid} x1="0" x2="0" y1="0" y2="1">
            <stop offset="0%" stopColor="var(--primary)" stopOpacity="0.22" />
            <stop offset="100%" stopColor="var(--primary)" stopOpacity="0" />
          </linearGradient>
        </defs>
        {geo.grid.map((v) => (
          <g key={v}>
            <line x1={PAD.left} x2={W - PAD.right} y1={geo.y(v)} y2={geo.y(v)} className={s.grid} />
            <text x={W - PAD.right + 10} y={geo.y(v) + 4} className={s.axis}>{short(v)}</text>
          </g>
        ))}
        <path d={geo.area} fill={`url(#${gid})`} className={s.area} />
        <path d={geo.line} pathLength={1} className={s.line} />
        {geo.xTicks.map((i, k) => (
          <text key={i} x={geo.x(i)} y={H - 6} className={s.axis} textAnchor={k === 0 ? "start" : k === 4 ? "end" : "middle"}>
            {dateLabel(data.points[i]!.date, range)}
          </text>
        ))}
        <g className={s.end} style={{ opacity: hp ? 0 : 1 }}>
          <circle cx={geo.x(last)} cy={geo.y(data.points[last]!.close)} r="4" className={s.ring} />
          <circle cx={geo.x(last)} cy={geo.y(data.points[last]!.close)} r="4" className={s.dot} />
        </g>
        {hp && hover !== null && (
          <g>
            <line x1={geo.x(hover)} x2={geo.x(hover)} y1={PAD.top} y2={PAD.top + geo.ih} className={s.cross} />
            <circle cx={geo.x(hover)} cy={geo.y(hp.close)} r="4.5" className={s.dot} />
          </g>
        )}
      </svg>
      {hp && (
        <div className={s.tip} style={{ left: `${(geo.x(hover!) / W) * 100}%` }}>
          <span className="mono">{inr(hp.close)}</span>
          <span>{dateLabel(hp.date, "1mo")} {hp.date.slice(0, 4)}</span>
        </div>
      )}
    </div>
  );
}

export default function NiftyCard() {
  const [range, setRange] = useState<NiftyRange>("1mo");
  const q = useNiftyHistory(range);
  const d = q.data;
  const ok = d && !isUnavailable(d) && d.points.length > 1;

  return (
    <figure className={s.card} aria-labelledby="nifty-cap">
      <div className={s.head}>
        <div>
          <div className={s.name}>
            Nifty 50 <span className={s.exch}>NSE</span>
          </div>
          {ok ? (
            <div className={s.valueRow}>
              <Tick className={s.value} value={d.last_close} format={inr} />
              <span className={d.day_change_pct >= 0 ? s.up : s.down}>
                {d.day_change_pct >= 0 ? "+" : "−"}{Math.abs(d.day_change_pct).toFixed(2)}%
              </span>
            </div>
          ) : (
            <div className={s.valueRow}>
              <span className={`${s.value} ${s.muted}`}>{q.isLoading ? "Loading" : "Data unavailable"}</span>
            </div>
          )}
        </div>
        <div className={s.tabs} role="group" aria-label="Range" style={{ "--at": RANGES.findIndex((r) => r.id === range) } as React.CSSProperties}>
          <span className={s.slider} aria-hidden="true" />
          {RANGES.map((r) => (
            <button key={r.id} type="button" aria-pressed={range === r.id} className={`${s.tab} ${range === r.id ? s.tabOn : ""}`} onClick={() => setRange(r.id)}>
              {r.label}
            </button>
          ))}
        </div>
      </div>

      {ok ? (
        <Chart key={range} data={d} range={range} />
      ) : (
        <div className={s.empty}>
          {q.isLoading ? (
            <span className={s.skeleton} aria-hidden="true" />
          ) : (
            <p>
              No data source answered just now, so there is no chart. InvestEdge shows this instead of an estimate.
            </p>
          )}
        </div>
      )}

      <figcaption id="nifty-cap" className={s.meta}>
        {ok ? (
          <>
            <span>Daily closes. Change is from the previous close.</span>
            <span className="mono">
              source: {d.source} · close of {new Date(`${d.points[d.points.length - 1]!.date}T00:00:00`).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" })}
            </span>
          </>
        ) : d && isUnavailable(d) ? (
          <span className="mono">
            tried: {d.source} · checked {formatAsOf(d.as_of) ?? d.as_of}
          </span>
        ) : q.isError ? (
          <span>Couldn't reach the server.</span>
        ) : (
          <span>Daily closes from the market-data provider.</span>
        )}
      </figcaption>
    </figure>
  );
}
