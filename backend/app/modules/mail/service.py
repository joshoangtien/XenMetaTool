"""Mailboxes: create at the provider, poll for new mail, cache messages, guest share links."""

import asyncio
import logging
import re
from datetime import timedelta

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, delete, func, select

from app.core.config import get_settings
from app.core.errors import AppError
from app.db import new_id, session_scope, utcnow
from app.modules.auth.principal import Principal
from app.modules.auth.tokens import hash_token, new_token
from app.modules.mail.models import Mailbox, MailMessage
from app.modules.mail.parse import detect
from app.modules.mail.providers import ProviderError, get_provider
from app.modules.mail.providers.guerrilla import LOCAL_PART
from app.services.events import get_bus, notify

log = logging.getLogger(__name__)

# background polling skips a mailbox checked this recently; an explicit Refresh always asks the provider
# (those are rate-limited per user / per guest IP in the router instead)
MIN_CHECK_INTERVAL = timedelta(seconds=5)
WATCH_FOR = timedelta(minutes=10)
BODY_LIMIT = 1_000_000
FETCH_PER_ROUND = 10
_locks: dict[str, asyncio.Lock] = {}


def provider_error(e: ProviderError) -> AppError:
    log.warning("mail provider error: %s", e)
    return AppError(502, "The mail provider is unavailable, try again shortly", "mail_provider")


def normalize_local(local_part: str) -> str:
    v = re.sub(r"\s+", "", local_part.strip().lower())
    if not LOCAL_PART.match(v):
        raise AppError(422, "Use 1-63 letters, digits, '.', '_' or '-'", "bad_local_part")
    return v


def _validate_domain(domain: str) -> str:
    domain = domain.strip().lower()
    if domain not in get_provider().domains:
        raise AppError(422, "Unknown domain", "bad_domain")
    return domain


def watch(box: Mailbox) -> None:
    box.watched_until = utcnow() + WATCH_FOR


# ---- views ----


def counts(s: Session, box_id: str) -> dict[str, int]:
    base = select(func.count()).select_from(MailMessage).where(MailMessage.mailbox_id == box_id)
    return {"total": s.exec(base).one(), "unread": s.exec(base.where(col(MailMessage.read).is_(False))).one()}


def share_url(key: str) -> str:
    return f"{get_settings().public_url.rstrip('/')}/#/shared?k={key}"


def mailbox_view(s: Session, box: Mailbox, *, private: bool) -> dict:
    view = {
        "id": box.id,
        "address": box.address,
        "local_part": box.local_part,
        "domain": box.domain,
        "provider": box.provider,
        "created_at": box.created_at,
        "last_checked_at": box.last_checked_at,
        **counts(s, box.id),
    }
    if private:  # owner only — never in the guest view
        view["note"] = box.note
        view["share_url"] = share_url(box.share_key) if box.share_key else None
    return view


def message_view(m: MailMessage, *, body: bool = False) -> dict:
    view = m.model_dump(exclude={"body", "mailbox_id"})
    if body:
        view["body"] = m.body
    return view


# ---- mailbox lifecycle ----


async def create(owner: Principal, local_part: str | None, domain: str) -> Mailbox:
    domain = _validate_domain(domain)
    local = normalize_local(local_part) if local_part else None
    limit = owner.limit("mailboxes")
    with session_scope() as s:
        owned = s.exec(select(func.count()).select_from(Mailbox).where(Mailbox.owner_id == owner.user_id)).one()
    if limit is not None and owned >= limit:
        raise AppError(402, f"Your plan keeps {limit} mailboxes — delete some or upgrade", "mailbox_limit")
    try:
        session = await get_provider().create(local)
    except ProviderError as e:
        raise provider_error(e) from e
    local = session.address.split("@")[0]
    box = Mailbox(
        id=new_id(),
        owner_id=owner.user_id,
        local_part=local,
        domain=domain,
        address=f"{local}@{domain}",
        sid=session.sid,
    )
    watch(box)
    with session_scope() as s:
        s.add(box)
        s.commit()
        s.refresh(box)
    try:
        await refresh(box.id, force=True)
    except AppError:
        pass  # created fine; the first poll can happen later
    return box


