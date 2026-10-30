from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session

from app.db import get_session
from app.modules.accounts import service
from app.modules.accounts.models import Account
from app.modules.accounts.schemas import AccountIn, AccountOut, Ids, Platform
from app.modules.auth.principal import Principal, require_permission

router = APIRouter(prefix="/accounts", tags=["accounts"])


def _get(account_id: str, s: Session = Depends(get_session)) -> Account:
    a = s.get(Account, account_id)
    if a is None:
        raise HTTPException(404, "Account not found")
    return a


READ = [Depends(require_permission("accounts.read"))]
WRITE = [Depends(require_permission("accounts.write"))]
DELETE = [Depends(require_permission("accounts.delete"))]


@router.get("", dependencies=READ)
def list_accounts(platform: Platform | None = None, s: Session = Depends(get_session)) -> list[AccountOut]:
    return [AccountOut.of(a) for a in service.list_accounts(s, platform)]


@router.get("/counts", dependencies=READ)
def counts(s: Session = Depends(get_session)) -> dict[str, int]:
    return service.counts(s)


@router.post("", dependencies=WRITE)
def create_account(body: AccountIn, s: Session = Depends(get_session)) -> AccountOut:
    return AccountOut.of(service.create(s, body))


@router.get("/{account_id}/password")
def get_password(
    a: Account = Depends(_get), p: Principal = Depends(require_permission("accounts.reveal_password"))
) -> dict[str, str]:
    password = service.reveal_password(a, p.user_id)
    if password is None:
        raise HTTPException(404, "Account uses OAuth")
    return {"password": password}


@router.post("/{account_id}/sync", dependencies=WRITE)
def sync_account(a: Account = Depends(_get), s: Session = Depends(get_session)) -> AccountOut:
    return AccountOut.of(service.sync(s, a))


@router.post("/{account_id}/logout", dependencies=WRITE)
def logout_account(a: Account = Depends(_get), s: Session = Depends(get_session)) -> AccountOut:
    return AccountOut.of(service.logout(s, a))


@router.delete("/{account_id}", dependencies=DELETE)
def delete_account(account_id: str, s: Session = Depends(get_session)) -> dict[str, bool]:
    if not service.delete_many(s, [account_id]):
        raise HTTPException(404, "Account not found")
    return {"ok": True}


@router.post("/delete")
def delete_many(
    body: Ids, p: Principal = Depends(require_permission("accounts.delete")), s: Session = Depends(get_session)
) -> dict[str, int]:
    # bulk size is a plan limit (see app/core/plans.py)
    limit = p.limit("bulk_actions")
    if limit is not None and len(body.ids) > limit:
        raise HTTPException(402, f"Your plan allows deleting {limit} accounts at once — upgrade for more")
    return {"deleted": service.delete_many(s, body.ids)}
