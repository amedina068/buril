"""The deep health check: the browsers, their processes and the server memory, for the owner."""

import json

import httpx
import pytest
from test_admin_auth import ORIGIN, PASSWORD, login

from buril import cli, cloudflare, fetch, owner
from buril.config import settings


@pytest.fixture
def owned(app_client):
    body = {"token": owner.new_token(settings().data_dir), "password": PASSWORD}
    assert app_client.post("/admin/api/setup", json=body, headers=ORIGIN).status_code == 204
    app_client.cookies.clear()
    return app_client


def test_the_deep_check_needs_a_session_and_the_plain_check_does_not(owned):
    assert owned.get("/health?deep=1").status_code == 401
    assert owned.get("/health").json() == {"status": "ok"}
    login(owned)
    assert owned.get("/health").json() == {"status": "ok"}
    body = owned.get("/health?deep=1").json()
    assert body["browsers"] == {"chromium": [], "camoufox": []}
    assert body["server"]["processes"] >= 1
    assert body["server"]["rss_bytes"] > 0


def test_head_gives_the_status_of_get_with_no_body(owned):
    # Some uptime monitors send HEAD.
    plain = owned.head("/health")
    assert (plain.status_code, plain.headers["content-type"]) == (200, "application/json")
    assert owned.head("/health?deep=1").status_code == 401


def test_head_health_sends_no_body_on_the_wire(live_server):
    response = httpx.head(f"{live_server}/health")
    assert (response.status_code, response.content) == (200, b"")


def test_the_deep_check_shows_each_browser_with_its_processes(owned, monkeypatch):
    async def stop() -> None:
        pass

    runs = {object(): fetch._Run(stop, "old", pages=200, open=1, due=True)}
    runs[object()] = fetch._Run(stop, "new", pages=3)
    monkeypatch.setattr(fetch.recycle, "runs", runs)
    monkeypatch.setattr(cloudflare.recycle, "runs", {object(): fetch._Run(stop, "gone")})
    rows = {"server": [(1, 0, 100)], "old": [(2, 0, 10), (3, 0, 20)], "new": [(4, 0, 5)]}
    monkeypatch.setattr(fetch, "browser_processes", lambda: rows)
    login(owned)
    assert owned.get("/health?deep=1").json() == {
        "status": "ok",
        "server": {"processes": 1, "rss_bytes": 100},
        "browsers": {
            "chromium": [
                {"state": "closing", "pages": 200, "in_flight": 1, "processes": 2, "rss_bytes": 30},
                {"state": "open", "pages": 3, "in_flight": 0, "processes": 1, "rss_bytes": 5},
            ],
            "camoufox": [
                {"state": "open", "pages": 0, "in_flight": 0, "processes": 0, "rss_bytes": 0}
            ],
        },
    }
    # Without /proc, the process counts are unknown.
    monkeypatch.setattr(fetch, "browser_processes", lambda: None)
    body = owned.get("/health?deep=1").json()
    assert body["server"] == {"processes": None, "rss_bytes": None}
    assert body["browsers"]["chromium"][1]["processes"] is None


def test_status_counts_the_browser_processes_of_this_data_dir(database, monkeypatch, capsys):
    monkeypatch.setattr(cli, "chromium_present", lambda config: True)
    monkeypatch.setattr(cli, "camoufox_present", lambda: True)
    a, b, other = fetch.new_mark(), fetch.new_mark(), "0123456789abcdef_0"
    rows = {"server": [(1, 0, 2**30)], a: [(2, 0, 2**20)], b: [(3, 0, 2**20), (4, 0, 2**20)]}
    rows[other] = [(5, 0, 2**30)]
    monkeypatch.setattr(fetch, "browser_processes", lambda: rows)
    assert cli.main(["status"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert "browser_processes: 3" in lines
    assert "browser_rss_mb: 3" in lines
    monkeypatch.setattr(fetch, "browser_processes", lambda: None)
    assert cli.main(["status", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)["data"]
    assert (data["browser_processes"], data["browser_rss_mb"]) == (None, None)


def test_the_deep_check_errors_have_the_admin_shape(owned):
    response = owned.get("/health?deep=1")
    assert response.status_code == 401
    assert response.json() == {"message": "Log in first.", "field": ""}
    response = owned.get("/health?deep=abc")
    assert response.status_code == 422
    assert response.json()["field"] == "deep"
    assert set(response.json()) == {"message", "field"}
