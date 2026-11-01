import pytest
from sqlmodel import delete, select

from app.db import session_scope
from app.modules.accounts.models import Account, AccountCategory, AccountType, PlatformDef
from app.modules.accounts.platforms import PLATFORMS


@pytest.fixture(autouse=True)
def restore(client):
    """Each test may reshape the catalog; put back what the migration seeded."""
    with session_scope() as s:
        s.exec(delete(Account))
        platforms = [p.model_dump() for p in s.exec(select(PlatformDef)).all()]
        types = [t.model_dump() for t in s.exec(select(AccountType)).all()]
        s.commit()
    yield
    from app.modules.accounts import catalog

    with session_scope() as s:
        s.exec(delete(Account))
        s.exec(delete(AccountCategory))
        s.exec(delete(PlatformDef))
        s.exec(delete(AccountType))
        s.add_all(PlatformDef(**p) for p in platforms)
        s.add_all(AccountType(**t) for t in types)
        s.commit()
        catalog.reload(s)


ACME = {"key": "acme", "label": "Acme AI", "color": "#f43f5e", "credentials": ["password", "api_key"], "position": 99}


def platform_list(client):
    return {p["key"]: p for p in client.get("/api/accounts/platforms").json()}


def add(client, **body):
    r = client.post("/api/accounts", json={"platform": "grok", "email": "a@example.com", **body})
    assert r.status_code == 200, r.text
    return r.json()


# ---- platforms ----


def test_seeded_from_the_old_defaults(client):
    listed = platform_list(client)
    assert list(listed)[:2] == ["chatgpt", "cursor"]
    assert listed["chatgpt"]["url"] == "https://chatgpt.com"
    assert [a["id"] for a in listed["chatgpt"]["actions"]] == ["check"]
    types = client.get("/api/accounts/catalog").json()["types"]
    assert [t["key"] for t in types] == ["free", "premium", "api_key"]


def test_a_new_platform_works_everywhere_at_once(client):
    assert client.post("/api/accounts/catalog/platforms", json=ACME).status_code == 200
    assert "acme" in PLATFORMS
    assert platform_list(client)["acme"]["label"] == "Acme AI"
    add(client, platform="acme", credentials={"api_key": "k"})
    assert client.get("/api/accounts/counts").json()["acme"] == 1
    # only what it was given
    bad = {"platform": "acme", "email": "b@example.com", "credentials": {"cookie": "c"}}
    assert client.post("/api/accounts", json=bad).status_code == 422


def test_editing_a_plugin_platform_keeps_its_actions(client):
    body = {"key": "chatgpt", "label": "GPT", "color": "#000000", "credentials": ["password", "api_key"]}
    assert client.put("/api/accounts/catalog/platforms/chatgpt", json=body).status_code == 200
    p = platform_list(client)["chatgpt"]
    assert p["label"] == "GPT" and p["credentials"] == ["password", "api_key"]
    assert [a["id"] for a in p["actions"]] == ["check"]


def test_the_key_never_changes(client):
    body = {**ACME, "key": "other"}
    client.post("/api/accounts/catalog/platforms", json=ACME)
    client.put("/api/accounts/catalog/platforms/acme", json=body)
    assert "acme" in platform_list(client) and "other" not in platform_list(client)


def test_platform_in_use_cannot_be_deleted(client):
    client.post("/api/accounts/catalog/platforms", json=ACME)
    a = add(client, platform="acme")
    r = client.delete("/api/accounts/catalog/platforms/acme")
    assert r.status_code == 409 and r.json()["code"] == "catalog_in_use"
    client.delete(f"/api/accounts/{a['id']}")
    assert client.delete("/api/accounts/catalog/platforms/acme").json() == {"ok": True}
    assert "acme" not in platform_list(client)
    assert client.delete("/api/accounts/catalog/platforms/acme").status_code == 404


