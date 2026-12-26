import type { CSSProperties } from "react";
import css from "./segmented.module.css";

/** One choice out of a few short ones, with a highlight that slides to the choice. */
export default function Segmented<T extends string>({ label, options, value, onChange }: { label: string; options: readonly { id: T; label: string }[]; value: T; onChange: (v: T) => void }) {
  return (
    <div role="group" aria-label={label} className={css.group} style={{ "--at": options.findIndex((o) => o.id === value), "--n": options.length } as CSSProperties}>
      <span className={css.slider} aria-hidden="true" />
      {options.map((o) => <button key={o.id} type="button" aria-pressed={o.id === value} className={css.option} onClick={() => onChange(o.id)}>{o.label}</button>)}
    </div>
  );
}
