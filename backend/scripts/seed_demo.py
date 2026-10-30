"""Fill the local DB with fake accounts for UI work.

    # 24 mixed samples across all platforms (@example.com)
    uv run --project backend python backend/scripts/seed_demo.py

    # a uniform batch, e.g. 1361 Grok premium accounts on @xenmeta.com
    uv run --project backend python backend/scripts/seed_demo.py --platform grok --count 1361 \
        --plan premium --state in_use --lifecycle active --usage 0 --domain xenmeta.com

    # remove every fake account on a domain (default example.com)
    uv run --project backend python backend/scripts/seed_demo.py --clear [--domain xenmeta.com]

Options left out are randomised per account.
"""

import argparse
import random
import secrets
import string
import sys
import uuid
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlmodel import Session, delete, select  # noqa: E402

from app.db import get_engine, utcnow  # noqa: E402
from app.db.migrate import migrate  # noqa: E402
from app.modules.accounts.models import Account, AccountCredential  # noqa: E402
from app.modules.accounts.platforms import PLATFORMS  # noqa: E402

FIRST = [
    "linh",
    "minh",
    "an",
    "khoa",
    "trang",
    "huy",
    "mai",
    "nam",
    "thao",
    "duc",
    "vy",
    "quang",
    "phuong",
    "tuan",
    "lan",
    "hoang",
    "bao",
    "ngoc",
    "son",
    "hieu",
    "long",
    "tam",
    "yen",
    "kiet",
    "nhi",
    "dat",
    "thu",
    "vinh",
]
LAST = ["nguyen", "tran", "le", "pham", "hoang", "vu", "vo", "dang", "bui", "do", "ho", "ngo", "duong", "ly"]
SEP = ["", ".", "_"]


def username(rnd: random.Random) -> str:
    """e.g. minh.tran93, ngoc_le2007, hieupham, thu.vo_k4"""
    parts = [rnd.choice(FIRST), rnd.choice(LAST)]
    rnd.shuffle(parts)
    name = rnd.choice(SEP).join(parts)
    tail = rnd.choice(
        [
            str(rnd.randint(1, 99)),
            str(rnd.randint(1980, 2008)),
            "",
            "_" + "".join(rnd.choices(string.ascii_lowercase + string.digits, k=2)),
        ]
    )
    return name + tail


def password() -> str:
    return secrets.token_urlsafe(12)


def age(rnd: random.Random, max_minutes: int) -> timedelta:
    """Skewed towards recent: plenty of 'just now' / 'x minutes ago', a long tail of days."""
    return timedelta(seconds=int((rnd.random() ** 3) * max_minutes * 60))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--clear", action="store_true")
    ap.add_argument("--platform", choices=list(PLATFORMS))
    ap.add_argument("--count", type=int, default=24)
    ap.add_argument("--plan", choices=["free", "premium", "api_key"])
    ap.add_argument("--state", choices=["in_use", "locked"])
    ap.add_argument("--lifecycle", choices=["active", "creating", "paying", "paid"])
    ap.add_argument("--usage", type=int)
    ap.add_argument("--domain", default="example.com")
    ap.add_argument("--oauth-ratio", type=float, default=None, help="share of accounts without a password")
    ap.add_argument("--max-age-days", type=int, default=30)
    ap.add_argument("--seed", type=int)
    args = ap.parse_args()

    migrate()
    with Session(get_engine()) as s:
        if args.clear:
            n = s.exec(delete(Account).where(Account.email.endswith(f"@{args.domain}"))).rowcount
            s.commit()
            print(f"removed {n} accounts @{args.domain}")
            return

        rnd = random.Random(args.seed)
        taken = set(s.exec(select(Account.email)).all())
        uniform = args.platform is not None
        # a uniform batch gets passwords for everyone unless asked otherwise
        oauth_ratio = args.oauth_ratio if args.oauth_ratio is not None else (0.0 if uniform else 0.3)
        now = utcnow()

        keys = list(PLATFORMS)
        rows = []
        secrets_ = []
        for i in range(args.count):
            email = f"{username(rnd)}@{args.domain}"
            while email in taken:
                email = f"{username(rnd)}{rnd.randint(100, 9999)}@{args.domain}"
            taken.add(email)
            account_id = uuid.uuid4().hex[:12]
            if rnd.random() >= oauth_ratio:
                secrets_.append(AccountCredential(account_id=account_id, kind="password", value=password()))
            rows.append(
                Account(
                    id=account_id,
                    platform=args.platform or keys[i % len(keys)],
                    email=email,
                    plan=args.plan or rnd.choice(["free", "free", "premium", "api_key"]),
                    state=args.state or rnd.choice(["in_use", "in_use", "locked"]),
                    usage=args.usage if args.usage is not None else rnd.randint(0, 100),
                    lifecycle=args.lifecycle
                    or rnd.choice(["active", "active", "active", "creating", "paying", "paid"]),
                    used_since=now - age(rnd, args.max_age_days * 24 * 60),
                )
            )
        s.add_all(rows)
        s.flush()  # credentials reference these rows
        s.add_all(secrets_)
        s.commit()
        print(f"added {len(rows)} accounts @{args.domain}")


if __name__ == "__main__":
    main()
