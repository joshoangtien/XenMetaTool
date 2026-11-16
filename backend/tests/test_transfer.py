"""Gộp dữ liệu cũ: bot Telegram -> shop_*, app desktop (SQLite) -> database chung. Nguồn luôn chỉ được đọc."""

import hashlib
import os
import sqlite3
from pathlib import Path

import pytest
from alembic import command
from sqlalchemy import MetaData, create_engine, text

from app.db import transfer
from app.db.migrate import alembic_config


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def migrated_engine(path: Path, revision: str = "head"):
    engine = create_engine(f"sqlite:///{path}")
    cfg = alembic_config()
    with engine.begin() as conn:
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, revision)
    return engine


# ---------------- bot -> shop_* ----------------


def make_bot_db(path: Path, revision: str = transfer.SHOP_SOURCE_REVISION) -> None:
    """Database giống repo telegram-bot: tên bảng cũ, có alembic_version."""
    from app.modules.shop.db.base import Base

    meta = MetaData()
    old_name = {v: k for k, v in transfer.SHOP_TABLES.items()}
    # cột/bảng XenMetaTool thêm sau khi gộp (bot cũ không có) -> bỏ, để kiểm tra import chịu được
    added = {"xenmeta_user_id", "license_plan", "license_days"}
    for t in Base.metadata.sorted_tables:
        if t.name in old_name:
            transfer._raw_table(t, meta, old_name[t.name], only={c.name for c in t.columns} - added)
    engine = create_engine(f"sqlite:///{path}")
    meta.create_all(engine)
    with engine.begin() as c:
        c.execute(text("create table alembic_version (version_num varchar(32) primary key)"))
        c.execute(text("insert into alembic_version values (:v)"), {"v": revision})
        for uid, ref, bal in [(100, 300, 5000), (200, None, 0), (300, 200, 70000)]:  # 100 được giới thiệu bởi 300
            c.execute(
                text(
                    "insert into users (id, full_name, balance, language, is_banned, referrer_id, last_seen_at,"
                    " created_at) values (:id, 'K', :b, 'vi', 0, :r, '2026-11-01 00:00:00', '2026-11-01 00:00:00')"
                ),
                {"id": uid, "r": ref, "b": bal},
            )
        c.execute(
            text(
                "insert into categories (id, name, sort_order, is_active, created_at)"
                " values (1, 'Via', 0, 1, '2026-11-01 00:00:00')"
            )
        )
        c.execute(
            text(
                "insert into products (id, category_id, name, description, price, delivery_type, min_qty, max_qty,"
                " is_active, sort_order, is_pinned, delivery_note, once_per_user, warranty_unit, warranty_value,"
                " created_at) values (1, 1, 'Via VN', '', 25000, 'stock', 1, 100, 1, 0, 0, '', 0, 'none', 0,"
                " '2026-11-01 00:00:00')"
            )
        )
        c.execute(
            text(
                "insert into stock_items (id, product_id, content, status, created_at)"
                " values (1, 1, 'gAAAAABciphertext==', 'available', '2026-11-01 00:00:00')"
            )
        )
    engine.dispose()


def test_import_shop(tmp_path):
    src = tmp_path / "bot.db"
    make_bot_db(src)
    before = sha(src)
    dst = migrated_engine(tmp_path / "new.db")

    report = transfer.import_shop(f"sqlite+aiosqlite:///{src}", dst, dry_run=True)
    assert report.ok and report.dry_run
    with dst.connect() as c:
        assert c.execute(text("select count(*) from shop_customers")).scalar() == 0  # chạy thử: không ghi

    report = transfer.import_shop(f"sqlite:///{src}", dst)
    assert report.ok, report.lines()
    counts = {t.target: t.copied for t in report.tables}
    assert counts["shop_customers"] == 3 and counts["shop_products"] == 1 and counts["shop_stock_items"] == 1
    assert ("shop_customers.balance", 75000, 75000) in report.sums
    with dst.connect() as c:
        refs = dict(c.execute(text("select id, referrer_id from shop_customers")).all())
        assert refs == {100: 300, 200: None, 300: 200}
        # hàng trong kho: chép nguyên chuỗi mã hóa
        assert c.execute(text("select content from shop_stock_items")).scalar() == "gAAAAABciphertext=="
        assert c.execute(text("select is_active from shop_products")).scalar() == 1

    assert sha(src) == before  # nguồn không bị chạm

    with pytest.raises(transfer.TransferError, match="đã có dữ liệu"):
        transfer.import_shop(f"sqlite:///{src}", dst)


