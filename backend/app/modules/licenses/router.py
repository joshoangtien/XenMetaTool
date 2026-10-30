from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlmodel import Session

from app.core.plans import PLANS
from app.db import get_session
from app.modules.auth.models import User
from app.modules.auth.principal import Principal, get_principal, require_permission
from app.modules.licenses import service
from app.modules.licenses.models import LicenseKey
from app.services import ratelimit

router = APIRouter(prefix="/licenses", tags=["licenses"])


class RedeemIn(BaseModel):
    key: str = Field(min_length=10, max_length=64)


class GenerateIn(BaseModel):
    plan: str
    duration_days: int | None = Field(default=30, ge=1, le=3650)  # null = lifetime
    max_uses: int = Field(default=1, ge=1, le=10_000)
    count: int = Field(default=1, ge=1, le=service.MAX_BATCH)
    expires_at: datetime | None = None
    note: str = Field(default="", max_length=255)


@router.get("/plans")
def plans(_: Principal = Depends(get_principal)) -> list[dict]:
    return [{"id": p.id, "rank": p.rank, "features": sorted(p.features), "limits": p.limits} for p in PLANS.values()]


@router.post("/redeem")
def redeem(body: RedeemIn, p: Principal = Depends(get_principal), s: Session = Depends(get_session)) -> dict:
    # every wrong guess costs the account a slot; keys have 100 bits anyway
    ratelimit.enforce(f"redeem:{p.user_id}", 10, 3600)
    user = s.get(User, p.user_id)
    if user is None:
        raise HTTPException(400, "Not available for the service token")
    red = service.redeem(s, user, body.key)
    return {"plan": red.plan, "previous_plan": red.previous_plan, "plan_expires_at": red.plan_expires_at}


@router.get("", dependencies=[Depends(require_permission("licenses.read"))])
def list_keys(
    status: str = Query("", pattern="^(|active|used|revoked)$"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    s: Session = Depends(get_session),
) -> dict:
    rows, total = service.list_keys(s, status, limit, offset)
    return {"items": [service.key_view(k) for k in rows], "total": total}


@router.post("", status_code=201)
def generate(
    body: GenerateIn, p: Principal = Depends(require_permission("licenses.write")), s: Session = Depends(get_session)
) -> dict:
    out = service.generate(
        s,
        plan=body.plan,
        duration_days=body.duration_days,
        max_uses=body.max_uses,
        count=body.count,
        expires_at=body.expires_at,
        note=body.note,
        created_by=None if p.is_service else p.user_id,
    )
    # the only time plaintext keys leave the server
    return {"keys": [k for k, _ in out], "items": [service.key_view(r) for _, r in out]}


@router.post("/{key_id}/revoke", dependencies=[Depends(require_permission("licenses.write"))])
def revoke(key_id: str, s: Session = Depends(get_session)) -> dict:
    key = s.get(LicenseKey, key_id)
    if key is None:
        raise HTTPException(404, "Key not found")
    service.revoke(s, key)
    return service.key_view(key)
