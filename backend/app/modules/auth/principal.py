"""Who is calling: resolve a bearer token to a `Principal` and gate routes by permission / plan feature.

@router.delete("/{id}", dependencies=[Depends(require_permission("accounts.delete"))])
def delete(..., me: Principal = Depends(get_principal)): ...
"""

import hmac
from dataclasses import asdict, dataclass, field
from datetime import datetime

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlmodel import Session, col, select

from app.core import permissions as perms
from app.core.config import Settings, get_settings
from app.core.plans import FREE, get_plan
from app.db import session_scope, utcnow
from app.modules.auth.models import AuthSession, Role, RolePermission, User, UserRole
from app.modules.auth.tokens import hash_token
from app.services.cache import get_cache

CACHE_TTL = 30  # seconds a resolved principal is reused; explicit invalidation covers revocation
SERVICE_ID = "service"
_bearer = HTTPBearer(auto_error=False)


@dataclass
class Principal:
    user_id: str
    email: str
    name: str
    grants: list[str]
    plan: str
    session_id: str | None = None
    access_expires: float = 0  # unix ts
    is_service: bool = False
    roles: list[str] = field(default_factory=list)

    def can(self, permission: str) -> bool:
        return perms.grants(self.grants, permission)

    def has_feature(self, feature: str) -> bool:
        return feature in get_plan(self.plan).features

    def limit(self, name: str) -> int | None:
        return get_plan(self.plan).limits.get(name)


def effective_plan(user: User, now: datetime | None = None) -> str:
    if user.plan_expires_at and user.plan_expires_at <= (now or utcnow()):
        return FREE
    return user.plan


def user_grants(s: Session, user_id: str) -> tuple[list[str], list[str]]:
    """→ (role names, permission grants) for a user."""
    rows = s.exec(
        select(Role.name, RolePermission.permission)
        .join(UserRole, col(UserRole.role_id) == col(Role.id))
        .join(RolePermission, col(RolePermission.role_id) == col(Role.id), isouter=True)
        .where(UserRole.user_id == user_id)
    ).all()
    roles = sorted({r for r, _ in rows})
    grants = sorted({p for _, p in rows if p})
    return roles, grants


def _cache_key(access_hash: str) -> str:
    return f"auth:principal:{access_hash}"


def invalidate_access(*access_hashes: str) -> None:
    get_cache().delete(*(_cache_key(h) for h in access_hashes))


def invalidate_user(s: Session, user_id: str) -> None:
    """Call after changing a user's roles, plan, status or sessions."""
    hashes = s.exec(select(AuthSession.access_hash).where(AuthSession.user_id == user_id)).all()
    invalidate_access(*hashes)


def resolve_access_token(token: str) -> Principal | None:
    h = hash_token(token)
    cached = get_cache().get(_cache_key(h))
    now = utcnow()
    if cached and cached["access_expires"] > now.timestamp():
        return Principal(**cached)

    with session_scope() as s:
        sess = s.exec(select(AuthSession).where(AuthSession.access_hash == h)).first()
        if not sess or sess.revoked_at or sess.access_expires_at <= now or sess.refresh_expires_at <= now:
            return None
        user = s.get(User, sess.user_id)
        if not user or not user.is_active:
            return None
        roles, grants = user_grants(s, user.id)
        p = Principal(
            user_id=user.id,
            email=user.email,
            name=user.name,
            grants=grants,
            plan=effective_plan(user, now),
            session_id=sess.id,
            access_expires=sess.access_expires_at.timestamp(),
            roles=roles,
        )
        # throttle last_used writes to once a minute
        if (now - sess.last_used_at).total_seconds() > 60:
            sess.last_used_at = now
            s.add(sess)
            s.commit()
    ttl = min(CACHE_TTL, p.access_expires - now.timestamp())
    if ttl > 0:
        get_cache().set(_cache_key(h), asdict(p), ttl)
    return p


def _service_principal() -> Principal:
    return Principal(user_id=SERVICE_ID, email="", name="service", grants=["*"], plan="business", is_service=True)


def principal_from_token(token: str, settings: Settings) -> Principal | None:
    service = settings.api_token.get_secret_value()
    if service and hmac.compare_digest(token.encode(), service.encode()):
        return _service_principal()
    return resolve_access_token(token) if token else None


def get_principal(
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
    settings: Settings = Depends(get_settings),
) -> Principal:
    p = principal_from_token(creds.credentials if creds else "", settings)
    if p is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated", headers={"WWW-Authenticate": "Bearer"})
    return p


def require_permission(*required: str):
    """Dependency factory: all listed permissions are needed."""

    def check(p: Principal = Depends(get_principal)) -> Principal:
        missing = [r for r in required if not p.can(r)]
        if missing:
            raise HTTPException(status.HTTP_403_FORBIDDEN, f"Missing permission: {', '.join(missing)}")
        return p

    check.required_permissions = required  # type: ignore[attr-defined]  # đọc bởi test rà quyền (tests/test_permissions_audit.py)
    return check


def require_feature(feature: str):
    """Dependency factory: the caller's plan must include `feature` (402 → UI suggests an upgrade)."""

    def check(p: Principal = Depends(get_principal)) -> Principal:
        if not p.has_feature(feature):
            raise HTTPException(status.HTTP_402_PAYMENT_REQUIRED, f"Your plan does not include '{feature}'")
        return p

    return check
