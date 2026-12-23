"""
Comprehensive Unit & Integration Tests for Multi-Agent System v2 (Phase 6).
Tests: tool wrappers, hierarchical routing, ReAct tool loop, max-step guard,
critic reflection revision of unsupported claims, and /api/v2/agent/query route.
"""
import pytest
from unittest.mock import patch, AsyncMock
from fastapi.testclient import TestClient

from backend.main import app
from backend.agents_v2.tools import ALL_TOOLS, get_tool_definitions
from backend.agents_v2.root_agent import RootAgent
from backend.agents_v2.subagents import TechnicalAgent, AgentStep
from backend.agents_v2.reflection import CriticReflectionEngine, ReflectionResult
from llm_client import LLMResponse, LLMToolCall
import llm_client

client = TestClient(app)


def test_tool_wrappers_registered_and_schemas():
    """Verifies that all 6 tools are properly wrapped and export valid schemas."""
    expected_tools = [
        "detect_chart_patterns",
        "fundamental_analysis",
        "get_market_regime",
        "news_rag_search",
        "analyze_portfolio",
        "assess_portfolio_risk",
    ]
    for t_name in expected_tools:
        assert t_name in ALL_TOOLS
        tool = ALL_TOOLS[t_name]
        schema = tool.to_schema()
        assert schema["type"] == "function"
        assert schema["function"]["name"] == t_name
        assert "description" in schema["function"]
        assert "parameters" in schema["function"]


@pytest.mark.asyncio
async def test_tool_execution_wrapper():
    """Verifies that tool execute() handles async execution gracefully."""
    tool = ALL_TOOLS["get_market_regime"]
    with patch("routers.market.market_regime", new_callable=AsyncMock) as mock_regime:
        mock_regime.return_value = {
            "regime": "Bull Run",
            "description": "Strong uptrend",
            "metrics": {"rsi": 62.0},
            "ai_insight": "Momentum intact."
        }
        res = await tool.execute()
        assert res["regime"] == "Bull Run"
        assert res["metrics"]["rsi"] == 62.0


def _router_llm(replies):
    """Fake llm_client.chat returning scripted router JSON, recording calls."""
    calls = []
    async def fake(messages, **kw):
        calls.append((messages, kw))
        return LLMResponse(content=replies[min(len(calls) - 1, len(replies) - 1)], model="m")
    return fake, calls


@pytest.mark.asyncio
async def test_router_uses_llm_structured_output(monkeypatch):
    fake, calls = _router_llm(['{"agents": ["technical_agent", "news_rag_agent"], "reason": "stock question"}'])
    monkeypatch.setattr(llm_client, "chat", fake)
    picked = await RootAgent().route_query("RSI for RELIANCE?", symbol="RELIANCE")
    assert picked == ["technical_agent", "news_rag_agent"]
    assert calls[0][1]["json_mode"] is True


@pytest.mark.asyncio
async def test_router_never_selects_portfolio_agents_without_holdings(monkeypatch):
    fake, _ = _router_llm(['{"agents": ["portfolio_agent"]}', '{"agents": ["market_data_agent"]}'])
    monkeypatch.setattr(llm_client, "chat", fake)
    assert await RootAgent().route_query("how is my portfolio?") == ["market_data_agent"]   # retried once


@pytest.mark.asyncio
async def test_router_fails_loudly_on_garbage(monkeypatch):
    fake, calls = _router_llm(["not json", '{"agents": ["made_up_agent"]}'])
    monkeypatch.setattr(llm_client, "chat", fake)
    with pytest.raises(llm_client.LLMError):
        await RootAgent().route_query("anything")
    assert len(calls) == 2


@pytest.mark.asyncio
async def test_router_with_holdings_can_pick_risk(monkeypatch):
    fake, _ = _router_llm(['{"agents": ["portfolio_agent", "risk_agent"]}'])
    monkeypatch.setattr(llm_client, "chat", fake)
    got = await RootAgent().route_query("risk?", holdings=[{"symbol": "TCS", "qty": 1, "avg_cost": 1}])
    assert got == ["portfolio_agent", "risk_agent"]


