"""Global Random | Custom value source.

Used by workflows (data.random, KeyValue fields, …) and anywhere else that needs a
fresh generated string or a fixed custom value. `resolve` is the single generator;
`resolve_tree` walks nested params and replaces `{mode: random|custom}` objects.
"""

from __future__ import annotations

import re
import secrets
import string
import uuid
from datetime import timedelta
from typing import Any, Literal

from app.db import utcnow

KINDS = (
    "text",
    "number",
    "email",
    "username",
    "name",
    "phone",
    "password",
    "uuid",
    "date",
    "pick",
    "url",
)
Style = Literal["meaningful", "gibberish"]
Join = Literal["adjacent", "spaced"]

FIRST = ("An", "Binh", "Chi", "Dung", "Giang", "Ha", "Khanh", "Linh", "Minh", "Nam", "Phuong", "Quan", "Thao", "Vy")
LAST = ("Nguyen", "Tran", "Le", "Pham", "Hoang", "Phan", "Vu", "Dang", "Bui", "Do", "Ho", "Ngo", "Duong", "Ly")
# display forms with diacritics for spaced names
FIRST_VN = ("An", "Bình", "Chi", "Dũng", "Giang", "Hà", "Khánh", "Linh", "Minh", "Nam", "Phương", "Quân", "Thảo", "Vy")
LAST_VN = ("Nguyễn", "Trần", "Lê", "Phạm", "Hoàng", "Phan", "Vũ", "Đặng", "Bùi", "Đỗ", "Hồ", "Ngô", "Dương", "Lý")
WORDS = (
    "cool",
    "fox",
    "blue",
    "river",
    "nova",
    "pixel",
    "cloud",
    "maple",
    "orbit",
    "swift",
    "amber",
    "cedar",
    "lotus",
    "spark",
    "wave",
)
TLDS = ("com", "net", "io", "app", "dev")
ICONS = ("★", "✦", "◆", "●", "▲", "■", "♦", "♥", "☀", "☁", "⚡", "❄", "✿", "❖", "◉", "◈")
SPECIAL = "!@#$%^&*"


class ValueSourceError(ValueError):
    """Invalid random/custom spec — message is safe to show the user."""


def _length(raw: Any, default: int, *, minimum: int = 1, maximum: int = 256) -> int:
    try:
        n = int(raw)
    except (TypeError, ValueError):
        return default
    return max(minimum, min(maximum, n))


def _charset_pools(charset: dict[str, Any] | None, *, password: bool = False) -> list[str]:
    c = charset or {}
    lower = c.get("lower", True)
    upper = c.get("upper", True if password else False)
    digits = c.get("digits", True)
    special = c.get("special", True if password else False)
    icons = c.get("icons", False)
    pools: list[str] = []
    if lower:
        pools.append(string.ascii_lowercase)
    if upper:
        pools.append(string.ascii_uppercase)
    if digits:
        pools.append(string.digits)
    if special:
        pools.append(SPECIAL)
    if icons:
        pools.append("".join(ICONS))
    if not pools:
        pools.append(string.ascii_lowercase + string.digits)
    return pools


def _from_pools(rng: secrets.SystemRandom, pools: list[str], n: int) -> str:
    n = max(len(pools), n)
    chars = [rng.choice(p) for p in pools] + [rng.choice("".join(pools)) for _ in range(n - len(pools))]
    rng.shuffle(chars)
    return "".join(chars)


def _join(parts: list[str], join: Join, *, sep: str = " ") -> str:
    if join == "spaced":
        return sep.join(parts)
    return "".join(parts)


def _ascii_slug(s: str) -> str:
    table = str.maketrans(
        {
            "ă": "a",
            "â": "a",
            "á": "a",
            "à": "a",
            "ả": "a",
            "ã": "a",
            "ạ": "a",
            "ế": "e",
            "ề": "e",
            "ể": "e",
            "ễ": "e",
            "ệ": "e",
            "ê": "e",
            "é": "e",
            "è": "e",
            "ẻ": "e",
            "ẽ": "e",
            "ẹ": "e",
            "ố": "o",
            "ồ": "o",
            "ổ": "o",
            "ỗ": "o",
            "ộ": "o",
            "ơ": "o",
            "ớ": "o",
            "ờ": "o",
            "ở": "o",
            "ỡ": "o",
            "ợ": "o",
            "ô": "o",
            "ó": "o",
            "ò": "o",
            "ỏ": "o",
            "õ": "o",
            "ọ": "o",
            "ư": "u",
            "ứ": "u",
            "ừ": "u",
            "ử": "u",
            "ữ": "u",
            "ự": "u",
            "ú": "u",
            "ù": "u",
            "ủ": "u",
            "ũ": "u",
            "ụ": "u",
            "ý": "y",
            "ỳ": "y",
            "ỷ": "y",
            "ỹ": "y",
            "ỵ": "y",
            "đ": "d",
            "Đ": "D",
        }
    )
    return re.sub(r"[^a-z0-9]", "", s.lower().translate(table))


