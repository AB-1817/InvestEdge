"""InvestEdge API: app assembly (middleware, lifespan, routers). Endpoint code lives in routers/."""
import asyncio
import logging
import os
import sys
from contextlib import asynccontextmanager
from datetime import datetime, timezone  # noqa: F401
from typing import Any, AsyncIterator

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

load_dotenv()

from agents_v2.routes import router as agents_v2_router  # noqa: E402
from auth import AuthMiddleware  # noqa: E402
from backtesting.routes import router as backtest_router  # noqa: E402
from chat_service import router as chat_router  # noqa: E402
from config import get_settings, testing, validate_for_startup  # noqa: E402
from data.base import DataUnavailable  # noqa: E402
from data.instruments import master as instrument_master  # noqa: E402
from db.bootstrap import ensure_schema  # noqa: E402
from db.session import dispose_engine  # noqa: E402
from funds.amfi import directory as fund_directory  # noqa: E402
from ipos import service as ipo_service  # noqa: E402
from logging_setup import RequestContextMiddleware, configure_logging, request_id_var  # noqa: E402
from observability.routes import router as metrics_router  # noqa: E402
from rag.embeddings import get_embedding_provider  # noqa: E402
from rag.routes import router as rag_router  # noqa: E402
from rate_limiter import RateLimitMiddleware  # noqa: E402
from routers import analysis, health, market, news, radar, search  # noqa: E402
from routes_funds import router as funds_router  # noqa: E402
from routes_ipos import router as ipos_router  # noqa: E402
from routes_me import router as me_router  # noqa: E402
from routes_portfolio import router as portfolio_router  # noqa: E402
from routes_track_record import router as track_record_router  # noqa: E402
from security import BodySizeLimitMiddleware, SecurityHeadersMiddleware  # noqa: E402
from telemetry import init_telemetry  # noqa: E402

if not testing() and "pytest" not in sys.modules:
    configure_logging(get_settings().log_format, get_settings().log_level)
logger = logging.getLogger("investedge")


def get_cors_origins() -> list[str]:
    raw_env = os.getenv("CORS_ORIGINS", "").strip()
    if raw_env:
        origins = [o.strip() for o in raw_env.replace(";", ",").split(",") if o.strip()]
        if origins:
            return origins
    return [
        "https://invest-edge-eight.vercel.app",
        "http://localhost:5173",
        "http://localhost:5174",
        "http://localhost:3000",
        "http://127.0.0.1:5173",
        "http://127.0.0.1:5174",
        "http://localhost:4173"
    ]

MASTER_REFRESH_SECONDS = 24 * 3600


async def _load_instrument_master_at_startup() -> None:
    """Production refuses to start without the instrument master; development warns."""
    try:
        n = await asyncio.to_thread(instrument_master.refresh)
        logger.info("Instrument master ready (%d symbols).", n)
    except Exception as e:
        if get_settings().is_production:
            raise RuntimeError(f"Instrument master could not be loaded: {e}") from e
        logger.warning("Instrument master not loaded (%s): symbols are format-validated only.", e)


async def _refresh_master_daily() -> None:
    while True:
        await asyncio.sleep(MASTER_REFRESH_SECONDS)
        try:
            await asyncio.to_thread(instrument_master.refresh)
        except Exception:
            logger.exception("Daily instrument master refresh failed; keeping yesterday's list")


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    if not testing():
        validate_for_startup()
        await ensure_schema(get_settings().is_production)
        if get_settings().is_production:
            await asyncio.to_thread(get_embedding_provider)   # fail fast if the model is missing
        await _load_instrument_master_at_startup()
        warmup = asyncio.create_task(_warmup_background())
        refresher = asyncio.create_task(_refresh_master_daily())
        ipo_watch = asyncio.create_task(ipo_service.keep_current())
    yield
    if not testing():
        refresher.cancel()
        ipo_watch.cancel()
        warmup.cancel()
    await dispose_engine()


app = FastAPI(title="InvestEdge API", version="2.0.0", lifespan=lifespan)


async def _warmup_background() -> None:
    """Pre-fill the indices and news caches so the first dashboard load is fast."""
    try:
        await asyncio.sleep(1)
        await market.get_indices_live()
        await news.fetch_news_feed("", None, 8)
    except Exception as e:
        logger.warning("Warmup notice: %s", e)
    try:
        await asyncio.to_thread(fund_directory.schemes)
    except Exception as e:
        logger.warning("Mutual fund list not loaded: %s", e)


def _cors_for(request: Request) -> dict[str, str]:
    """A crash is answered outside CORSMiddleware. Without this header the browser hides the answer and the app
    reports that the server cannot be reached."""
    origin = request.headers.get("origin")
    return {"Access-Control-Allow-Origin": origin, "Vary": "Origin"} if origin and origin in get_cors_origins() else {}


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception) -> Any:
    if isinstance(exc, HTTPException):
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.detail},
            headers=getattr(exc, "headers", None)
        )
    # This handler runs in ServerErrorMiddleware, outside RequestContextMiddleware, so read the id from scope.
    rid = request.scope.get("state", {}).get("request_id")
    token = request_id_var.set(rid)
    try:
        logger.error("Unhandled exception on %s: %s", request.url.path, exc.__class__.__name__, exc_info=exc)
    finally:
        request_id_var.reset(token)
    return JSONResponse(
        status_code=500,
        content={"detail": "An internal server error occurred processing your request.", "request_id": rid},
        headers={"x-request-id": rid or "", **_cors_for(request)},
    )

app.add_middleware(RateLimitMiddleware)
app.add_middleware(AuthMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_cors_origins(),
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", "Accept", "X-Requested-With"],
)
app.add_middleware(BodySizeLimitMiddleware, max_bytes=get_settings().max_body_bytes)
app.add_middleware(SecurityHeadersMiddleware)

app.add_middleware(RequestContextMiddleware)

for _router in (health.router, backtest_router, chat_router, me_router, portfolio_router, funds_router, ipos_router, track_record_router, rag_router,
                agents_v2_router, metrics_router, analysis.router, market.router, news.router, radar.router,
                search.router):
    app.include_router(_router)

init_telemetry(app)


@app.exception_handler(DataUnavailable)
async def _data_unavailable_handler(request: Request, exc: DataUnavailable) -> Any:
    return JSONResponse(status_code=503, content=exc.to_payload())


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)  # noqa: S104 - container entrypoint