@pytest.mark.asyncio
async def test_subagent_react_loop_and_max_step_guard():
    """Verifies that subagents execute the ReAct loop and cleanly terminate at max_steps."""
    agent = TechnicalAgent()

    # Mock LLM calling tool repeatedly to test max-step limit
    step_count = 0

    async def mock_call_llm(*args, **kwargs):
        nonlocal step_count
        step_count += 1
        return LLMResponse(
            content=f"Reasoning step {step_count}",
            tool_calls=[
                LLMToolCall(
                    id="tc_123",
                    name="detect_chart_patterns",
                    arguments={"symbol": "RELIANCE", "period": "6mo"}
                )
            ],
            model="mock",
            provider="mock",
            total_tokens=50
        )

    with patch("llm_client.chat", side_effect=mock_call_llm):
        with patch.object(ALL_TOOLS["detect_chart_patterns"], "execute", new_callable=AsyncMock) as mock_exec:
            mock_exec.return_value = {"bias": "bullish", "rsi": 28.5}
            res = await agent.run(task="Check RELIANCE RSI", context={"symbol": "RELIANCE"}, max_steps=3)

            # Must not exceed max_steps
            assert len(res.steps) <= 3
            assert res.agent_name == "technical_agent"
            assert "summary after" in res.final_output or "bullish" in res.final_output


@pytest.mark.asyncio
async def test_critic_reflection_revises_unsupported_claims():
    """
    Verifies that the CriticReflectionEngine identifies an unsupported metric
    and revises the draft response once.
    """
    critic = CriticReflectionEngine(enabled=True)

    query = "What is the target price for Infosys?"
    # Draft makes an ungrounded claim of ₹9,999 which is not in ground truth
    draft = "Infosys target price is ₹9,999 with 85% upside."

    tool_observations = [
        {
            "tool_name": "fundamental_analysis",
            "output": {"symbol": "INFY", "target_price": 1950.0, "current_price": 1850.0}
        }
    ]

    async def mock_critic_call(*args, **kwargs):
        return LLMResponse(
            content="CRITIQUE: The target price of ₹9,999 is unsupported by the evidence.\nREVISED: Infosys consensus target price is ₹1,950 based on Wall Street research.",
            model="mock",
            provider="mock"
        )

    with patch("llm_client.chat", side_effect=mock_critic_call):
        result: ReflectionResult = await critic.reflect_and_revise(
            query=query,
            draft_answer=draft,
            tool_observations=tool_observations,
            retrieved_evidence=[]
        )

        assert result.reflection_applied is True
        assert "₹1,950" in result.final_answer
        assert "₹9,999" not in result.final_answer


def test_api_v2_agent_query_endpoint(monkeypatch):
    """Verifies POST /api/v2/agent/query returns final answer, trace, and citations."""
    async def mock_execute(self, query, symbol=None, holdings=None, max_steps=None):
        from backend.agents_v2.root_agent import AgentQueryResult
        return AgentQueryResult(
            query=query,
            symbol=symbol,
            final_answer="Comprehensive multi-agent analysis for RELIANCE: Bullish technicals and resilient fundamentals.",
            trace_id="trace_test_999",
            agent_trace=[
                {"agent_name": "technical_agent", "steps_taken": 2, "tools_invoked": ["detect_chart_patterns"], "tokens_used": 100, "summary": "RSI oversold"}
            ],
            citations=[{"chunk_id": "c1", "source": "NSE", "doc_type": "news", "text_snippet": "RIL energy", "similarity_score": 0.88}],
            reflection_applied=False,
            total_steps=2,
            execution_time_ms=120.5,
            model_provider="groq:test"
        )

    import agents_v2.routes
    monkeypatch.setattr(agents_v2.routes.RootAgent, "execute", mock_execute)

    payload = {
        "query": "Give me a full multi-agent breakdown of RELIANCE",
        "symbol": "RELIANCE",
        "max_steps": 3
    }
    res = client.post("/api/v2/agent/query", json=payload)
    assert res.status_code == 200
    data = res.json()
    assert "final_answer" in data
    assert "trace_id" in data
    assert "agent_trace" in data
    assert len(data["agent_trace"]) > 0
    assert "citations" in data
    assert data["trace_id"] == "trace_test_999"



