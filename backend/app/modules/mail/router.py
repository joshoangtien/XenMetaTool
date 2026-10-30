from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlmodel import Session, col, or_, select

from app.db import get_session, session_scope, utcnow
from app.modules.auth.principal import Principal, require_permission
from app.modules.mail import service
from app.modules.mail.models import Mailbox, MailMessage
from app.modules.mail.providers import get_provider
from app.services import ratelimit

router = APIRouter(prefix="/mail", tags=["mail"], dependencies=[Depends(require_permission("mail.use"))])
public = APIRouter(prefix="/mail/shared", tags=["mail"])

Filter = Query("all", pattern="^(all|unread|starred|verification)$")
REFRESH_PER_MINUTE = 30  # explicit refreshes hit the provider; keep them bounded


class CreateIn(BaseModel):
    local_part: str | None = Field(default=None, max_length=63)
    domain: str = Field(max_length=64)


class UpdateIn(BaseModel):
    note: str | None = Field(default=None, max_length=500)
    domain: str | None = Field(default=None, max_length=64)


class MessageIn(BaseModel):
    read: bool | None = None
    starred: bool | None = None


def _list_messages(s: Session, box_id: str, filter: str, q: str, limit: int) -> list[dict]:
    stmt = select(MailMessage).where(MailMessage.mailbox_id == box_id)
    if filter == "unread":
        stmt = stmt.where(col(MailMessage.read).is_(False))
    elif filter == "starred":
        stmt = stmt.where(col(MailMessage.starred).is_(True))
    elif filter == "verification":
        stmt = stmt.where(col(MailMessage.is_verification).is_(True))
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(col(MailMessage.subject).ilike(like), col(MailMessage.sender).ilike(like)))
    rows = s.exec(stmt.order_by(col(MailMessage.received_at).desc()).limit(limit)).all()
    return [service.message_view(m) for m in rows]


def _message(s: Session, box_id: str, message_id: str) -> MailMessage:
    m = s.get(MailMessage, message_id)
    if m is None or m.mailbox_id != box_id:
        raise HTTPException(404, "Message not found")
    return m


# ---- owner ----


def _box(
    box_id: str, p: Principal = Depends(require_permission("mail.use")), s: Session = Depends(get_session)
) -> Mailbox:
    box = s.get(Mailbox, box_id)
    if box is None or box.owner_id != p.user_id:  # someone else's mailbox looks exactly like a missing one
        raise HTTPException(404, "Mailbox not found")
    return box


@router.get("/domains")
def domains() -> list[str]:
    return get_provider().domains


@router.get("/boxes")
def my_boxes(p: Principal = Depends(require_permission("mail.use")), s: Session = Depends(get_session)) -> list[dict]:
    rows = s.exec(
        select(Mailbox).where(Mailbox.owner_id == p.user_id).order_by(col(Mailbox.last_opened_at).desc()).limit(500)
    ).all()
    return [service.mailbox_view(s, b, private=True) for b in rows]


@router.post("/boxes", status_code=201)
async def create_box(body: CreateIn, p: Principal = Depends(require_permission("mail.use"))) -> dict:
    ratelimit.enforce(f"mail-create:{p.user_id}", 30, 3600)  # each one opens an upstream session
    box = await service.create(p, body.local_part, body.domain)
    with session_scope() as s:
        return service.mailbox_view(s, s.get(Mailbox, box.id) or box, private=True)


@router.get("/boxes/{box_id}")
def get_box(box: Mailbox = Depends(_box), s: Session = Depends(get_session)) -> dict:
    box.last_opened_at = utcnow()
    service.watch(box)
    s.add(box)
    s.commit()
    return service.mailbox_view(s, box, private=True)


@router.patch("/boxes/{box_id}")
def update_box(body: UpdateIn, box: Mailbox = Depends(_box), s: Session = Depends(get_session)) -> dict:
    if body.note is not None:
        box.note = body.note.strip()
    if body.domain is not None:
        # every provider domain delivers to the same inbox — only the displayed address changes
        box.domain = service._validate_domain(body.domain)
        box.address = f"{box.local_part}@{box.domain}"
    s.add(box)
    s.commit()
    return service.mailbox_view(s, box, private=True)


