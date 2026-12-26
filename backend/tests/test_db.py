"""Phase 5: migrations, schema drift, startup checks, conversations, SQLite dev path, background jobs."""
import asyncio
import os
import subprocess
import sys
import uuid

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

import db.session as dbs
from config import reset_settings_cache
from db.bootstrap import ensure_schema, head_revision
from db.conversation_repo import MAX_HISTORY_MESSAGES, ConversationRepository
from db.ledger_repo import SignalLedgerRepository
from db.models import Base
from main import app

run = asyncio.run
BACKEND = os.path.join(os.path.dirname(__file__), "..")


def _fresh_db(pg_url: str) -> str:
    name = "t_" + uuid.uuid4().hex[:10]
    admin = create_engine(pg_url, isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        c.execute(text(f'CREATE DATABASE "{name}"'))
    admin.dispose()
    return make_url(pg_url).set(database=name).render_as_string(hide_password=False)


def _alembic(url: str, *args: str):
    return subprocess.run([sys.executable, "-m", "alembic", *args], cwd=BACKEND, capture_output=True, text=True,
                          env={**os.environ, "DATABASE_URL": url})


def test_migrations_run_up_down_up(pg_url):
    url = _fresh_db(pg_url)
    assert _alembic(url, "upgrade", "head").returncode == 0
    assert _alembic(url, "downgrade", "base").returncode == 0
    r = _alembic(url, "upgrade", "head")
    assert r.returncode == 0, r.stderr
    eng = create_engine(url)
    with eng.connect() as c:
        tables = {r[0] for r in c.execute(text("select tablename from pg_tables where schemaname='public'"))}
        assert {"signals", "signal_outcomes", "conversations", "messages", "llm_metrics", "rag_chunks"} <= tables
        assert c.execute(text("select extversion from pg_extension where extname='vector'")).scalar_one()
        assert c.execute(text("select count(*) from pg_indexes where indexname='ix_rag_chunks_embedding'")).scalar_one() == 1
    eng.dispose()


def test_models_match_the_migrations(pg_url):
    """Fails when someone edits a model without writing a migration."""
    url = _fresh_db(pg_url)
    assert _alembic(url, "upgrade", "head").returncode == 0
    eng = create_engine(url)
    with eng.connect() as c:
        ctx = MigrationContext.configure(c, opts={"compare_type": True,
                                                   "include_object": lambda o, name, t, r, cmp: name != "rag_chunks"})
        diff = compare_metadata(ctx, Base.metadata)
    eng.dispose()
    assert diff == [], diff


def test_production_refuses_an_unmigrated_database(pg_url, monkeypatch):
    url = _fresh_db(pg_url)                                   # empty: no alembic_version
    monkeypatch.setenv("DATABASE_URL", url)
    reset_settings_cache()
    dbs.set_database_url(None)
    with pytest.raises(RuntimeError, match="alembic upgrade head"):
        run(ensure_schema(production=True))
    run(ensure_schema(production=False))                      # development only warns


def test_production_accepts_a_migrated_database(pg_url, monkeypatch):
    url = _fresh_db(pg_url)
    assert _alembic(url, "upgrade", "head").returncode == 0
    monkeypatch.setenv("DATABASE_URL", url)
    reset_settings_cache()
    dbs.set_database_url(None)
    run(ensure_schema(production=True))
    assert head_revision() == "0004"


def test_every_table_is_closed_to_supabases_public_api_role(pg_url):
    """Supabase grants its public "anon" role access to new tables, so row level security has to stop it."""
    url = _fresh_db(pg_url)
    assert _alembic(url, "upgrade", "head").returncode == 0
    eng = create_engine(url)
    with eng.begin() as c:
        open_tables = c.execute(text("SELECT relname FROM pg_class WHERE relkind = 'r' AND relnamespace = 'public'::regnamespace "
                                     "AND NOT relrowsecurity")).scalars().all()
        assert open_tables == []
        c.execute(text("INSERT INTO saved_holdings (user_id, symbol, qty, avg_cost) VALUES ('u1', 'TCS', 1, 10)"))
        c.execute(text("CREATE ROLE anon_stub"))
        c.execute(text("GRANT SELECT ON ALL TABLES IN SCHEMA public TO anon_stub"))
        assert c.execute(text("SELECT count(*) FROM saved_holdings")).scalar_one() == 1      # the backend still reads
        c.execute(text("SET LOCAL ROLE anon_stub"))
        assert c.execute(text("SELECT count(*) FROM saved_holdings")).scalar_one() == 0      # the public role does not
        c.execute(text("RESET ROLE"))
        c.execute(text("DROP OWNED BY anon_stub"))
        c.execute(text("DROP ROLE anon_stub"))
    eng.dispose()


def test_readyz_reports_database_ok():
    r = TestClient(app).get("/readyz", headers={"Authorization": ""})
    assert r.json()["database"] == "ok" and r.json()["status"] == "ready"


# ── Conversations ────────────────────────────────────────────────────────────

def test_conversation_history_is_persistent_ordered_and_bounded():
    for i in range(15):
        assert run(ConversationRepository.append("conv-abcdef12", "u1", [{"role": "user", "content": f"q{i}"},
                                                                          {"role": "assistant", "content": f"a{i}"}]))
    hist = run(ConversationRepository.get("conv-abcdef12", "u1"))
    assert len(hist) == MAX_HISTORY_MESSAGES
    assert hist[-1] == {"role": "assistant", "content": "a14"} and hist[0]["content"] == "q5"


def test_conversation_is_invisible_to_other_users():
    run(ConversationRepository.append("conv-abcdef12", "u1", [{"role": "user", "content": "secret"}]))
    assert run(ConversationRepository.get("conv-abcdef12", "u2")) is None
    assert run(ConversationRepository.append("conv-abcdef12", "u2", [{"role": "user", "content": "x"}])) is False
    assert run(ConversationRepository.get("conv-abcdef12", "u1")) == [{"role": "user", "content": "secret"}]
    assert run(ConversationRepository.get("never-existed", "u2")) == []


def test_conversation_survives_an_engine_restart():
    run(ConversationRepository.append("conv-abcdef12", "u1", [{"role": "user", "content": "kept"}]))
    run(dbs.dispose_engine())
    assert run(ConversationRepository.get("conv-abcdef12", "u1"))[0]["content"] == "kept"


# ── Development SQLite path ──────────────────────────────────────────────────

def test_sqlite_dev_database_works_without_postgres(tmp_path, monkeypatch):
    from ledger_service import record_investedge_signal
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{(tmp_path / 'dev.db').as_posix()}")
    reset_settings_cache()
    dbs.set_database_url(None)
    assert not dbs.is_postgres()
    run(ensure_schema(production=False))
    sid = run(record_investedge_signal(symbol="TCS", signal_type="x", strategy_name="s", signal_direction="bullish",
                                       signal_price=10.0, signal_timestamp="2025-01-01T00:00:00+00:00"))
    assert sid and len(run(SignalLedgerRepository.get_signal_detail(sid))["outcomes"]) == 3
    with pytest.raises(RuntimeError, match="Postgres"):
        run(ensure_schema(production=True))


def test_a_second_portfolio_visit_works_on_sqlite(tmp_path, monkeypatch):
    """SQLite returns times without a zone; comparing one with a headline's time used to crash the page."""
    import routes_portfolio
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{(tmp_path / 'dev.db').as_posix()}")
    reset_settings_cache()
    dbs.set_database_url(None)
    run(ensure_schema(production=False))

    async def _news(*_a, **_k):
        return [{"title": "TCS", "time": "2099-01-01T00:00:00+00:00", "source": "stub"}]

    async def _filings():
        return {"items": [], "fetched_at": "2026-01-01T00:00:00+00:00"}

    monkeypatch.setattr(routes_portfolio, "fetch_news_feed", _news)
    monkeypatch.setattr(routes_portfolio, "filings_snapshot", _filings)
    c = TestClient(app)
    c.put("/api/me/portfolio", json={"holdings": [{"symbol": "TCS", "qty": 1, "avg_cost": 1}]})
    c.post("/api/me/portfolio/seen")
    r = c.get("/api/me/portfolio/updates")
    assert r.status_code == 200
    assert r.json()["holdings"][0]["news"][0]["new"] is True


# ── Jobs ─────────────────────────────────────────────────────────────────────

def test_enqueue_runs_inline_only_without_redis(monkeypatch):
    import jobs
    monkeypatch.delenv("REDIS_URL", raising=False)
    reset_settings_cache()
    out = run(jobs.enqueue("evaluate_outcomes"))
    assert out["status"] == "completed_inline" and out["result"]["resolved"] == 0


def test_enqueue_uses_the_queue_when_available():
    import jobs
    seen = []

    class Pool:
        async def enqueue_job(self, name, *a):
            seen.append((name, a))
            return type("J", (), {"job_id": "abc"})()

    jobs.set_pool(Pool())
    try:
        assert run(jobs.enqueue("ingest_rag", ["TCS"])) == {"status": "queued", "job": "ingest_rag", "job_id": "abc"}
        assert seen == [("ingest_rag", (["TCS"],))]
        with pytest.raises(ValueError):
            run(jobs.enqueue("rm_rf"))
    finally:
        jobs.set_pool(None)


def test_worker_schedules_outcome_evaluation_after_market_close():
    import jobs
    names = {f.__name__ for f in jobs.WorkerSettings.functions}
    assert {"evaluate_outcomes", "ingest_rag"} <= names
    cron = jobs.WorkerSettings.cron_jobs[0]
    assert cron.hour == {10} and cron.minute == {15}          # 15:45 IST


def test_chat_history_is_stored_per_user_in_the_database(monkeypatch):
    import httpx
    monkeypatch.setenv("GROQ_API_KEY", "gsk_x")
    reset_settings_cache()

    class R:
        status_code, is_success, headers = 200, True, {"content-type": "application/json"}

        def json(self):
            return {"choices": [{"message": {"role": "assistant", "content": "hello back"}}], "usage": {"total_tokens": 5,
                    "prompt_tokens": 3, "completion_tokens": 2}}

    async def post(*a, **k):
        return R()

    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    c = TestClient(app)
    cid = c.post("/api/chat", json={"message": "hi"}).json()["conversation_id"]
    hist = run(ConversationRepository.get(cid, "11111111-1111-1111-1111-111111111111"))
    assert [m["role"] for m in hist] == ["user", "assistant"] and hist[1]["content"] == "hello back"
    from observability.metrics import get_recent_calls
    calls = run(get_recent_calls(5))
    assert calls and calls[0]["provider"] == "groq" and calls[0]["total_tokens"] == 5
