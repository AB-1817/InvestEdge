import logging
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter

logger = logging.getLogger("investedge")
router = APIRouter()

# ─── Health & Readiness Endpoints (Cloud Run / Kubernetes / Render) ───────────

@router.get("/", tags=["Health"])
async def root() -> dict[str, Any]:
    return {
        "status": "ok",
        "app": "InvestEdge Financial Intelligence API",
        "version": "2.0.0"
    }

@router.get("/health", tags=["Health"])
async def health_check() -> dict[str, Any]:
    return {"status": "ok"}

@router.get("/healthz", tags=["Health"])
async def healthz_check() -> dict[str, Any]:
    return {"status": "ok", "service": "investedge-backend", "version": "2.0.0"}

@router.get("/readyz", tags=["Health"])
async def readiness_check() -> dict[str, Any]:
    try:
        from sqlalchemy import text

        from db.session import get_engine
        async with get_engine().connect() as conn:
            await conn.execute(text("SELECT 1"))
        db_ready = True
    except Exception as e:
        logger.warning(f"Readiness check DB warning: {e}")
        db_ready = False

    return {
        "status": "ready" if db_ready else "degraded",
        "database": "ok" if db_ready else "error",
        "timestamp": datetime.now(timezone.utc).isoformat()
    }

