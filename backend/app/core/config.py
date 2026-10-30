"""Typed, environment-aware settings.

Values come from (highest priority first): process env → `.env.{XENMETA_ENV}` → `.env` → defaults.
Every variable is prefixed `XENMETA_` (e.g. `XENMETA_DATABASE_URL`). See `backend/.env.example`.

Environments:
- local       developer machine / desktop app. SQLite by default, console mailer, secret key auto-generated.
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
    # Optional service token for automation (scripts, CI): acts as a superuser. Empty → disabled.
    # Users authenticate with email + password sessions; the UI never uses this token.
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

    # ---- users & sessions ----
    access_token_minutes: int = Field(15, ge=1, le=60)
    refresh_token_days: int = Field(30, ge=1, le=365)  # "remember me"
    session_hours: int = Field(12, ge=1, le=72)  # without "remember me"
    # None → true outside production. The desktop release sets it so its single user becomes admin.
    first_user_admin: bool | None = None
    # this email always gets the admin role on registration (server bootstrap)
    bootstrap_admin_email: str = ""
    require_email_verification: bool = False
    # None → Secure cookies in production (needs HTTPS)
    cookie_secure: bool | None = None
    # base URL of the UI, used in e-mail links
    public_url: str = "http://localhost:5173"

    # ---- e-mail ----
    # console: printed to the log (local only) · smtp · disabled: no mail (forgot-password unavailable)
    mail_backend: Literal["console", "smtp", "disabled", "memory"] = "console"
    mail_from: str = "XenMetaTool <no-reply@localhost>"
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: SecretStr = SecretStr("")
    smtp_starttls: bool = True

    # ---- temp mail (modules/mail) ----
    guerrilla_api_url: str = "https://api.guerrillamail.com/ajax.php"
    # only if the provider starts requiring it ("Authorization: ApiToken …"); never commit it
    guerrilla_api_token: SecretStr = SecretStr("")
    mail_poller: bool = True  # background polling of mailboxes someone is looking at
    mail_poll_seconds: int = Field(15, ge=5, le=300)

    # ---- modules / tasks ----
    disabled_modules: CsvList = Field(default_factory=list)
    task_recover_on_startup: bool = True

    @field_validator("cors_origins", "allowed_hosts", "disabled_modules", mode="before")
    @classmethod
    def _csv(cls, v: object) -> object:
        return _split(v)

    @field_validator("first_user_admin", mode="before")
    @classmethod
    def _blank_is_unset(cls, v: object) -> object:
        # .env.example ships `XENMETA_FIRST_USER_ADMIN=`. Not env_ignore_empty: tests rely on an
        # empty env var overriding a value in the developer's .env.
        return None if v == "" else v

    @property
    def is_production(self) -> bool:
        return self.env == "production"

    @property
    def service_token_enabled(self) -> bool:
        return bool(self.api_token.get_secret_value())

    @property
    def resolved_first_user_admin(self) -> bool:
        return self.first_user_admin if self.first_user_admin is not None else not self.is_production

    @property
    def resolved_cookie_secure(self) -> bool:
        return self.cookie_secure if self.cookie_secure is not None else self.is_production

    @property
    def mail_enabled(self) -> bool:
        return self.mail_backend != "disabled"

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
        if self.service_token_enabled and len(self.api_token.get_secret_value()) < 32:
            problems.append("XENMETA_API_TOKEN must be >= 32 chars (or empty to disable the service token)")
        if self.mail_backend in ("console", "memory"):
            problems.append("XENMETA_MAIL_BACKEND must be 'smtp' or 'disabled' in production")
        if self.mail_backend == "smtp" and not self.smtp_host:
            problems.append("XENMETA_SMTP_HOST is required when XENMETA_MAIL_BACKEND=smtp")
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
