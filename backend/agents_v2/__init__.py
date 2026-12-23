"""
InvestEdge Agents v2: Hierarchical Multi-Agent Orchestration with LLM routing and native tool-calling loops.
Features 6 specialized subagents, tool wrapping of existing logic, and critic reflection.
"""
from .reflection import CriticReflectionEngine
from .root_agent import RootAgent
from .subagents import FundamentalsAgent, MarketDataAgent, NewsRAGAgent, PortfolioAgent, RiskAgent, TechnicalAgent
from .tools import ALL_TOOLS, get_tool_definitions

__all__ = [
    "ALL_TOOLS",
    "CriticReflectionEngine",
    "FundamentalsAgent",
    "MarketDataAgent",
    "NewsRAGAgent",
    "PortfolioAgent",
    "RiskAgent",
    "RootAgent",
    "TechnicalAgent",
    "get_tool_definitions",
]

