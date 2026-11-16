"""Chuyển dữ liệu từ hệ cũ sang database chung (gộp XenMetaTool + bot Telegram).

- `import_xenmeta`: file SQLite của app desktop XenMetaTool -> database hiện tại (thường là Postgres trên server).
- `import_shop`: database của repo telegram-bot (Postgres) -> các bảng `shop_*`.

An toàn với dữ liệu thật:
- Nguồn chỉ được đọc. Postgres mở với `default_transaction_read_only=on`; file SQLite được chép ra bản tạm rồi mới
  đọc (bản tạm được nâng schema bằng Alembic, file gốc không bị chạm).
- Đích phải trống ở các bảng sẽ ghi, không bao giờ ghi đè. Toàn bộ chạy trong 1 transaction: lỗi giữa chừng thì
  không có gì được ghi; `dry_run=True` chạy hết rồi rollback.
- Cột mã hóa được chép nguyên chuỗi đã mã hóa (không giải mã/mã hóa lại) -> đích phải dùng cùng khóa với nguồn.
"""

from __future__ import annotations

import sqlite3
import tempfile
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy import Column, MetaData, String, Table, Text, create_engine, func, inspect, select, text, update
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.types import TypeDecorator

BATCH = 1000
SHOP_SOURCE_REVISION = "0011"  # migration mới nhất của repo telegram-bot
#: tên bảng cũ của bot -> tên mới
SHOP_TABLES = {
    "users": "shop_customers",
    "categories": "shop_categories",
    "products": "shop_products",
    "stock_items": "shop_stock_items",
    "orders": "shop_orders",
    "warranty_claims": "shop_warranty_claims",
    "coupons": "shop_coupons",
    "coupon_usages": "shop_coupon_usages",
    "transactions": "shop_transactions",
    "payments": "shop_payments",
    "events": "shop_events",
    "app_settings": "shop_settings",
    "game_prizes": "shop_game_prizes",
    "game_spins": "shop_game_spins",
    "checkins": "shop_checkins",
    "posts": "shop_posts",
    "crypto_invoices": "shop_crypto_invoices",
}
#: tổng tiền phải khớp tuyệt đối sau khi chuyển (bảng mới, cột)
SHOP_SUMS = [
    ("shop_customers", "balance"),
    ("shop_orders", "total"),
    ("shop_transactions", "amount"),
    ("shop_payments", "amount"),
]


class TransferError(Exception):
    pass


@dataclass
class TableResult:
    source: str
    target: str
    source_rows: int
    copied: int


@dataclass
class TransferReport:
    tables: list[TableResult] = field(default_factory=list)
    sums: list[tuple[str, int, int]] = field(default_factory=list)  # (bảng.cột, nguồn, đích)
    dry_run: bool = False
    notes: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return all(t.source_rows == t.copied for t in self.tables) and all(a == b for _, a, b in self.sums)

    def lines(self) -> list[str]:
        out = [f"{'Bảng nguồn':<24} {'Bảng đích':<26} {'Nguồn':>8} {'Đã chép':>8}"]
        for t in self.tables:
            mark = "" if t.source_rows == t.copied else "  ✗ LỆCH"
            out.append(f"{t.source:<24} {t.target:<26} {t.source_rows:>8} {t.copied:>8}{mark}")
        for name, a, b in self.sums:
            out.append(f"Tổng {name}: nguồn {a:,} · đích {b:,}{'' if a == b else '  ✗ LỆCH'}")
        out += self.notes
        out.append(
            ("CHẠY THỬ (đã rollback, chưa ghi gì)" if self.dry_run else "ĐÃ GHI")
            + (" — khớp toàn bộ" if self.ok else " — CÓ LỆCH")
        )
        return out


# ---------------- tiện ích ----------------


def _raw_table(table: Table, metadata: MetaData, name: str | None = None, only: set[str] | None = None) -> Table:
    """Bản sao bảng với kiểu mã hóa (TypeDecorator chuyên mã hóa) thay bằng kiểu lưu trữ gốc: đọc/ghi nguyên chuỗi.
    `only`: chỉ giữ các cột này (cột bản mới thêm mà nguồn chưa có -> để mặc định ở đích)."""
    cols = []
    for c in table.columns:
        if only is not None and c.name not in only:
            continue
        typ = c.type
        if isinstance(typ, TypeDecorator) and type(typ).__name__.startswith("Encrypted"):
            typ = Text() if isinstance(typ.impl, Text) else String()
        cols.append(Column(c.name, typ, primary_key=c.primary_key, key=c.key))
    raw = Table(name or table.name, metadata, *cols)
    # bản sao không mang khóa ngoại: ghi lại cột tự tham chiếu từ bảng gốc (vd khách giới thiệu khách)
    raw.info["self_ref"] = [fk.parent.name for fk in table.foreign_keys if fk.column.table is table]
    return raw


def _self_ref_columns(table: Table) -> list[str]:
    return list(table.info.get("self_ref", []))


def _count(conn: Connection, table: Table) -> int:
    return conn.execute(select(func.count()).select_from(table)).scalar_one()


