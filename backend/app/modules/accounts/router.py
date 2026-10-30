from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session

from app.core.errors import AppError
from app.db import get_session
from app.modules.accounts import service
from app.modules.accounts.models import Account
from app.modules.accounts.platforms import PLATFORMS, CredentialKind, PlatformError
from app.modules.accounts.schemas import AccountIn, AccountOut, ActionResultOut, CredentialIn, Ids, PlatformOut
from app.modules.auth.principal import Principal, require_permission

router = APIRouter(prefix="/accounts", tags=["accounts"])


def _get(account_id: str, s: Session = Depends(get_session)) -> Account:
    a = s.get(Account, account_id)
    if a is None:
        raise HTTPException(404, "Account not found")
    return a


def _out(s: Session, a: Account) -> AccountOut:
    return AccountOut.of(a, service.credential_kinds(s, [a.id]).get(a.id, []))


READ = [Depends(require_permission("accounts.read"))]
WRITE = [Depends(require_permission("accounts.write"))]
DELETE = [Depends(require_permission("accounts.delete"))]


@router.get("", dependencies=READ)
def list_accounts(platform: str | None = None, s: Session = Depends(get_session)) -> list[AccountOut]:
    kinds = service.credential_kinds(s)
    return [AccountOut.of(a, kinds.get(a.id, [])) for a in service.list_accounts(s, platform)]


@router.get("/platforms", dependencies=READ)
def list_platforms() -> list[PlatformOut]:
    return [PlatformOut.of(p) for p in PLATFORMS.values()]


@router.get("/counts", dependencies=READ)
def counts(s: Session = Depends(get_session)) -> dict[str, int]:
    return service.counts(s)


@router.post("", dependencies=WRITE)
def create_account(body: AccountIn, s: Session = Depends(get_session)) -> AccountOut:
    return _out(s, service.create(s, body))


@router.get("/{account_id}/credentials/{kind}")
def get_credential(
    kind: CredentialKind,
    a: Account = Depends(_get),
    p: Principal = Depends(require_permission("accounts.reveal_password")),
    s: Session = Depends(get_session),
) -> dict[str, str]:
    value = service.reveal_credential(s, a, kind, p.user_id)
    if value is None:
        raise HTTPException(404, "Credential not found")
    return {"value": value}


@router.put("/{account_id}/credentials/{kind}", dependencies=WRITE)
def put_credential(
    kind: CredentialKind, body: CredentialIn, a: Account = Depends(_get), s: Session = Depends(get_session)
) -> AccountOut:
    plugin = PLATFORMS.get(a.platform)
    if plugin is None or kind not in plugin.credentials:
        raise HTTPException(422, f"This platform does not use {kind}")
    service.set_credential(s, a, kind, body.value)
    return _out(s, a)


@router.delete("/{account_id}/credentials/{kind}", dependencies=WRITE)
def delete_credential(
    kind: CredentialKind, a: Account = Depends(_get), s: Session = Depends(get_session)
) -> AccountOut:
    if not service.delete_credential(s, a, kind):
        raise HTTPException(404, "Credential not found")
    return _out(s, a)


@router.post("/{account_id}/actions/{action_id}", dependencies=WRITE)
async def run_action(action_id: str, a: Account = Depends(_get), s: Session = Depends(get_session)) -> ActionResultOut:
    plugin = PLATFORMS.get(a.platform)
    if plugin is None or action_id not in {x.id for x in plugin.actions}:
        raise HTTPException(404, "This platform has no such action")
    try:
        result = await service.run_action(s, a, action_id)
    except PlatformError as e:
        raise AppError(502, str(e), "platform_action_failed") from e
    return ActionResultOut(account=_out(s, a), message=result.message)


@router.post("/{account_id}/logout", dependencies=WRITE)
def logout_account(a: Account = Depends(_get), s: Session = Depends(get_session)) -> AccountOut:
    return _out(s, service.logout(s, a))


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
