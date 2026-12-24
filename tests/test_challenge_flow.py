"""The Camoufox wait on a challenge page, and the cookies of the request after a solve."""

import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from fixtures.target import CHALLENGE
from test_audit_cloudflare import FakePage, use_page

from pyscrap import cloudflare, fetch

SPANISH = (
    CHALLENGE.decode()
    .replace("Just a moment...", "Un momento…")
    .replace("Verifying you are human.", "Verificando que es humano.")
)


class SpanishChallenge(FakePage):
    """A challenge with a Spanish title that never ends."""

    async def evaluate(self, expression: str) -> str:
        return "Un momento…"


async def test_camoufox_waits_for_a_challenge_with_a_title_in_another_language(monkeypatch):
    use_page(monkeypatch, SpanishChallenge(SPANISH))
    started = time.monotonic()
    with pytest.raises(fetch.FetchError) as error:
        await cloudflare.browse("http://example.com/", {}, started + 0.5)
    assert error.value.kind == fetch.CHALLENGE
    assert time.monotonic() - started >= 0.5


async def test_a_page_with_the_cloudflare_bot_script_is_not_a_challenge(monkeypatch):
    # Cloudflare also adds this script to pages that passed.
    page = '<p>ok</p><script src="/cdn-cgi/challenge-platform/scripts/jsd/main.js"></script>'
    use_page(monkeypatch, FakePage(page))
    result = await cloudflare.browse("http://example.com/", {}, time.monotonic() + 2)
    assert (result.status, result.text) == (200, page)


@pytest.fixture
def echo():
    """A target that records each Cookie line of each request."""
    lines: list[list[str]] = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            lines.append(self.headers.get_all("Cookie") or [])
            self.send_response(200)
            self.send_header("Content-Length", "2")
            self.end_headers()
            self.wfile.write(b"ok")

        def log_message(self, *args) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}/", lines
    server.shutdown()
    server.server_close()


async def test_the_clearance_and_the_request_cookies_go_in_one_cookie_line(echo):
    url, lines = echo
    clearance = cloudflare.Clearance("127.0.0.1", {"cf_clearance": "c"}, "ua", time.time() + 600)
    cloudflare._clearances.append(clearance)
    deadline = time.monotonic() + 5
    await cloudflare._http_with_clearance(url, "127.0.0.1", {"cookie": "a=1"}, deadline, None)
    assert lines == [["a=1; cf_clearance=c"]]
