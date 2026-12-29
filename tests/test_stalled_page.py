"""A target can stop in the middle of its HTML and keep the connection open.

The browser then never fires DOMContentLoaded. buril must read the page that it has.
"""

import asyncio
import time
from urllib.parse import quote

import pytest
from conftest import TEST_KEY
from fastapi.testclient import TestClient
from playwright.async_api import Error as PlaywrightError
from playwright.async_api import TimeoutError as PlaywrightTimeout

from buril import cloudflare, fetch
from buril.app import create_app


@pytest.fixture(autouse=True)
def short_stall(monkeypatch):
    monkeypatch.setattr(fetch, "STALL_S", 1)


@pytest.mark.browser
def test_chromium_reads_a_page_whose_html_never_ends(target):
    params = {"api_key": TEST_KEY, "url": f"{target.url}/stall", "timeout": "10000"}
    with TestClient(create_app()) as client:
        response = client.get("/api/v1/", params=params)
    assert response.status_code == 200
    assert '<p id="js">rendered by js</p>' in response.text


@pytest.mark.browser
async def test_camoufox_reads_a_page_whose_html_never_ends(target):
    try:  # The shared browser belongs to the loop of this test.
        result = await cloudflare.browse(
            f"{target.url}/stall", {}, time.monotonic() + 30, block_resources=True
        )
    finally:
        await cloudflare.close()
    assert result.status == 200
    assert '<p id="js">rendered by js</p>' in result.text


@pytest.mark.browser
def test_a_script_that_never_loads_keeps_the_wait(target):
    """The parser waits for the script, so the markup stops growing. That is not a stall."""
    url = f"{target.url}/stall?src={quote(target.url + '/hold')}"
    params = {"api_key": TEST_KEY, "url": url, "timeout": "5000"}
    with TestClient(create_app()) as client:
        response = client.get("/api/v1/", params=params)
    assert response.status_code == 500
    assert response.json() == {"message": "The target did not answer in 5 s"}


class FakeResponse:
    request = "document"


class FakePage:
    """A page whose load wait ends with `loaded`, and whose document reads come from `states`.

    The requests in `open_requests` stay open. The document request also stays open.
    """

    def __init__(self, states, loaded=None, open_requests=()) -> None:
        self.states, self.loaded, self.reads = list(states), loaded, 0
        self.open_requests, self.listeners = ["document", *open_requests], {}

    def on(self, event, handler):
        self.listeners[event] = handler

    def remove_listener(self, event, handler):
        assert self.listeners.pop(event) is handler

    async def goto(self, url, wait_until, timeout):
        assert wait_until == "commit"
        for request in self.open_requests:
            self.listeners["request"](request)
        return FakeResponse()

    async def wait_for_load_state(self, state, timeout):
        if isinstance(self.loaded, float):
            await asyncio.sleep(self.loaded)
            raise PlaywrightTimeout("Timeout exceeded.")
        if self.loaded is None:
            await asyncio.Event().wait()
        if isinstance(self.loaded, Exception):
            raise self.loaded

    async def evaluate(self, script):
        self.reads += 1
        state = self.states[min(self.reads, len(self.states)) - 1]
        if isinstance(state, Exception):
            raise state
        return state


async def open_fake(page, state="load"):
    return await fetch.open_page(page, "u", time.monotonic() + 5, fetch.TIMEOUT, state)


async def test_a_document_that_stops_growing_ends_the_wait(monkeypatch):
    monkeypatch.setattr(fetch, "STALL_S", 0.01)
    # A navigation, a page that is loaded but waits for a resource, then a stalled page.
    states = [PlaywrightError("navigated"), ["interactive", 5], ["loading", 9], ["loading", 9]]
    page = FakePage(states)
    assert isinstance(await open_fake(page), FakeResponse)
    assert page.reads >= 4
    assert page.listeners == {}


async def test_an_open_request_keeps_the_wait(monkeypatch):
    monkeypatch.setattr(fetch, "STALL_S", 0.01)
    page = FakePage([["loading", 9]], loaded=0.2, open_requests=["script"])
    with pytest.raises(PlaywrightTimeout):
        await open_fake(page)
    assert page.listeners == {}


@pytest.mark.parametrize("loaded", [True, PlaywrightTimeout("Timeout 5000ms exceeded.")])
async def test_the_load_wait_gives_its_result(loaded):
    page = FakePage([["loading", 1]], loaded)
    if loaded is True:
        assert isinstance(await open_fake(page, "domcontentloaded"), FakeResponse)
    else:
        with pytest.raises(PlaywrightTimeout):
            await open_fake(page, "domcontentloaded")
