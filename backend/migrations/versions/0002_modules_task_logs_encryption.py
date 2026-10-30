"""modules: task jobs + logs table, encrypt account passwords at rest

Revision ID: 0002
Revises: 0001
Create Date: 2026-10-30
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "task_log",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("task_id", sa.String(), sa.ForeignKey("task.id", ondelete="CASCADE"), nullable=False),
        sa.Column("seq", sa.Integer(), nullable=False),
        sa.Column("line", sa.String(), nullable=False),
        sa.Column("ts", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_task_log_task_id", "task_log", ["task_id"])

    with op.batch_alter_table("task") as b:
        b.add_column(sa.Column("job", sa.String(length=100), nullable=False, server_default="demo"))
        b.add_column(sa.Column("params", sa.JSON(), nullable=False, server_default="{}"))
        b.add_column(sa.Column("error", sa.String(length=2000), nullable=True))
        b.add_column(sa.Column("finished_at", sa.DateTime(), nullable=True))
        b.create_index("ix_task_created_at", ["created_at"])
        b.create_index("ix_task_job", ["job"])
        b.create_index("ix_task_status", ["status"])

    with op.batch_alter_table("account") as b:
        b.create_index("ix_account_used_since", ["used_since"])

    _encrypt_legacy_passwords()


def _encrypt_legacy_passwords() -> None:
    """v0.1.0 stored passwords in plaintext — encrypt them in place."""
    from app.core.security import encrypt, is_encrypted

    conn = op.get_bind()
    account = sa.table("account", sa.column("id", sa.String), sa.column("password", sa.String))
    rows = conn.execute(sa.select(account.c.id, account.c.password).where(account.c.password.is_not(None))).all()
    for row_id, pw in rows:
        if not is_encrypted(pw):
            conn.execute(account.update().where(account.c.id == row_id).values(password=encrypt(pw)))


def downgrade() -> None:
    # passwords stay encrypted on downgrade — decrypt manually if ever needed
    with op.batch_alter_table("account") as b:
        b.drop_index("ix_account_used_since")
    with op.batch_alter_table("task") as b:
        b.drop_index("ix_task_status")
        b.drop_index("ix_task_job")
        b.drop_index("ix_task_created_at")
        b.drop_column("finished_at")
        b.drop_column("error")
        b.drop_column("params")
        b.drop_column("job")
    op.drop_index("ix_task_log_task_id", table_name="task_log")
    op.drop_table("task_log")