@pytest.mark.parametrize(
    "bad",
    [
        {"key": "Has Space"},
        {"key": ""},
        {"color": "red"},
        {"label": "  "},
        {"url": "javascript:alert(1)"},
        {"billing_url": "file:///c:/x"},
        {"credentials": ["nope"]},
    ],
)
def test_platform_input_is_checked(client, bad):
    assert client.post("/api/accounts/catalog/platforms", json={**ACME, **bad}).status_code == 422


def test_duplicate_key_is_refused(client):
    client.post("/api/accounts/catalog/platforms", json=ACME)
    r = client.post("/api/accounts/catalog/platforms", json=ACME)
    assert r.status_code == 409 and r.json()["code"] == "catalog_exists"


# ---- types ----


def test_type_lifecycle(client):
    body = {"key": "team", "label": "TEAM", "color": "#112233"}
    assert add(client).get("plan") == "free"
    assert (
        client.post("/api/accounts", json={"platform": "grok", "email": "b@example.com", "plan": "team"}).status_code
        == 422
    )

    assert client.post("/api/accounts/catalog/types", json=body).status_code == 200
    a = add(client, email="b@example.com", plan="team")
    assert a["plan"] == "team"

    assert client.put("/api/accounts/catalog/types/team", json={**body, "label": "Team+"}).json()["label"] == "Team+"
    assert client.delete("/api/accounts/catalog/types/team").status_code == 409
    client.delete(f"/api/accounts/{a['id']}")
    assert client.delete("/api/accounts/catalog/types/team").json() == {"ok": True}


# ---- categories ----


def category(client, platform="chatgpt", name="Plus"):
    r = client.post("/api/accounts/catalog/categories", json={"platform": platform, "name": name})
    assert r.status_code == 200, r.text
    return r.json()


def test_category_belongs_to_one_platform(client):
    plus = category(client)
    a = add(client, platform="chatgpt", category_id=plus["id"])
    assert a["category_id"] == plus["id"]

    wrong = {"platform": "grok", "email": "b@example.com", "category_id": plus["id"]}
    r = client.post("/api/accounts", json=wrong)
    assert r.status_code == 422 and r.json()["code"] == "invalid_category"
    assert client.post("/api/accounts", json={**wrong, "category_id": "nope"}).status_code == 422

    grok = add(client, email="c@example.com")
    assert client.patch(f"/api/accounts/{grok['id']}", json={"category_id": plus["id"]}).status_code == 422


def test_same_name_is_fine_on_another_platform(client):
    category(client, "chatgpt", "Plus")
    category(client, "grok", "Plus")
    r = client.post("/api/accounts/catalog/categories", json={"platform": "grok", "name": "Plus"})
    assert r.status_code == 409 and r.json()["code"] == "catalog_exists"
    r = client.post("/api/accounts/catalog/categories", json={"platform": "nope", "name": "Plus"})
    assert r.status_code == 422


def test_patch_sets_clears_and_keeps(client):
    plus = category(client)
    a = add(client, platform="chatgpt")
    url = f"/api/accounts/{a['id']}"
    assert client.patch(url, json={"category_id": plus["id"]}).json()["category_id"] == plus["id"]
    assert client.patch(url, json={"note": "x"}).json()["category_id"] == plus["id"]  # left out: kept
    assert client.patch(url, json={"category_id": None}).json()["category_id"] is None  # null: cleared


def test_bulk_category(client):
    plus = category(client)
    a = add(client, platform="chatgpt", email="a@example.com")
    b = add(client, platform="chatgpt", email="b@example.com")
    g = add(client, email="g@example.com")
    ids = [a["id"], b["id"]]
    assert client.post("/api/accounts/bulk-update", json={"ids": ids, "category_id": plus["id"]}).json()["updated"] == 2
    assert {x["category_id"] for x in client.get("/api/accounts?platform=chatgpt").json()} == {plus["id"]}
    # all or nothing: an account of another platform refuses the whole request
    r = client.post("/api/accounts/bulk-update", json={"ids": [g["id"]], "category_id": plus["id"]})
    assert r.status_code == 422
    assert client.post("/api/accounts/bulk-update", json={"ids": ids, "note": "x"}).json()["updated"] == 2
    assert {x["category_id"] for x in client.get("/api/accounts?platform=chatgpt").json()} == {plus["id"]}


