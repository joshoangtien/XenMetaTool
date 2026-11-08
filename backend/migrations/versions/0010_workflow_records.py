"""workflow records: rows saved by data.save steps

Revision ID: 0010
Revises: 0009
Create Date: 2026-11-08
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0010"
down_revision: str | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "workflow_record",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("workflow_id", sa.String(), nullable=False),
        sa.Column("run_id", sa.String(length=32), nullable=True),
        sa.Column("data", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["workflow_id"], ["workflow.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("workflow_record", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_workflow_record_created_at"), ["created_at"], unique=False)
        batch_op.create_index(batch_op.f("ix_workflow_record_workflow_id"), ["workflow_id"], unique=False)


def downgrade() -> None:
    with op.batch_alter_table("workflow_record", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_workflow_record_workflow_id"))
        batch_op.drop_index(batch_op.f("ix_workflow_record_created_at"))
    op.drop_table("workflow_record")
