"""offer documents seen on SEBI's site

Revision ID: 0005
Revises: 0004
"""
import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

TS = sa.DateTime(timezone=True)


def upgrade() -> None:
    op.create_table(
        "ipo_filings",
        sa.Column("sebi_id", sa.Integer, autoincrement=False, nullable=False),
        sa.Column("company", sa.String(200), nullable=False),
        sa.Column("slug", sa.String(120), nullable=False),
        sa.Column("stage", sa.String(16), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("url", sa.String(500), nullable=False),
        sa.Column("pdf_url", sa.String(1000)),
        sa.Column("filed_on", sa.Date, nullable=False),
        sa.Column("facts", sa.JSON),
        sa.Column("facts_version", sa.Integer, nullable=False, server_default="0"),
        sa.Column("seen_at", TS, server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("sebi_id", name="pk_ipo_filings"),
    )
    op.create_index("ix_ipo_filings_slug", "ipo_filings", ["slug"])
    op.create_index("ix_ipo_filings_filed_on", "ipo_filings", ["filed_on"])
    if op.get_bind().dialect.name == "postgresql":
        op.execute("ALTER TABLE ipo_filings ENABLE ROW LEVEL SECURITY")   # see 0003


def downgrade() -> None:
    op.drop_table("ipo_filings")
