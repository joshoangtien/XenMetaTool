import uuid
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlmodel import Session, func, select

from app.db import PLATFORMS, Account, get_session, utcnow

router = APIRouter(prefix="/api/accounts")

Platform = Literal["chatgpt", "cursor", "grok", "kiro", "gemini", "deepseek"]


class AccountOut(BaseModel):
    """Public view of an account — the password itself is never listed, only whether one exists."""

    id: str
    platform: str
    email: str
    has_password: bool
    plan: str
    state: str
    usage: int
    lifecycle: str
    used_since: datetime
    synced_at: datetime | None

    @classmethod
    def of(cls, a: Account) -> "AccountOut":
        return cls(**a.model_dump(exclude={"password"}), has_password=a.password is not None)


class AccountIn(BaseModel):
    platform: Platform
    email: str
    password: str | None = None
    plan: Literal["free", "premium", "api_key"] = "free"


class Ids(BaseModel):
    ids: list[str]


def _get(s: Session, account_id: str) -> Account:
    a = s.get(Account, account_id)
    if a is None:
        raise HTTPException(404, "Account not found")
    return a


@router.get("")
def list_accounts(platform: Platform | None = None, s: Session = Depends(get_session)) -> list[AccountOut]:
    q = select(Account).order_by(Account.used_since.desc())
    if platform:
        q = q.where(Account.platform == platform)
    return [AccountOut.of(a) for a in s.exec(q).all()]


@router.get("/counts")
def counts(s: Session = Depends(get_session)) -> dict[str, int]:
    rows = dict(s.exec(select(Account.platform, func.count()).group_by(Account.platform)).all())
    return {"all": sum(rows.values()), **{p: rows.get(p, 0) for p in PLATFORMS}}


@router.post("")
def create_account(body: AccountIn, s: Session = Depends(get_session)) -> AccountOut:
    a = Account(id=uuid.uuid4().hex[:12], **body.model_dump())
    s.add(a)
    s.commit()
    s.refresh(a)
    return AccountOut.of(a)


@router.get("/{account_id}/password")
def get_password(account_id: str, s: Session = Depends(get_session)) -> dict[str, str]:
    a = _get(s, account_id)
    if a.password is None:
        raise HTTPException(404, "Account uses OAuth")
    return {"password": a.password}


@router.post("/{account_id}/sync")
def sync_account(account_id: str, s: Session = Depends(get_session)) -> AccountOut:
    # Placeholder: a real sync would query the platform for quota/plan. For now just stamp the time.
    a = _get(s, account_id)
    a.synced_at = utcnow()
    s.add(a)
    s.commit()
    s.refresh(a)
    return AccountOut.of(a)


@router.post("/{account_id}/logout")
def logout_account(account_id: str, s: Session = Depends(get_session)) -> AccountOut:
    # Placeholder: drop the local session; the account is marked locked until used again.
    a = _get(s, account_id)
    a.state = "locked"
    s.add(a)
    s.commit()
    s.refresh(a)
    return AccountOut.of(a)


@router.delete("/{account_id}")
def delete_account(account_id: str, s: Session = Depends(get_session)) -> dict[str, bool]:
    s.delete(_get(s, account_id))
    s.commit()
    return {"ok": True}


@router.post("/delete")
def delete_many(body: Ids, s: Session = Depends(get_session)) -> dict[str, int]:
    rows = s.exec(select(Account).where(Account.id.in_(body.ids))).all()
    for a in rows:
        s.delete(a)
    s.commit()
    return {"deleted": len(rows)}
