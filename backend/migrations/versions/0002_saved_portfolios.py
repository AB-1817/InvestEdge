"""saved portfolios: per-user holdings and the time of the last visit

Revision ID: 0002
Revises: 0001
"""
import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

TS = sa.DateTime(timezone=True)
BIGID = sa.BigInteger().with_variant(sa.Integer, "sqlite")


def upgrade() -> None:
    op.create_table(
        "saved_holdings",
        sa.Column("id", BIGID, autoincrement=True, nullable=False),
        sa.Column("user_id", sa.String(64), nullable=False),
        sa.Column("symbol", sa.String(32), nullable=False),
        sa.Column("qty", sa.Integer, nullable=False),
        sa.Column("avg_cost", sa.Float, nullable=False),
        sa.Column("position", sa.Integer, nullable=False, server_default="0"),
        sa.Column("created_at", TS, server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", TS, server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_saved_holdings"),
        sa.UniqueConstraint("user_id", "symbol", name="uq_saved_holdings_user_symbol"),
        sa.CheckConstraint("qty > 0", name="ck_saved_holdings_qty_positive"),
        sa.CheckConstraint("avg_cost > 0", name="ck_saved_holdings_avg_cost_positive"),
    )
    op.create_index("ix_saved_holdings_user_id", "saved_holdings", ["user_id"])
    op.create_table(
        "portfolio_visits",
        sa.Column("user_id", sa.String(64), nullable=False),
        sa.Column("last_seen_at", TS, nullable=False),
        sa.PrimaryKeyConstraint("user_id", name="pk_portfolio_visits"),
    )


def downgrade() -> None:
    op.drop_table("portfolio_visits")
    op.drop_index("ix_saved_holdings_user_id", table_name="saved_holdings")
    op.drop_table("saved_holdings")
