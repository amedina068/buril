"""The transport that served the page, also when a plain fetch opens Camoufox for a challenge."""

import time

from test_audit_cloudflare import FakePage, use_page

from pyscrap import cloudflare, fetch, requestlog
from pyscrap.params import parse_scrape_params
from pyscrap.scrape import run_scrape


async def test_a_camoufox_page_says_that_camoufox_served_it(monkeypatch):
    use_page(monkeypatch, FakePage())
    result = await cloudflare.browse("http://example.com/", {}, time.monotonic() + 5)
    assert result.transport == "camoufox"


async def test_a_plain_fetch_that_camoufox_served_lists_the_cookies_as_ignored(target, monkeypatch):
    async def browse(url, headers, deadline, **options) -> fetch.Result:
        return fetch.Result(200, url, b"ok", "text/html", "ok", transport="camoufox")

    monkeypatch.setattr(cloudflare, "is_challenge", lambda result: True)
    monkeypatch.setattr(cloudflare, "browse", browse)
    rows = []
    monkeypatch.setattr(requestlog, "put", rows.append)
    params = {"url": f"{target.url}/html", "render_js": "false", "cookies": "a=1"}
    outcome = await run_scrape(parse_scrape_params(params), {}, "env:1", database=None)
    assert outcome.response.headers["spb-ignored-params"] == "cookies"
    assert (outcome.transport, rows[0]["transport"]) == ("camoufox", "camoufox")
