"""initial schema: ledger, conversations, llm metrics, pgvector rag chunks

Revision ID: 0001
Revises:
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

TS = sa.DateTime(timezone=True)
BIGID = sa.BigInteger().with_variant(sa.Integer, "sqlite")


def _json():
    return sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade() -> None:
    bind = op.get_bind()
    pg = bind.dialect.name == "postgresql"

    op.create_table(
        "signals",
        sa.Column("signal_id", sa.String(128), nullable=False),
        sa.Column("symbol", sa.String(32), nullable=False),
        sa.Column("signal_type", sa.String(64), nullable=False),
        sa.Column("strategy_name", sa.String(64), nullable=False),
        sa.Column("signal_direction", sa.String(16), nullable=False),
        sa.Column("signal_timestamp", TS, nullable=False),
        sa.Column("signal_price", sa.Float, nullable=False),
        sa.Column("market_regime", sa.String(64), nullable=False),
        sa.Column("source_data_snapshot", _json(), nullable=False),
        sa.Column("engine_version", sa.String(64), nullable=False),
        sa.Column("created_at", TS, server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("signal_id", name="pk_signals"),
        sa.UniqueConstraint("symbol", "signal_type", "strategy_name", "signal_timestamp", name="uq_signals_identity"),
        sa.CheckConstraint("signal_direction in ('bullish','bearish')", name="ck_signals_direction"),
    )
    op.create_index("ix_signals_symbol", "signals", ["symbol"])

    op.create_table(
        "signal_outcomes",
        sa.Column("id", BIGID, autoincrement=True, nullable=False),
        sa.Column("signal_id", sa.String(128), nullable=False),
        sa.Column("horizon_days", sa.Integer, nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="PENDING"),
        sa.Column("evaluation_date", sa.Date),
        sa.Column("outcome_price", sa.Float),
        sa.Column("return_pct", sa.Float),
        sa.Column("benchmark_return_pct", sa.Float),
        sa.Column("alpha_pct", sa.Float),
        sa.Column("result", sa.String(16)),
        sa.Column("updated_at", TS, server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_signal_outcomes"),
        sa.ForeignKeyConstraint(["signal_id"], ["signals.signal_id"], ondelete="CASCADE",
                                name="fk_signal_outcomes_signal_id_signals"),
        sa.UniqueConstraint("signal_id", "horizon_days", name="uq_outcomes_signal_horizon"),
        sa.CheckConstraint("status in ('PENDING','RESOLVED','INVALID')", name="ck_signal_outcomes_status"),
    )
    op.create_index("ix_outcomes_status", "signal_outcomes", ["status"])

    op.create_table(
        "conversations",
        sa.Column("id", sa.String(64), nullable=False),
        sa.Column("user_id", sa.String(64), nullable=False),
        sa.Column("created_at", TS, server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", TS, server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_conversations"),
    )
    op.create_index("ix_conversations_user_id", "conversations", ["user_id"])

    op.create_table(
        "messages",
        sa.Column("id", BIGID, autoincrement=True, nullable=False),
        sa.Column("conversation_id", sa.String(64), nullable=False),
        sa.Column("role", sa.String(16), nullable=False),
        sa.Column("content", sa.Text, nullable=False),
        sa.Column("created_at", TS, server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_messages"),
        sa.ForeignKeyConstraint(["conversation_id"], ["conversations.id"], ondelete="CASCADE",
                                name="fk_messages_conversation_id_conversations"),
    )
    op.create_index("ix_messages_conversation_id", "messages", ["conversation_id"])

    op.create_table(
        "llm_metrics",
        sa.Column("call_id", sa.String(64), nullable=False),
        sa.Column("trace_id", sa.String(64), nullable=False),
        sa.Column("session_id", sa.String(64)),
        sa.Column("user_id", sa.String(64)),
        sa.Column("endpoint", sa.String(128)),
        sa.Column("provider", sa.String(32), nullable=False),
        sa.Column("model", sa.String(64), nullable=False),
        sa.Column("prompt_tokens", sa.Integer, nullable=False, server_default="0"),
        sa.Column("completion_tokens", sa.Integer, nullable=False, server_default="0"),
        sa.Column("total_tokens", sa.Integer, nullable=False, server_default="0"),
        sa.Column("latency_ms", sa.Float, nullable=False, server_default="0"),
        sa.Column("tokens_per_sec", sa.Float, nullable=False, server_default="0"),
        sa.Column("estimated_cost_usd", sa.Float, nullable=False, server_default="0"),
        sa.Column("status", sa.String(16), nullable=False, server_default="success"),
        sa.Column("error_message", sa.Text),
        sa.Column("created_at", TS, server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("call_id", name="pk_llm_metrics"),
    )
    op.create_index("ix_llm_metrics_trace_id", "llm_metrics", ["trace_id"])
    op.create_index("ix_llm_metrics_created_at", "llm_metrics", ["created_at"])

    if pg:
        op.execute("CREATE EXTENSION IF NOT EXISTS vector")
        op.execute("""
            CREATE TABLE rag_chunks (
                id           varchar(128) PRIMARY KEY,
                symbol       varchar(32),
                doc_type     varchar(32),
                source       varchar(128),
                title        text,
                url          text,
                published_at timestamptz,
                text         text NOT NULL,
                extra        jsonb NOT NULL DEFAULT '{}',
                embedding    vector(384) NOT NULL,
                created_at   timestamptz NOT NULL DEFAULT now()
            )""")
        op.execute("CREATE INDEX ix_rag_chunks_symbol ON rag_chunks (symbol)")
        op.execute("CREATE INDEX ix_rag_chunks_embedding ON rag_chunks USING hnsw (embedding vector_cosine_ops)")


def downgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        op.execute("DROP TABLE IF EXISTS rag_chunks")
    for t in ("llm_metrics", "messages", "conversations", "signal_outcomes", "signals"):
        op.drop_table(t)
