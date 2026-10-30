"""Spot verification e-mails and pull out the one-time code."""

import html
import re

_KEYWORDS = re.compile(
    r"verif|confirm|activat|one[- ]?time|\botp\b|passcode|security code|login code|sign[- ]?in code|"
    r"\bcode\b|mã xác|xác minh|xác nhận|验证",
    re.I,
)
_TAGS = re.compile(r"<(script|style)[^>]*>.*?</\1>|<[^>]+>", re.I | re.S)
_SIX = re.compile(r"(?<![\w-])(\d{6})(?![\w-])")
# "code: AB12CD", "Mã của bạn là AB12CD" — up to three words between the keyword and the code
_AFTER_WORD = re.compile(r"(?:code|otp|passcode|mã)(?:\W+\w+){0,3}?\W+([A-Z0-9]{4,10})\b", re.I)
_DIGITS = re.compile(r"(?<![\w-])(\d{4,8})(?![\w-])")
_YEAR = re.compile(r"^(19|20)\d\d$")


def html_to_text(body: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(_TAGS.sub(" ", body))).strip()


def detect(subject: str, excerpt: str, body: str | None = None) -> tuple[bool, str | None]:
    """→ (is_verification, code). Only messages that look like verification mail get a code."""
    if not (_KEYWORDS.search(subject) or _KEYWORDS.search(excerpt)):
        return False, None
    text = " ".join(filter(None, [subject, excerpt, html_to_text(body) if body else ""]))
    if m := _SIX.search(text):
        return True, m.group(1)
    for m in _AFTER_WORD.finditer(text):
        if any(ch.isdigit() for ch in m.group(1)) and not _YEAR.match(m.group(1)):
            return True, m.group(1).upper()
    return True, next((d for d in _DIGITS.findall(text) if not _YEAR.match(d)), None)
