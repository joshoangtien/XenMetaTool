import csv
import io
import json

import pytest
from sqlmodel import delete

from app.db import session_scope
from app.modules.accounts.models import Account
from app.modules.accounts.transfer import _guard, _unguard

KEEP_OUT = ("id",)  # a new row gets a new id; everything else must come back


@pytest.fixture(autouse=True)
def empty(client):
    def wipe():
        with session_scope() as s:
            s.exec(delete(Account))
            s.commit()
        client.get("/api/accounts/counts")

    wipe()
    yield
    wipe()


def add(client, **body):
    r = client.post("/api/accounts", json={"platform": "grok", "email": "a@example.com", **body})
    assert r.status_code == 200, r.text
    return r.json()


def export(client, **body):
    r = client.post("/api/accounts/export", json=body)
    assert r.status_code == 200, r.text
    return r


def import_(client, fmt, content, **body):
    return client.post("/api/accounts/import", json={"format": fmt, "content": content, **body})


def preview(client, fmt, content):
    r = client.post("/api/accounts/import/preview", json={"format": fmt, "content": content})
    assert r.status_code == 200, r.text
    return r.json()


def snapshot(client):
    """Every account with every secret, without the ids that change on import."""
    rows = []
    for a in client.get("/api/accounts").json():
        secrets = {k: client.get(f"/api/accounts/{a['id']}/credentials/{k}").json()["value"] for k in a["credentials"]}
        rows.append({**{k: v for k, v in a.items() if k not in KEEP_OUT}, "secrets": secrets})
    return sorted(rows, key=lambda r: (r["platform"], r["email"]))


def wipe_accounts():
    with session_scope() as s:
        s.exec(delete(Account))
        s.commit()


def seed(client):
    add(client, platform="grok", email="plain@example.com", credentials={"password": "=1+1"}, plan="premium")
    add(
        client,
        platform="chatgpt",
        email="tokens@example.com",
        credentials={"password": "p,\"w\n'x", "access_token": "at-Ünï", "refresh_token": "-rt", "session_token": "'s"},
    )
    add(client, platform="gemini", email="oauth@example.com")
    with session_scope() as s:
        a = s.get(Account, next(x["id"] for x in client.get("/api/accounts").json() if x["platform"] == "gemini"))
        a.check_error, a.validity, a.usage, a.state, a.lifecycle = '=boom, "quoted"', "invalid", 42, "locked", "paid"
        s.add(a)
        s.commit()


@pytest.mark.parametrize("fmt", ["json", "csv"])
def test_export_then_import_into_an_empty_db_loses_nothing(client, fmt):
    seed(client)
    before = snapshot(client)
    content = export(client, format=fmt, include_secrets=True).content.decode("utf-8-sig")

    wipe_accounts()
    assert client.get("/api/accounts").json() == []

    p = preview(client, fmt, content)
    assert (p["total"], p["new"], p["duplicates"], p["invalid"]) == (3, 3, 0, 0)
    assert client.get("/api/accounts").json() == []  # a preview writes nothing

    r = import_(client, fmt, content).json()
    assert r == {"created": 3, "updated": 0, "skipped": 0, "invalid": 0}
    assert snapshot(client) == before


@pytest.mark.parametrize("fmt", ["json", "csv"])
def test_export_leaves_secrets_out_by_default(client, fmt):
    add(client, credentials={"password": "hunter2"})
    body = export(client, format=fmt).text
    assert "hunter2" not in body and "credentials" not in body and "password" not in body
    assert "a@example.com" in body


def test_export_scope(client):
    a = add(client, platform="grok", email="a@example.com")
    add(client, platform="kiro", email="b@example.com")
    assert len(export(client, format="json").json()["accounts"]) == 2
    assert [x["email"] for x in export(client, format="json", platform="kiro").json()["accounts"]] == ["b@example.com"]
    assert [x["email"] for x in export(client, format="json", ids=[a["id"]]).json()["accounts"]] == ["a@example.com"]


def test_secrets_need_their_own_permission(client, make_user):
    add(client, credentials={"password": "hunter2"})
    v = make_user(["viewer"])
    assert v.post("/api/accounts/export", json={}).status_code == 200
    assert v.post("/api/accounts/export", json={"include_secrets": True}).status_code == 403
    assert v.post("/api/accounts/import", json={"format": "csv", "content": ""}).status_code == 403
    assert v.post("/api/accounts/import/preview", json={"format": "csv", "content": ""}).status_code == 403
    assert make_user(["user"]).post("/api/accounts/export", json={"include_secrets": True}).status_code == 403


