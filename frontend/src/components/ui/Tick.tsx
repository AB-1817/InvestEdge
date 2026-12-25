import { useEffect, useRef, useState } from "react";

const ROLL_MS = 650;
const easeOut = (t: number) => 1 - (1 - t) ** 3;
const reduced = () => typeof window.matchMedia === "function" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

/**
 * A live figure. The first value renders as is; when a refresh brings a new value it rolls from the old one
 * and briefly takes the colour of the move (green up, red down), as a terminal does.
 */
export default function Tick({ value, format, className }: { value: number; format: (n: number) => string; className?: string }) {
  const [shown, setShown] = useState(value);
  const [move, setMove] = useState<{ dir: "up" | "down"; n: number } | null>(null);
  const prev = useRef(value);

  useEffect(() => {
    const from = prev.current;
    prev.current = value;
    if (from === value) return;
    setMove((m) => ({ dir: value > from ? "up" : "down", n: (m?.n ?? 0) + 1 }));
    if (reduced()) {
      setShown(value);
      return;
    }
    let raf = 0;
    const start = performance.now();
    const step = () => {
      const t = Math.min(1, Math.max(0, (performance.now() - start) / ROLL_MS));
      setShown(t === 1 ? value : from + (value - from) * easeOut(t));
      if (t < 1) raf = requestAnimationFrame(step);
    };
    raf = requestAnimationFrame(step);
    return () => cancelAnimationFrame(raf);
  }, [value]);

  return (
    <span key={move?.n ?? 0} className={[className, move ? `tick-${move.dir}` : ""].filter(Boolean).join(" ")}>
      {format(shown)}
    </span>
  );
}
