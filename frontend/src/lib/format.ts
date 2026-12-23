export function formatAsOf(iso: string | null | undefined): string | null {
  if (!iso) return null;
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return null;
  // A daily candle's timestamp is midnight with no zone: it names a trading day, not a clock time.
  if (/^\d{4}-\d{2}-\d{2}(T00:00(:00(\.0+)?)?)?$/.test(iso)) return `${d.toLocaleDateString("en-IN", { dateStyle: "medium" })} close`;
  return d.toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" });
}

export function formatNumber(n: number | null | undefined, digits = 2): string {
  return n == null || Number.isNaN(n) ? "—" : n.toLocaleString("en-IN", { maximumFractionDigits: digits, minimumFractionDigits: digits });
}
