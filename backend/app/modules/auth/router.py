from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request, Response
from sqlmodel import Session, col, select

from app.core import permissions as perms
from app.core.config import Settings, get_settings
from app.db import get_session, utcnow
from app.modules.auth import admin, service
from app.modules.auth.models import AuthSession, Role, User
from app.modules.auth.principal import Principal, get_principal, require_permission
from app.modules.auth.schemas import (
    ChangePasswordIn,
    ForgotIn,
    LoginIn,
    ProfileIn,
    RefreshIn,
    RegisterIn,
    ResetIn,
    RoleIn,
    SetPasswordIn,
    TokenIn,
    UserCreateIn,
    UserUpdateIn,
)
from app.services import ratelimit
from app.services.mailer import send_safely

COOKIE = "xm_refresh"
COOKIE_PATH = "/api/auth"
# Cookie-based calls must carry this header: a cross-site form can't set it, so no CSRF.
CLIENT_HEADER = "x-xm-client"
MAX_LOGIN_FAILURES = 5

public = APIRouter(prefix="/auth", tags=["auth"])
router = APIRouter(tags=["auth"])


def _session_response(
    response: Response, user: User, issued: service.IssuedSession, s: Session, transport: str
) -> dict:
    settings = get_settings()
    body = {
        "access_token": issued.access_token,
        "expires_in": settings.access_token_minutes * 60,
        "session_id": issued.session.id,
        "user": service.me_payload(s, user),
    }
    if issued.refresh_token:
        if transport == "body":
            body["refresh_token"] = issued.refresh_token
        else:
            response.set_cookie(
                COOKIE,
                issued.refresh_token,
                max_age=int((issued.session.refresh_expires_at - utcnow()).total_seconds())
                if issued.session.remember
                else None,
                path=COOKIE_PATH,
                httponly=True,
                secure=settings.resolved_cookie_secure,
                samesite="strict",
            )
    return body


def _require_client_header(request: Request) -> None:
    if not request.headers.get(CLIENT_HEADER):
        raise HTTPException(400, f"Missing {CLIENT_HEADER} header")


# ---- public ----


@public.get("/config")
def auth_config(s: Session = Depends(get_session), settings: Settings = Depends(get_settings)) -> dict:
    """What the login screen should offer."""
    return {
        "registration_open": service.user_count(s) == 0 or service.registration_open(s),
        "has_users": service.user_count(s) > 0,
        "mail_enabled": settings.mail_enabled,
        "require_email_verification": settings.require_email_verification,
    }


@public.post("/register", status_code=201)
def register(body: RegisterIn, request: Request, s: Session = Depends(get_session)) -> dict:
    ratelimit.enforce(f"register:{ratelimit.client_ip(request)}", 10, 3600)
    user = service.register(s, body.email, body.password, body.name)
    return {"id": user.id, "email": user.email, "email_verification_sent": get_settings().mail_enabled}


@public.post("/login")
def login(body: LoginIn, request: Request, response: Response, s: Session = Depends(get_session)) -> dict:
    ip = ratelimit.client_ip(request)
    email = service.normalize_email(body.email)
    ratelimit.enforce(f"login-ip:{ip}", 30, 600)
    # per-account lockout: 5 wrong passwords → 15 minutes, counted on failures only
    fail_key = f"login-fail:{email}"
    if ratelimit.count(fail_key) >= MAX_LOGIN_FAILURES:
        raise HTTPException(429, "Too many failed attempts, try again later", headers={"Retry-After": "900"})
    try:
        user, issued = service.login(s, email, body.password, body.remember, request.headers.get("user-agent", ""), ip)
    except service.AuthError as e:
        if e.code == "invalid_credentials":
            ratelimit.hit(fail_key, MAX_LOGIN_FAILURES, 900)
        raise
    ratelimit.reset(fail_key)
    return _session_response(response, user, issued, s, body.transport)


@public.post("/refresh")
def refresh(
    request: Request, response: Response, body: RefreshIn | None = None, s: Session = Depends(get_session)
) -> dict:
    ratelimit.enforce(f"refresh:{ratelimit.client_ip(request)}", 120, 600)
    token, transport = (
        (body.refresh_token, "body") if body and body.refresh_token else (request.cookies.get(COOKIE), "cookie")
    )
    if transport == "cookie":
        _require_client_header(request)
    if not token:
        raise HTTPException(401, "Not authenticated")
    try:
        user, issued = service.refresh(s, token)
    except service.AuthError:
        if transport == "cookie":
            response.delete_cookie(COOKIE, path=COOKIE_PATH)
        raise
    return _session_response(response, user, issued, s, transport)


