"""account catalog: platforms, types and categories editable by admins

`account.category_id` has no foreign key on purpose. Adding one makes SQLite rebuild `account`, and with foreign keys
on, dropping the old table would cascade into `account_credential` and delete every secret. The service clears the
column when a category is deleted.

Revision ID: 0008
Revises: 0007
Create Date: 2026-11-01
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

COMMON = ["password", "totp_secret", "recovery_email", "cookie"]
PLATFORMS = [
    (
        "chatgpt",
        "ChatGPT",
        "#10b981",
        "https://chatgpt.com",
        "https://chatgpt.com/#pricing",
        [
            "password",
            "totp_secret",
            "recovery_email",
            "access_token",
            "refresh_token",
            "session_token",
            "api_key",
            "cookie",
        ],
    ),
    (
        "cursor",
        "Cursor",
        "#71717a",
        "https://cursor.com/dashboard",
        "https://cursor.com/pricing",
        [*COMMON, "session_token"],
    ),
    ("grok", "Grok", "#94a3b8", "https://grok.com", "https://grok.com/plans", [*COMMON, "session_token"]),
    (
        "kiro",
        "Kiro",
        "#8b5cf6",
        "https://app.kiro.dev",
        "https://kiro.dev/pricing",
        [*COMMON, "access_token", "refresh_token"],
    ),
    (
        "gemini",
        "Gemini",
        "#0ea5e9",
        "https://gemini.google.com",
        "https://one.google.com/about/plans",
        [*COMMON, "api_key"],
    ),
    (
        "deepseek",
        "DeepSeek",
        "#2563eb",
        "https://chat.deepseek.com",
        "https://platform.deepseek.com/top_up",
        [*COMMON, "api_key"],
    ),
]
TYPES = [("free", "FREE", "#71717a"), ("premium", "PREMIUM", "#f59e0b"), ("api_key", "API KEY", "#8b5cf6")]


def upgrade() -> None:
    platforms = op.create_table(
        "platform_def",
        sa.Column("key", sa.String(length=40), nullable=False),
        sa.Column("label", sa.String(length=60), nullable=False),
        sa.Column("color", sa.String(length=7), nullable=False),
        sa.Column("url", sa.String(length=500), nullable=False),
        sa.Column("billing_url", sa.String(length=500), nullable=False),
        sa.Column("credentials", sa.JSON(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("key"),
    )
    types = op.create_table(
        "account_type",
        sa.Column("key", sa.String(length=40), nullable=False),
        sa.Column("label", sa.String(length=60), nullable=False),
        sa.Column("color", sa.String(length=7), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("key"),
    )
    op.create_table(
        "account_category",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("platform", sa.String(length=40), nullable=False),
        sa.Column("name", sa.String(length=60), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("platform", "name"),
    )
    with op.batch_alter_table("account_category", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_account_category_platform"), ["platform"], unique=False)
    with op.batch_alter_table("account", schema=None) as batch_op:
        batch_op.add_column(sa.Column("category_id", sa.String(), nullable=True))
    op.create_index(op.f("ix_account_category_id"), "account", ["category_id"], unique=False)

    op.bulk_insert(
        platforms,
        [
            {"key": k, "label": l, "color": c, "url": u, "billing_url": b, "credentials": cr, "position": i}
            for i, (k, l, c, u, b, cr) in enumerate(PLATFORMS)
        ],
    )
    op.bulk_insert(types, [{"key": k, "label": l, "color": c, "position": i} for i, (k, l, c) in enumerate(TYPES)])


def downgrade() -> None:
    op.drop_index(op.f("ix_account_category_id"), table_name="account")
    # plain ALTER, not batch mode: a rebuilt table would cascade into what references it, deleting those rows
    op.execute("ALTER TABLE account DROP COLUMN category_id")
    op.drop_table("account_category")
    op.drop_table("account_type")
    op.drop_table("platform_def")