async def refresh(box_id: str, *, force: bool = False) -> int:
    """Pull new messages from the provider. → number of new messages."""
    lock = _locks.setdefault(box_id, asyncio.Lock())
    async with lock:
        with session_scope() as s:
            box = s.get(Mailbox, box_id)
            if box is None:
                return 0
            if not force and box.last_checked_at and utcnow() - box.last_checked_at < MIN_CHECK_INTERVAL:
                return 0
            sid, local, seq, owner = box.sid, box.local_part, box.last_seq, box.owner_id
            known = set(s.exec(select(MailMessage.provider_id).where(MailMessage.mailbox_id == box_id)).all())

        provider = get_provider()
        try:
            messages, sid = await provider.check(sid, local, seq)
        except ProviderError as e:
            raise provider_error(e) from e

        fresh = [m for m in messages if m.id not in known]
        for m in fresh[:FETCH_PER_ROUND]:
            # cache the body now: the provider deletes mail after ~1h, guests shouldn't hit it
            try:
                m.body = (await provider.fetch(sid, m.id)).body
            except ProviderError:
                m.body = None

        added = 0
        with session_scope() as s:
            box = s.get(Mailbox, box_id)
            if box is None:
                return 0
            for m in fresh:
                body = (m.body or "")[:BODY_LIMIT] or None
                is_verification, code = detect(m.subject, m.excerpt, body)
                s.add(
                    MailMessage(
                        id=new_id(),
                        mailbox_id=box_id,
                        provider_id=m.id,
                        sender=m.sender,
                        subject=m.subject,
                        excerpt=m.excerpt,
                        body=body,
                        received_at=m.received_at,
                        is_verification=is_verification,
                        code=code,
                    )
                )
                try:
                    s.flush()
                    added += 1
                except IntegrityError:  # another instance stored it first
                    s.rollback()
            numeric = [int(m.id) for m in messages if m.id.isdigit()]
            box.last_seq = max([box.last_seq, *numeric])
            box.sid = sid
            box.last_checked_at = utcnow()
            s.add(box)
            s.commit()
            address = box.address

    if added:
        get_bus().publish("mail.message", {"mailbox_id": box_id, "count": added}, user=owner)
        latest = fresh[0]
        notify(latest.subject or address, latest.sender, level="info", user=owner, mailbox_id=box_id)
    return added


async def delete_mailbox(box: Mailbox) -> None:
    try:
        await get_provider().forget(box.sid, f"{box.local_part}@{box.domain}")
    except ProviderError:
        pass  # forgetting upstream is best-effort; the address expires there anyway
    with session_scope() as s:
        s.exec(delete(MailMessage).where(col(MailMessage.mailbox_id) == box.id))
        row = s.get(Mailbox, box.id)
        if row:
            s.delete(row)
        s.commit()
    _locks.pop(box.id, None)


# ---- guest links ----


def rotate_share(s: Session, box: Mailbox) -> str:
    """New guest link; the old one stops working immediately."""
    plain, h = new_token()
    box.share_hash, box.share_key = h, plain
    s.add(box)
    s.commit()
    return plain


def disable_share(s: Session, box: Mailbox) -> None:
    box.share_hash = box.share_key = None
    s.add(box)
    s.commit()


def by_share_key(s: Session, key: str) -> Mailbox | None:
    if not key or len(key) > 200:
        return None
    return s.exec(select(Mailbox).where(Mailbox.share_hash == hash_token(key))).first()


# ---- background poller ----


async def poll_watched(concurrency: int = 4) -> None:
    with session_scope() as s:
        ids = list(s.exec(select(Mailbox.id).where(col(Mailbox.watched_until) > utcnow())).all())
    sem = asyncio.Semaphore(concurrency)

    async def one(box_id: str) -> None:
        async with sem:
            try:
                await refresh(box_id)
            except AppError:
                pass  # provider hiccup — next round

    await asyncio.gather(*(one(i) for i in ids))


async def poller_loop() -> None:
    interval = get_settings().mail_poll_seconds
    while True:
        try:
            await poll_watched()
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001 — the loop must survive anything
            log.exception("mail poller round failed")
        await asyncio.sleep(interval)