def test_csv_cells_cannot_run_as_spreadsheet_formulas(client):
    add(client, credentials={"password": "=HYPERLINK(1)"})
    body = export(client, format="csv", include_secrets=True).content.decode("utf-8-sig")
    row = next(csv.DictReader(io.StringIO(body)))
    assert row["password"] == "'=HYPERLINK(1)"


@pytest.mark.parametrize("value", ["=1", "+1", "-1", "@1", "'", "'=1", "''", "plain", "'plain", "a=1"])
def test_formula_guard_round_trips(value):
    assert _unguard(_guard(value)) == value


CSV = "platform,email,password,plan,nickname\ngrok,a@example.com,new-pw,premium,x\n"


def test_duplicates_are_skipped_by_default(client):
    a = add(client, credentials={"password": "old-pw"})
    p = preview(client, "csv", CSV)
    assert (p["new"], p["duplicates"], p["invalid"]) == (0, 1, 0)
    assert p["ignored_columns"] == ["nickname"]  # a mistyped column must not vanish silently

    assert import_(client, "csv", CSV).json() == {"created": 0, "updated": 0, "skipped": 1, "invalid": 0}
    assert client.get(f"/api/accounts/{a['id']}/credentials/password").json() == {"value": "old-pw"}
    assert client.get("/api/accounts").json()[0]["plan"] == "free"


def test_duplicates_match_whatever_the_case(client):
    add(client, email="MixedCase@example.com")
    assert preview(client, "csv", CSV.replace("a@example.com", "mixedcase@EXAMPLE.com"))["duplicates"] == 1


def test_update_only_touches_what_the_file_gives(client):
    a = add(client, credentials={"password": "old-pw"}, plan="premium")
    with session_scope() as s:
        row = s.get(Account, a["id"])
        row.usage = 77
        s.add(row)
        s.commit()

    # blank password and plan cells: keep them. A new token: add it.
    content = "platform,email,password,plan,session_token\ngrok,a@example.com,,,st\n"
    r = import_(client, "csv", content, on_duplicate="update").json()
    assert r == {"created": 0, "updated": 1, "skipped": 0, "invalid": 0}
    after = client.get("/api/accounts").json()[0]
    assert (after["plan"], after["usage"]) == ("premium", 77)
    assert sorted(after["credentials"]) == ["password", "session_token"]
    assert client.get(f"/api/accounts/{a['id']}/credentials/password").json() == {"value": "old-pw"}


def test_bad_rows_are_reported_and_good_ones_still_import(client):
    content = (
        "platform,email,password,usage\n"
        "grok,good@example.com,topsecret,5\n"
        "nope,a@example.com,topsecret,5\n"
        "grok,not-an-email,topsecret,5\n"
        "grok,b@example.com,topsecret,500\n"
        "grok,good@example.com,topsecret,5\n"
    )
    p = preview(client, "csv", content)
    assert (p["total"], p["new"], p["invalid"]) == (5, 1, 4)
    assert [e["line"] for e in p["errors"]] == [3, 4, 5, 6]
    assert "topsecret" not in json.dumps(p)

    assert import_(client, "csv", content).json()["created"] == 1
    assert [a["email"] for a in client.get("/api/accounts").json()] == ["good@example.com"]


def test_credential_the_platform_does_not_use_is_a_row_error(client):
    p = preview(client, "csv", "platform,email,api_key\ngrok,a@example.com,k\n")
    assert p["invalid"] == 1 and "api_key" in p["errors"][0]["message"]


def test_json_accepts_a_bare_list_and_reports_non_objects(client):
    p = preview(client, "json", json.dumps([{"platform": "grok", "email": "a@example.com", "extra": 1}, 5]))
    assert (p["new"], p["invalid"]) == (1, 1) and p["ignored_columns"] == ["extra"]


@pytest.mark.parametrize(
    ("fmt", "content"),
    [("json", "{not json"), ("json", '{"a": 1}'), ("json", "5"), ("csv", ""), ("csv", "a,b\n1,2\n")],
)
def test_unreadable_files_are_rejected(client, fmt, content):
    r = client.post("/api/accounts/import/preview", json={"format": fmt, "content": content})
    assert r.status_code == 422 and r.json()["code"] == "invalid_import_file"


def test_import_size_is_a_plan_limit(client, make_user):
    rows = "".join(f"grok,u{i}@example.com\n" for i in range(51))
    content = f"platform,email\n{rows}"
    user = make_user(["user"])  # free plan: 50 at once
    assert user.post("/api/accounts/import/preview", json={"format": "csv", "content": content}).json()["limit"] == 50
    assert user.post("/api/accounts/import", json={"format": "csv", "content": content}).status_code == 402
    assert client.get("/api/accounts").json() == []
