"""User & role administration with privilege-escalation guards:
you can only hand out permissions (directly or through roles) that you hold yourself,
and the last active admin can never be removed."""

from sqlmodel import Session, col, delete, func, select

from app.core import permissions as perms
from app.db import new_id
from app.modules.auth.models import Role, RolePermission, User, UserRole
from app.modules.auth.principal import Principal, effective_plan, user_grants
from app.modules.auth.service import ADMIN, AuthError, create_user, revoke_sessions, set_password, touch_user
from app.services.events import get_bus


def role_grants(s: Session, role_id: str) -> list[str]:
    return list(s.exec(select(RolePermission.permission).where(RolePermission.role_id == role_id)).all())


def _assert_can_grant(me: Principal, grants: list[str]) -> None:
    denied = [g for g in grants if not perms.covers(me.grants, g)]
    if denied:
        raise AuthError(403, f"You cannot grant permissions you don't have: {', '.join(denied)}", "escalation")


def _roles_by_name(s: Session, names: list[str]) -> list[Role]:
    roles = list(s.exec(select(Role).where(col(Role.name).in_(names))).all())
    missing = set(names) - {r.name for r in roles}
    if missing:
        raise AuthError(422, f"Unknown role(s): {', '.join(sorted(missing))}", "unknown_role")
    return roles


def _active_admins(s: Session) -> set[str]:
    admin = s.exec(select(Role).where(Role.name == ADMIN)).one()
    return set(
        s.exec(
            select(User.id)
            .join(UserRole, col(UserRole.user_id) == col(User.id))
            .where(UserRole.role_id == admin.id, col(User.is_active).is_(True))
        ).all()
    )


# ---- users ----


def list_users(s: Session, q: str = "", limit: int = 100, offset: int = 0) -> tuple[list[dict], int]:
    stmt = select(User)
    count = select(func.count()).select_from(User)
    if q:
        like = f"%{q.strip().lower()}%"
        cond = col(User.email).like(like) | col(User.name).ilike(like)
        stmt, count = stmt.where(cond), count.where(cond)
    users = s.exec(stmt.order_by(col(User.created_at).desc()).offset(offset).limit(limit)).all()
    return [user_view(s, u) for u in users], s.exec(count).one()


def user_view(s: Session, u: User) -> dict:
    roles, _ = user_grants(s, u.id)
    return {
        "id": u.id,
        "email": u.email,
        "name": u.name,
        "is_active": u.is_active,
        "email_verified": u.email_verified_at is not None,
        "roles": roles,
        "plan": effective_plan(u),
        "plan_expires_at": u.plan_expires_at,
        "created_at": u.created_at,
        "last_login_at": u.last_login_at,
    }


def admin_create_user(s: Session, me: Principal, email: str, password: str, name: str, roles: list[str]) -> User:
    for r in _roles_by_name(s, roles):
        _assert_can_grant(me, role_grants(s, r.id))
    return create_user(s, email, password, name, roles)


def update_user(
    s: Session,
    me: Principal,
    user: User,
    *,
    name: str | None = None,
    is_active: bool | None = None,
    roles: list[str] | None = None,
) -> User:
    if name is not None:
        user.name = name.strip()
    if is_active is not None and is_active != user.is_active:
        if user.id == me.user_id and not is_active:
            raise AuthError(400, "You cannot disable your own account", "self_disable")
        user.is_active = is_active
    if roles is not None:
        current, _ = user_grants(s, user.id)
        new_roles = _roles_by_name(s, roles)
        # adding or removing a role both require holding its permissions
        changed = set(current) ^ set(roles)
        for r in s.exec(select(Role).where(col(Role.name).in_(changed))).all():
            _assert_can_grant(me, role_grants(s, r.id))
        s.exec(delete(UserRole).where(col(UserRole.user_id) == user.id))
        for r in new_roles:
            s.add(UserRole(user_id=user.id, role_id=r.id))
    s.add(user)
    s.flush()
    if not _active_admins(s):
        s.rollback()
        raise AuthError(400, "At least one active admin must remain", "last_admin")
    s.commit()
    s.refresh(user)
    if is_active is False:
        revoke_sessions(s, user.id)
    touch_user(s, user.id)
    return user


def admin_set_password(s: Session, me: Principal, user: User, password: str) -> None:
    _, target = user_grants(s, user.id)
    _assert_can_grant(me, target)  # can't take over an account more powerful than yours
    set_password(s, user, password)


# ---- roles ----


def list_roles(s: Session) -> list[dict]:
    roles = s.exec(select(Role).order_by(col(Role.is_system).desc(), col(Role.name))).all()
    counts = dict(s.exec(select(UserRole.role_id, func.count()).group_by(UserRole.role_id)).all())
    return [
        {
            "id": r.id,
            "name": r.name,
            "description": r.description,
            "is_system": r.is_system,
            "permissions": sorted(role_grants(s, r.id)),
            "users": counts.get(r.id, 0),
        }
        for r in roles
    ]


def _validate_grants(grants: list[str]) -> list[str]:
    grants = sorted(set(grants))
    bad = [g for g in grants if not perms.is_valid_grant(g)]
    if bad:
        raise AuthError(422, f"Unknown permission(s): {', '.join(bad)}", "unknown_permission")
    return grants


def save_role(s: Session, me: Principal, role: Role | None, name: str, description: str, grants: list[str]) -> Role:
    grants = _validate_grants(grants)
    if role and role.name == ADMIN:
        raise AuthError(400, "The admin role cannot be changed", "admin_immutable")
    _assert_can_grant(me, grants + (role_grants(s, role.id) if role else []))
    name = name.strip().lower()
    clash = s.exec(select(Role).where(Role.name == name)).first()
    if clash and (role is None or clash.id != role.id):
        raise AuthError(409, "A role with this name already exists", "role_exists")
    if role is None:
        role = Role(id=new_id(), name=name, description=description)
    elif role.is_system and name != role.name:
        raise AuthError(400, "System roles cannot be renamed", "system_role")
    else:
        role.name, role.description = name, description
    s.add(role)
    s.flush()
    s.exec(delete(RolePermission).where(col(RolePermission.role_id) == role.id))
    for g in grants:
        s.add(RolePermission(role_id=role.id, permission=g))
    s.commit()
    s.refresh(role)
    for uid in s.exec(select(UserRole.user_id).where(UserRole.role_id == role.id)).all():
        touch_user(s, uid)
    get_bus().publish("roles.changed", {"id": role.id})
    return role


def delete_role(s: Session, me: Principal, role: Role) -> None:
    if role.is_system:
        raise AuthError(400, "System roles cannot be deleted", "system_role")
    _assert_can_grant(me, role_grants(s, role.id))
    members = list(s.exec(select(UserRole.user_id).where(UserRole.role_id == role.id)).all())
    s.delete(role)
    s.commit()
    for uid in members:
        touch_user(s, uid)
    get_bus().publish("roles.changed", {"id": role.id})
