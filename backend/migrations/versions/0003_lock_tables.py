"""row level security on every table

Supabase serves the public schema over its own REST API to anyone holding the publishable key, which ships in the
frontend. With row level security on and no policies, that API sees no rows. The backend connects as the role that
owns the tables, which row level security does not restrict, and keeps filtering by user id itself.

Revision ID: 0003
Revises: 0002
"""
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

TABLES = ("signals", "signal_outcomes", "conversations", "messages", "llm_metrics", "rag_chunks",
          "saved_holdings", "portfolio_visits", "alembic_version")


def upgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        for t in TABLES:
            op.execute(f"ALTER TABLE {t} ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        for t in TABLES:
            op.execute(f"ALTER TABLE {t} DISABLE ROW LEVEL SECURITY")
