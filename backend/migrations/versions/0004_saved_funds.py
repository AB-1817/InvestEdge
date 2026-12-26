"""saved mutual funds, one row per scheme a user holds

Revision ID: 0004
Revises: 0003
"""
import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

TS = sa.DateTime(timezone=True)
BIGID = sa.BigInteger().with_variant(sa.Integer, "sqlite")


def upgrade() -> None:
    op.create_table(
        "saved_funds",
        sa.Column("id", BIGID, autoincrement=True, nullable=False),
        sa.Column("user_id", sa.String(64), nullable=False),
        sa.Column("scheme_code", sa.Integer, nullable=False),
        sa.Column("units", sa.Float, nullable=False),
        sa.Column("avg_nav", sa.Float, nullable=False),
        sa.Column("position", sa.Integer, nullable=False, server_default="0"),
        sa.Column("updated_at", TS, server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_saved_funds"),
        sa.UniqueConstraint("user_id", "scheme_code", name="uq_saved_funds_user_scheme"),
        sa.CheckConstraint("units > 0", name="units_positive"),
        sa.CheckConstraint("avg_nav > 0", name="avg_nav_positive"),
    )
    op.create_index("ix_saved_funds_user_id", "saved_funds", ["user_id"])
    if op.get_bind().dialect.name == "postgresql":
        op.execute("ALTER TABLE saved_funds ENABLE ROW LEVEL SECURITY")   # see 0003


def downgrade() -> None:
    op.drop_index("ix_saved_funds_user_id", table_name="saved_funds")
    op.drop_table("saved_funds")
