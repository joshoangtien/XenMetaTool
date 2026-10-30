"""Typed, environment-aware settings.

Values come from (highest priority first): process env → `.env.{XENMETA_ENV}` → `.env` → defaults.
Every variable is prefixed `XENMETA_` (e.g. `XENMETA_DATABASE_URL`). See `backend/.env.example`.

Environments:
- local       developer machine / desktop app. SQLite by default, auth optional, secret key auto-generated.
- test        pytest. Isolated temp database.
- production  server or packaged desktop release. Fails fast on missing or unsafe secrets.
"""

import os
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
Env = Literal["local", "test", "production"]

_ENV = os.environ.get("XENMETA_ENV", "local")


def _split(v: object) -> object:
    return [s.strip() for s in v.split(",") if s.strip()] if isinstance(v, str) else v


CsvList = Annotated[list[str], NoDecode]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="XENMETA_",
        env_file=(BACKEND_DIR / ".env", BACKEND_DIR / f".env.{_ENV}"),
        extra="ignore",
    )

    env: Env = "local"
    host: str = "127.0.0.1"
    port: int = 18600
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    # ---- storage ----
    data_dir: Path = BACKEND_DIR / "data"
    # empty → SQLite file in data_dir. Docker/production: postgresql+psycopg://user:pass@host/db
    database_url: str = ""
    db_auto_migrate: bool = True

    # ---- realtime / cache ----
    # empty → in-process (single instance). Set to share events & cache across instances behind a load balancer.
    redis_url: str = ""

    # ---- security ----
    # Bearer token required on every /api route except /api/health. Empty disables auth (local only).
    api_token: SecretStr = SecretStr("")
    # Fernet key that encrypts account secrets at rest. Either inline, or a file (Docker secret, desktop app-data).
    secret_key: SecretStr = SecretStr("")
    secret_key_file: Path | None = None  # default: data_dir/secret.key
    # create the key file if missing. Always on for local/test; the desktop release turns it on explicitly.
    # Keep it off on servers: a silently regenerated key makes existing encrypted data unreadable.
    secret_key_autogen: bool = False
    cors_origins: CsvList = Field(
        default_factory=lambda: ["http://localhost:5173", "tauri://localhost", "http://tauri.localhost"]
    )
    # Host header allow-list — blocks DNS-rebinding attacks against the localhost API.
    allowed_hosts: CsvList = Field(default_factory=lambda: ["127.0.0.1", "localhost"])

    # ---- modules / tasks ----
    disabled_modules: CsvList = Field(default_factory=list)
    task_recover_on_startup: bool = True

    @field_validator("cors_origins", "allowed_hosts", "disabled_modules", mode="before")
    @classmethod
    def _csv(cls, v: object) -> object:
        return _split(v)

    @property
    def is_production(self) -> bool:
        return self.env == "production"

    @property
    def auth_enabled(self) -> bool:
        return bool(self.api_token.get_secret_value())

    @property
    def resolved_secret_key_file(self) -> Path:
        return self.secret_key_file or self.data_dir / "secret.key"

    @property
    def can_autogen_secret(self) -> bool:
        return self.secret_key_autogen or not self.is_production

    @property
    def resolved_database_url(self) -> str:
        return self.database_url or f"sqlite:///{self.data_dir / 'xenmeta.db'}"

    @model_validator(mode="after")
    def _production_guards(self) -> "Settings":
        if not self.is_production:
            return self
        problems = []
        if len(self.api_token.get_secret_value()) < 32:
            problems.append("XENMETA_API_TOKEN must be set (>= 32 chars)")
        if not (
            self.secret_key.get_secret_value() or self.resolved_secret_key_file.exists() or self.secret_key_autogen
        ):
            problems.append(
                "XENMETA_SECRET_KEY or XENMETA_SECRET_KEY_FILE must be set "
                "(generate: python -m app.core.security keygen)"
            )
        if "*" in self.cors_origins:
            problems.append("XENMETA_CORS_ORIGINS must not contain '*'")
        if "*" in self.allowed_hosts:
            problems.append("XENMETA_ALLOWED_HOSTS must not contain '*'")
        if self.log_level == "DEBUG":
            problems.append("XENMETA_LOG_LEVEL=DEBUG is not allowed in production")
        if problems:
            raise ValueError("Unsafe production config:\n  - " + "\n  - ".join(problems))
        return self


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    s.data_dir.mkdir(parents=True, exist_ok=True)
    return s