def is_value_source(spec: Any) -> bool:
    """True only for ValueSource objects — not node params that happen to have a `mode` key
    (e.g. mail.create mode=random|custom|prefix, flow.stop mode=error|success)."""
    if not isinstance(spec, dict):
        return False
    mode = spec.get("mode")
    if mode == "random":
        return "kind" in spec  # random ValueSource always names a generator kind
    if mode == "custom":
        return "value" in spec and "kind" not in spec
    return False


def resolve(spec: dict[str, Any] | str | Any) -> Any:
    """Resolve a ValueSource to a concrete value.

    - plain string / number / … → returned as-is (legacy custom)
    - `{mode: custom, value}` → value
    - `{mode: random, kind, …}` → generated
    """
    if not isinstance(spec, dict):
        return spec
    if not is_value_source(spec):
        return spec
    if spec.get("mode") == "custom":
        return spec.get("value", "")
    return _random(spec)


def resolve_tree(value: Any) -> Any:
    """Replace every ValueSource object inside nested dict/list structures."""
    if isinstance(value, dict):
        if is_value_source(value):
            return resolve(value)
        return {k: resolve_tree(v) for k, v in value.items()}
    if isinstance(value, list):
        return [resolve_tree(v) for v in value]
    return value


def _random(spec: dict[str, Any]) -> Any:
    kind = str(spec.get("kind") or "text")
    if kind not in KINDS:
        raise ValueSourceError(f"Unknown random kind {kind}")
    style: Style = "meaningful" if spec.get("style") == "meaningful" else "gibberish"
    join: Join = "spaced" if spec.get("join") == "spaced" else "adjacent"
    option = str(spec.get("option") or "")
    length = spec.get("length")
    charset = spec.get("charset") if isinstance(spec.get("charset"), dict) else None
    rng = secrets.SystemRandom()

    if kind == "password":
        n = _length(length if length is not None else (option or 14), 14, minimum=8)
        return _from_pools(rng, _charset_pools(charset, password=True), n)

    if kind == "number":
        raw = option or (f"0-{length}" if length is not None else "0-1000")
        lo, _, hi = str(raw).partition("-")
        try:
            a, b = int(lo or 0), int(hi or 1000)
        except ValueError as e:
            raise ValueSourceError(f"Number range {raw!r}: use min-max, e.g. 1-100") from e
        return rng.randint(min(a, b), max(a, b))

    if kind == "uuid":
        return str(uuid.uuid4())

    if kind == "date":
        return (utcnow() - timedelta(days=rng.randint(18 * 365, 50 * 365))).date().isoformat()

    if kind == "phone":
        return "0" + rng.choice("35789") + "".join(rng.choice(string.digits) for _ in range(8))

    if kind == "pick":
        choices = [c.strip() for c in re.split(r"[\n,]", option) if c.strip()]
        if not choices:
            raise ValueSourceError("Pick needs choices, one per line or separated by commas")
        return rng.choice(choices)

    if kind == "name":
        if style == "meaningful":
            last, first = rng.choice(LAST_VN), rng.choice(FIRST_VN)
            if join == "spaced":
                return f"{last} {first}"
            return _ascii_slug(last) + _ascii_slug(first)
        n = _length(length if length is not None else (option or 10), 10)
        return _from_pools(rng, _charset_pools(charset), n)

    if kind == "username":
        if style == "meaningful":
            word = rng.choice(WORDS)
            num = str(rng.randint(1, 9999))
            return _join([word, num], join, sep="")
        n = _length(length if length is not None else (option or 10), 10)
        # keep leading letter for username-ish gibberish
        body = _from_pools(rng, _charset_pools(charset or {"lower": True, "digits": True}), max(1, n - 1))
        return rng.choice(string.ascii_lowercase) + body[: n - 1]

    if kind == "email":
        domain = option.strip().lstrip("@") or "example.com"
        local = resolve(
            {
                "mode": "random",
                "kind": "username",
                "style": style,
                "join": "adjacent",
                "length": length or 10,
                "charset": charset,
            }
        )
        return f"{local}@{domain}"

    if kind == "url":
        if style == "meaningful":
            host = f"{rng.choice(WORDS)}.{rng.choice(TLDS)}"
            path = rng.choice(WORDS) + ("" if join == "adjacent" else "-") + secrets.token_hex(2)
            return f"https://{host}/{path}"
        host = _from_pools(rng, _charset_pools({"lower": True, "digits": True}), 8)
        path = _from_pools(rng, _charset_pools({"lower": True, "digits": True}), 6)
        return f"https://{host}.example/{path}"

    if kind == "text":
        if style == "meaningful":
            count = _length(length if length is not None else 2, 2, minimum=1, maximum=8)
            parts = [rng.choice(WORDS) for _ in range(count)]
            return _join(parts, join, sep=" " if join == "spaced" else "")
        n = _length(length if length is not None else (option or 8), 8)
        return _from_pools(rng, _charset_pools(charset or {"lower": True, "digits": True}), n)

    raise ValueSourceError(f"Unknown random kind {kind}")
