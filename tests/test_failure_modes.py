"""Regression tests for failure modes that similar scrapers had: SSRF, secrets, sessions, proxies."""

import logging
import socket
import time
from contextlib import closing

import pytest
from fastapi.testclient import TestClient
from fixtures.cli import run
from fixtures.forward_proxy import ForwardProxy
from fixtures.target import CHALLENGE
from test_audit_cloudflare import FakePage, use_page

from pyscrap import cloudflare, db, fetch, guard, keys, owner, proxies, requestlog
from pyscrap.admin import auth
from pyscrap.config import settings

ORIGIN = {"origin": "http://testserver"}

# --- SSRF: shared address space and local-use NAT64 ----------------------------------


@pytest.mark.parametrize(
    "address",
    ["100.64.0.1", "100.127.255.254", "64:ff9b:1::a00:1", "64:ff9b:1::5db8:d822"],
)
async def test_shared_and_local_nat64_addresses_are_refused(monkeypatch, address):
    monkeypatch.setenv("PYSCRAP_ALLOW_PRIVATE", "false")
    settings.cache_clear()

    async def resolve(host: str) -> list[str]:
        if host != "cgnat.example.com":
            raise socket.gaierror(host)
        return [address]

    monkeypatch.setattr(guard, "resolve", resolve)
    # resolve_public pins the address for curl and for the egress proxy of the browsers.
    with pytest.raises(guard.ForbiddenTarget):
        await guard.resolve_public("cgnat.example.com")
    with pytest.raises(guard.ForbiddenTarget):
        await guard.assert_public("http://cgnat.example.com/")


@pytest.mark.parametrize("host", ["100.64.0.1", "[64:ff9b:1::a00:1]"])
async def test_a_shared_or_local_nat64_ip_in_the_url_is_refused(monkeypatch, host):
    monkeypatch.setenv("PYSCRAP_ALLOW_PRIVATE", "false")
    settings.cache_clear()
    with pytest.raises(guard.ForbiddenTarget, match="is not a public address"):
        await guard.assert_public(f"http://{host}/")


# --- Secrets stay out of the request log, the output and the errors -------------------

SPB_VALUE = "spb-S3CRET-value"
COOKIE_VALUE = "cookie-S3CRET-value"
PROXY_PASSWORD = "proxy-S3CRET-value"


def test_no_secret_reaches_the_request_log_the_output_or_an_error(
    app_client, target, caplog, capfd
):
    caplog.set_level(logging.DEBUG)
    with closing(db.connect(settings().db_path)) as conn:
        api_key = keys.create(conn, "crawler")["key"]
    headers = {"Spb-Authorization": f"Bearer {SPB_VALUE}", "Spb-Cookie": f"spb={SPB_VALUE}"}
    errors = []

    def get(url: str, **extra: str) -> None:
        params = {"api_key": api_key, "url": url, "render_js": "false", "forward_headers": "true"}
        params |= {"cookies": f"sid={COOKIE_VALUE}"} | extra
        response = app_client.get("/api/v1/", params=params, headers=headers)
        if response.status_code != 200:
            errors.append(response.text)

    get(f"{target.url}/html")
    get(f"{target.url}/redirect?to=http://127.0.0.1:1/")
    get("http://127.0.0.1:1/")
    get(f"{target.url}/slow?s=2", timeout="1000")
    get(f"{target.url}/html", cookies=f"bad value={COOKIE_VALUE}")
    # From here on, each request goes through a proxy that does not answer.
    dead_proxy = f"http://proxyuser:{PROXY_PASSWORD}@127.0.0.1:1"
    app_client.portal.call(proxies.add, app_client.app.state.db, "standard", dead_proxy)
    get(f"{target.url}/html")
    app_client.portal.call(requestlog.drain)

    with closing(db.connect(settings().db_path)) as conn:
        rows = conn.execute("SELECT * FROM request_log").fetchall()
    assert len(rows) == 5  # The bad cookies param gets a 400 before the log.
    assert len(errors) == 5
    # httpx is the test client. It logs the request URL of the test, not a server line.
    server_logs = [r.getMessage() for r in caplog.records if not r.name.startswith("httpx")]
    out, err = capfd.readouterr()
    texts = {"request log": repr(rows), "logs": repr(server_logs), "output": out + err}
    texts["errors"] = repr(errors)
    for secret in (api_key, SPB_VALUE, COOKIE_VALUE, PROXY_PASSWORD):
        for where, text in texts.items():
            assert secret not in text, f"a secret is in the {where}"


# --- Sessions end on owner:reset and on a password change -----------------------------


def setup(client: TestClient, password: str) -> str:
    """Create the owner. Return the session cookie of the setup."""
    body = {"token": owner.new_token(settings().data_dir), "password": password}
    assert client.post("/admin/api/setup", json=body, headers=ORIGIN).status_code == 204
    return client.cookies[auth.COOKIE]


