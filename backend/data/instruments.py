"""Daily NSE equity instrument master (Upstox public file). Feeds symbol validation and key lookup."""
import gzip
import json
import logging
from datetime import datetime, timezone
from typing import Any, Dict, Optional

import httpx

import symbols

logger = logging.getLogger("investedge.data.instruments")

NSE_MASTER_URL = "https://assets.upstox.com/market-quote/instruments/exchange/NSE.json.gz"

# Index keys are fixed identifiers, not part of the equity master.
UPSTOX_INDEX_KEYS = {
    "^NSEI": "NSE_INDEX|Nifty 50",
    "^NSEBANK": "NSE_INDEX|Nifty Bank",
    "^BSESN": "BSE_INDEX|SENSEX",
}


class InstrumentMaster:
    def __init__(self) -> None:
        self._by_symbol: Dict[str, dict[str, Any]] = {}
        self.loaded_at: Optional[str] = None
        self.source = "upstox-instrument-master"

    def __len__(self) -> int:
        return len(self._by_symbol)

    def load_rows(self, rows: list[Any]) -> int:
        out: Dict[str, dict[str, Any]] = {}
        for r in rows:
            if r.get("segment") != "NSE_EQ" or r.get("instrument_type") != "EQ":
                continue
            sym = (r.get("trading_symbol") or "").strip().upper()
            key = r.get("instrument_key")
            if sym and key:
                out[sym] = {"instrument_key": key, "name": r.get("name"), "isin": r.get("isin")}
        if not out:
            raise ValueError("Instrument master contained no NSE equities")
        self._by_symbol = out
        self.loaded_at = datetime.now(timezone.utc).isoformat()
        symbols.load_instrument_master(out.keys())
        logger.info("Instrument master loaded: %d NSE equities", len(out))
        return len(out)

    def refresh(self, client: Optional[httpx.Client] = None, url: str = NSE_MASTER_URL) -> int:
        c = client or httpx.Client(timeout=60)
        try:
            resp = c.get(url)
            resp.raise_for_status()
            rows = json.loads(gzip.decompress(resp.content))
        finally:
            if client is None:
                c.close()
        return self.load_rows(rows)

    def name_index(self) -> Dict[str, str]:
        """Normalised company name -> symbol, only where the name is unique in the master."""
        from filings.feeds import normalize_name
        seen: Dict[str, str] = {}
        dupes: set[str] = set()
        for sym, rec in self._by_symbol.items():
            n = normalize_name(rec.get("name") or "")
            if not n:
                continue
            if n in seen:
                dupes.add(n)
            seen[n] = sym
        return {n: s for n, s in seen.items() if n not in dupes}

    def name_of(self, symbol: str) -> Optional[str]:
        rec = self._by_symbol.get(symbol.upper().replace(".NS", "").replace(".BO", ""))
        return (rec.get("name") or None) if rec else None

    def search(self, query: str, limit: int = 8) -> list[dict[str, Any]]:
        """Symbols and company names matching `query`, best first: exact symbol, symbol prefix, a name that starts
        with it, a word in the name that starts with it, then anywhere in either."""
        q = " ".join(query.upper().split())
        if not q:
            return []
        hits: list[tuple[int, int, str, str]] = []
        for sym, rec in self._by_symbol.items():
            name = " ".join(str(rec.get("name") or "").upper().split())
            if sym == q:
                rank = 0
            elif sym.startswith(q):
                rank = 1
            elif name.startswith(q):
                rank = 2
            elif f" {q}" in name:
                rank = 3
            elif len(q) > 2 and (q in sym or q in name):
                rank = 4
            else:
                continue
            hits.append((rank, len(sym), sym, str(rec.get("name") or "")))
        hits.sort()
        return [{"symbol": sym, "name": name or None} for _, _, sym, name in hits[:limit]]

    def isin(self, symbol: str) -> Optional[str]:
        rec = self._by_symbol.get(symbol.upper().replace(".NS", "").replace(".BO", ""))
        return (rec.get("isin") or str(rec["instrument_key"]).partition("|")[2] or None) if rec else None

    def upstox_key(self, symbol: str) -> Optional[str]:
        s = symbol.upper()
        if s in UPSTOX_INDEX_KEYS:
            return UPSTOX_INDEX_KEYS[s]
        base = s.replace(".NS", "").replace(".BO", "")
        rec = self._by_symbol.get(base)
        return rec["instrument_key"] if rec else None


master = InstrumentMaster()
