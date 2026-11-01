from fastapi import APIRouter, Depends, HTTPException, Response
from sqlmodel import Session

from app.core.errors import AppError
from app.db import get_session
from app.modules.accounts import service, totp, transfer
from app.modules.accounts.catalog_router import router as catalog_router
from app.modules.accounts.jobs import account_lock
from app.modules.accounts.models import Account
from app.modules.accounts.platforms import PLATFORMS, CredentialKind, PlatformError
from app.modules.accounts.schemas import (
    AccountIn,
    AccountOut,
    AccountPatch,
    ActionResultOut,
    BulkActionIn,
    BulkActionOut,
    BulkUpdateIn,
    CredentialIn,
    ExportIn,
    Ids,
    ImportIn,
    ImportIssue,
    ImportPreview,
    ImportResult,
    PlatformOut,
)
from app.modules.auth.principal import Principal, get_principal, require_permission
from app.modules.tasks.models import task_view
from app.modules.tasks.runner import runner

router = APIRouter(prefix="/accounts", tags=["accounts"])
router.include_router(catalog_router)

MAX_PREVIEW_ERRORS = 50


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


@router.post("/export")
def export_accounts(
    body: ExportIn, p: Principal = Depends(require_permission("accounts.read")), s: Session = Depends(get_session)
) -> Response:
    # a separate permission: seeing the list doesn't mean taking every secret out in one file
    if body.include_secrets and not p.can("accounts.export_secrets"):
        raise HTTPException(403, "You may not export secrets")
    rows = service.export_rows(s, body.ids, body.platform, body.include_secrets, p.user_id)
    content, media_type = {
        "json": lambda: (transfer.dump_json(rows), "application/json"),
        "csv": lambda: (transfer.dump_csv(rows, body.include_secrets), "text/csv; charset=utf-8"),
        "lines": lambda: (transfer.dump_lines(rows, body.include_secrets), "text/plain; charset=utf-8"),
    }[body.format]()
    return Response(content, media_type=media_type, headers={"Cache-Control": "no-store"})


@router.post("/import/preview", dependencies=WRITE)
def preview_import(
    body: ImportIn, p: Principal = Depends(get_principal), s: Session = Depends(get_session)
) -> ImportPreview:
    plan = service.plan_import(s, body)
    return ImportPreview(
        total=plan.total,
        new=len(plan.new),
        duplicates=len(plan.duplicates),
        invalid=len(plan.errors),
        errors=[ImportIssue(line=line, message=m) for line, m in plan.errors[:MAX_PREVIEW_ERRORS]],
        ignored_columns=plan.ignored_columns,
        limit=p.limit("bulk_actions"),
    )


@router.post("/import", dependencies=WRITE)
def import_accounts(
    body: ImportIn, p: Principal = Depends(get_principal), s: Session = Depends(get_session)
) -> ImportResult:
    plan = service.plan_import(s, body)
    writes = len(plan.new) + (len(plan.duplicates) if body.on_duplicate == "update" else 0)
    # bulk size is a plan limit (see app/core/plans.py)
    limit = p.limit("bulk_actions")
    if limit is not None and writes > limit:
        raise HTTPException(402, f"Your plan allows importing {limit} accounts at once — upgrade for more")
    created, updated = service.run_import(s, plan, body.on_duplicate, p.user_id)
    return ImportResult(
        created=created, updated=updated, skipped=len(plan.duplicates) - updated, invalid=len(plan.errors)
    )


@router.post("/bulk-update", dependencies=WRITE)
def bulk_update(
    body: BulkUpdateIn, p: Principal = Depends(get_principal), s: Session = Depends(get_session)
) -> dict[str, int]:
    # bulk size is a plan limit (see app/core/plans.py)
    limit = p.limit("bulk_actions")
    if limit is not None and len(body.ids) > limit:
        raise HTTPException(402, f"Your plan allows updating {limit} accounts at once — upgrade for more")
    return {"updated": service.bulk_update(s, body)}


@router.patch("/{account_id}", dependencies=WRITE)
def patch_account(body: AccountPatch, a: Account = Depends(_get), s: Session = Depends(get_session)) -> AccountOut:
    return _out(s, service.patch_account(s, a, body))


@router.get("/{account_id}/totp")
def get_totp(
    a: Account = Depends(_get),
    p: Principal = Depends(require_permission("accounts.reveal_password")),
    s: Session = Depends(get_session),
) -> dict[str, str | int]:
    current = service.totp_code(s, a, p.user_id)
    if current is None:
        raise HTTPException(404, "This account has no 2FA secret")
    return {"code": current[0], "remaining": current[1]}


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
    value = body.value
    if kind == "totp_secret":
        try:
            value = totp.normalize(value)
        except ValueError as e:
            raise HTTPException(422, str(e)) from None
    service.set_credential(s, a, kind, value)
    return _out(s, a)


@router.delete("/{account_id}/credentials/{kind}", dependencies=WRITE)
def delete_credential(
    kind: CredentialKind, a: Account = Depends(_get), s: Session = Depends(get_session)
) -> AccountOut:
    if not service.delete_credential(s, a, kind):
        raise HTTPException(404, "Credential not found")
    return _out(s, a)


@router.post("/actions/{action_id}", dependencies=WRITE)
def start_bulk_action(
    action_id: str, body: BulkActionIn, p: Principal = Depends(get_principal), s: Session = Depends(get_session)
) -> BulkActionOut:
    # bulk size is a plan limit (see app/core/plans.py)
    limit = p.limit("bulk_actions")
    if limit is not None and len(body.ids) > limit:
        raise HTTPException(402, f"Your plan allows acting on {limit} accounts at once — upgrade for more")
    if not runner.started:
        raise HTTPException(409, "The tasks module is disabled")
    tasks, skipped = service.start_bulk_action(s, body.ids, action_id, body.language, p.user_id)
    if not tasks:
        raise HTTPException(404, "None of these accounts has such an action")
    return BulkActionOut(tasks=[task_view(t) for t in tasks], skipped=skipped)


@router.post("/{account_id}/actions/{action_id}", dependencies=WRITE)
async def run_action(action_id: str, a: Account = Depends(_get), s: Session = Depends(get_session)) -> ActionResultOut:
    plugin = PLATFORMS.get(a.platform)
    if plugin is None or action_id not in {x.id for x in plugin.actions}:
        raise HTTPException(404, "This platform has no such action")
    lock = account_lock(a.id)
    if not runner.try_hold(lock):
        raise AppError(409, "A task is working on this account", "account_busy")
    try:
        result = await service.run_action(s, a, action_id)
    except PlatformError as e:
        raise AppError(502, str(e), "platform_action_failed") from e
    finally:
        runner.release(lock)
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
