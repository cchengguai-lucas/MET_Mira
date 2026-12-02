from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0033"
down_revision = "0032"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "delivery_ledger",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("project_id", sa.Integer, nullable=False),
        sa.Column("project_created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("project_key", sa.String(16), nullable=False),
        sa.Column("seq", sa.Integer, nullable=False),
        sa.Column("issue_key", sa.String(48)),
        sa.Column("event_type", sa.String(32), nullable=False),
        sa.Column("actor_name", sa.String(200)),
        sa.Column("payload_json", sa.JSON, nullable=False),
        sa.Column("prev_hash", sa.String(64), nullable=False),
        sa.Column("entry_hash", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("project_id", "project_created_at", "seq", name="uq_ledger_project_seq"),
        sa.CheckConstraint("seq > 0", name="ck_ledger_seq_positive"),
    )


def downgrade() -> None:
    op.drop_table("delivery_ledger")
