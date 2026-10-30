from dataclasses import dataclass
from datetime import datetime
from typing import Protocol


class ProviderError(Exception):
    """The upstream mail service failed or answered something unexpected."""


@dataclass
class ProviderSession:
    address: str  # what the provider says the mailbox is (user@domain)
    sid: str  # opaque session token — a credential, stored encrypted


@dataclass
class ProviderMessage:
    id: str
    sender: str
    subject: str
    excerpt: str
    received_at: datetime
    body: str | None = None  # HTML, only from fetch()


class MailProvider(Protocol):
    name: str
    domains: list[str]

    async def create(self, local_part: str | None = None) -> ProviderSession: ...

    async def check(self, sid: str, local_part: str, seq: int) -> tuple[list[ProviderMessage], str]:
        """New messages with id > seq → (messages, possibly renewed sid)."""
        ...

    async def fetch(self, sid: str, message_id: str) -> ProviderMessage: ...

    async def forget(self, sid: str, address: str) -> None: ...