def test_deleting_a_category_keeps_its_accounts(client):
    plus = category(client)
    a = add(client, platform="chatgpt", category_id=plus["id"], credentials={"password": "pw"})
    assert client.delete(f"/api/accounts/catalog/categories/{plus['id']}").json() == {"ok": True}
    after = client.get("/api/accounts").json()[0]
    assert after["id"] == a["id"] and after["category_id"] is None and after["credentials"] == ["password"]


def test_deleting_a_platform_takes_its_categories(client):
    client.post("/api/accounts/catalog/platforms", json=ACME)
    category(client, "acme", "X")
    client.delete("/api/accounts/catalog/platforms/acme")
    assert client.get("/api/accounts/catalog").json()["categories"] == []


def test_rename_and_move(client):
    plus = category(client)
    url = f"/api/accounts/catalog/categories/{plus['id']}"
    assert client.put(url, json={"platform": "chatgpt", "name": "Pro"}).json()["name"] == "Pro"
    assert client.put(url, json={"platform": "grok", "name": "Pro"}).status_code == 422


# ---- files ----


@pytest.mark.parametrize("fmt", ["csv", "json"])
def test_category_survives_a_file_by_name(client, fmt):
    plus = category(client)
    add(client, platform="chatgpt", category_id=plus["id"])
    content = client.post("/api/accounts/export", json={"format": fmt}).content.decode("utf-8-sig")
    assert "Plus" in content
    with session_scope() as s:
        s.exec(delete(Account))
        s.commit()
    assert client.post("/api/accounts/import", json={"format": fmt, "content": content}).json()["created"] == 1
    assert client.get("/api/accounts").json()[0]["category_id"] == plus["id"]


def test_lines_can_name_a_category_and_unknown_ones_are_row_errors(client):
    plus = category(client)
    body = {
        "format": "lines",
        "platform": "chatgpt",
        "columns": ["email", "category", "plan"],
        "content": "a@example.com|Plus|premium\nb@example.com|Nope|free\nc@example.com||vip\n",
    }
    p = client.post("/api/accounts/import/preview", json=body).json()
    assert (p["new"], p["invalid"]) == (1, 2)
    assert "Nope" in p["errors"][0]["message"] and "vip" in p["errors"][1]["message"]
    assert client.post("/api/accounts/import", json=body).json()["created"] == 1
    a = client.get("/api/accounts").json()[0]
    assert a["category_id"] == plus["id"] and a["plan"] == "premium"


def test_update_by_file_keeps_a_category_it_does_not_mention(client):
    plus = category(client)
    add(client, platform="chatgpt", category_id=plus["id"])
    body = {"format": "csv", "content": "platform,email,note\nchatgpt,a@example.com,hi\n", "on_duplicate": "update"}
    assert client.post("/api/accounts/import", json=body).json()["updated"] == 1
    a = client.get("/api/accounts").json()[0]
    assert a["note"] == "hi" and a["category_id"] == plus["id"]


# ---- who may ----


def test_only_catalog_managers_can_change_it(client, make_user):
    for who in (make_user(["viewer"]), make_user(["user"])):
        assert who.get("/api/accounts/catalog").status_code == 200  # everyone reads, for the forms
        assert who.post("/api/accounts/catalog/platforms", json=ACME).status_code == 403
        assert who.put("/api/accounts/catalog/platforms/grok", json={**ACME, "key": "grok"}).status_code == 403
        assert who.delete("/api/accounts/catalog/platforms/grok").status_code == 403
        assert (
            who.post("/api/accounts/catalog/types", json={"key": "x", "label": "X", "color": "#000000"}).status_code
            == 403
        )
        assert who.post("/api/accounts/catalog/categories", json={"platform": "grok", "name": "X"}).status_code == 403