@public.post("/logout", status_code=204)
def logout(
    request: Request, response: Response, body: RefreshIn | None = None, s: Session = Depends(get_session)
) -> None:
    token = body.refresh_token if body and body.refresh_token else request.cookies.get(COOKIE)
    if token and not (body and body.refresh_token):
        _require_client_header(request)
    if token:
        service.logout(s, refresh_token=token)
    response.delete_cookie(COOKIE, path=COOKIE_PATH)


@public.post("/password/forgot", status_code=202)
def forgot_password(
    body: ForgotIn, request: Request, background: BackgroundTasks, s: Session = Depends(get_session)
) -> dict:
    if not get_settings().mail_enabled:
        raise HTTPException(503, "Password reset by e-mail is not available — ask an administrator")
    ratelimit.enforce(f"forgot-ip:{ratelimit.client_ip(request)}", 5, 3600)
    email = service.normalize_email(body.email)
    # same answer whether or not the account exists; mail is sent off the request path (no timing leak)
    if ratelimit.hit(f"forgot-email:{email}", 3, 3600):
        mail = service.forgot_password(s, email)
        if mail:
            background.add_task(send_safely, *mail)
    return {"ok": True}


@public.post("/password/reset", status_code=204)
def reset_password(body: ResetIn, request: Request, s: Session = Depends(get_session)) -> None:
    ratelimit.enforce(f"reset:{ratelimit.client_ip(request)}", 20, 3600)
    service.reset_password(s, body.token, body.password)


@public.post("/email/verify", status_code=204)
def verify_email(body: TokenIn, request: Request, s: Session = Depends(get_session)) -> None:
    ratelimit.enforce(f"verify:{ratelimit.client_ip(request)}", 20, 3600)
    service.verify_email(s, body.token)


# ---- current user ----


def _me(p: Principal, s: Session) -> User:
    user = s.get(User, p.user_id)
    if user is None:
        raise HTTPException(400, "Not available for the service token")
    return user


@router.get("/auth/me")
def me(p: Principal = Depends(get_principal), s: Session = Depends(get_session)) -> dict:
    if p.is_service:
        return {
            "id": p.user_id,
            "email": "",
            "name": "service",
            "roles": [],
            "permissions": sorted(perms.PERMISSIONS),
            "plan": {"id": p.plan},
        }
    return service.me_payload(s, _me(p, s))


@router.patch("/auth/me")
def update_me(body: ProfileIn, p: Principal = Depends(get_principal), s: Session = Depends(get_session)) -> dict:
    user = _me(p, s)
    user.name = body.name.strip()
    s.add(user)
    s.commit()
    service.touch_user(s, user.id)
    return service.me_payload(s, user)


@router.post("/auth/password/change", status_code=204)
def change_password(
    body: ChangePasswordIn, p: Principal = Depends(get_principal), s: Session = Depends(get_session)
) -> None:
    ratelimit.enforce(f"change-pw:{p.user_id}", 10, 3600)
    service.change_password(s, _me(p, s), body.current_password, body.new_password, p.session_id)


@router.post("/auth/email/resend", status_code=202)
def resend_verification(p: Principal = Depends(get_principal), s: Session = Depends(get_session)) -> dict:
    user = _me(p, s)
    if user.email_verified_at:
        return {"ok": True}
    if not get_settings().mail_enabled:
        raise HTTPException(503, "E-mail is disabled")
    ratelimit.enforce(f"resend:{user.id}", 3, 3600)
    service.send_verification(s, user)
    return {"ok": True}


@router.get("/auth/sessions")
def my_sessions(p: Principal = Depends(get_principal), s: Session = Depends(get_session)) -> list[dict]:
    now = utcnow()
    rows = s.exec(
        select(AuthSession)
        .where(
            AuthSession.user_id == p.user_id,
            col(AuthSession.revoked_at).is_(None),
            AuthSession.refresh_expires_at > now,
        )
        .order_by(col(AuthSession.last_used_at).desc())
    ).all()
    return [
        {
            "id": r.id,
            "user_agent": r.user_agent,
            "ip": r.ip,
            "created_at": r.created_at,
            "last_used_at": r.last_used_at,
            "current": r.id == p.session_id,
        }
        for r in rows
    ]


