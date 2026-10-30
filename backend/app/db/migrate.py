"""Run Alembic migrations programmatically (startup, tests, packaged desktop build).

uv run alembic upgrade head                       # manual
uv run alembic revision --autogenerate -m "..."   # after changing models
"""

from pathlib import Path

from alembic import command
from alembic.config import Config

from app.core.config import BACKEND_DIR, get_settings


def alembic_config() -> Config:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(Path(BACKEND_DIR / "migrations")))
    cfg.set_main_option("sqlalchemy.url", get_settings().resolved_database_url.replace("%", "%%"))
    return cfg


def migrate() -> None:
    command.upgrade(alembic_config(), "head")
