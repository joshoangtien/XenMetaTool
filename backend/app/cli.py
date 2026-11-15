"""Admin CLI — works without the UI or e-mail (server bootstrap, locked-out desktop user).

uv run python -m app.cli create-admin --email you@example.com
uv run python -m app.cli reset-password --email you@example.com
uv run python -m app.cli set-roles --email bob@example.com --roles admin
uv run python -m app.cli generate-keys --plan pro --days 30 --count 5

Gộp dữ liệu cũ vào database hiện tại (XENMETA_DATABASE_URL), chạy TRƯỚC lần khởi động server đầu tiên:
uv run python -m app.cli import-xenmeta --sqlite /path/to/xenmeta.db [--dry-run]
uv run python -m app.cli import-shop --source postgresql://bot:pass@host:5432/bot [--dry-run]
"""

import argparse
import getpass
import sys

from sqlmodel import select

from app.core import permissions
from app.core.errors import AppError
from app.db import session_scope
from app.db.migrate import migrate
from app.modules import load_modules
from app.modules.auth import service
from app.modules.auth.models import Role, User, UserRole
from app.modules.licenses.service import generate


def _password(prompt: str = "Password: ") -> str:
    pw = getpass.getpass(prompt)
    if pw != getpass.getpass("Repeat: "):
        sys.exit("Passwords don't match")
    return pw


def _user(s, email: str) -> User:
    user = s.exec(select(User).where(User.email == service.normalize_email(email))).first()
    if not user:
        sys.exit(f"No user {email}")
    return user


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="python -m app.cli")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("create-admin")
    c.add_argument("--email", required=True)
    c.add_argument("--name", default="")
    r = sub.add_parser("reset-password")
    r.add_argument("--email", required=True)
    sr = sub.add_parser("set-roles")
    sr.add_argument("--email", required=True)
    sr.add_argument("--roles", required=True, help="comma-separated role names")
    g = sub.add_parser("generate-keys")
    g.add_argument("--plan", required=True)
    g.add_argument("--days", type=int, default=None, help="omit for lifetime")
    g.add_argument("--uses", type=int, default=1)
    g.add_argument("--count", type=int, default=1)
    g.add_argument("--note", default="")
    ix = sub.add_parser("import-xenmeta", help="chép dữ liệu app desktop (file SQLite) vào database hiện tại")
    ix.add_argument("--sqlite", required=True, help="đường dẫn xenmeta.db (chỉ đọc, file gốc không bị sửa)")
    ix.add_argument("--dry-run", action="store_true", help="chạy thử rồi rollback, không ghi gì")
    ish = sub.add_parser("import-shop", help="chép dữ liệu bot Telegram (repo telegram-bot) vào bảng shop_*")
    ish.add_argument("--source", required=True, help="DATABASE_URL của bot (mở chỉ đọc)")
    ish.add_argument("--dry-run", action="store_true", help="chạy thử rồi rollback, không ghi gì")
    args = ap.parse_args(argv)

    for m in load_modules():
        permissions.register(m.permissions, m.event_permissions)
    migrate()

    if args.cmd in ("import-xenmeta", "import-shop"):
        # Trước seed_roles: database đích phải còn trống
        from app.db import get_engine
        from app.db.transfer import TransferError, import_shop, import_xenmeta

        try:
            if args.cmd == "import-xenmeta":
                report = import_xenmeta(args.sqlite, get_engine(), dry_run=args.dry_run)
            else:
                report = import_shop(args.source, get_engine(), dry_run=args.dry_run)
        except TransferError as e:
            sys.exit(f"Lỗi: {e}")
        print("\n".join(report.lines()))
        if not report.ok:
            sys.exit(1)
        return

    with session_scope() as s:
        service.seed_roles(s)
        try:
            if args.cmd == "create-admin":
                user = service.create_user(s, args.email, _password(), args.name, [service.ADMIN])
                print(f"Created admin {user.email}")
            elif args.cmd == "reset-password":
                service.set_password(s, _user(s, args.email), _password("New password: "))
                print("Password changed; all sessions signed out")
            elif args.cmd == "set-roles":
                user = _user(s, args.email)
                names = [n.strip() for n in args.roles.split(",") if n.strip()]
                roles = s.exec(select(Role).where(Role.name.in_(names))).all()  # type: ignore[attr-defined]
                if len(roles) != len(names):
                    sys.exit(f"Unknown role in {names}")
                for ur in s.exec(select(UserRole).where(UserRole.user_id == user.id)).all():
                    s.delete(ur)
                for role in roles:
                    s.add(UserRole(user_id=user.id, role_id=role.id))
                s.commit()
                service.touch_user(s, user.id)
                print(f"{user.email}: {', '.join(names)}")
            elif args.cmd == "generate-keys":
                out = generate(
                    s,
                    plan=args.plan,
                    duration_days=args.days,
                    max_uses=args.uses,
                    count=args.count,
                    expires_at=None,
                    note=args.note,
                    created_by=None,
                )
                print("\n".join(k for k, _ in out))
        except AppError as e:
            sys.exit(f"Error: {e.detail}")


if __name__ == "__main__":
    main()
