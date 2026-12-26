import type { HoldingInput, HoldingRow } from "../../queries";

export const MAX_HOLDINGS = 50;

// Column names used by broker holdings exports (Zerodha: Instrument / Qty. / Avg. cost; Upstox and others:
// Symbol / Quantity / Average price). Matched on the start of the header cell.
const COLS = {
  symbol: /^(instrument|symbol|trading ?symbol|tradingsymbol|scrip|ticker)\b/i,
  qty: /^(qty|quantity|net qty)\b/i,
  avg: /^(avg|average)/i,
};

function splitRow(line: string, sep: string): string[] {
  const out: string[] = [];
  let cur = "", quoted = false;
  for (const ch of line) {
    if (ch === '"') quoted = !quoted;
    else if (ch === sep && !quoted) { out.push(cur); cur = ""; }
    else cur += ch;
  }
  out.push(cur);
  return out.map(s => s.trim());
}

const toNumber = (s: string) => (s.trim() ? Number(s.replace(/[₹,\s]/g, "")) : NaN);

/** Reads "SYMBOL QTY AVG" lines, or a pasted CSV/TSV holdings export with a header row. Lines for the same
 *  symbol are combined: quantities added, average price weighted by quantity. */
export function parseHoldings(raw: string): HoldingInput[] {
  const lines = raw.trim().split(/\r?\n/).filter(l => l.trim());
  const rows: HoldingInput[] = [];
  const header = lines[0] ?? "";
  const sep = header.includes("\t") ? "\t" : header.includes(",") ? "," : null;
  const cols = sep ? splitRow(header, sep) : [];
  const si = cols.findIndex(c => COLS.symbol.test(c));
  const qi = cols.findIndex(c => COLS.qty.test(c));
  const ai = cols.findIndex(c => COLS.avg.test(c));

  if (sep && si >= 0 && qi >= 0 && ai >= 0) {
    for (const line of lines.slice(1)) {
      const cells = splitRow(line, sep);
      const symbol = (cells[si] ?? "").toUpperCase().replace(/-(EQ|BE)$/, "").replace(/\.NS$/, "");
      const qty = toNumber(cells[qi] ?? ""), avg = toNumber(cells[ai] ?? "");
      if (/^[A-Z0-9&-]+$/.test(symbol) && Number.isInteger(qty) && qty > 0 && avg > 0) rows.push({ symbol, qty, avg_cost: avg });
    }
  } else {
    for (const line of lines) {
      const m = line.match(/^\s*([A-Z0-9&-]+)\s+(\d+)\s+₹?(\d+(?:\.\d+)?)\s*$/i);
      if (m) rows.push({ symbol: m[1]!.toUpperCase(), qty: parseInt(m[2]!, 10), avg_cost: parseFloat(m[3]!) });
    }
  }

  const merged = new Map<string, HoldingInput>();
  for (const r of rows) {
    const m = merged.get(r.symbol);
    if (!m) { merged.set(r.symbol, { ...r }); continue; }
    const qty = m.qty + r.qty;
    m.avg_cost = Math.round(((m.avg_cost * m.qty + r.avg_cost * r.qty) / qty) * 100) / 100;
    m.qty = qty;
  }
  return [...merged.values()];
}

export const toText = (h: HoldingInput[]) => h.map(x => `${x.symbol} ${x.qty} ${x.avg_cost}`).join("\n");

/** Spreadsheets run a cell that starts with one of these as a formula, so such text is quoted with an apostrophe. */
const cell = (v: string | number | null | undefined) => {
  if (v == null) return "";
  if (typeof v === "number") return String(v);
  const safe = /^[=+\-@\t\r]/.test(v) ? `'${v}` : v;
  return /[",\n]/.test(safe) ? `"${safe.replace(/"/g, '""')}"` : safe;
};
/** The table as CSV. Its first three columns are ones this page can read back in. Missing prices stay blank. */
export function toCsv(rows: HoldingRow[], source?: string, asOf?: string): string {
  const head = ["Symbol", "Quantity", "Average price", "Price", "Invested", "Value", "Profit or loss", "Profit or loss %", "Price source", "Price as of"];
  const lines = rows.map((h) => {
    const invested = h.qty != null && h.avg_cost != null ? Math.round(h.qty * h.avg_cost * 100) / 100 : null;
    const value = h.current_price != null && h.qty != null ? Math.round(h.qty * h.current_price * 100) / 100 : null;
    const priced = h.current_price != null;
    return [h.symbol, h.qty, h.avg_cost, h.current_price, invested, value, h.pnl, h.pnl_pct, priced ? source : null, priced ? asOf : null].map(cell).join(",");
  });
  return [head.join(","), ...lines].join("\r\n") + "\r\n";
}

export type SortKey = "symbol" | "qty" | "avg_cost" | "current_price" | "pnl" | "weight_pct";
/** Sorts by one column. Rows without that figure go last in either direction; they are not zero. */
export function sortHoldings(rows: HoldingRow[], key: SortKey, desc: boolean): HoldingRow[] {
  return [...rows].sort((a, b) => {
    const x = a[key], y = b[key];
    if (x == null || y == null) return x == null && y == null ? 0 : x == null ? 1 : -1;
    const order = typeof x === "string" ? x.localeCompare(String(y)) : x - Number(y);
    return desc ? -order : order;
  });
}