def session_status(client: TestClient, cookie: str) -> int:
    client.cookies.clear()
    client.cookies.set(auth.COOKIE, cookie)
    return client.get("/admin/api/session").status_code


def test_a_password_change_ends_the_sessions_of_the_old_password(app_client, capsys):
    old = setup(app_client, "first password")
    # pyscrap has no password form. The owner changes the password with owner:reset and setup.
    assert run(capsys, "owner:reset")[0] == 0
    new = setup(app_client, "second password")
    assert (session_status(app_client, old), session_status(app_client, new)) == (401, 204)
    login = {"password": "first password"}
    assert app_client.post("/admin/api/login", json=login, headers=ORIGIN).status_code == 401


def test_log_out_ends_the_sessions_on_all_devices(app_client):
    first = setup(app_client, "first password")
    login = {"password": "first password"}
    assert app_client.post("/admin/api/login", json=login, headers=ORIGIN).status_code == 204
    second = app_client.cookies[auth.COOKIE]
    assert app_client.post("/admin/api/logout", headers=ORIGIN).status_code == 204
    assert (session_status(app_client, first), session_status(app_client, second)) == (401, 401)


# --- A proxy user name with quotes, newlines and @ ------------------------------------


@pytest.mark.parametrize(
    "userinfo",
    [
        "a@b:password1",  # curl reads the host after the first @, Python after the last @.
        "user:pass@word1",
        "us\ner:password1",
        "us%0Aer:password1",  # curl decodes the user name and refuses the newline.
        "user:pass%0D%0Aword1",
    ],
)
async def test_a_proxy_user_name_that_curl_reads_another_way_is_refused(database, userinfo):
    with pytest.raises(proxies.ProxyURLError) as error:
        await proxies.add(database, "bad", f"http://{userinfo}@127.0.0.1:3128")
    assert "password1" not in str(error.value)
    assert await proxies.list_proxies(database) == []


@pytest.mark.parametrize(
    ("username", "encoded"), [("us\"er'", "us\"er'"), ("a@b", "a%40b"), ("u:x", "u%3Ax")]
)
async def test_curl_sends_a_user_name_with_quotes_or_an_encoded_at(
    database, target, username, encoded
):
    proxy = ForwardProxy(username, "password1")
    try:
        url = f"http://{encoded}:password1@127.0.0.1:{proxy.port}"
        proxy_id = await proxies.add(database, "odd", url)
        [row] = await proxies.list_proxies(database)
        assert row.display == f"http://{encoded}:***@127.0.0.1:{proxy.port}"
        site = target.url.replace("127.0.0.1", "site.example.com") + "/html"
        result = await fetch.fetch_http(site, {}, 5, proxy=fetch.Proxy(proxy_id, url))
        assert (result.status, proxy.hits) == (200, 1)
        assert fetch.Proxy(proxy_id, url).playwright()["username"] == username
    finally:
        proxy.stop()


@pytest.mark.browser
@pytest.mark.parametrize(("username", "encoded"), [("us\"er'", "us\"er'"), ("a@b", "a%40b")])
async def test_chromium_sends_a_user_name_with_quotes_or_an_encoded_at(target, username, encoded):
    proxy = ForwardProxy(username, "password1")
    url = f"http://{encoded}:password1@127.0.0.1:{proxy.port}"
    site = target.url.replace("127.0.0.1", "site.example.com") + "/html"
    try:
        await fetch._get_browser()  # A cold launch under load must not use the deadline.
        args = (time.monotonic() + 20, None, 0)
        options = {"block_resources": False, "proxy": fetch.Proxy(1, url)}
        result = await fetch.fetch_browser(site, {}, *args, **options)
        assert (result.status, proxy.hits > 0) == (200, True)
    finally:
        await fetch.close_browser()
        proxy.stop()


# --- A challenge page in another language ---------------------------------------------

LOCALIZED = (
    CHALLENGE.decode()
    .replace('lang="en-US"', 'lang="es"')
    .replace("Just a moment...", "Un momento…")
    .replace("Verifying you are human. This may take a few seconds.", "Verificando que es humano.")
)


def test_a_challenge_page_in_another_language_is_a_challenge():
    assert "Just a moment" not in LOCALIZED
    result = fetch.Result(403, "http://example.com/", LOCALIZED.encode(), "text/html", LOCALIZED)
    assert cloudflare.is_challenge(result)


class LocalizedChallengePage(FakePage):
    """Camoufox shows a challenge in Spanish that never ends."""

    async def evaluate(self, expression: str) -> str:
        return "Un momento…"


@pytest.mark.xfail(
    reason="The Camoufox wait reads only the English title of the challenge.", strict=True
)
async def test_camoufox_waits_for_a_challenge_page_in_another_language(monkeypatch):
    use_page(monkeypatch, LocalizedChallengePage(LOCALIZED))
    with pytest.raises(fetch.FetchError) as error:
        await cloudflare.browse("http://example.com/", {}, time.monotonic() + 0.5)
    assert error.value.kind == fetch.CHALLENGE
