export const inr = (n: number, digits = 2) => `₹${n.toLocaleString("en-IN", { minimumFractionDigits: digits, maximumFractionDigits: digits })}`;
const sign = (n: number) => (n > 0 ? "+" : n < 0 ? "−" : "");
export const signedInr = (n: number, digits = 2) => `${sign(n)}${inr(Math.abs(n), digits)}`;
export const signedPct = (n: number | null | undefined) => (n == null ? "" : `${sign(n)}${Math.abs(n).toFixed(2)}%`);
export const direction = (n: number | null | undefined) => (!n ? undefined : n > 0 ? "up" : "down");
export const day = (iso: string) => new Date(`${iso}T00:00:00`).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });
