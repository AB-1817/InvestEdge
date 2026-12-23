"""
Internal LLM metrics layer for InvestEdge.

Persists LLM telemetry (tokens, latency, tokens/sec, provider, model, estimated cost) to the llm_metrics table and
aggregates it: p50/p95 latency, cost per request, error rate, per-model breakdown.
"""
import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import numpy as np
from sqlalchemy import select

from db.models import LLMCall
from db.session import session_scope
from observability.pricing import calculate_llm_cost

logger = logging.getLogger("investedge.observability.metrics")


async def record_llm_call(
    trace_id: str,
    provider: str,
    model: str,
    prompt_tokens: int,
    completion_tokens: int,
    latency_ms: float,
    status: str = "success",
    error_message: Optional[str] = None,
    endpoint: Optional[str] = None,
    session_id: Optional[str] = None,
    call_id: Optional[str] = None,
    user_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Persists one LLM invocation. A storage failure is logged and does not fail the request."""
    prompt_toks = max(0, int(prompt_tokens))
    comp_toks = max(0, int(completion_tokens))
    lat_ms = max(0.0, float(latency_ms))
    tps = round(comp_toks / (lat_ms / 1000.0), 2) if lat_ms > 0 and comp_toks > 0 else 0.0
    record = {
        "call_id": call_id or f"llm_{uuid.uuid4().hex[:12]}", "trace_id": trace_id, "session_id": session_id,
        "user_id": user_id, "endpoint": endpoint or "/api/chat", "provider": provider.lower(), "model": model,
        "prompt_tokens": prompt_toks, "completion_tokens": comp_toks, "total_tokens": prompt_toks + comp_toks,
        "latency_ms": lat_ms, "tokens_per_sec": tps,
        "estimated_cost_usd": calculate_llm_cost(model, prompt_toks, comp_toks),
        "status": status, "error_message": error_message, "created_at": datetime.now(timezone.utc),
    }
    try:
        async with session_scope() as s:
            s.add(LLMCall(**record))
    except Exception:
        logger.exception("Failed to record LLM call telemetry")
    created_at = datetime.now(timezone.utc)
    return {**record, "created_at": created_at.isoformat()}


def _empty_summary(hours: int) -> Dict[str, Any]:
    return {"period_hours": hours, "total_calls": 0, "successful_calls": 0, "failed_calls": 0, "error_rate_pct": 0.0,
            "tokens": {"prompt": 0, "completion": 0, "total": 0},
            "costs": {"total_cost_usd": 0.0, "avg_cost_per_request_usd": 0.0},
            "latency_ms": {"p50": 0.0, "p95": 0.0, "mean": 0.0}, "mean_tokens_per_sec": 0.0, "models": {}}


async def get_metrics_summary(hours: int = 24) -> Dict[str, Any]:
    since = datetime.now(timezone.utc) - timedelta(hours=hours)
    async with session_scope() as s:
        rows = (await s.execute(select(LLMCall).where(LLMCall.created_at >= since))).scalars().all()
    if not rows:
        return _empty_summary(hours)

    total = len(rows)
    ok = sum(1 for r in rows if r.status == "success")
    cost = round(sum(r.estimated_cost_usd for r in rows), 6)
    lat = [float(r.latency_ms) for r in rows]
    tps = [float(r.tokens_per_sec) for r in rows if r.tokens_per_sec > 0]
    models: Dict[str, Dict[str, Any]] = {}
    for r in rows:
        m = models.setdefault(r.model, {"calls": 0, "total_tokens": 0, "cost_usd": 0.0, "provider": r.provider})
        m["calls"] += 1
        m["total_tokens"] += r.total_tokens
        m["cost_usd"] = round(m["cost_usd"] + r.estimated_cost_usd, 6)
    return {
        "period_hours": hours, "total_calls": total, "successful_calls": ok, "failed_calls": total - ok,
        "error_rate_pct": round((total - ok) / total * 100.0, 2),
        "tokens": {"prompt": sum(r.prompt_tokens for r in rows), "completion": sum(r.completion_tokens for r in rows),
                   "total": sum(r.total_tokens for r in rows)},
        "costs": {"total_cost_usd": cost, "avg_cost_per_request_usd": round(cost / total, 6)},
        "latency_ms": {"p50": round(float(np.percentile(lat, 50)), 2), "p95": round(float(np.percentile(lat, 95)), 2),
                       "mean": round(float(np.mean(lat)), 2)},
        "mean_tokens_per_sec": round(float(np.mean(tps)), 2) if tps else 0.0,
        "models": models,
    }


async def get_recent_calls(limit: int = 50) -> List[Dict[str, Any]]:
    async with session_scope() as s:
        rows = (await s.execute(select(LLMCall).order_by(LLMCall.created_at.desc())
                                .limit(min(max(1, limit), 200)))).scalars().all()
    cols = ["call_id", "trace_id", "session_id", "endpoint", "provider", "model", "prompt_tokens", "completion_tokens",
            "total_tokens", "latency_ms", "tokens_per_sec", "estimated_cost_usd", "status", "error_message"]
    return [{**{c: getattr(r, c) for c in cols}, "created_at": r.created_at.isoformat()} for r in rows]
