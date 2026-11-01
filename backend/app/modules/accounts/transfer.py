"""Account files: JSON and CSV, both ways. Pure conversion — nothing here touches the database."""

import csv
import io
import json
from dataclasses import dataclass, field
from typing import Any

from app.core.errors import AppError
from app.modules.accounts.models import Account
from app.modules.accounts.platforms import CREDENTIAL_KINDS

FIELDS = (
    "platform",
    "email",
    "plan",
    "state",
    "usage",
    "lifecycle",
    "used_since",
    "synced_at",
    "validity",
    "status_reason",
    "expires_at",
    "checked_at",
    "last_alive_at",
    "check_error",
    "tags",
    "note",
    "category",
)
REQUIRED_COLUMNS = {"platform", "email"}
FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


def to_row(a: Account, categories: dict[str, str], credentials: dict[str, str] | None = None) -> dict[str, Any]:
    row = a.model_dump(mode="json", include=set(FIELDS))
    row["category"] = categories.get(a.category_id or "")
    if credentials is not None:
        row["credentials"] = credentials
    return row


# ---- writing ----


def dump_json(rows: list[dict[str, Any]]) -> bytes:
    return json.dumps({"version": 1, "accounts": rows}, ensure_ascii=False, indent=2).encode()


def _guard(value: Any) -> Any:
    """Spreadsheets run a cell starting with `=` as a formula: an apostrophe keeps it text. `_unguard` undoes it."""
    if isinstance(value, str) and value.startswith((*FORMULA_START, "'")):
        return f"'{value}"
    return value


def _unguard(value: str) -> str:
    return value[1:] if value.startswith("'") and value[1:].startswith((*FORMULA_START, "'")) else value


def dump_csv(rows: list[dict[str, Any]], with_secrets: bool) -> bytes:
    kinds = CREDENTIAL_KINDS if with_secrets else ()
    out = io.StringIO(newline="")
    writer = csv.DictWriter(out, fieldnames=[*FIELDS, *kinds])
    writer.writeheader()
    for row in rows:
        secrets = row.get("credentials", {})
        cells = {**{k: row[k] for k in FIELDS}, **{k: secrets.get(k) for k in kinds}}
        cells["tags"] = ";".join(row["tags"])
        writer.writerow({k: _guard(v) for k, v in cells.items()})
    return out.getvalue().encode("utf-8-sig")  # the BOM makes Excel read it as UTF-8


def dump_lines(rows: list[dict[str, Any]], with_secrets: bool) -> bytes:
    """`email|password|totp_secret|...` in a fixed order, blanks kept so columns line up. Accounts only: no statuses."""
    kinds = CREDENTIAL_KINDS if with_secrets else ()
    lines = []
    for r in rows:
        secrets = r.get("credentials", {})
        lines.append("|".join([r["email"], *(secrets.get(k, "") for k in kinds)]))
    return ("\n".join(lines) + "\n").encode()


# ---- reading ----


@dataclass
class ParsedFile:
    rows: list[tuple[int, dict[str, Any]]]  # (line in a CSV / position in a JSON list, raw values)
    ignored_columns: list[str] = field(default_factory=list)


def _bad_file(detail: str) -> AppError:
    return AppError(422, detail, "invalid_import_file")


def _parse_json(content: str) -> ParsedFile:
    try:
        data = json.loads(content)
    except ValueError as e:
        raise _bad_file("This is not a valid JSON file") from e
    items = data.get("accounts") if isinstance(data, dict) else data
    if not isinstance(items, list):
        raise _bad_file('Expected a list of accounts, or an object with an "accounts" list')
    known = {*FIELDS, "credentials"}
    ignored = {k for item in items if isinstance(item, dict) for k in item} - known
    # a row that isn't an object is reported by validation like any other bad row
    rows = [(i, item if isinstance(item, dict) else {"_": item}) for i, item in enumerate(items, start=1)]
    return ParsedFile(rows, sorted(ignored))


def _parse_csv(content: str) -> ParsedFile:
    reader = csv.DictReader(io.StringIO(content, newline=""))
    try:
        columns = [c.strip() for c in reader.fieldnames or []]
        if not REQUIRED_COLUMNS <= set(columns):
            raise _bad_file("The first line must name the columns, including platform and email")
        reader.fieldnames = columns
        rows = []
        for raw in reader:
            # a blank cell means "not given", so an update never wipes a value
            cells = {k: _unguard(v) for k, v in raw.items() if k in columns and isinstance(v, str) and v != ""}
            credentials = {k: cells.pop(k) for k in CREDENTIAL_KINDS if k in cells}
            rows.append((reader.line_num, {**cells, "credentials": credentials} if credentials else cells))
    except csv.Error as e:
        raise _bad_file("This CSV file could not be read") from e
    return ParsedFile(rows, sorted(set(columns) - {*FIELDS, *CREDENTIAL_KINDS}))


def _parse_lines(content: str, columns: list[str], separator: str, platform: str) -> ParsedFile:
    """No quoting in this format: a separator inside a value shifts the cells after it, so that row shows up as bad."""
    rows = []
    longest = 0
    for number, line in enumerate(content.lstrip("﻿").splitlines(), start=1):
        if not line.strip():
            continue
        cells = [c.strip() for c in line.split(separator)]
        longest = max(longest, len(cells))
        row: dict[str, Any] = {"platform": platform}
        credentials: dict[str, str] = {}
        notes: list[str] = []
        for column, cell in zip(columns, cells, strict=False):
            if not cell or column == "ignore":
                continue
            if column in CREDENTIAL_KINDS:
                credentials[column] = cell
            elif column == "note":
                notes.append(cell)
            else:
                row[column] = cell
        if credentials:
            row["credentials"] = credentials
        if notes:
            row["note"] = " | ".join(notes)
        rows.append((number, row))
    # cells past the last named column would otherwise vanish silently
    return ParsedFile(rows, [f"#{i}" for i in range(len(columns) + 1, longest + 1)])


def parse(content: str, fmt: str, columns: list[str], separator: str, platform: str | None) -> ParsedFile:
    if fmt == "json":
        return _parse_json(content)
    if fmt == "lines":
        return _parse_lines(content, columns, separator, platform or "")
    return _parse_csv(content)
