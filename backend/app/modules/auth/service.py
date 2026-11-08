"""Authentication flows: register, login, refresh (rotation + reuse detection), logout, password reset,
e-mail verification. HTTP-agnostic so the CLI and tests use the same code."""

import logging
from dataclasses import dataclass
from datetime import timedelta

from sqlmodel import Session, col, delete, func, select, update

from app.core import permissions as perms
from app.core.config import get_settings
from app.core.errors import AppError
from app.core.plans import get_plan
from app.db import new_id, utcnow
from app.modules.auth import passwords
from app.modules.auth.models import AuthSession, AuthToken, Role, RolePermission, User, UserRole
from app.modules.auth.principal import effective_plan, invalidate_access, invalidate_user, user_grants
from app.modules.auth.tokens import hash_token, new_token
from app.modules.system.models import Setting
from app.services.events import get_bus
from app.services.mailer import send_safely

log = logging.getLogger(__name__)

ADMIN, USER, VIEWER = "admin", "user", "viewer"
SYSTEM_ROLES: dict[str, tuple[str, list[str]]] = {
    ADMIN: ("Full access", ["*"]),
    USER: (
        "Day-to-day operator",
        [
            "accounts.read",
            "accounts.write",
            "tasks.read",
            "tasks.run",
            "tasks.stop",
            "settings.read",
            "mail.use",
            "workflows.read",
            "workflows.write",
            "workflows.run",
        ],
    ),
    VIEWER: ("Read-only", ["accounts.read", "tasks.read", "settings.read", "workflows.read"]),
}
RESET_TTL = timedelta(minutes=30)
VERIFY_TTL = timedelta(days=2)
# a refresh token replayed within this window is a race between tabs, not theft
REFRESH_GRACE = timedelta(seconds=30)


class AuthError(AppError):
    pass


@dataclass
class IssuedSession:
    session: AuthSession
    access_token: str
    refresh_token: str | None  # None when only the access token was re-issued (grace window)


def normalize_email(email: str) -> str:
    return email.strip().lower()


# ---- roles bootstrap ----


def seed_roles(s: Session) -> None:
    """Create the system roles if missing. Existing roles are left alone (they're editable), except admin = *."""
    for name, (description, grants) in SYSTEM_ROLES.items():
        role = s.exec(select(Role).where(Role.name == name)).first()
        if role is None:
            role = Role(id=new_id(), name=name, description=description, is_system=True)
            s.add(role)
            s.flush()
            for g in grants:
                s.add(RolePermission(role_id=role.id, permission=g))
        elif name == ADMIN:
            current = set(s.exec(select(RolePermission.permission).where(RolePermission.role_id == role.id)).all())
            if current != {"*"}:
                s.exec(delete(RolePermission).where(col(RolePermission.role_id) == role.id))
                s.add(RolePermission(role_id=role.id, permission="*"))
    s.commit()


def role_by_name(s: Session, name: str) -> Role:
    role = s.exec(select(Role).where(Role.name == name)).first()
    if role is None:
        raise AuthError(500, f"Role {name!r} missing — roles not seeded")
    return role


def registration_open(s: Session) -> bool:
    row = s.get(Setting, "auth.registration")
    return (row.value if row else "open") == "open"


def user_count(s: Session) -> int:
    return s.exec(select(func.count()).select_from(User)).one()


# ---- profile view ----


def me_payload(s: Session, user: User) -> dict:
    roles, grants = user_grants(s, user.id)
    plan = get_plan(effective_plan(user))
    return {
        "id": user.id,
        "email": user.email,
        "name": user.name,
        "email_verified": user.email_verified_at is not None,
        "roles": roles,
        # expanded, so the UI only needs `includes()`
        "permissions": sorted(p for p in perms.PERMISSIONS if perms.grants(grants, p)),
        "plan": {
            "id": plan.id,
            "expires_at": user.plan_expires_at if plan.id == user.plan else None,
            "features": sorted(plan.features),
            "limits": plan.limits,
        },
        "created_at": user.created_at,
    }


# ---- register / login ----


def _check_password(password: str, email: str) -> None:
    errors = passwords.policy_errors(password, email)
    if errors:
        raise AuthError(422, "Password: " + ", ".join(errors), "weak_password")


def create_user(s: Session, email: str, password: str, name: str = "", roles: list[str] | None = None) -> User:
    email = normalize_email(email)
    _check_password(password, email)
    if s.exec(select(User).where(User.email == email)).first():
        raise AuthError(409, "This e-mail is already registered", "email_taken")
    user = User(id=new_id(), email=email, name=name.strip(), password_hash=passwords.hash_password(password))
    s.add(user)
    s.flush()
    for r in roles or [USER]:
        s.add(UserRole(user_id=user.id, role_id=role_by_name(s, r).id))
    s.commit()
    s.refresh(user)
    get_bus().publish("users.changed", {"action": "created", "id": user.id})
    return user


