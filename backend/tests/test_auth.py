from pydantic import SecretStr

from app.core.config import get_settings
from app.main import app

TOKEN = "t" * 40


def _with_token(client):
    s = get_settings().model_copy(update={"api_token": SecretStr(TOKEN)})
    app.dependency_overrides[get_settings] = lambda: s


def test_token_required_when_configured(client):
    _with_token(client)
    try:
        assert client.get("/api/accounts").status_code == 401
        assert client.get("/api/accounts", headers={"Authorization": "Bearer wrong"}).status_code == 401
        assert client.get("/api/events").status_code == 401
        assert client.get("/api/accounts", headers={"Authorization": f"Bearer {TOKEN}"}).status_code == 200
        assert client.get("/api/health").status_code == 200  # stays public
    finally:
        app.dependency_overrides.clear()
