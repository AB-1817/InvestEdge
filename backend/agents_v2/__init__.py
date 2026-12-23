"""
InvestEdge Agents v2: Hierarchical Multi-Agent Orchestration with LLM routing and native tool-calling loops.
Features 6 specialized subagents, tool wrapping of existing logic, and critic reflection.
"""
from .root_agent import RootAgent
from .tools import ALL_TOOLS, get_tool_definitions
from .subagents import (
    MarketDataAgent, TechnicalAgent, FundamentalsAgent,
    NewsRAGAgent, PortfolioAgent, RiskAgent
)
from .reflection import CriticReflectionEngine

__all__ = [
    "RootAgent",
    "ALL_TOOLS",
    "get_tool_definitions",
    "MarketDataAgent",
    "TechnicalAgent",
    "FundamentalsAgent",
    "NewsRAGAgent",
    "PortfolioAgent",
    "RiskAgent",
    "CriticReflectionEngine",
]

