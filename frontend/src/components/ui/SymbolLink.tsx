import { Link } from "react-router-dom";
import { baseSymbol, companyPath, isSymbol } from "../../lib/symbol";

/** A stock symbol that opens its company page. Text that isn't an NSE symbol stays plain. */
export default function SymbolLink({ symbol, className }: { symbol: string; className?: string }) {
  const s = baseSymbol(symbol);
  if (!isSymbol(s)) return <span className={className}>{symbol}</span>;
  return <Link to={companyPath(s)} className={`symbol-link ${className ?? ""}`}>{s}</Link>;
}
