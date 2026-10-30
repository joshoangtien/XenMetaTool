import pytest
from pydantic import ValidationError

from app.core.config import Settings

SAFE = {"env": "production", "mail_backend": "disabled", "secret_key": "k"}


def test_production_requires_secret_key_and_real_mail(tmp_path):
    with pytest.raises(ValidationError) as e:
        Settings(env="production", secret_key="", data_dir=tmp_path, mail_backend="console")
    assert "XENMETA_SECRET_KEY" in str(e.value) and "XENMETA_MAIL_BACKEND" in str(e.value)


def test_production_service_token_optional_but_long():
    assert Settings(**SAFE, api_token="").is_production
    with pytest.raises(ValidationError) as e:
        Settings(**SAFE, api_token="short")
    assert "XENMETA_API_TOKEN" in str(e.value)


def test_production_rejects_wildcards_debug_and_smtp_without_host():
    with pytest.raises(ValidationError) as e:
        Settings(**{**SAFE, "mail_backend": "smtp"}, cors_origins="*", log_level="DEBUG")
    msg = str(e.value)
    assert "CORS" in msg and "DEBUG" in msg and "SMTP_HOST" in msg


def test_csv_lists_and_default_sqlite(tmp_path):
    s = Settings(cors_origins="http://a, http://b", data_dir=tmp_path, database_url="")
    assert s.cors_origins == ["http://a", "http://b"]
    assert s.resolved_database_url == f"sqlite:///{tmp_path / 'xenmeta.db'}"


def test_env_dependent_defaults():
    local = Settings(env="local")
    prod = Settings(**SAFE)
    assert local.resolved_first_user_admin and not prod.resolved_first_user_admin
    assert not local.resolved_cookie_secure and prod.resolved_cookie_secure


def test_blank_first_user_admin_means_unset(monkeypatch):
    monkeypatch.setenv("XENMETA_FIRST_USER_ADMIN", "")  # as written by .env.example
    assert Settings(env="local").resolved_first_user_admin
    assert not Settings(**SAFE).resolved_first_user_admin

    monkeypatch.setenv("XENMETA_FIRST_USER_ADMIN", "false")
    assert not Settings(env="local").resolved_first_user_admin


def test_production_accepts_key_file_or_desktop_autogen(tmp_path):
    key_file = tmp_path / "k"
    key_file.write_text("x")
    base = {"env": "production", "mail_backend": "disabled"}
    assert Settings(**base, secret_key_file=key_file).is_production
    s = Settings(**base, data_dir=tmp_path / "d", secret_key_autogen=True)
    assert s.can_autogen_secret
    assert not Settings(**base, secret_key="k").can_autogen_secret