def test_import_shop_refuses_old_bot_version(tmp_path):
    src = tmp_path / "bot.db"
    make_bot_db(src, revision="0009")
    dst = migrated_engine(tmp_path / "new.db")
    with pytest.raises(transfer.TransferError, match="0009"):
        transfer.import_shop(f"sqlite:///{src}", dst)


def test_readonly_source_cannot_be_written(tmp_path):
    src = tmp_path / "bot.db"
    make_bot_db(src)
    engine = transfer.readonly_engine(f"sqlite:///{src}")
    with engine.connect() as c, pytest.raises(Exception, match="readonly"):
        c.execute(text("delete from users"))
    engine.dispose()


# ---------------- app desktop (SQLite) -> database chung ----------------


def test_import_xenmeta_from_older_desktop_db(tmp_path):
    src = tmp_path / "xenmeta.db"
    migrated_engine(src, "0010").dispose()  # app desktop bản cũ hơn (chưa có bảng shop)
    with sqlite3.connect(src) as c:
        c.execute(
            "insert into user (id, email, name, password_hash, is_active, plan, created_at, password_changed_at)"
            " values ('u1', 'a@example.com', 'A', 'argon2-hash', 1, 'pro', '2026-11-01 00:00:00.000000',"
            " '2026-11-01 00:00:00.000000')"
        )
        c.execute(
            "insert into account (id, platform, email, plan, state, usage, lifecycle, used_since, validity, tags, note)"
            " values ('a1', 'grok', 'x@example.com', 'free', 'in_use', 0, 'active', '2026-01-01 00:00:00.000000',"
            " 'unknown', '[]', '')"
        )
        c.execute(
            "insert into account_credential (account_id, kind, value, updated_at)"
            " values ('a1', 'password', 'enc:v1:secret-cipher', '2026-01-01 00:00:00.000000')"
        )
    before = sha(src)
    dst = migrated_engine(tmp_path / "server.db")

    assert transfer.import_xenmeta(src, dst, dry_run=True).ok
    with dst.connect() as c:
        assert c.execute(text('select count(*) from "user"')).scalar() == 0

    report = transfer.import_xenmeta(src, dst)
    assert report.ok, report.lines()
    with dst.connect() as c:
        assert c.execute(text('select email, plan from "user"')).one() == ("a@example.com", "pro")
        # secret chép nguyên dạng mã hóa
        assert c.execute(text("select value from account_credential")).scalar() == "enc:v1:secret-cipher"
        # danh mục mặc định do migration chèn: thay bằng bản của nguồn, không bị nhân đôi
        assert c.execute(text("select count(*) from platform_def")).scalar() == next(
            t.source_rows for t in report.tables if t.target == "platform_def"
        )

    assert sha(src) == before
    with sqlite3.connect(src) as c:  # file gốc vẫn ở migration cũ: chỉ bản sao được nâng
        assert c.execute("select version_num from alembic_version").fetchone()[0] == "0010"

    with pytest.raises(transfer.TransferError, match="đã có dữ liệu"):
        transfer.import_xenmeta(src, dst)


@pytest.mark.skipif(not os.environ.get("TEST_PG_URL"), reason="đặt TEST_PG_URL để chạy trên Postgres thật")
def test_import_shop_into_postgres(tmp_path):
    """TEST_PG_URL: database Postgres trống, đã migrate head (vd postgresql+psycopg://bot:bot@localhost/xm_test)."""
    src = tmp_path / "bot.db"
    make_bot_db(src)
    dst = create_engine(os.environ["TEST_PG_URL"])
    report = transfer.import_shop(f"sqlite:///{src}", dst, dry_run=True)
    assert report.ok