@router.delete("/auth/sessions/{session_id}", status_code=204)
def revoke_my_session(
    session_id: str, p: Principal = Depends(get_principal), s: Session = Depends(get_session)
) -> None:
    if not service.revoke_sessions(s, p.user_id, [session_id]):
        raise HTTPException(404, "Session not found")


@router.post("/auth/sessions/revoke-others")
def revoke_other_sessions(p: Principal = Depends(get_principal), s: Session = Depends(get_session)) -> dict:
    return {"revoked": service.revoke_sessions(s, p.user_id, keep=p.session_id)}


# ---- users (admin) ----


def _user(user_id: str, s: Session = Depends(get_session)) -> User:
    u = s.get(User, user_id)
    if u is None:
        raise HTTPException(404, "User not found")
    return u


@router.get("/users", dependencies=[Depends(require_permission("users.read"))])
def list_users(
    q: str = Query("", max_length=100),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    s: Session = Depends(get_session),
) -> dict:
    items, total = admin.list_users(s, q, limit, offset)
    return {"items": items, "total": total}


@router.post("/users", status_code=201)
def create_user(
    body: UserCreateIn, p: Principal = Depends(require_permission("users.write")), s: Session = Depends(get_session)
) -> dict:
    return admin.user_view(s, admin.admin_create_user(s, p, body.email, body.password, body.name, body.roles))


@router.patch("/users/{user_id}")
def update_user(
    body: UserUpdateIn,
    u: User = Depends(_user),
    p: Principal = Depends(require_permission("users.write")),
    s: Session = Depends(get_session),
) -> dict:
    return admin.user_view(s, admin.update_user(s, p, u, name=body.name, is_active=body.is_active, roles=body.roles))


@router.post("/users/{user_id}/password", status_code=204)
def set_user_password(
    body: SetPasswordIn,
    u: User = Depends(_user),
    p: Principal = Depends(require_permission("users.write")),
    s: Session = Depends(get_session),
) -> None:
    admin.admin_set_password(s, p, u, body.password)


@router.post("/users/{user_id}/sessions/revoke", dependencies=[Depends(require_permission("users.write"))])
def revoke_user_sessions(u: User = Depends(_user), s: Session = Depends(get_session)) -> dict:
    return {"revoked": service.revoke_sessions(s, u.id)}


# ---- roles & permissions ----


@router.get("/permissions", dependencies=[Depends(require_permission("roles.read"))])
def list_permissions() -> list[dict]:
    return [{"code": c, "description": d} for c, d in sorted(perms.PERMISSIONS.items())]


@router.get("/roles", dependencies=[Depends(require_permission("roles.read"))])
def list_roles(s: Session = Depends(get_session)) -> list[dict]:
    return admin.list_roles(s)


def _role(role_id: str, s: Session = Depends(get_session)) -> Role:
    r = s.get(Role, role_id)
    if r is None:
        raise HTTPException(404, "Role not found")
    return r


@router.post("/roles", status_code=201)
def create_role(
    body: RoleIn, p: Principal = Depends(require_permission("roles.write")), s: Session = Depends(get_session)
) -> dict:
    role = admin.save_role(s, p, None, body.name, body.description, body.permissions)
    return next(r for r in admin.list_roles(s) if r["id"] == role.id)


@router.put("/roles/{role_id}")
def update_role(
    body: RoleIn,
    r: Role = Depends(_role),
    p: Principal = Depends(require_permission("roles.write")),
    s: Session = Depends(get_session),
) -> dict:
    role = admin.save_role(s, p, r, body.name, body.description, body.permissions)
    return next(x for x in admin.list_roles(s) if x["id"] == role.id)


@router.delete("/roles/{role_id}", status_code=204)
def delete_role(
    r: Role = Depends(_role),
    p: Principal = Depends(require_permission("roles.write")),
    s: Session = Depends(get_session),
) -> None:
    admin.delete_role(s, p, r)
