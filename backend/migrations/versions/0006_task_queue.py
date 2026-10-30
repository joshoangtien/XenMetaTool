"""task queue: attempts, retries, locks, groups, checkpoints

Revision ID: 0006
Revises: 0005
Create Date: 2026-10-31
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("task", schema=None) as batch_op:
        batch_op.add_column(sa.Column("error_category", sa.String(length=32), nullable=True))
        batch_op.add_column(sa.Column("attempt", sa.Integer(), nullable=False, server_default="0"))
        batch_op.add_column(sa.Column("max_attempts", sa.Integer(), nullable=False, server_default="1"))
        batch_op.add_column(sa.Column("run_after", sa.DateTime(), nullable=True))
        batch_op.add_column(sa.Column("locks", sa.JSON(), nullable=False, server_default="[]"))
        batch_op.add_column(sa.Column("task_group", sa.String(length=100), nullable=True))
        batch_op.add_column(sa.Column("state", sa.JSON(), nullable=False, server_default="{}"))


def downgrade() -> None:
    with op.batch_alter_table("task", schema=None) as batch_op:
        batch_op.drop_column("state")
        batch_op.drop_column("task_group")
        batch_op.drop_column("locks")
        batch_op.drop_column("run_after")
        batch_op.drop_column("max_attempts")
        batch_op.drop_column("attempt")
        batch_op.drop_column("error_category")
