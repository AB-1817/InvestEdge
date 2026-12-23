"""Pydantic argument models for LLM-callable tools. Validated before execution."""
from typing import List, Literal, Optional

from pydantic import BaseModel, Field

from symbols import Symbol


class ChartArgs(BaseModel):
    symbol: Symbol
    period: Literal["3mo", "6mo", "1y"] = "6mo"


class FundamentalArgs(BaseModel):
    symbol: Symbol


class HoldingArg(BaseModel):
    symbol: Symbol
    qty: int = Field(gt=0, le=10_000_000)
    avg_cost: float = Field(gt=0, le=10_000_000)


class PortfolioArgs(BaseModel):
    holdings: List[HoldingArg] = Field(min_length=1, max_length=50)


class NewsArgs(BaseModel):
    query: str = Field(min_length=1, max_length=500)
    symbol: Optional[Symbol] = None
    k: int = Field(default=4, ge=1, le=15)


class NoArgs(BaseModel):
    pass
