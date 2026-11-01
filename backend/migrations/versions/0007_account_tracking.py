"""account tracking: status reason, last alive, tags, note

Revision ID: 0007
Revises: 0006
Create Date: 2026-10-31
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("account", schema=None) as batch_op:
        batch_op.add_column(sa.Column("status_reason", sa.String(length=500), nullable=True))
        batch_op.add_column(sa.Column("last_alive_at", sa.DateTime(), nullable=True))
        batch_op.add_column(sa.Column("tags", sa.JSON(), nullable=False, server_default="[]"))
        batch_op.add_column(sa.Column("note", sa.String(length=2000), nullable=False, server_default=""))


def downgrade() -> None:
    # plain ALTER, not batch mode: a rebuilt table would cascade into what references it, deleting those rows
    for column in ("note", "tags", "last_alive_at", "status_reason"):
        op.execute(f"ALTER TABLE account DROP COLUMN {column}")