def _copy_table(src: Connection, dst: Connection, s_table: Table, d_table: Table) -> int:
    """Chép theo lô. Cột tự tham chiếu (vd khách giới thiệu khách) để trống rồi cập nhật sau để không vướng FK."""
    self_ref = _self_ref_columns(d_table)
    pk = [c.name for c in d_table.primary_key.columns]
    pending: list[dict] = []
    copied = 0
    common = [c.name for c in d_table.columns if c.name in s_table.c]
    result = src.execution_options(stream_results=True).execute(
        select(*[s_table.c[n] for n in common]).order_by(*[s_table.c[n] for n in pk if n in s_table.c])
    )
    while rows := result.fetchmany(BATCH):
        batch = []
        for row in rows:
            data = dict(row._mapping)
            for col in self_ref:
                if data.get(col) is not None:
                    pending.append({**{k: data[k] for k in pk}, col: data[col]})
                    data[col] = None
            batch.append(data)
        dst.execute(d_table.insert(), batch)
        copied += len(batch)
    for item in pending:
        col = next(k for k in item if k not in pk)
        cond = [d_table.c[k] == item[k] for k in pk]
        dst.execute(update(d_table).where(*cond).values({col: item[col]}))
    return copied


def _reset_sequences(dst: Connection, tables: Iterable[Table]) -> None:
    """Postgres: chèn id tường minh không đẩy sequence -> đặt lại để bản ghi mới không trùng id."""
    if dst.dialect.name != "postgresql":
        return
    for t in tables:
        for c in t.primary_key.columns:
            seq = dst.execute(text("select pg_get_serial_sequence(:t, :c)"), {"t": t.name, "c": c.name}).scalar()
            if seq:
                dst.execute(
                    text(
                        f'select setval(:seq, coalesce((select max("{c.name}") from "{t.name}"), 1), '  # noqa: S608
                        f'(select max("{c.name}") from "{t.name}") is not null)'
                    ),
                    {"seq": seq},
                )


def _ensure_empty(dst: Connection, tables: Iterable[Table], seeded: set[str] = frozenset()) -> None:
    """Đích phải trống. Bảng `seeded` (migration tự chèn dữ liệu mặc định, vd danh mục nền tảng) được xóa để
    thay bằng bản của nguồn — chỉ khi mọi bảng còn lại đều trống (tức database thật sự mới)."""
    tables = list(tables)
    busy = [t.name for t in tables if t.name not in seeded and _count(dst, t)]
    if not busy:
        for t in reversed(tables):
            if t.name in seeded:
                dst.execute(t.delete())
        return
    if busy:
        raise TransferError(
            "Database đích đã có dữ liệu ở: " + ", ".join(busy) + ". Chỉ chuyển vào database mới tạo (chưa chạy app)."
        )


def _run(dst_engine: Engine, dry_run: bool, body: Callable[[Connection], TransferReport]) -> TransferReport:
    with dst_engine.connect() as dst:
        trans = dst.begin()
        try:
            if dst.dialect.name == "sqlite":
                dst.exec_driver_sql("PRAGMA defer_foreign_keys=ON")
            report = body(dst)
            report.dry_run = dry_run
            if dry_run or not report.ok:
                trans.rollback()
                if not report.ok and not dry_run:
                    report.notes.append("Số liệu lệch -> đã rollback, đích không bị thay đổi.")
            else:
                trans.commit()
        except BaseException:
            trans.rollback()
            raise
    return report


# ---------------- bot Telegram -> shop_* ----------------


def readonly_engine(url: str) -> Engine:
    """Engine chỉ đọc cho database nguồn. URL async của bot (asyncpg) được đổi sang driver đồng bộ."""
    url = url.replace("+asyncpg", "+psycopg").replace("+aiosqlite", "")
    if url.startswith("postgresql://"):
        url = url.replace("postgresql://", "postgresql+psycopg://", 1)
    if url.startswith("postgresql"):
        return create_engine(url, connect_args={"options": "-c default_transaction_read_only=on"})
    if url.startswith("sqlite:///"):
        path = url.removeprefix("sqlite:///")
        return create_engine("sqlite://", creator=lambda: sqlite3.connect(f"file:{path}?mode=ro", uri=True))
    raise TransferError(f"Không hỗ trợ database nguồn: {url.split(':', 1)[0]}")


