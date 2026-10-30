"""mail mailboxes

Revision ID: 0004
Revises: 0003
Create Date: 2026-10-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "mailbox",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("owner_id", sa.String(), nullable=False),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("local_part", sa.String(length=64), nullable=False),
        sa.Column("domain", sa.String(length=64), nullable=False),
        sa.Column("address", sa.String(length=160), nullable=False),
        sa.Column("sid", sa.String(), nullable=False),
        sa.Column("note", sa.String(length=500), nullable=False),
        sa.Column("share_hash", sa.String(length=64), nullable=True),
        sa.Column("share_key", sa.String(), nullable=True),
        sa.Column("last_seq", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("last_opened_at", sa.DateTime(), nullable=False),
        sa.Column("last_checked_at", sa.DateTime(), nullable=True),
        sa.Column("watched_until", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["owner_id"], ["user.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("mailbox", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_mailbox_last_opened_at"), ["last_opened_at"], unique=False)
        batch_op.create_index(batch_op.f("ix_mailbox_local_part"), ["local_part"], unique=False)
        batch_op.create_index(batch_op.f("ix_mailbox_owner_id"), ["owner_id"], unique=False)
        batch_op.create_index(batch_op.f("ix_mailbox_share_hash"), ["share_hash"], unique=True)
        batch_op.create_index(batch_op.f("ix_mailbox_watched_until"), ["watched_until"], unique=False)

    op.create_table(
        "mail_message",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("mailbox_id", sa.String(), nullable=False),
        sa.Column("provider_id", sa.String(length=64), nullable=False),
        sa.Column("sender", sa.String(length=320), nullable=False),
        sa.Column("subject", sa.String(length=500), nullable=False),
        sa.Column("excerpt", sa.String(length=500), nullable=False),
        sa.Column("body", sa.Text(), nullable=True),
        sa.Column("received_at", sa.DateTime(), nullable=False),
        sa.Column("read", sa.Boolean(), nullable=False),
        sa.Column("starred", sa.Boolean(), nullable=False),
        sa.Column("is_verification", sa.Boolean(), nullable=False),
        sa.Column("code", sa.String(length=16), nullable=True),
        sa.ForeignKeyConstraint(["mailbox_id"], ["mailbox.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("mailbox_id", "provider_id"),
    )
    with op.batch_alter_table("mail_message", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_mail_message_mailbox_id"), ["mailbox_id"], unique=False)
        batch_op.create_index(batch_op.f("ix_mail_message_received_at"), ["received_at"], unique=False)

    _grant_user_role("mail.use")


def _grant_user_role(permission: str) -> None:
    conn = op.get_bind()
    role_id = conn.execute(sa.text("select id from role where name = 'user'")).scalar()
    if role_id is None:
        return
    exists = conn.execute(
        sa.text("select 1 from role_permission where role_id = :r and permission = :p"), {"r": role_id, "p": permission}
    ).first()
    if not exists:
        conn.execute(
            sa.text("insert into role_permission (role_id, permission) values (:r, :p)"),
            {"r": role_id, "p": permission},
        )


def downgrade() -> None:
    op.execute(sa.text("delete from role_permission where permission = 'mail.use'"))
    with op.batch_alter_table("mail_message", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_mail_message_received_at"))
        batch_op.drop_index(batch_op.f("ix_mail_message_mailbox_id"))

    op.drop_table("mail_message")
    with op.batch_alter_table("mailbox", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_mailbox_watched_until"))
        batch_op.drop_index(batch_op.f("ix_mailbox_share_hash"))
        batch_op.drop_index(batch_op.f("ix_mailbox_owner_id"))
        batch_op.drop_index(batch_op.f("ix_mailbox_local_part"))
        batch_op.drop_index(batch_op.f("ix_mailbox_last_opened_at"))

    op.drop_table("mailbox")
