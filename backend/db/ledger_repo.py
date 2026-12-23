"""Signal ledger access (async). Idempotent inserts, immutable snapshots, 1/5/15-day outcome rows."""
from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional, cast

from sqlalchemy import select, update
from sqlalchemy.engine import CursorResult
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import selectinload

from db.models import Signal, SignalOutcome
from db.session import session_scope
from models_ledger import SignalRecordSchema

HORIZONS = (1, 5, 15)
_BULL = {"BUY", "BULLISH", "UP", "LONG"}
_BEAR = {"SELL", "BEARISH", "DOWN", "SHORT"}


def normalize_bias(direction: str) -> str:
    d = (direction or "").upper()
    if d in _BULL:
        return "bullish"
    if d in _BEAR:
        return "bearish"
    raise ValueError(f"Unknown signal direction: {direction!r}")


def _aware(ts: str) -> datetime:
    dt = datetime.fromisoformat(ts)
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _iso(v: Any) -> Optional[str]:
    return v.isoformat() if v is not None else None


def _outcome_dict(o: SignalOutcome) -> Dict[str, Any]:
    return {"id": o.id, "signal_id": o.signal_id, "horizon_days": o.horizon_days, "status": o.status,
            "evaluation_date": _iso(o.evaluation_date), "outcome_price": o.outcome_price, "return_pct": o.return_pct,
            "benchmark_return_pct": o.benchmark_return_pct, "alpha_pct": o.alpha_pct, "result": o.result,
            "updated_at": _iso(o.updated_at)}


def _signal_dict(s: Signal) -> Dict[str, Any]:
    return {"signal_id": s.signal_id, "symbol": s.symbol, "signal_type": s.signal_type, "strategy_name": s.strategy_name,
            "signal_direction": s.signal_direction, "signal_timestamp": _iso(s.signal_timestamp),
            "signal_price": s.signal_price, "market_regime": s.market_regime,
            "source_data_snapshot": s.source_data_snapshot or {}, "engine_version": s.engine_version,
            "created_at": _iso(s.created_at)}


class SignalLedgerRepository:
    @staticmethod
    async def save_signal(record: SignalRecordSchema) -> bool:
        """False if the same (symbol, type, strategy, timestamp) was already recorded."""
        sig = Signal(signal_id=record.signal_id, symbol=record.symbol.upper(), signal_type=record.signal_type,
                     strategy_name=record.strategy_name, signal_direction=normalize_bias(record.signal_direction),
                     signal_timestamp=_aware(record.signal_timestamp), signal_price=record.signal_price,
                     market_regime=record.market_regime, source_data_snapshot=record.source_data_snapshot,
                     engine_version=record.engine_version, created_at=_aware(record.created_at),
                     outcomes=[SignalOutcome(horizon_days=h, status="PENDING") for h in HORIZONS])
        async with session_scope() as s:
            try:
                async with s.begin_nested():
                    s.add(sig)
                    await s.flush()
            except IntegrityError:
                return False
        return True

    @staticmethod
    async def get_pending_outcomes() -> List[Dict[str, Any]]:
        async with session_scope() as s:
            rows = (await s.execute(
                select(SignalOutcome.id, SignalOutcome.horizon_days, Signal.signal_id, Signal.symbol,
                       Signal.signal_direction, Signal.signal_timestamp, Signal.signal_price, Signal.market_regime,
                       Signal.engine_version)
                .join(Signal, Signal.signal_id == SignalOutcome.signal_id)
                .where(SignalOutcome.status == "PENDING"))).all()
        return [{"outcome_id": r.id, "horizon_days": r.horizon_days, "signal_id": r.signal_id, "symbol": r.symbol,
                 "signal_direction": r.signal_direction, "signal_timestamp": _iso(r.signal_timestamp),
                 "signal_price": r.signal_price, "market_regime": r.market_regime,
                 "engine_version": r.engine_version} for r in rows]

    @staticmethod
    async def update_outcome(outcome_id: int, evaluation_date: str, outcome_price: float, return_pct: float,
                             benchmark_return_pct: float, alpha_pct: float, result: str) -> bool:
        """PENDING -> RESOLVED exactly once; resolved rows are never rewritten."""
        async with session_scope() as s:
            res = await s.execute(
                update(SignalOutcome).where(SignalOutcome.id == outcome_id, SignalOutcome.status == "PENDING")
                .values(status="RESOLVED", evaluation_date=date.fromisoformat(evaluation_date[:10]),
                        outcome_price=outcome_price, return_pct=return_pct, benchmark_return_pct=benchmark_return_pct,
                        alpha_pct=alpha_pct, result=result, updated_at=datetime.now(timezone.utc)))
            return bool(cast("CursorResult[Any]", res).rowcount > 0)

    @staticmethod
    async def list_signals(symbol: Optional[str] = None, signal_type: Optional[str] = None,
                           result: Optional[str] = None, horizon_days: int = 15, limit: int = 100) -> List[Dict[str, Any]]:
        q = (select(Signal, SignalOutcome).join(SignalOutcome, SignalOutcome.signal_id == Signal.signal_id)
             .where(SignalOutcome.horizon_days == horizon_days))
        if symbol:
            q = q.where(Signal.symbol == symbol.upper())
        if signal_type:
            q = q.where(Signal.signal_type == signal_type)
        if result:
            q = q.where(SignalOutcome.result == result)
        q = q.order_by(Signal.signal_timestamp.desc()).limit(limit)
        async with session_scope() as s:
            rows = (await s.execute(q)).all()
        out = []
        for sig, o in rows:
            d = _signal_dict(sig)
            d.update(horizon_days=o.horizon_days, status=o.status, evaluation_date=_iso(o.evaluation_date),
                     outcome_price=o.outcome_price, return_pct=o.return_pct,
                     benchmark_return_pct=o.benchmark_return_pct, alpha_pct=o.alpha_pct, result=o.result)
            out.append(d)
        return out

    @staticmethod
    async def get_signal_detail(signal_id: str) -> Optional[Dict[str, Any]]:
        async with session_scope() as s:
            sig = (await s.execute(select(Signal).options(selectinload(Signal.outcomes))
                                   .where(Signal.signal_id == signal_id))).scalar_one_or_none()
            if sig is None:
                return None
            d = _signal_dict(sig)
            d["outcomes"] = [_outcome_dict(o) for o in sig.outcomes]
            return d
