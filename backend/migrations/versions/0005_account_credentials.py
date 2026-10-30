"""account credentials and validity

Passwords move to `account_credential` as they are: the stored ciphertext is copied, nothing is decrypted.

The rows are held in memory across the `account` rebuild: SQLite recreates the table in batch mode, and with
foreign keys on, dropping the old one would cascade into `account_credential` if it already referenced it.

Revision ID: 0005
Revises: 0004
Create Date: 2026-10-31
"""

from collections.abc import Sequence
from datetime import UTC, datetime

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    conn = op.get_bind()
    passwords = conn.execute(sa.text("select id, password from account where password is not null")).all()

    with op.batch_alter_table("account", schema=None) as batch_op:
        batch_op.drop_column("password")
        batch_op.add_column(sa.Column("validity", sa.String(), nullable=False, server_default="unknown"))
        batch_op.add_column(sa.Column("expires_at", sa.DateTime(), nullable=True))
        batch_op.add_column(sa.Column("checked_at", sa.DateTime(), nullable=True))
        batch_op.add_column(sa.Column("check_error", sa.String(length=500), nullable=True))
        batch_op.create_index(batch_op.f("ix_account_validity"), ["validity"], unique=False)

    table = op.create_table(
        "account_credential",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("account_id", sa.String(), nullable=False),
        sa.Column("kind", sa.String(length=32), nullable=False),
        sa.Column("value", sa.String(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["account_id"], ["account.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("account_id", "kind"),
    )
    with op.batch_alter_table("account_credential", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_account_credential_account_id"), ["account_id"], unique=False)

    now = datetime.now(UTC).replace(tzinfo=None)
    if passwords:
        op.bulk_insert(
            table, [{"account_id": i, "kind": "password", "value": p, "updated_at": now} for i, p in passwords]
        )


def downgrade() -> None:
    conn = op.get_bind()
    passwords = conn.execute(sa.text("select account_id, value from account_credential where kind = 'password'")).all()

    op.drop_table("account_credential")
    with op.batch_alter_table("account", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_account_validity"))
        batch_op.drop_column("check_error")
        batch_op.drop_column("checked_at")
        batch_op.drop_column("expires_at")
        batch_op.drop_column("validity")
        batch_op.add_column(sa.Column("password", sa.String(), nullable=True))

    for account_id, value in passwords:
        conn.execute(sa.text("update account set password = :value where id = :id"), {"value": value, "id": account_id})