@router.delete("/boxes/{box_id}", status_code=204)
async def delete_box(box: Mailbox = Depends(_box)) -> None:
    await service.delete_mailbox(box)


@router.post("/boxes/{box_id}/refresh")
async def refresh_box(box: Mailbox = Depends(_box)) -> dict:
    ratelimit.enforce(f"mail-refresh:{box.owner_id}", REFRESH_PER_MINUTE, 60)
    added = await service.refresh(box.id, force=True)
    with session_scope() as s:
        row = s.get(Mailbox, box.id) or box
        service.watch(row)
        s.add(row)
        s.commit()
        return {"added": added, **service.mailbox_view(s, row, private=True)}


@router.get("/boxes/{box_id}/messages")
def messages(
    box: Mailbox = Depends(_box),
    filter: str = Filter,
    q: str = Query("", max_length=100),
    limit: int = Query(200, ge=1, le=500),
    s: Session = Depends(get_session),
) -> list[dict]:
    return _list_messages(s, box.id, filter, q, limit)


@router.get("/boxes/{box_id}/messages/{message_id}")
def message(message_id: str, box: Mailbox = Depends(_box), s: Session = Depends(get_session)) -> dict:
    m = _message(s, box.id, message_id)
    if not m.read:
        m.read = True
        s.add(m)
        s.commit()
        s.refresh(m)  # commit expires the instance; model_dump would see an empty object
    return service.message_view(m, body=True)


@router.patch("/boxes/{box_id}/messages/{message_id}")
def update_message(
    message_id: str, body: MessageIn, box: Mailbox = Depends(_box), s: Session = Depends(get_session)
) -> dict:
    m = _message(s, box.id, message_id)
    if body.read is not None:
        m.read = body.read
    if body.starred is not None:
        m.starred = body.starred
    s.add(m)
    s.commit()
    s.refresh(m)
    return service.message_view(m)


@router.post("/boxes/{box_id}/share")
def rotate_share(box: Mailbox = Depends(_box), s: Session = Depends(get_session)) -> dict:
    return {"share_url": service.share_url(service.rotate_share(s, box))}


@router.delete("/boxes/{box_id}/share", status_code=204)
def disable_share(box: Mailbox = Depends(_box), s: Session = Depends(get_session)) -> None:
    service.disable_share(s, box)


# ---- guest (read-only, by share key) ----
# The key travels in a header, not the URL, so it doesn't end up in proxy/access logs.


def _shared(request: Request, x_share_key: str = Header(default=""), s: Session = Depends(get_session)) -> Mailbox:
    ratelimit.enforce(f"mail-shared:{ratelimit.client_ip(request)}", 600, 600)
    box = service.by_share_key(s, x_share_key)
    if box is None:
        raise HTTPException(404, "This link is invalid or was disabled")
    return box


@public.get("")
def shared_box(box: Mailbox = Depends(_shared), s: Session = Depends(get_session)) -> dict:
    service.watch(box)
    s.add(box)
    s.commit()
    return service.mailbox_view(s, box, private=False)


@public.post("/refresh")
async def shared_refresh(request: Request, box: Mailbox = Depends(_shared)) -> dict:
    # per guest and per mailbox throttling, so a shared link can't be used to hammer the provider
    ratelimit.enforce(f"mail-shared-refresh:{ratelimit.client_ip(request)}", REFRESH_PER_MINUTE, 60)
    ratelimit.enforce(f"mail-shared-refresh-box:{box.id}", REFRESH_PER_MINUTE * 2, 60)
    added = await service.refresh(box.id, force=True)
    with session_scope() as s:
        return {"added": added, **service.mailbox_view(s, s.get(Mailbox, box.id) or box, private=False)}


@public.get("/messages")
def shared_messages(
    box: Mailbox = Depends(_shared),
    filter: str = Filter,
    q: str = Query("", max_length=100),
    s: Session = Depends(get_session),
) -> list[dict]:
    return _list_messages(s, box.id, filter, q, 200)


@public.get("/messages/{message_id}")
def shared_message(message_id: str, box: Mailbox = Depends(_shared), s: Session = Depends(get_session)) -> dict:
    return service.message_view(_message(s, box.id, message_id), body=True)  # guests never change read state
