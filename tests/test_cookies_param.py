"""The ScrapingBee cookies param."""

import socket
from urllib.parse import quote

import pytest
from fixtures.target import TargetServer
from test_ignored_params import get

from pyscrap import cloudflare, guard
from pyscrap.config import settings
from pyscrap.params import MAX_COOKIES, ParamError, parse_scrape_params

URL = "https://example.com/"


@pytest.mark.parametrize(
    ("raw", "header"),
    [
        ("a=1", "a=1"),
        ("a=1;b=2", "a=1; b=2"),
        (" a = 1 ; ; b=x=y ;", "a=1; b=x=y"),
        ("a=1,domain=example.com;b=2,path=/,expires=0", "a=1; b=2"),
        ("a=", "a="),
        ('t="q v"', 't="q v"'),
        ("", None),
    ],
)
def test_cookies_take_the_scrapingbee_format(raw, header):
    p = parse_scrape_params({"url": URL, "cookies": raw})
    assert (p.cookies, p.ignored) == (header, ())


@pytest.mark.parametrize("raw", ["novalue", "=1", "a b=1", "a=1\r\nX: y", "a=café", "a\x00=1"])
def test_cookies_that_are_not_valid_are_refused_with_no_value_in_the_message(raw):
    with pytest.raises(ParamError, match=r"^cookies must be name=value pairs") as caught:
        parse_scrape_params({"url": URL, "cookies": raw})
    assert raw not in str(caught.value)


def test_cookies_have_a_length_cap():
    assert parse_scrape_params({"url": URL, "cookies": "a=" + "v" * (MAX_COOKIES - 2)}).cookies
    with pytest.raises(ParamError, match=f"^cookies is longer than {MAX_COOKIES} characters$"):
        parse_scrape_params({"url": URL, "cookies": "a=" + "v" * (MAX_COOKIES - 1)})


# --- The cookies go only to the origin of url ------------------------------------------


@pytest.fixture
def other():
    """A second target. It has another port, so it is another origin."""
    server = TargetServer().start()
    yield server
    server.stop()


def cookie_of(server: TargetServer, path: str) -> list[str | None]:
    """The Cookie header of each request for `path`."""
    hits = [r["headers"] for r in server.requests if r["path"] == path]
    return [{k.lower(): v for k, v in h.items()}.get("cookie") for h in hits]


def test_a_plain_redirect_to_another_origin_gets_no_cookie(target, other):
    back = quote(f"{target.url}/html")
    url = f"{target.url}/redirect?to={quote(f'{other.url}/redirect?to={back}')}"
    response = get({"url": url, "render_js": "false", "cookies": "a=1;b=2"})
    assert response.status_code == 200
    assert cookie_of(target, "/redirect") == ["a=1; b=2"]
    assert cookie_of(other, "/redirect") == [None]
    # The redirect comes back to the origin of url, so the cookies go again.
    assert cookie_of(target, "/html") == ["a=1; b=2"]


@pytest.mark.browser
@pytest.mark.parametrize("browser", ["chromium", "camoufox"])
def test_a_browser_redirect_to_another_origin_gets_no_cookie(target, other, browser):
    if browser == "camoufox":
        cloudflare.mark_stealth_host("127.0.0.1")
    url = f"{target.url}/redirect?to={other.url}/html"
    response = get({"url": url, "render_js": "true", "cookies": "a=1"})
    assert "Hello fixture" in response.text
    assert cookie_of(other, "/html") == [None]
    # Camoufox sends no forwarded header, and the answer says so.
    camoufox = browser == "camoufox"
    assert cookie_of(target, "/redirect") == [None if camoufox else "a=1"]
    assert ("spb-ignored-params" in response.headers) is camoufox


@pytest.fixture
def named(monkeypatch):
    """Give each server a host name. The guard is on, so that Chromium loads the script."""
    monkeypatch.setenv("PYSCRAP_ALLOW_PRIVATE", "false")
    settings.cache_clear()

    async def resolve(host: str) -> list[str]:
        if not host.endswith(".localhost"):
            raise socket.gaierror(f"unknown host {host}")
        return ["127.0.0.1"]

    monkeypatch.setattr(guard, "resolve", resolve)
    monkeypatch.setattr(guard, "is_global", lambda addresses: addresses == ["127.0.0.1"])
    return lambda server, name: server.url.replace("127.0.0.1", f"{name}.localhost")


@pytest.mark.browser
def test_a_script_of_another_origin_gets_no_cookie(target, other, named):
    url = f"{named(target, 'site')}/embed?src={named(other, 'cdn')}/script.js"
    assert get({"url": url, "render_js": "true", "cookies": "a=1"}).status_code == 200
    assert cookie_of(target, "/embed") == ["a=1"]
    assert cookie_of(other, "/script.js") == [None]
