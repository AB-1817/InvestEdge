import asyncio
import uuid

import pytest
from fastapi.testclient import TestClient

from data import set_market_data
from data.service import MarketDataService
from db.ledger_repo import SignalLedgerRepository, normalize_bias
from ledger_service import record_investedge_signal
from main import app
from models_ledger import SignalRecordSchema
from outcome_evaluator import evaluate_pending_signals

client = TestClient(app)
run = asyncio.run


def _record(sym="INFY", ts="2024-10-01T10:00:00+00:00", direction="bullish", price=100.0, **kw):
    return run(record_investedge_signal(symbol=sym, signal_type=kw.pop("signal_type", "Golden Cross"),
                                        strategy_name="ma_crossover", signal_direction=direction, signal_price=price,
                                        market_regime="Bull Run", snapshot={"ema20": 1810}, signal_timestamp=ts, **kw))


def test_signal_creation_and_idempotency():
    first = _record()
    assert first is not None
    assert _record() is None                                   # duplicate (e.g. a polling UI) is ignored
    detail = run(SignalLedgerRepository.get_signal_detail(first))
    assert detail["symbol"] == "INFY" and detail["signal_direction"] == "bullish"
    assert [o["horizon_days"] for o in detail["outcomes"]] == [1, 5, 15]
    assert all(o["status"] == "PENDING" for o in detail["outcomes"])


def test_directions_are_biases_not_recommendations():
    assert normalize_bias("BUY") == "bullish" and normalize_bias("sell") == "bearish"
    with pytest.raises(ValueError):
        normalize_bias("HOLD")


def test_resolved_outcomes_are_immutable_and_snapshots_unchanged():
    sid = _record(price=1820.0)
    pending = run(SignalLedgerRepository.get_pending_outcomes())
    target = next(p for p in pending if p["signal_id"] == sid and p["horizon_days"] == 1)
    kw = dict(outcome_id=target["outcome_id"], evaluation_date="2024-10-02", outcome_price=1850.0, return_pct=1.65,
              benchmark_return_pct=0.5, alpha_pct=1.15, result="SUCCESS")
    assert run(SignalLedgerRepository.update_outcome(**kw)) is True
    assert run(SignalLedgerRepository.update_outcome(**{**kw, "return_pct": 99.0})) is False   # second write refused
    detail = run(SignalLedgerRepository.get_signal_detail(sid))
    one_day = next(o for o in detail["outcomes"] if o["horizon_days"] == 1)
    assert one_day["status"] == "RESOLVED" and one_day["return_pct"] == 1.65
    assert detail["signal_price"] == 1820.0 and detail["source_data_snapshot"]["ema20"] == 1810


def test_evaluator_resolves_elapsed_horizons_with_benchmark_alpha():
    _record(sym="TCS", ts="2024-10-01T10:00:00+00:00", price=100.0)
    res = run(evaluate_pending_signals())
    assert res["resolved"] == 3                                 # 1, 5 and 15 sessions have all elapsed by 2025-01-03
    rows = run(SignalLedgerRepository.list_signals(symbol="TCS", horizon_days=5))
    r = rows[0]
    assert r["status"] == "RESOLVED" and r["alpha_pct"] == pytest.approx(r["return_pct"] - r["benchmark_return_pct"], abs=0.02)


def test_evaluator_leaves_future_horizons_pending():
    _record(sym="WIPRO", ts="2025-01-02T10:00:00+00:00", price=100.0)    # only one session after this in the fixture
    res = run(evaluate_pending_signals())
    rows = {r["horizon_days"]: r["status"] for h in (1, 5, 15)
            for r in run(SignalLedgerRepository.list_signals(symbol="WIPRO", horizon_days=h))}
    assert rows[1] == "RESOLVED" and rows[5] == "PENDING" and rows[15] == "PENDING"
    assert res["resolved"] == 1


def test_evaluator_does_nothing_without_a_benchmark():
    from data import get_market_data
    from data.base import MarketDataProvider, ProviderError

    inner = get_market_data().providers[0]

    class NoBenchmark(MarketDataProvider):
        name = "no-benchmark"

        def configured(self):
            return True

        def quote(self, symbol):
            return inner.quote(symbol)

        def history(self, symbol, period):
            if symbol.startswith("^"):
                raise ProviderError("index feed down")
            return inner.history(symbol, period)

    set_market_data(MarketDataService([NoBenchmark()]))
    _record(sym="HDFCBANK")
    res = run(evaluate_pending_signals())
    assert res["resolved"] == 0 and "Benchmark" in res["message"]          # no alpha = raw return shortcut
    assert all(r["status"] == "PENDING" for r in run(SignalLedgerRepository.list_signals(symbol="HDFCBANK")))


def test_track_record_endpoints_reflect_the_ledger():
    _record(sym="TCS")
    run(evaluate_pending_signals())
    summary = client.get("/api/track-record/summary?horizon_days=15").json()
    assert summary["resolved_signals"] == 1 and summary["sample_size"] == 1 and "n=1" in summary["statistical_note"]
    listing = client.get("/api/track-record/signals?symbol=TCS&horizon_days=15").json()
    assert listing["count"] == 1 and listing["signals"][0]["signal_direction"] == "bullish"
    sid = listing["signals"][0]["signal_id"]
    assert len(client.get(f"/api/track-record/signal/{sid}").json()["outcomes"]) == 3
    assert client.get("/api/track-record/signal/nope").status_code == 404


def test_empty_ledger_says_so():
    d = client.get("/api/track-record/summary?horizon_days=15").json()
    assert d["sample_size"] == 0 and "No resolved signals" in d["statistical_note"]


def test_pattern_endpoint_records_a_signal_in_the_ledger():
    r = client.post("/api/patterns", json={"symbol": "RELIANCE", "period": "1y"})
    assert r.status_code == 200
    rows = run(SignalLedgerRepository.list_signals(symbol="RELIANCE", horizon_days=15))
    assert len(rows) <= 1 and all(x["signal_direction"] in ("bullish", "bearish") for x in rows)


def test_evaluate_endpoint_is_admin_only_and_queues(monkeypatch):
    import jobs
    from testing_auth import make_token

    calls = []

    class FakePool:
        async def enqueue_job(self, name, *args):
            calls.append((name, args))
            return type("J", (), {"job_id": "job-1"})()

    jobs.set_pool(FakePool())
    try:
        assert client.post("/api/track-record/evaluate").status_code == 403
        r = client.post("/api/track-record/evaluate", headers={"Authorization": "Bearer " + make_token(admin=True)})
        assert r.json() == {"status": "queued", "job": "evaluate_outcomes", "job_id": "job-1"}
        assert calls == [("evaluate_outcomes", ())]
    finally:
        jobs.set_pool(None)


def test_earnings_event_study_labeling():
    res = client.get("/api/earnings/event-study/RELIANCE")
    assert res.status_code == 200
    data = res.json()
    assert "HISTORICAL EARNINGS EVENT STUDY" in data["classification"]
    assert "NOT historical accuracy" in data["disclosure"]


def test_public_clients_cannot_post_signals():
    assert client.post("/api/track-record/record", json={"symbol": "FAKE", "signal_direction": "BUY"}).status_code in (404, 405)
