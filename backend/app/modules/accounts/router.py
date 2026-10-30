from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session

from app.db import get_session
from app.modules.accounts import service
from app.modules.accounts.models import Account
from app.modules.accounts.schemas import AccountIn, AccountOut, Ids, Platform

router = APIRouter(prefix="/accounts", tags=["accounts"])


def _get(account_id: str, s: Session = Depends(get_session)) -> Account:
    a = s.get(Account, account_id)
    if a is None:
        raise HTTPException(404, "Account not found")
    return a


@router.get("")
def list_accounts(platform: Platform | None = None, s: Session = Depends(get_session)) -> list[AccountOut]:
    return [AccountOut.of(a) for a in service.list_accounts(s, platform)]


@router.get("/counts")
def counts(s: Session = Depends(get_session)) -> dict[str, int]:
    return service.counts(s)


@router.post("")
def create_account(body: AccountIn, s: Session = Depends(get_session)) -> AccountOut:
    return AccountOut.of(service.create(s, body))


@router.get("/{account_id}/password")
def get_password(a: Account = Depends(_get)) -> dict[str, str]:
    password = service.reveal_password(a)
    if password is None:
        raise HTTPException(404, "Account uses OAuth")
    return {"password": password}


@router.post("/{account_id}/sync")
def sync_account(a: Account = Depends(_get), s: Session = Depends(get_session)) -> AccountOut:
    return AccountOut.of(service.sync(s, a))


@router.post("/{account_id}/logout")
def logout_account(a: Account = Depends(_get), s: Session = Depends(get_session)) -> AccountOut:
    return AccountOut.of(service.logout(s, a))


@router.delete("/{account_id}")
def delete_account(account_id: str, s: Session = Depends(get_session)) -> dict[str, bool]:
    if not service.delete_many(s, [account_id]):
        raise HTTPException(404, "Account not found")
    return {"ok": True}


@router.post("/delete")
def delete_many(body: Ids, s: Session = Depends(get_session)) -> dict[str, int]:
    return {"deleted": service.delete_many(s, body.ids)}
