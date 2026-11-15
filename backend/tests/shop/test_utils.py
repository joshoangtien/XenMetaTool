import pytest

from app.modules.shop.config import Settings
from app.modules.shop.utils.formatting import money, parse_amount


@pytest.mark.parametrize(
    ("value", "expected"),
    [(0, "0đ"), (15000, "15.000đ"), (1234567, "1.234.567đ"), (-5000, "-5.000đ")],
)
def test_money(value, expected):
    assert money(value) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("50000", 50000),
        ("50.000", 50000),
        ("50,000", 50000),
        ("50k", 50000),
        ("1.5m", 1500000),
        ("2tr", 2000000),
        ("abc", None),
        ("0", None),
        ("-5", None),
    ],
)
def test_parse_amount(raw, expected):
    assert parse_amount(raw) == expected


def test_settings_admin_ids_csv(monkeypatch):
    monkeypatch.setenv("BOT_TOKEN", "1:x")
    monkeypatch.setenv("STOCK_ENCRYPTION_KEY", "k")
    monkeypatch.setenv("ADMIN_IDS", "1, 2,3")
    monkeypatch.setenv("REDIS_URL", "")
    settings = Settings(_env_file=None)
    assert settings.admin_ids == [1, 2, 3]
    assert settings.redis_url is None
