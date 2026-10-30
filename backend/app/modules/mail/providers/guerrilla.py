"""Guerrilla Mail public API (https://www.guerrillamail.com/GuerrillaMailAPI.html).

A session is identified by `sid_token`. Every Guerrilla domain delivers to the same inbox for a given
user part, so the domain a user picks is cosmetic. Sessions expire after inactivity; when that happens
we start a new one and bind it to the same user part again (`set_email_user`), which reopens the inbox.
"""

import html
import re
from datetime import UTC, datetime

import httpx

from app import __version__
from app.core.config import get_settings
from app.modules.mail.providers.base import ProviderError, ProviderMessage, ProviderSession

DOMAINS = [
    "guerrillamailblock.com",
    "sharklasers.com",
    "guerrillamail.net",
    "guerrillamail.org",
    "guerrillamail.com",
    "guerrillamail.de",
    "guerrillamail.biz",
    "guerrillamail.info",
    "grr.la",
    "pokemail.net",
    "spam4.me",
]
LOCAL_PART = re.compile(r"^[a-z0-9][a-z0-9._-]{0,62}$")
_TAGS = re.compile(r"<[^>]+>|<[^>]*$")  # also a tag cut in half by the provider's excerpt


def _text(v: object, limit: int) -> str:
    """Provider fields arrive HTML-escaped (and sometimes with tags); store plain text."""
    return html.unescape(_TAGS.sub("", str(v or ""))).strip()[:limit]


def _ts(v: object) -> datetime:
    try:
        ts = int(str(v))
    except (TypeError, ValueError):
        ts = 0
    # the welcome message comes with timestamp 0
    return datetime.fromtimestamp(ts, UTC) if ts > 0 else datetime.now(UTC)


def _message(m: dict) -> ProviderMessage:
    return ProviderMessage(
        id=str(m.get("mail_id", "")),
        sender=_text(m.get("mail_from"), 320),
        subject=_text(m.get("mail_subject"), 500),
        excerpt=_text(m.get("mail_excerpt"), 500),
        received_at=_ts(m.get("mail_timestamp")),
        body=m.get("mail_body"),
    )


class GuerrillaProvider:
    name = "guerrilla"
    domains = DOMAINS
    _instance: "GuerrillaProvider | None" = None

    def __init__(self, client: httpx.AsyncClient | None = None, url: str | None = None) -> None:
        s = get_settings()
        headers = {"User-Agent": f"XenMetaTool/{__version__}", "Accept": "application/json"}
        token = s.guerrilla_api_token.get_secret_value()
        if token:
            headers["Authorization"] = f"ApiToken {token}"
        self.url = url or s.guerrilla_api_url
        self.client = client or httpx.AsyncClient(timeout=15, headers=headers, follow_redirects=False)

    @classmethod
    def shared(cls) -> "GuerrillaProvider":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    async def _call(self, f: str, sid: str | None = None, **params: object) -> dict:
        query = {"f": f, "lang": "en", "ip": "127.0.0.1", "agent": "XenMetaTool", **params}
        if sid:
            query["sid_token"] = sid
        try:
            r = await self.client.get(self.url, params=query)
        except httpx.HTTPError as e:
            raise ProviderError(f"Guerrilla Mail unreachable: {e.__class__.__name__}") from e
        if r.status_code != 200:
            raise ProviderError(f"Guerrilla Mail answered HTTP {r.status_code}")
        try:
            data = r.json()
        except ValueError as e:
            raise ProviderError("Guerrilla Mail answered non-JSON") from e
        if not isinstance(data, dict):
            raise ProviderError("Guerrilla Mail answered an unexpected payload")
        return data

    async def create(self, local_part: str | None = None) -> ProviderSession:
        data = await self._call("get_email_address")
        sid = str(data.get("sid_token") or "")
        if not sid:
            raise ProviderError("Guerrilla Mail did not return a session")
        if local_part:
            data = await self._call("set_email_user", sid, email_user=local_part)
            sid = str(data.get("sid_token") or sid)
        address = str(data.get("email_addr") or "")
        if "@" not in address:
            raise ProviderError("Guerrilla Mail did not return an address")
        return ProviderSession(address=address.lower(), sid=sid)

    async def check(self, sid: str, local_part: str, seq: int) -> tuple[list[ProviderMessage], str]:
        data = await self._call("check_email", sid, seq=seq)
        current = str(data.get("email") or "").split("@")[0].lower()
        if not data.get("sid_token") or (current and current != local_part):
            # session expired and the provider handed us a fresh random inbox → rebind ours
            session = await self.create(local_part)
            sid = session.sid
            data = await self._call("check_email", sid, seq=seq)
        sid = str(data.get("sid_token") or sid)
        items = data.get("list") or []
        if not isinstance(items, list):
            raise ProviderError("Guerrilla Mail answered an unexpected list")
        return [_message(m) for m in items if isinstance(m, dict) and m.get("mail_id")], sid

    async def fetch(self, sid: str, message_id: str) -> ProviderMessage:
        data = await self._call("fetch_email", sid, email_id=message_id)
        if not data.get("mail_id"):
            raise ProviderError("Message no longer available at the provider")
        return _message(data)

    async def forget(self, sid: str, address: str) -> None:
        await self._call("forget_me", sid, email_addr=address)
