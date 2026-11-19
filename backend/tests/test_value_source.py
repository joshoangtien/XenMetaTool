from app.services.value_source import resolve, resolve_tree


def test_custom_and_legacy_string():
    assert resolve("hello") == "hello"
    assert resolve({"mode": "custom", "value": "x"}) == "x"


def test_password_charset_guarantees():
    pw = resolve(
        {
            "mode": "random",
            "kind": "password",
            "length": 16,
            "charset": {"lower": True, "upper": True, "digits": True, "special": True, "icons": False},
        }
    )
    assert len(pw) >= 16
    assert any(c.islower() for c in pw)
    assert any(c.isupper() for c in pw)
    assert any(c.isdigit() for c in pw)
    assert any(c in "!@#$%^&*" for c in pw)


def test_meaningful_name_join():
    spaced = resolve({"mode": "random", "kind": "name", "style": "meaningful", "join": "spaced"})
    assert " " in spaced
    adjacent = resolve({"mode": "random", "kind": "name", "style": "meaningful", "join": "adjacent"})
    assert " " not in adjacent
    assert adjacent.isascii() and adjacent.isalnum()


def test_url_and_email():
    url = resolve({"mode": "random", "kind": "url", "style": "meaningful", "join": "adjacent"})
    assert url.startswith("https://")
    email = resolve({"mode": "random", "kind": "email", "style": "gibberish", "option": "x.io"})
    assert email.endswith("@x.io")


def test_resolve_tree_walks_params():
    tree = {
        "query": [
            {"key": "q", "value": {"mode": "custom", "value": "a"}},
            {"key": "n", "value": {"mode": "random", "kind": "number", "option": "5-5"}},
        ],
        "plain": "keep",
    }
    out = resolve_tree(tree)
    assert out["plain"] == "keep"
    assert out["query"][0]["value"] == "a"
    assert out["query"][1]["value"] == 5


def test_resolve_tree_ignores_mail_create_mode():
    """mail.create uses mode=random|custom|prefix — must not be treated as a ValueSource."""
    params = {
        "mode": "random",
        "domain": "sharklasers.com",
        "local_part": "",
        "prefix": {"mode": "random", "kind": "username", "style": "gibberish", "join": "adjacent"},
    }
    out = resolve_tree(params)
    assert isinstance(out, dict)
    assert out["mode"] == "random"
    assert out["domain"] == "sharklasers.com"
    assert isinstance(out["prefix"], str) and out["prefix"]