def register(s: Session, email: str, password: str, name: str) -> User:
    settings = get_settings()
    first = user_count(s) == 0
    if not first and not registration_open(s):
        raise AuthError(403, "Registration is closed", "registration_closed")
    email = normalize_email(email)
    is_admin = (first and settings.resolved_first_user_admin) or (
        bool(settings.bootstrap_admin_email) and email == normalize_email(settings.bootstrap_admin_email)
    )
    user = create_user(s, email, password, name, [ADMIN] if is_admin else [USER])
    if settings.mail_enabled:
        send_verification(s, user)
    return user


def _issue(s: Session, user: User, remember: bool, user_agent: str, ip: str) -> IssuedSession:
    settings = get_settings()
    now = utcnow()
    access, access_hash = new_token()
    refresh, refresh_hash = new_token()
    sess = AuthSession(
        id=new_id(),
        user_id=user.id,
        access_hash=access_hash,
        access_expires_at=now + timedelta(minutes=settings.access_token_minutes),
        refresh_hash=refresh_hash,
        refresh_expires_at=now
        + (timedelta(days=settings.refresh_token_days) if remember else timedelta(hours=settings.session_hours)),
        remember=remember,
        user_agent=user_agent[:255],
        ip=ip[:64],
    )
    s.add(sess)
    s.commit()
    s.refresh(sess)
    return IssuedSession(sess, access, refresh)


def login(
    s: Session, email: str, password: str, remember: bool, user_agent: str = "", ip: str = ""
) -> tuple[User, IssuedSession]:
    user = s.exec(select(User).where(User.email == normalize_email(email))).first()
    ok, rehash = passwords.verify_password(user.password_hash if user else None, password)
    if not user or not ok:
        raise AuthError(401, "Invalid e-mail or password", "invalid_credentials")
    if not user.is_active:
        raise AuthError(403, "This account is disabled", "account_disabled")
    if get_settings().require_email_verification and not user.email_verified_at:
        raise AuthError(403, "Please verify your e-mail first", "email_unverified")
    if rehash:
        user.password_hash = passwords.hash_password(password)
    user.last_login_at = utcnow()
    s.add(user)
    return user, _issue(s, user, remember, user_agent, ip)


def refresh(s: Session, refresh_token: str) -> tuple[User, IssuedSession]:
    settings = get_settings()
    now = utcnow()
    h = hash_token(refresh_token)
    sess = s.exec(select(AuthSession).where(AuthSession.refresh_hash == h)).first()
    replay = False
    if sess is None:
        sess = s.exec(select(AuthSession).where(AuthSession.prev_refresh_hash == h)).first()
        if sess is None:
            raise AuthError(401, "Session expired", "session_expired")
        replay = True
    if sess.revoked_at or sess.refresh_expires_at <= now:
        raise AuthError(401, "Session expired", "session_expired")
    user = s.get(User, sess.user_id)
    if not user or not user.is_active:
        raise AuthError(401, "Session expired", "session_expired")

    access, access_hash = new_token()
    invalidate_access(sess.access_hash)
    sess.access_hash = access_hash
    sess.access_expires_at = now + timedelta(minutes=settings.access_token_minutes)
    sess.last_used_at = now

    if replay:
        if sess.rotated_at and now - sess.rotated_at <= REFRESH_GRACE:
            # two tabs refreshed at once: hand out an access token, keep the newer refresh token
            s.add(sess)
            s.commit()
            return user, IssuedSession(sess, access, None)
        # an old refresh token came back after rotation → it was copied. Kill the session.
        log.warning("refresh token reuse detected for session %s (user %s) — revoking", sess.id, user.id)
        revoke_sessions(s, user.id, [sess.id])
        raise AuthError(401, "Session expired", "session_expired")

    new_refresh, new_refresh_hash = new_token()
    sess.prev_refresh_hash = sess.refresh_hash
    sess.refresh_hash = new_refresh_hash
    sess.rotated_at = now
    s.add(sess)
    s.commit()
    return user, IssuedSession(sess, access, new_refresh)


def revoke_sessions(s: Session, user_id: str, session_ids: list[str] | None = None, keep: str | None = None) -> int:
    q = select(AuthSession).where(AuthSession.user_id == user_id, col(AuthSession.revoked_at).is_(None))
    if session_ids is not None:
        q = q.where(col(AuthSession.id).in_(session_ids))
    rows = [r for r in s.exec(q).all() if r.id != keep]
    now = utcnow()
    for r in rows:
        r.revoked_at = now
        s.add(r)
    s.commit()
    invalidate_access(*(r.access_hash for r in rows))
    if rows:
        get_bus().publish("auth.sessions.revoked", {"ids": [r.id for r in rows]}, user=user_id)
    return len(rows)


