"""SQLAlchemy 2 models. Alembic owns the schema; these mirror the migrations."""
from datetime import date, datetime
from typing import Any, Dict, List, Optional

from sqlalchemy import (
    JSON,
    BigInteger,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

NAMING = {"ix": "ix_%(column_0_label)s", "uq": "uq_%(table_name)s_%(column_0_name)s",
          "ck": "ck_%(table_name)s_%(constraint_name)s", "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
          "pk": "pk_%(table_name)s"}
Json = JSON().with_variant(JSONB(), "postgresql")
TS = DateTime(timezone=True)


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING)


class Signal(Base):
    """Immutable snapshot of a signal the engine emitted. Direction is a bias, not a recommendation."""
    __tablename__ = "signals"
    __table_args__ = (
        UniqueConstraint("symbol", "signal_type", "strategy_name", "signal_timestamp", name="uq_signals_identity"),
        CheckConstraint("signal_direction in ('bullish','bearish')", name="direction"),
        Index("ix_signals_symbol", "symbol"),
    )
    signal_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    symbol: Mapped[str] = mapped_column(String(32))
    signal_type: Mapped[str] = mapped_column(String(64))
    strategy_name: Mapped[str] = mapped_column(String(64))
    signal_direction: Mapped[str] = mapped_column(String(16))
    signal_timestamp: Mapped[datetime] = mapped_column(TS)
    signal_price: Mapped[float] = mapped_column(Float)
    market_regime: Mapped[str] = mapped_column(String(64))
    source_data_snapshot: Mapped[Dict[str, Any]] = mapped_column(Json, default=dict)
    engine_version: Mapped[str] = mapped_column(String(64), default="v1.0.0-investedge")
    created_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())
    outcomes: Mapped[List["SignalOutcome"]] = relationship(back_populates="signal", cascade="all, delete-orphan",
                                                           order_by="SignalOutcome.horizon_days")


class SignalOutcome(Base):
    __tablename__ = "signal_outcomes"
    __table_args__ = (
        UniqueConstraint("signal_id", "horizon_days", name="uq_outcomes_signal_horizon"),
        CheckConstraint("status in ('PENDING','RESOLVED','INVALID')", name="status"),
        Index("ix_outcomes_status", "status"),
    )
    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True)
    signal_id: Mapped[str] = mapped_column(ForeignKey("signals.signal_id", ondelete="CASCADE"))
    horizon_days: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(16), default="PENDING")
    evaluation_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    outcome_price: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    return_pct: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    benchmark_return_pct: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    alpha_pct: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    result: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())
    signal: Mapped[Signal] = relationship(back_populates="outcomes")


class Conversation(Base):
    __tablename__ = "conversations"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(64), index=True)
    created_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())
    messages: Mapped[List["Message"]] = relationship(back_populates="conversation", cascade="all, delete-orphan",
                                                     order_by="Message.id")


class Message(Base):
    __tablename__ = "messages"
    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True)
    conversation_id: Mapped[str] = mapped_column(ForeignKey("conversations.id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(String(16))
    content: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())
    conversation: Mapped[Conversation] = relationship(back_populates="messages")


class LLMCall(Base):
    __tablename__ = "llm_metrics"
    __table_args__ = (Index("ix_llm_metrics_created_at", "created_at"),)
    call_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    trace_id: Mapped[str] = mapped_column(String(64), index=True)
    session_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    user_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    endpoint: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    provider: Mapped[str] = mapped_column(String(32))
    model: Mapped[str] = mapped_column(String(64))
    prompt_tokens: Mapped[int] = mapped_column(Integer, default=0)
    completion_tokens: Mapped[int] = mapped_column(Integer, default=0)
    total_tokens: Mapped[int] = mapped_column(Integer, default=0)
    latency_ms: Mapped[float] = mapped_column(Float, default=0.0)
    tokens_per_sec: Mapped[float] = mapped_column(Float, default=0.0)
    estimated_cost_usd: Mapped[float] = mapped_column(Float, default=0.0)
    status: Mapped[str] = mapped_column(String(16), default="success")
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())


class SavedHolding(Base):
    """One line of a user's saved portfolio. Personal data: read and written only for the signed-in owner."""
    __tablename__ = "saved_holdings"
    __table_args__ = (
        UniqueConstraint("user_id", "symbol", name="uq_saved_holdings_user_symbol"),
        CheckConstraint("qty > 0", name="qty_positive"),
        CheckConstraint("avg_cost > 0", name="avg_cost_positive"),
    )
    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(String(64), index=True)
    symbol: Mapped[str] = mapped_column(String(32))
    qty: Mapped[int] = mapped_column(Integer)
    avg_cost: Mapped[float] = mapped_column(Float)
    position: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())


class PortfolioVisit(Base):
    """When a user last looked at their portfolio updates, so newer headlines and filings can be marked new."""
    __tablename__ = "portfolio_visits"
    user_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    last_seen_at: Mapped[datetime] = mapped_column(TS)


class SavedFund(Base):
    """One mutual fund a user holds. Personal data, scoped like SavedHolding."""
    __tablename__ = "saved_funds"
    __table_args__ = (
        UniqueConstraint("user_id", "scheme_code", name="uq_saved_funds_user_scheme"),
        CheckConstraint("units > 0", name="units_positive"),
        CheckConstraint("avg_nav > 0", name="avg_nav_positive"),
    )
    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(String(64), index=True)
    scheme_code: Mapped[int] = mapped_column(Integer)
    units: Mapped[float] = mapped_column(Float)
    avg_nav: Mapped[float] = mapped_column(Float)
    position: Mapped[int] = mapped_column(Integer, default=0)
    updated_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())


class IpoFiling(Base):
    """An offer document on SEBI's site, and what was read from its short version. Public, not tied to a user."""
    __tablename__ = "ipo_filings"
    sebi_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    company: Mapped[str] = mapped_column(String(200))
    slug: Mapped[str] = mapped_column(String(120), index=True)
    stage: Mapped[str] = mapped_column(String(16))
    kind: Mapped[str] = mapped_column(String(16))
    title: Mapped[str] = mapped_column(String(300))
    url: Mapped[str] = mapped_column(String(500))
    pdf_url: Mapped[Optional[str]] = mapped_column(String(1000))
    filed_on: Mapped[date] = mapped_column(Date, index=True)
    facts: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON(none_as_null=True))
    facts_version: Mapped[int] = mapped_column(Integer, default=0)
    seen_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())


EMBED_DIM = 384


class RagChunk(Base):
    """Vector store rows. Postgres only (pgvector); the table is created by the migration, not create_all."""
    __tablename__ = "rag_chunks"
    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    symbol: Mapped[Optional[str]] = mapped_column(String(32), index=True, nullable=True)
    doc_type: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    source: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    title: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    published_at: Mapped[Optional[datetime]] = mapped_column(TS, nullable=True)
    text: Mapped[str] = mapped_column(Text)
    extra: Mapped[Dict[str, Any]] = mapped_column(Json, default=dict)
    # embedding vector(384) is declared in the migration (pgvector type has no SQLite equivalent)
    created_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())


NON_VECTOR_TABLES = [t for n, t in Base.metadata.tables.items() if n != "rag_chunks"]
