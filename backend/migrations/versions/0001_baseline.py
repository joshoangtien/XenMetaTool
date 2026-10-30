"""baseline: schema of the initial release (previously created with create_all)

Revision ID: 0001
Revises:
Create Date: 2026-10-30
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Databases created by v0.1.0 already have these tables — adopt them instead of failing.
    existing = set(sa.inspect(op.get_bind()).get_table_names())

    if "task" not in existing:
        op.create_table(
            "task",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column("name", sa.String(), nullable=False),
            sa.Column("status", sa.String(), nullable=False),
            sa.Column("progress", sa.Integer(), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
        )
    if "account" not in existing:
        op.create_table(
            "account",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column("platform", sa.String(), nullable=False),
            sa.Column("email", sa.String(), nullable=False),
            sa.Column("password", sa.String(), nullable=True),
            sa.Column("plan", sa.String(), nullable=False),
            sa.Column("state", sa.String(), nullable=False),
            sa.Column("usage", sa.Integer(), nullable=False),
            sa.Column("lifecycle", sa.String(), nullable=False),
            sa.Column("used_since", sa.DateTime(), nullable=False),
            sa.Column("synced_at", sa.DateTime(), nullable=True),
        )
        op.create_index("ix_account_platform", "account", ["platform"])
    if "setting" not in existing:
        op.create_table(
            "setting",
            sa.Column("key", sa.String(), primary_key=True),
            sa.Column("value", sa.String(), nullable=False),
        )


def downgrade() -> None:
    op.drop_table("setting")
    op.drop_index("ix_account_platform", table_name="account")
    op.drop_table("account")
    op.drop_table("task")
