import os
import sqlite3
import subprocess
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent


def alembic(data_dir: Path, *args: str) -> None:
    env = {**os.environ, "XENMETA_DATA_DIR": str(data_dir)}
    command = [sys.executable, "-m", "alembic", *args]
    subprocess.run(command, cwd=BACKEND, env=env, check=True, capture_output=True)  # noqa: S603 — fixed arguments


def test_going_down_and_up_keeps_rows_that_reference_rebuilt_tables(tmp_path):
    """SQLite rebuilds a table in batch mode; with foreign keys on, dropping the old one empties whatever cascades
    from it. These rows are secrets and logs, so a migration in either direction must leave them alone."""
    alembic(tmp_path, "upgrade", "head")
    db = tmp_path / "xenmeta.db"
    with sqlite3.connect(db) as c:
        c.execute(
            "insert into account (id, platform, email, plan, state, usage, lifecycle, used_since, validity, tags, note)"
            " values ('a1', 'grok', 'a@example.com', 'free', 'in_use', 0, 'active', '2026-01-01 00:00:00.000000',"
            " 'unknown', '[]', '')"
        )
        c.execute(
            "insert into account_credential (account_id, kind, value, updated_at)"
            " values ('a1', 'password', 'enc:v1:x', '2026-01-01 00:00:00.000000')"
        )
        c.execute(
            "insert into task"
            " (id, name, job, params, status, progress, created_at, attempt, max_attempts, locks, state)"
            " values ('t1', 'n', 'demo', '{}', 'done', 100, '2026-01-01 00:00:00.000000', 1, 1, '[]', '{}')"
        )
        c.execute("insert into task_log (task_id, seq, line, ts) values ('t1', 1, 'x', '2026-01-01 00:00:00.000000')")

    def counts() -> tuple[int, int]:
        with sqlite3.connect(db) as c:
            secrets = c.execute("select count(*) from account_credential").fetchone()[0]
            logs = c.execute("select count(*) from task_log").fetchone()[0]
        return secrets, logs

    for revision in ("0007", "0006", "0005"):
        alembic(tmp_path, "downgrade", revision)
        assert counts() == (1, 1), revision
    alembic(tmp_path, "upgrade", "head")
    assert counts() == (1, 1)
