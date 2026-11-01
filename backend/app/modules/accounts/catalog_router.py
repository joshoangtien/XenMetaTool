from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session

from app.db import get_session, new_id
from app.modules.accounts import catalog, service
from app.modules.accounts.models import AccountCategory, AccountType, PlatformDef
from app.modules.accounts.schemas import CatalogOut, CategoryIn, PlatformDefIn, TypeIn
from app.modules.auth.principal import require_permission

router = APIRouter(prefix="/catalog", tags=["accounts"])

READ = [Depends(require_permission("accounts.read"))]
MANAGE = [Depends(require_permission("accounts.catalog"))]


def _found(row):
    if row is None or row is False:
        raise HTTPException(404, "Not found")
    return row


@router.get("", dependencies=READ)
def read_catalog(s: Session = Depends(get_session)) -> CatalogOut:
    return CatalogOut(types=catalog.list_types(s), categories=catalog.list_categories(s))


# Platforms are read through GET /accounts/platforms, which includes each plugin's actions.
@router.post("/platforms", dependencies=MANAGE)
def create_platform(body: PlatformDefIn, s: Session = Depends(get_session)) -> PlatformDef:
    row = catalog.create_platform(s, body)
    service.counts_changed()
    return row


@router.put("/platforms/{key}", dependencies=MANAGE)
def update_platform(key: str, body: PlatformDefIn, s: Session = Depends(get_session)) -> PlatformDef:
    return _found(catalog.update_platform(s, key, body))


@router.delete("/platforms/{key}", dependencies=MANAGE)
def delete_platform(key: str, s: Session = Depends(get_session)) -> dict[str, bool]:
    _found(catalog.delete_platform(s, key))
    service.counts_changed()
    return {"ok": True}


@router.post("/types", dependencies=MANAGE)
def create_type(body: TypeIn, s: Session = Depends(get_session)) -> AccountType:
    return catalog.create_type(s, body)


@router.put("/types/{key}", dependencies=MANAGE)
def update_type(key: str, body: TypeIn, s: Session = Depends(get_session)) -> AccountType:
    return _found(catalog.update_type(s, key, body))


@router.delete("/types/{key}", dependencies=MANAGE)
def delete_type(key: str, s: Session = Depends(get_session)) -> dict[str, bool]:
    _found(catalog.delete_type(s, key))
    return {"ok": True}


@router.post("/categories", dependencies=MANAGE)
def create_category(body: CategoryIn, s: Session = Depends(get_session)) -> AccountCategory:
    return catalog.create_category(s, new_id(), body)


@router.put("/categories/{category_id}", dependencies=MANAGE)
def update_category(category_id: str, body: CategoryIn, s: Session = Depends(get_session)) -> AccountCategory:
    return _found(catalog.update_category(s, category_id, body))


@router.delete("/categories/{category_id}", dependencies=MANAGE)
def delete_category(category_id: str, s: Session = Depends(get_session)) -> dict[str, bool]:
    _found(catalog.delete_category(s, category_id))
    service.account_list_changed()
    return {"ok": True}
