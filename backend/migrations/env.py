from alembic import context
from sqlmodel import SQLModel

from app.db import get_engine
from app.modules import import_all_models

import_all_models()
from app.modules.shop.db.base import Base as ShopBase  # noqa: E402 — sau import_all_models

# Bảng XenMeta (SQLModel) + bảng shop_* (SQLAlchemy declarative, metadata riêng có naming convention)
target_metadata = [SQLModel.metadata, ShopBase.metadata]


def run_migrations_offline() -> None:
    context.configure(
        url=context.config.get_main_option("sqlalchemy.url"),
        target_metadata=target_metadata,
        literal_binds=True,
        render_as_batch=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def _migrate(conn) -> None:
    # render_as_batch: SQLite can't ALTER most things; batch mode recreates the table instead
    context.configure(connection=conn, target_metadata=target_metadata, render_as_batch=True, compare_type=True)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    # Caller-provided connection (e.g. app.db.transfer upgrading a temp copy of a desktop database)
    given = context.config.attributes.get("connection")
    if given is not None:
        _migrate(given)
        return
    with get_engine().connect() as conn:
        _migrate(conn)
        conn.commit()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
