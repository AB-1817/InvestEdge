"""
Hierarchical Root Orchestrator Agent for InvestEdge Agents v2.

Delegates to specialized sub-agents, aggregates multi-perspective evidence,
and executes the Critic/Reflection step before finalizing answers.
"""
import asyncio
import logging
import time
import uuid
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, ValidationError

import llm_client
from config import get_settings

from .reflection import CriticReflectionEngine, ReflectionResult
from .subagents import (
    FundamentalsAgent,
    MarketDataAgent,
    NewsRAGAgent,
    PortfolioAgent,
    RiskAgent,
    SubAgentResult,
    TechnicalAgent,
)

logger = logging.getLogger("investedge.agents.root")


class AgentQueryResult(BaseModel):
    query: str
    symbol: Optional[str] = None
    final_answer: str
    trace_id: str
    agent_trace: List[Dict[str, Any]]
    citations: List[Dict[str, Any]]
    reflection_applied: bool
    total_steps: int
    execution_time_ms: float
    model_provider: str


ROUTABLE = {
    "market_data_agent": "market regime and index levels",
    "technical_agent": "price-based technical indicators for one stock",
    "fundamentals_agent": "valuation and company fundamentals for one stock",
    "news_rag_agent": "retrieval over ingested filings and news",
    "portfolio_agent": "P&L and weights of the user's holdings",
    "risk_agent": "concentration and diversification risk of the user's holdings",
}
HOLDINGS_ONLY = {"portfolio_agent", "risk_agent"}


class RouteDecision(BaseModel):
    agents: List[str] = Field(min_length=1, max_length=6)
    reason: str = ""


class RootAgent:
    """Root agent: an LLM router selects specialist sub-agents, they run in parallel (each a
    native tool-calling loop), then a critic pass checks the draft against tool evidence."""

    def __init__(
        self,
        max_steps: int = 5,
        enable_reflection: Optional[bool] = None
    ):
        self.max_steps = max_steps
        self.market_agent = MarketDataAgent()
        self.tech_agent = TechnicalAgent()
        self.fund_agent = FundamentalsAgent()
        self.news_agent = NewsRAGAgent()
        self.portfolio_agent = PortfolioAgent()
        self.risk_agent = RiskAgent()
        self.critic = CriticReflectionEngine(enabled=enable_reflection)

    async def route_query(
        self,
        query: str,
        symbol: Optional[str] = None,
        holdings: Optional[List[Dict[str, Any]]] = None
    ) -> List[str]:
        """Ask the LLM (JSON mode, validated against the known agent names) which sub-agents to run.
        An invalid answer is retried once, then raises: there is no keyword fallback."""
        has_holdings = bool(holdings)
        allowed = [n for n in ROUTABLE if has_holdings or n not in HOLDINGS_ONLY]
        prompt = (
            "Pick the specialist agents needed to answer the user's question.\n"
            "Agents: " + "; ".join(f"{n}: {ROUTABLE[n]}" for n in allowed) + "\n"
            f"Question: {query!r}\nSymbol given: {symbol or 'none'}\nPortfolio holdings given: {has_holdings}\n"
            'Reply with JSON only: {"agents": ["<name>", ...], "reason": "<one sentence>"}. Choose 1-4 agents.'
        )
        last_err = ""
        for _ in range(2):
            resp = await llm_client.chat(
                [{"role": "system", "content": "You are a routing component. Output JSON only."},
                 {"role": "user", "content": prompt + (f"\nPrevious reply was invalid: {last_err}" if last_err else "")}],
                temperature=0.0, max_tokens=200, json_mode=True, endpoint="/api/v2/agent/query")
            try:
                decision = RouteDecision.model_validate_json(resp.content)
            except ValidationError as e:
                last_err = str(e.errors()[0]["msg"])
                continue
            picked = [a for a in dict.fromkeys(decision.agents) if a in allowed]
            if picked and len(picked) == len(set(decision.agents)):
                return picked
            last_err = f"agents must be a non-empty subset of {allowed}"
        raise llm_client.LLMUpstreamError("router returned an invalid agent selection")

    async def execute(
        self,
        query: str,
        symbol: Optional[str] = None,
        holdings: Optional[List[Dict[str, Any]]] = None,
        max_steps: Optional[int] = None
    ) -> AgentQueryResult:
        """
        Executes hierarchical agent workflow:
        1. Route to sub-agents
        2. Run sub-agents in parallel
        3. Collect observations & draft synthesis
        4. Critic reflection step
        5. Return grounded response with full execution trace
        """
        t0 = time.perf_counter()
        trace_id = f"trace_{uuid.uuid4().hex[:12]}"
        steps_limit = max_steps or self.max_steps

        # 1. Routing
        subagent_names = await self.route_query(query, symbol, holdings)
        agent_map = {
            "market_data_agent": self.market_agent,
            "technical_agent": self.tech_agent,
            "fundamentals_agent": self.fund_agent,
            "news_rag_agent": self.news_agent,
            "portfolio_agent": self.portfolio_agent,
            "risk_agent": self.risk_agent,
        }

        # 2. Parallel Delegation
        tasks = []
        for name in subagent_names:
            agent = agent_map[name]
            task_desc = f"Address user query: '{query}' for symbol '{symbol or 'N/A'}'."
            ctx = {"query": query, "symbol": symbol, "holdings": holdings or []}
            tasks.append(agent.run(task=task_desc, context=ctx, max_steps=steps_limit))

        subagent_results: List[SubAgentResult] = await asyncio.gather(*tasks, return_exceptions=False)

        # 3. Aggregate Traces & Observations
        trace_records = []
        all_citations = []
        all_observations = []
        total_steps_count = 0

        draft_parts = []
        for res in subagent_results:
            total_steps_count += len(res.steps)
            all_citations.extend(res.citations)
            draft_parts.append(f"### {res.agent_name.replace('_', ' ').title()}:\n{res.final_output}")

            for s in res.steps:
                if s.observation:
                    all_observations.append({
                        "agent": res.agent_name,
                        "tool_name": s.tool_name,
                        "output": s.observation
                    })

            trace_records.append({
                "agent_name": res.agent_name,
                "steps_taken": len(res.steps),
                "tools_invoked": [s.tool_name for s in res.steps if s.tool_name],
                "tokens_used": res.tokens_used,
                "summary": res.final_output[:250] + ("..." if len(res.final_output) > 250 else "")
            })

        draft_combined = "\n\n".join(draft_parts)

        # 4. Critic & Reflection Step
        reflection_res: ReflectionResult = await self.critic.reflect_and_revise(
            query=query,
            draft_answer=draft_combined,
            tool_observations=all_observations,
            retrieved_evidence=all_citations
        )

        final_answer = reflection_res.final_answer
        exec_time = round((time.perf_counter() - t0) * 1000, 2)

        provider_name = f"{llm_client.PROVIDER}:{get_settings().chat_model}"

        return AgentQueryResult(
            query=query,
            symbol=symbol,
            final_answer=final_answer,
            trace_id=trace_id,
            agent_trace=trace_records,
            citations=all_citations[:8],
            reflection_applied=reflection_res.reflection_applied,
            total_steps=total_steps_count,
            execution_time_ms=exec_time,
            model_provider=provider_name
        )

