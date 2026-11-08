"""workflows: graphs of nodes run as tasks, by hand, on a schedule or from a webhook

Existing installs keep their seeded roles (they're editable), so the system roles `user` and `viewer` get the new
permissions here, the same ones a fresh install seeds.

Revision ID: 0009
Revises: 0008
Create Date: 2026-11-08
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

GRANTS = {
    "user": ["workflows.read", "workflows.write", "workflows.run"],
    "viewer": ["workflows.read"],
}


def upgrade() -> None:
    op.create_table(
        "workflow",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("description", sa.String(length=2000), nullable=False),
        sa.Column("nodes", sa.JSON(), nullable=False),
        sa.Column("edges", sa.JSON(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("trigger", sa.String(length=40), nullable=False),
        sa.Column("schedule_minutes", sa.Integer(), nullable=True),
        sa.Column("next_run_at", sa.DateTime(), nullable=True),
        sa.Column("webhook_key", sa.String(length=64), nullable=True),
        sa.Column("last_run_at", sa.DateTime(), nullable=True),
        sa.Column("last_status", sa.String(length=16), nullable=True),
        sa.Column("created_by", sa.String(length=32), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("webhook_key"),
    )
    with op.batch_alter_table("workflow", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_workflow_created_at"), ["created_at"], unique=False)
        batch_op.create_index(batch_op.f("ix_workflow_created_by"), ["created_by"], unique=False)
        batch_op.create_index(batch_op.f("ix_workflow_next_run_at"), ["next_run_at"], unique=False)

    op.create_table(
        "workflow_run",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("workflow_id", sa.String(), nullable=False),
        sa.Column("trigger", sa.String(length=16), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["workflow_id"], ["workflow.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("workflow_run", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_workflow_run_created_at"), ["created_at"], unique=False)
        batch_op.create_index(batch_op.f("ix_workflow_run_workflow_id"), ["workflow_id"], unique=False)

    conn = op.get_bind()
    for role, grants in GRANTS.items():
        role_id = conn.execute(sa.text("select id from role where name = :n and is_system"), {"n": role}).scalar()
        if role_id is None:
            continue  # fresh database: roles are seeded at startup, with these grants
        for grant in grants:
            exists = conn.execute(
                sa.text("select 1 from role_permission where role_id = :r and permission = :p"),
                {"r": role_id, "p": grant},
            ).first()
            if not exists:
                conn.execute(
                    sa.text("insert into role_permission (role_id, permission) values (:r, :p)"),
                    {"r": role_id, "p": grant},
                )


def downgrade() -> None:
    conn = op.get_bind()
    conn.execute(sa.text("delete from role_permission where permission like 'workflows.%'"))
    with op.batch_alter_table("workflow_run", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_workflow_run_workflow_id"))
        batch_op.drop_index(batch_op.f("ix_workflow_run_created_at"))
    op.drop_table("workflow_run")
    with op.batch_alter_table("workflow", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_workflow_next_run_at"))
        batch_op.drop_index(batch_op.f("ix_workflow_created_by"))
        batch_op.drop_index(batch_op.f("ix_workflow_created_at"))
    op.drop_table("workflow")