def import_shop(source_url: str, dst_engine: Engine, *, dry_run: bool = False) -> TransferReport:
    from app.modules.shop.db.base import Base as ShopBase

    src_engine = readonly_engine(source_url)
    try:
        with src_engine.connect() as src:
            names = set(inspect(src).get_table_names())
            if "alembic_version" not in names:
                raise TransferError("Database nguồn không có alembic_version — có đúng là database của bot?")
            rev = src.execute(text("select version_num from alembic_version")).scalar()
            if rev != SHOP_SOURCE_REVISION:
                raise TransferError(
                    f"Database bot đang ở migration {rev}, cần {SHOP_SOURCE_REVISION}. "
                    "Cập nhật bot lên bản mới nhất (git pull + alembic upgrade head) rồi chạy lại."
                )
            src_meta, dst_meta = MetaData(), MetaData()
            pairs = []
            new_to_old = {v: k for k, v in SHOP_TABLES.items()}
            for d in ShopBase.metadata.sorted_tables:
                if d.name not in new_to_old:
                    continue  # bảng chỉ có ở XenMetaTool (vd shop_link_tokens): bot cũ không có dữ liệu
                old = new_to_old[d.name]
                if old not in names:
                    raise TransferError(f"Database nguồn thiếu bảng {old}")
                src_cols = {c["name"] for c in inspect(src).get_columns(old)}
                pairs.append((_raw_table(d, src_meta, old, only=src_cols), _raw_table(d, dst_meta)))

            def body(dst: Connection) -> TransferReport:
                _ensure_empty(dst, [d for _, d in pairs])
                report = TransferReport()
                for s, d in pairs:
                    report.tables.append(TableResult(s.name, d.name, _count(src, s), _copy_table(src, dst, s, d)))
                _reset_sequences(dst, [d for _, d in pairs])
                for new, col in SHOP_SUMS:
                    s_tab = next(s for s, d in pairs if d.name == new)
                    d_tab = next(d for _, d in pairs if d.name == new)
                    a = src.execute(select(func.coalesce(func.sum(s_tab.c[col]), 0))).scalar_one()
                    b = dst.execute(select(func.coalesce(func.sum(d_tab.c[col]), 0))).scalar_one()
                    report.sums.append((f"{new}.{col}", int(a), int(b)))
                report.notes.append(
                    "Nhớ: hàng trong kho được chép nguyên dạng mã hóa -> app mới phải dùng đúng "
                    "STOCK_ENCRYPTION_KEY của bot."
                )
                return report

            return _run(dst_engine, dry_run, body)
    finally:
        src_engine.dispose()


# ---------------- XenMetaTool desktop (SQLite) -> database hiện tại ----------------


def _xenmeta_tables() -> list[Table]:
    from sqlmodel import SQLModel

    from app.modules import import_all_models

    import_all_models()
    return [t for t in SQLModel.metadata.sorted_tables if not t.name.startswith("shop_")]


def _upgrade_copy(path: Path) -> None:
    """Nâng schema của BẢN SAO file SQLite lên mới nhất (Alembic), file gốc không bị chạm."""
    from alembic import command

    from app.db.migrate import alembic_config

    cfg = alembic_config()
    cfg.set_main_option("sqlalchemy.url", f"sqlite:///{path}")
    engine = create_engine(f"sqlite:///{path}")
    try:
        with engine.begin() as conn:
            cfg.attributes["connection"] = conn
            command.upgrade(cfg, "head")
    finally:
        engine.dispose()


def _migration_seeded_tables(workdir: Path, tables: list[Table]) -> set[str]:
    """Bảng nào migration tự chèn dữ liệu: migrate 1 database trống tạm rồi xem bảng nào có dòng."""
    probe = workdir / "probe.db"
    _upgrade_copy(probe)
    engine = create_engine(f"sqlite:///{probe}")
    try:
        with engine.connect() as c:
            return {t.name for t in tables if _count(c, t)}
    finally:
        engine.dispose()


def import_xenmeta(sqlite_path: str | Path, dst_engine: Engine, *, dry_run: bool = False) -> TransferReport:
    path = Path(sqlite_path)
    if not path.is_file():
        raise TransferError(f"Không thấy file {path}")
    with tempfile.TemporaryDirectory(prefix="xenmeta-import-") as tmp:
        copy = Path(tmp) / "source.db"
        # sqlite backup API: bản chụp nhất quán kể cả khi app desktop đang mở (WAL)
        with sqlite3.connect(f"file:{path}?mode=ro", uri=True) as s, sqlite3.connect(copy) as d:
            s.backup(d)
        _upgrade_copy(copy)
        src_engine = create_engine(f"sqlite:///{copy}")
        try:
            tables = _xenmeta_tables()
            src_meta, dst_meta = MetaData(), MetaData()
            pairs = [(_raw_table(t, src_meta), _raw_table(t, dst_meta)) for t in tables]
            seeded = _migration_seeded_tables(Path(tmp), [d for _, d in pairs])
            with src_engine.connect() as src:

                def body(dst: Connection) -> TransferReport:
                    _ensure_empty(dst, [d for _, d in pairs], seeded)
                    report = TransferReport()
                    for s, d in pairs:
                        report.tables.append(TableResult(s.name, d.name, _count(src, s), _copy_table(src, dst, s, d)))
                    _reset_sequences(dst, [d for _, d in pairs])
                    report.notes.append(
                        "Nhớ: mật khẩu/secret được chép nguyên dạng mã hóa -> server phải dùng đúng secret.key "
                        "của app desktop (XENMETA_SECRET_KEY hoặc XENMETA_SECRET_KEY_FILE)."
                    )
                    return report

                return _run(dst_engine, dry_run, body)
        finally:
            src_engine.dispose()