def logout(s: Session, *, session_id: str | None = None, refresh_token: str | None = None) -> None:
    sess = None
    if session_id:
        sess = s.get(AuthSession, session_id)
    elif refresh_token:
        sess = s.exec(select(AuthSession).where(AuthSession.refresh_hash == hash_token(refresh_token))).first()
    if sess and not sess.revoked_at:
        revoke_sessions(s, sess.user_id, [sess.id])


# ---- passwords ----


def set_password(s: Session, user: User, password: str, *, keep_session: str | None = None) -> None:
    _check_password(password, user.email)
    user.password_hash = passwords.hash_password(password)
    user.password_changed_at = utcnow()
    s.add(user)
    s.commit()
    revoke_sessions(s, user.id, keep=keep_session)


def change_password(s: Session, user: User, current: str, new: str, session_id: str | None) -> None:
    ok, _ = passwords.verify_password(user.password_hash, current)
    if not ok:
        raise AuthError(400, "Current password is incorrect", "invalid_password")
    set_password(s, user, new, keep_session=session_id)


def _new_mail_token(s: Session, user: User, purpose: str, ttl: timedelta) -> str:
    # one live token per purpose: issuing a new one invalidates older links
    s.exec(
        update(AuthToken)
        .where(AuthToken.user_id == user.id, AuthToken.purpose == purpose, col(AuthToken.used_at).is_(None))
        .values(used_at=utcnow())
    )
    plain, h = new_token()
    s.add(AuthToken(id=new_id(), user_id=user.id, purpose=purpose, token_hash=h, expires_at=utcnow() + ttl))
    s.commit()
    return plain


def _consume(s: Session, plain: str, purpose: str) -> User:
    t = s.exec(select(AuthToken).where(AuthToken.token_hash == hash_token(plain), AuthToken.purpose == purpose)).first()
    if not t or t.used_at or t.expires_at <= utcnow():
        raise AuthError(400, "This link is invalid or has expired", "invalid_token")
    user = s.get(User, t.user_id)
    if not user or not user.is_active:
        raise AuthError(400, "This link is invalid or has expired", "invalid_token")
    t.used_at = utcnow()
    s.add(t)
    return user


def forgot_password(s: Session, email: str) -> tuple[str, str, str] | None:
    """→ (to, subject, body) to send, or None. The caller always answers the same way (no enumeration)."""
    user = s.exec(select(User).where(User.email == normalize_email(email))).first()
    if not user or not user.is_active:
        return None
    token = _new_mail_token(s, user, "reset", RESET_TTL)
    url = f"{get_settings().public_url.rstrip('/')}/#/reset-password?token={token}"
    body = (
        f"Hi {user.name or user.email},\n\n"
        f"Reset your XenMetaTool password with this link (valid for 30 minutes):\n{url}\n\n"
        f"Or paste this code in the app: {token}\n\n"
        "If you didn't ask for this, ignore this e-mail — your password is unchanged."
    )
    return user.email, "Reset your XenMetaTool password", body


def reset_password(s: Session, token: str, password: str) -> None:
    user = _consume(s, token, "reset")
    if not user.email_verified_at:
        user.email_verified_at = utcnow()  # they just proved they own the inbox
    set_password(s, user, password)  # also signs out every session


def send_verification(s: Session, user: User) -> tuple[str, str, str]:
    token = _new_mail_token(s, user, "verify", VERIFY_TTL)
    url = f"{get_settings().public_url.rstrip('/')}/#/verify-email?token={token}"
    body = f"Welcome to XenMetaTool!\n\nConfirm your e-mail address:\n{url}\n\nCode: {token}\n"
    send_safely(user.email, "Confirm your e-mail", body)
    return user.email, "Confirm your e-mail", body


def verify_email(s: Session, token: str) -> User:
    user = _consume(s, token, "verify")
    user.email_verified_at = user.email_verified_at or utcnow()
    s.add(user)
    s.commit()
    get_bus().publish("user.updated", {"id": user.id}, user=user.id)
    return user


def touch_user(s: Session, user_id: str) -> None:
    """Something about the user changed (roles, plan, status): drop cached principals and tell their UIs."""
    invalidate_user(s, user_id)
    get_bus().publish("user.updated", {"id": user_id}, user=user_id)
    get_bus().publish("users.changed", {"action": "updated", "id": user_id})
