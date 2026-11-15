import html
import secrets
import string

_CODE_ALPHABET = string.ascii_uppercase + string.digits


def money(amount: int) -> str:
    """15000 -> '15.000đ'"""
    sign = "-" if amount < 0 else ""
    return f"{sign}{abs(amount):,}đ".replace(",", ".")


def esc(text: object) -> str:
    return html.escape(str(text), quote=False)


def random_code(prefix: str, length: int = 8) -> str:
    return prefix + "".join(secrets.choice(_CODE_ALPHABET) for _ in range(length))


def parse_amount(text: str) -> int | None:
    """Chấp nhận '50000', '50.000', '50,000', '50k', '1.5m'."""
    raw = text.strip().lower().replace(" ", "")
    multiplier = 1
    if raw.endswith("k"):
        multiplier, raw = 1_000, raw[:-1]
    elif raw.endswith("m") or raw.endswith("tr"):
        multiplier, raw = 1_000_000, raw.rstrip("mtr")
    raw = raw.replace(".", "").replace(",", "") if multiplier == 1 else raw.replace(",", ".")
    try:
        value = float(raw) * multiplier
    except ValueError:
        return None
    if value <= 0 or value != value:  # NaN guard
        return None
    return int(round(value))
