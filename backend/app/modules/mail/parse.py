"""Spot verification e-mails and pull out the one-time code."""

import html
import re

_KEYWORDS = re.compile(
    r"verif|confirm|activat|one[- ]?time|\botp\b|passcode|security code|login code|sign[- ]?in code|"
    r"\bcode\b|mã xác|xác minh|xác nhận|验证",
    re.I,
)
_TAGS = re.compile(r"<(script|style)[^>]*>.*?</\1>|<[^>]+>", re.I | re.S)
_DASHES = str.maketrans(dict.fromkeys("‐‑‒–—−", "-"))
# 123456, 123-456, 1-2-3-4-5-6 — not part of a colour, URL, decimal or longer number.
# 12-34-56 reads like a date, so it only counts right after a keyword (_AFTER_WORD).
_SIX = re.compile(r"(?<![\w#/=.-])(\d{6}|\d{3}-\d{3}|\d(?:-\d){5})(?![\w/-]|[.,]\d)")
# "code: AB12CD", "Mã của bạn là AB12CD" — up to three words between the keyword and the code
# (a lookahead, so "code code: 123456" still gets a second try; a code has at least one digit)
_AFTER_WORD = re.compile(
    r"(?:code|otp|passcode|mã)(?=(?:\W+\w+){0,3}?\W+(?<![#/=.-])"
    r"(\d{3}-\d{3}|\d\d-\d\d-\d\d|\d(?:-\d){5}|(?=[A-Z]*\d)[A-Z0-9]{4,10})(?![\w/-]|[.,]\d))",
    re.I,
)
_DIGITS = re.compile(r"(?<![\w#/=.-])(\d{4,8})(?![\w/-]|[.,]\d)")
_YEAR = re.compile(r"^(19|20)\d\d$")


def html_to_text(body: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(_TAGS.sub(" ", body))).strip()


def detect(subject: str, excerpt: str, body: str | None = None) -> tuple[bool, str | None]:
    """→ (is_verification, code). Only messages that look like verification mail get a code."""
    body_text = html_to_text(body).translate(_DASHES) if body else ""
    if not (_KEYWORDS.search(subject) or _KEYWORDS.search(excerpt)):
        # keyword only in the body: marketing mail says "code" too, so require a 6-digit code right after it
        for m in _AFTER_WORD.finditer(body_text):
            if _SIX.fullmatch(m.group(1)) or "-" in m.group(1):
                return True, m.group(1)
        return False, None
    text = " ".join(filter(None, [subject, excerpt, body_text])).translate(_DASHES)
    if m := _SIX.search(text):
        return True, m.group(1)
    for m in _AFTER_WORD.finditer(text):
        if not _YEAR.match(m.group(1)):
            return True, m.group(1).upper()
    return True, next((d for d in _DIGITS.findall(text) if not _YEAR.match(d)), None)
