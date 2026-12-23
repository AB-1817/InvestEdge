"""Symbol validation.

Format validation always applies. If an instrument master is loaded (see
load_instrument_master), symbols must also be members of it. The master is
populated by the data layer; until then only the format check is enforced and
a warning is logged at startup.
"""
import logging
import re
from typing import Annotated, Iterable, Optional, Set

from fastapi import HTTPException
from pydantic import AfterValidator

logger = logging.getLogger("investedge.symbols")

_SYMBOL_RE = re.compile(r"^[A-Z0-9][A-Z0-9&\-]{0,19}(\.(NS|BO))?$")
_INDEX_SYMBOLS = {"^NSEI", "^BSESN", "^NSEBANK"}

_master: Optional[Set[str]] = None


def load_instrument_master(symbols: Iterable[str]) -> None:
    global _master
    _master = {s.upper().replace(".NS", "").replace(".BO", "") for s in symbols}


def master_loaded() -> bool:
    return _master is not None


def normalize_symbol(raw: str) -> str:
    s = (raw or "").strip().upper()
    if s in _INDEX_SYMBOLS:
        return s
    if not _SYMBOL_RE.match(s):
        raise ValueError(f"Invalid symbol format: {raw!r}")
    base = s.replace(".NS", "").replace(".BO", "")
    if _master is not None and base not in _master:
        raise ValueError(f"Unknown symbol: {base}")
    return s


def validate_symbol(raw: str) -> str:
    """For path/query params: raises HTTP 422 on invalid symbols."""
    try:
        return normalize_symbol(raw)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from None


Symbol = Annotated[str, AfterValidator(normalize_symbol)]
