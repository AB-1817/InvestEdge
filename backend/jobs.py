"""Background jobs (Arq on Redis). Run the worker with:  arq jobs.WorkerSettings

Web requests enqueue; the worker executes. Without REDIS_URL (development only) enqueue() runs the job inline and says so.
"""
import asyncio
import logging
from typing import Any, Dict, Optional

from arq import create_pool, cron
from arq.connections import ArqRedis, RedisSettings

from config import get_settings

logger = logging.getLogger("investedge.jobs")


async def evaluate_outcomes(ctx: Dict[str, Any]) -> Dict[str, Any]:
    from outcome_evaluator import evaluate_pending_signals
    return await evaluate_pending_signals()


async def ingest_rag(ctx: Dict[str, Any], symbols: Optional[list[str]] = None) -> Dict[str, Any]:
    from rag.ingest import run_full_ingestion
    return await asyncio.to_thread(run_full_ingestion, symbols)


JOBS = {"evaluate_outcomes": evaluate_outcomes, "ingest_rag": ingest_rag}


def _redis_settings() -> RedisSettings:
    return RedisSettings.from_dsn(get_settings().redis_url or "redis://localhost:6379")


class WorkerSettings:
    functions = [evaluate_outcomes, ingest_rag]
    # 10:15 UTC = 15:45 IST, after the NSE close
    cron_jobs = [cron(evaluate_outcomes, hour={10}, minute={15}, run_at_startup=False)]
    redis_settings = _redis_settings()
    max_jobs = 4
    job_timeout = 900


_pool: Optional[ArqRedis] = None


def set_pool(pool: Optional[Any]) -> None:
    global _pool
    _pool = pool


async def enqueue(name: str, *args: Any) -> Dict[str, Any]:
    global _pool
    if name not in JOBS:
        raise ValueError(f"Unknown job: {name}")
    if not get_settings().redis_url and _pool is None:
        logger.warning("REDIS_URL not set: running job %s inline (development only).", name)
        return {"status": "completed_inline", "job": name, "result": await JOBS[name]({}, *args)}
    if _pool is None:
        _pool = await create_pool(_redis_settings())
    job = await _pool.enqueue_job(name, *args)
    if job is None:
        return {"status": "already_queued", "job": name}
    return {"status": "queued", "job": name, "job_id": job.job_id}