@pytest.mark.asyncio
async def test_subagent_uses_native_tool_messages(monkeypatch):
    """Assistant turn carries tool_calls; each result goes back as role=tool with the same id."""
    seen = []
    raw_call = {"id": "call_1", "type": "function", "function": {"name": "get_market_regime", "arguments": "{}"}}

    async def fake(messages, **kw):
        seen.append([dict(m) for m in messages])
        if len(seen) == 1:
            return LLMResponse(content="", model="m", tool_calls=[LLMToolCall(id="call_1", name="get_market_regime", arguments={})],
                               raw_message={"role": "assistant", "content": None, "tool_calls": [raw_call]})
        return LLMResponse(content="Regime is sideways.", model="m")

    from backend.agents_v2.subagents import MarketDataAgent
    monkeypatch.setattr(llm_client, "chat", fake)
    with patch.object(ALL_TOOLS["get_market_regime"], "execute", new_callable=AsyncMock, return_value={"regime": "Sideways"}):
        res = await MarketDataAgent().run(task="regime?", max_steps=3)
    second = seen[1]
    assert second[-2]["role"] == "assistant" and second[-2]["tool_calls"] == [raw_call]
    assert second[-1] == {"role": "tool", "tool_call_id": "call_1", "content": '{"regime": "Sideways"}'}
    assert res.final_output == "Regime is sideways."


@pytest.mark.asyncio
async def test_subagent_rejects_tool_outside_its_allowlist(monkeypatch):
    async def fake(messages, **kw):
        if not any(m["role"] == "tool" for m in messages):
            return LLMResponse(content="", model="m", tool_calls=[LLMToolCall(id="c", name="analyze_portfolio", arguments={})],
                               raw_message={"role": "assistant", "content": None, "tool_calls": []})
        assert "not available" in [m for m in messages if m["role"] == "tool"][0]["content"]
        return LLMResponse(content="done", model="m")
    from backend.agents_v2.subagents import MarketDataAgent
    monkeypatch.setattr(llm_client, "chat", fake)
    with patch.object(ALL_TOOLS["analyze_portfolio"], "execute", new_callable=AsyncMock) as ex:
        res = await MarketDataAgent().run(task="x", max_steps=3)
    ex.assert_not_awaited()
    assert res.final_output == "done"


@pytest.mark.asyncio
async def test_subagent_llm_failure_is_reported_not_leaked(monkeypatch):
    async def fake(messages, **kw):
        raise llm_client.LLMUpstreamError("gsk_secret in message")
    from backend.agents_v2.subagents import MarketDataAgent
    monkeypatch.setattr(llm_client, "chat", fake)
    res = await MarketDataAgent().run(task="x", max_steps=2)
    assert "unavailable" in res.final_output and "gsk_" not in res.final_output


@pytest.mark.asyncio
async def test_critic_outage_is_stated_not_hidden(monkeypatch):
    async def fake(messages, **kw):
        raise llm_client.LLMUpstreamError("down")
    monkeypatch.setattr(llm_client, "chat", fake)
    r = await CriticReflectionEngine(enabled=True).reflect_and_revise(
        "q", "Price is 100.", [{"tool_name": "t", "output": {"price": 100}}], [])
    assert r.reflection_applied is False and "NOT independently checked" in r.critique


def test_no_adk_or_langfuse_claims_remain():
    import pathlib
    root = pathlib.Path(__file__).resolve().parents[1]
    for f in root.rglob("*.py"):
        if "tests" in f.parts or f.name == "tracer.py":
            continue
        text = f.read_text(encoding="utf-8")
        assert "ADKRootAgent" not in text and "Google ADK" not in text, f
        assert "from langfuse" not in text, f
