import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_production_requires_secrets(tmp_path):
    with pytest.raises(ValidationError) as e:
        Settings(env="production", api_token="", secret_key="", data_dir=tmp_path)
    assert "XENMETA_API_TOKEN" in str(e.value) and "XENMETA_SECRET_KEY" in str(e.value)


def test_production_rejects_wildcards_and_debug():
    with pytest.raises(ValidationError) as e:
        Settings(env="production", api_token="x" * 40, secret_key="k", cors_origins="*", log_level="DEBUG")
    assert "CORS" in str(e.value) and "DEBUG" in str(e.value)


def test_csv_lists_and_default_sqlite(tmp_path):
    s = Settings(cors_origins="http://a, http://b", data_dir=tmp_path, database_url="")
    assert s.cors_origins == ["http://a", "http://b"]
    assert s.resolved_database_url == f"sqlite:///{tmp_path / 'xenmeta.db'}"


def test_production_accepts_key_file_or_desktop_autogen(tmp_path):
    key_file = tmp_path / "k"
    key_file.write_text("x")
    assert Settings(env="production", api_token="x" * 40, secret_key_file=key_file).is_production
    s = Settings(env="production", api_token="x" * 40, data_dir=tmp_path / "d", secret_key_autogen=True)
    assert s.can_autogen_secret
    assert not Settings(env="production", api_token="x" * 40, secret_key="k").can_autogen_secret
