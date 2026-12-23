"""Portfolio orchestration and news synthesis: hermetic (all data and LLM calls patched)."""
import os
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

import orchestrator
from main import app
from rag.retriever import Citation, RagResult
from testing_auth import make_token

HOLDINGS = [{"symbol": "AAA", "qty": 10, "avg_cost": 100.0}, {"symbol": "BBB", "qty": 5, "avg_cost": 200.0}]


def _diag(h):
    sym = h["symbol"]
    cur = 150.0 if sym == "AAA" else 180.0
    invested = h["qty"] * h["avg_cost"]
    current = h["qty"] * cur
    return {"symbol": sym, "sector": "Test Sector", "qty": h["qty"], "avg_cost": h["avg_cost"],
            "current_price": cur, "invested": invested, "current": current, "pnl": current - invested,
            "pnl_pct": (current - invested) / invested * 100, "weight": 0, "rsi": 55.0, "beta": None, "pe": None}


async def _advice(regime):
    news = AsyncMock(return_value=[{"symbol": "AAA.NS", "title": "AAA announces results", "publisher": "x"}])
    with patch("routers.market.market_regime", regime), \
         patch("common._fetch_news_titles", news), \
         patch("orchestrator._fetch_single_holding_diag", side_effect=_diag), \
         patch("common._groq_chat", AsyncMock(return_value="")):
        return await orchestrator.get_contextual_advice(HOLDINGS)


@pytest.mark.asyncio
async def test_portfolio_advice_uses_news_and_regime():
    regime = AsyncMock(return_value={"regime": "Bull Run", "description": "trend up", "color": "#000"})
    res = await _advice(regime)
    assert res["regime"]["regime"] == "Bull Run"
    assert res["relevant_news"][0]["title"] == "AAA announces results"
    assert res["summary"]["count"] == 2
    assert sum(res["sector_allocation"].values()) == pytest.approx(100, abs=0.2)


@pytest.mark.asyncio
async def test_regime_failure_is_reported_unavailable_not_invented():
    res = await _advice(AsyncMock(side_effect=RuntimeError("upstream down")))
    assert res["regime"]["status"] == "unavailable"
    assert res["regime"]["regime"] is None
    assert res["regime"]["source"] and res["regime"]["as_of"]
    assert "Sideways Chop" not in str(res)
    assert res["agent_insights"]["regime_agent"]["regime"] == "Unavailable"


def test_synthesize_vector_path_returns_rag_result(monkeypatch):
    monkeypatch.setenv("USE_VECTOR_RAG", "true")
    cite = Citation(chunk_id="c1", source="EVAL", symbol="AAA", doc_type="filing", text_snippet="snippet",
                    similarity_score=0.9)
    result = RagResult(status="answered", answer="AAA grew [1]", citations=[cite], as_of="2026-01-01T00:00:00+00:00")
    client = TestClient(app)
    with patch("rag.retriever.Retriever.answer_with_rag", AsyncMock(return_value=result)):
        r = client.post("/api/news/synthesize", json={"query": "AAA results", "symbol": "AAA"},
                        headers={"Authorization": "Bearer " + make_token()})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "answered" and body["vector_rag_active"] is True
    assert body["article_count"] == 1 and body["disclaimer"] and body["as_of"] and body["source"]
    assert os.getenv("USE_VECTOR_RAG") == "true"
