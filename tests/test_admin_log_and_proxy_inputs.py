"""The admin API inputs: the log host filter, the proxy country and the status codes."""

import pytest

from buril import db, owner, requestlog
from buril.config import settings

URL = "http://proxyuser:proxy-pw-S3CRET@127.0.0.1:3128"
ROW = {"created_at": "2026-01-15T12:00:00Z", "key_id": None, "key_label": "env:1"}
ROW |= {"host": "example.com", "url": "https://example.com/", "render_js": 0}
ROW |= {"transport": "http", "proxy_id": None, "status": 200, "kind": "ok"}
ROW |= {"duration_ms": 5, "bytes": 10, "error": None}
# PUT replaces the whole proxy, so a PUT body has each field.
EDIT = {"label": "a", "url": None, "country": None, "premium": False, "enabled": True}
REQUIRED = "Field required"


@pytest.fixture
def admin(app_client):
    """An app client with an owner and a session. Each request sends the Origin."""
    app_client.headers.update({"origin": "http://testserver"})
    body = {"token": owner.new_token(settings().data_dir), "password": "twelve chars"}
    assert app_client.post("/admin/api/setup", json=body).status_code == 204
    return app_client


@pytest.mark.parametrize(
    "host",
    [
        "Example.com",
        "EXAMPLE.COM",
        " example.com ",
        "https://example.com/",
        "https://Example.com:8443/path?q=1",
        "example.com.",
        "example.com/",
    ],
)
def test_the_log_host_filter_finds_the_host_in_any_form(admin, host):
    conn = db.connect(settings().db_path)
    rows = [ROW, {**ROW, "host": "other.example.org"}, ROW]
    conn.executemany(requestlog.INSERT, [[r[c] for c in requestlog.COLUMNS] for r in rows])
    conn.commit()
    conn.close()
    ids = [r["id"] for r in admin.get("/admin/api/log", params={"host": host}).json()["rows"]]
    assert ids == [3, 1]


@pytest.mark.parametrize("country", ["1a", "usa", "u", "u1"])
def test_a_bad_proxy_country_gives_422_with_plain_text(admin, country):
    bad = admin.post("/admin/api/proxies", json={"label": "a", "url": URL, "country": country})
    message = {"message": "Use two letters, for example us.", "field": "country"}
    assert (bad.status_code, bad.json()) == (422, message)


def test_a_good_proxy_country_is_stored_in_lowercase(admin):
    added = admin.post("/admin/api/proxies", json={"label": "a", "url": URL, "country": " US "})
    assert (added.status_code, added.json()["country"]) == (201, "us")


def test_a_bad_proxy_url_gives_422_with_the_same_message(admin):
    message = {"message": "The proxy URL must start with http:// or https://", "field": "url"}
    added = admin.post("/admin/api/proxies", json={"label": "a", "url": "ftp://u:p@h"})
    assert (added.status_code, added.json()) == (422, message)
    proxy_id = admin.post("/admin/api/proxies", json={"label": "a", "url": URL}).json()["id"]
    edited = admin.put(f"/admin/api/proxies/{proxy_id}", json=EDIT | {"url": "ftp://h"})
    assert (edited.status_code, edited.json()) == (422, message)


@pytest.mark.parametrize(
    ("label", "message"),
    [
        ("", "Type a label."),
        ("   ", "Type a label."),
        ("x" * 101, "Use 100 characters or fewer."),
        ("a\x07b", "Remove the control and invisible characters from the label."),
        ("a\u202eb", "Remove the control and invisible characters from the label."),
        ("a\u200bb", "Remove the control and invisible characters from the label."),
    ],
)
def test_a_bad_proxy_label_gives_422_with_plain_text(admin, label, message):
    bad = admin.post("/admin/api/proxies", json={"label": label, "url": URL})
    assert (bad.status_code, bad.json()) == (422, {"message": message, "field": "label"})
    proxy_id = admin.post("/admin/api/proxies", json={"label": "a", "url": URL}).json()["id"]
    edited = admin.put(f"/admin/api/proxies/{proxy_id}", json=EDIT | {"label": label})
    assert (edited.status_code, edited.json()) == (422, {"message": message, "field": "label"})


def test_a_proxy_label_of_100_characters_is_stored(admin):
    added = admin.post("/admin/api/proxies", json={"label": "x" * 100, "url": URL})
    assert (added.status_code, added.json()["label"]) == (201, "x" * 100)


def test_a_proxy_edit_with_a_missing_field_gives_422_and_changes_nothing(admin):
    proxy_id = admin.post("/admin/api/proxies", json={"label": "a", "url": URL}).json()["id"]
    path = f"/admin/api/proxies/{proxy_id}"
    assert admin.put(path, json=EDIT | {"enabled": False}).status_code == 200
    renamed = admin.put(path, json={"label": "x"})
    assert (renamed.status_code, renamed.json()["field"]) == (422, "url")
    for field in EDIT:
        body = {name: value for name, value in EDIT.items() if name != field}
        answer = admin.put(path, json=body)
        assert (answer.status_code, answer.json()) == (422, {"message": REQUIRED, "field": field})
    stored = admin.get("/admin/api/proxies").json()[0]
    assert (stored["label"], stored["enabled"]) == ("a", False)


@pytest.mark.parametrize("empty", ["", None])
def test_an_empty_proxy_url_keeps_the_url_and_an_empty_country_means_any(admin, empty):
    added = admin.post("/admin/api/proxies", json={"label": "a", "url": URL, "country": "us"})
    path = f"/admin/api/proxies/{added.json()['id']}"
    edited = admin.put(path, json=EDIT | {"url": empty, "country": empty})
    assert edited.status_code == 200
    assert (edited.json()["display"], edited.json()["country"]) == (added.json()["display"], None)
    any_country = admin.post("/admin/api/proxies", json={"label": "b", "url": URL, "country": ""})
    assert (any_country.status_code, any_country.json()["country"]) == (201, None)


@pytest.mark.parametrize("value", ["yes", "true", 1, 0, None])
def test_a_proxy_flag_that_is_not_a_json_boolean_gives_422(admin, value):
    message = {"message": "Use true or false.", "field": "premium"}
    added = admin.post("/admin/api/proxies", json={"label": "a", "url": URL, "premium": value})
    assert (added.status_code, added.json()) == (422, message)
    proxy_id = admin.post("/admin/api/proxies", json={"label": "a", "url": URL}).json()["id"]
    for field in ("premium", "enabled"):
        edited = admin.put(f"/admin/api/proxies/{proxy_id}", json=EDIT | {field: value})
        assert (edited.status_code, edited.json()) == (422, message | {"field": field})
    assert [row["premium"] for row in admin.get("/admin/api/proxies").json()] == [False]
