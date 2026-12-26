import { plain } from "../../lib/results";
import css from "./BarChart.module.css";

/** `sign` turns red below zero; `second` is the quieter colour for the other half of a pair. */
export interface BarSeries { name: string; values: (number | null)[]; tone?: "second" | "sign" }

const label = (v: number, places?: number) => plain(v, places ?? (Math.abs(v) >= 1000 ? 0 : 1));

/** Columns on one scale from a shared zero line, in the order given (oldest first); losses hang below it. */
export default function BarChart({ title, unit, spokenUnit = unit, note, periods, series, places, prefix = "", suffix = "" }: {
  title: string; unit?: string; spokenUnit?: string; note?: string | null; periods: string[]; series: BarSeries[]; places?: number; prefix?: string; suffix?: string;
}) {
  const all = series.flatMap((s) => s.values.filter((v): v is number => v != null));
  const top = Math.max(0, ...all), bottom = Math.min(0, ...all), span = top - bottom || 1;
  const pct = (v: number) => (v / span) * 100;
  const show = (v: number) => `${v < 0 ? "−" : ""}${prefix}${label(Math.abs(v), places)}${suffix}`;
  const spoken = series.map((s) => `${s.name}: ${periods.map((p, i) => `${s.values[i] == null ? "no figure" : show(s.values[i]!)} in ${p.replace("\n", " ")}`).join(", ")}`).join(". ");
  return (
    <figure className={css.chart} data-pair={series.length > 1 || undefined}>
      <figcaption>
        <h3>{title}{unit && <small>{unit}</small>}</h3>
        {series.length > 1 && <p className={css.key}>{series.map((s) => <span key={s.name} data-tone={s.tone}>{s.name}</span>)}</p>}
        {note && <p>{note}</p>}
      </figcaption>
      <div role="img" aria-label={`${spoken}.${spokenUnit ? ` In ${spokenUnit}.` : ""}`}>
        <div className={css.plot} data-below={bottom < 0 || undefined}>
          <div className={css.columns}>
            <i className={css.zero} style={{ top: `${pct(top)}%` }} />
            {periods.map((p, i) => (
              <div key={p} className={css.period}>
                {series.map((s) => {
                  const v = s.values[i];
                  return (
                    <div key={s.name} className={css.slot}>
                      {v == null
                        ? <span className={css.missing} style={{ top: `${pct(top)}%` }}>No figure</span>
                        : <div className={css.col} data-tone={s.tone} data-negative={v < 0 || undefined} style={{ top: `${pct(top - Math.max(v, 0))}%`, height: `${Math.abs(pct(v))}%` }}><span>{show(v)}</span></div>}
                    </div>
                  );
                })}
              </div>
            ))}
          </div>
        </div>
        <div className={css.periods}>{periods.map((p) => <span key={p}>{p}</span>)}</div>
      </div>
    </figure>
  );
}
export const chartGrid = css.grid;
