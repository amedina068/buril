"""The browser life cycle: the install check, the recycle, and the deep health check."""

import asyncio
import os
import time
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace

import pytest

from buril import cli, fetch
from buril.config import Settings, settings

# --- The Chromium install check -------------------------------------------------------


@pytest.mark.parametrize(("shell", "full", "present"), [(1, 0, True), (0, 1, False), (0, 0, False)])
def test_status_finds_the_headless_shell_that_a_launch_uses(
    tmp_path, monkeypatch, shell, full, present
):
    # Playwright names the full Chromium. A headless launch uses the shell of the same build.
    chrome = tmp_path / "chromium-1234/chrome-linux64/chrome"
    binary = tmp_path / "chromium_headless_shell-1234/chrome-headless-shell-linux64"
    for path, wanted in ((chrome, full), (binary / "chrome-headless-shell", shell)):
        if wanted:
            path.parent.mkdir(parents=True)
            path.touch()

    async def playwright_chromium() -> str:
        return str(chrome)

    monkeypatch.setattr(cli, "_playwright_chromium", playwright_chromium)
    assert cli.chromium_present(Settings()) is present
    assert cli.chromium_present(Settings(chromium_path=str(tmp_path / "none"))) is False
    assert cli.chromium_present(Settings(chromium_path=str(tmp_path))) is True


# --- The recycle ----------------------------------------------------------------------


class FakeBrowser:
    def __init__(self, **options) -> None:
        self.options, self.closed, self.contexts, self.asked = options, False, [], False
        self.hold = asyncio.Event()  # new_context waits for it.

    def is_connected(self) -> bool:
        return not self.closed

    async def close(self) -> None:
        self.closed = True

    async def new_context(self, **options) -> "FakeBrowser":
        self.asked = True
        await self.hold.wait()
        self.contexts.append(FakeBrowser())
        return self.contexts[-1]


class FakeChromium:
    def __init__(self) -> None:
        self.browsers: list[FakeBrowser] = []
        self.ready = asyncio.Event()  # A launch waits for it.
        self.ready.set()

    async def launch(self, **options) -> FakeBrowser:
        await self.ready.wait()
        self.browsers.append(FakeBrowser(**options))
        return self.browsers[-1]


@pytest.fixture
def chromium(monkeypatch) -> FakeChromium:
    """The real launch code with a fake Playwright."""
    fake = FakeChromium()
    monkeypatch.setattr(fetch, "_playwright", SimpleNamespace(chromium=fake))
    return fake


def use(monkeypatch, **values: object) -> None:
    for name, value in values.items():
        monkeypatch.setenv(f"BURIL_{name.upper()}", str(value))
    settings.cache_clear()


def page(seconds: float = 5):
    return fetch.recycle.page(time.monotonic() + seconds, fetch.TIMEOUT, fetch._get_browser)


def open_page(seconds: float = 5):
    deadline = time.monotonic() + seconds
    return fetch.fetch_browser("http://127.0.0.1/", {}, deadline, None, 0, block_resources=False)


async def soon(check: Callable[[], object]) -> None:
    for _ in range(500):
        if check():
            return
        await asyncio.sleep(0.02)
    pytest.fail("the condition did not come true in 10 s")


async def test_a_due_browser_takes_no_new_page_and_closes_after_its_last_page(
    monkeypatch, chromium
):
    use(monkeypatch, browser_max_pages=2)
    async with page() as first:
        async with page() as again:
            assert again is first
        async with page() as second:
            assert second is not first
        assert not first.closed  # A page of the first browser is still open.
    await soon(lambda: first.closed)
    assert not second.closed
    mark = first.options["env"][fetch.MARK]
    assert f"--{fetch.MARK}={mark}" in first.options["args"]


async def test_an_idle_browser_closes(monkeypatch, chromium):
    use(monkeypatch, browser_idle_seconds=0.05)
    async with page() as first:
        await asyncio.sleep(0.1)
    assert not first.closed  # A browser with a page open is not idle.
    await soon(lambda: first.closed)
    async with page() as second:
        assert second is not first


async def test_a_cancel_during_the_launch_blocks_no_recycle(monkeypatch, chromium):
    use(monkeypatch, browser_idle_seconds=0.05)
    chromium.ready.clear()
    request = asyncio.ensure_future(open_page())
    await asyncio.sleep(0.05)
    request.cancel()
    with pytest.raises(asyncio.CancelledError):
        await request
    chromium.ready.set()  # The launch ends after the cancel.
    await soon(lambda: chromium.browsers and chromium.browsers[0].closed)
    async with asyncio.timeout(1), page() as browser:
        assert browser is not chromium.browsers[0]


async def test_a_cancel_during_new_context_blocks_no_recycle(monkeypatch, chromium):
    use(monkeypatch, browser_max_pages=1)
    request = asyncio.ensure_future(open_page())
    # Wait for new_context. A cancel before it takes no page, so the browser stays open.
    await soon(lambda: chromium.browsers and chromium.browsers[0].asked)
    request.cancel()
    with pytest.raises(asyncio.CancelledError):
        await request
    browser = chromium.browsers[0]
    await soon(lambda: browser.closed)
    browser.hold.set()  # The context comes after the cancel. It closes at once.
    await soon(lambda: browser.contexts and browser.contexts[0].closed)
    assert fetch.recycle.runs == {}


async def test_a_page_past_its_deadline_on_a_due_browser_ends_in_time(monkeypatch, chromium):
    use(monkeypatch, browser_max_pages=1)
    started = time.monotonic()
    with pytest.raises(fetch.FetchError):
        await open_page(0.3)  # new_context never ends.
    assert time.monotonic() - started < 1
    await soon(lambda: chromium.browsers[0].closed)


@pytest.mark.skipif(not Path("/proc/self/stat").exists(), reason="needs /proc")
async def test_a_recycle_kills_the_processes_that_the_close_left():
    # A child with an empty environment belongs to the mark through its parent.
    env = {**os.environ, fetch.MARK: "left"}
    shell = await asyncio.create_subprocess_exec("sh", "-c", "env -i sleep 30 & wait", env=env)
    await soon(lambda: len((fetch.browser_processes() or {}).get("left", [])) == 2)

    async def close_that_leaves_the_processes() -> None:
        pass

    browser = FakeBrowser()
    fetch.recycle.launched(browser, close_that_leaves_the_processes, "left")
    fetch.recycle.retire(browser)
    assert await asyncio.wait_for(shell.wait(), 2) == -9
    await soon(lambda: "left" not in (fetch.browser_processes() or {}))


@pytest.mark.browser
async def test_a_recycled_chromium_leaves_no_process(monkeypatch, target):
    use(monkeypatch, browser_max_pages=2)
    marks: list[str] = []
    launched = fetch.recycle.launched
    monkeypatch.setattr(
        fetch.recycle, "launched", lambda *run: (marks.append(run[2]), launched(*run))
    )
    try:
        for _ in range(3):
            await fetch.fetch_browser(
                f"{target.url}/html", {}, time.monotonic() + 30, None, 0, block_resources=True
            )
        await soon(lambda: marks[0] not in (fetch.browser_processes() or {}))
        assert len(fetch.browser_processes()[marks[1]]) >= 2
    finally:
        await fetch.close_browser()


async def test_a_page_that_does_not_close_gives_the_next_request_a_new_browser(
    monkeypatch, chromium
):
    monkeypatch.setattr(fetch, "CLOSE_SECONDS", 0.05)

    class StuckContext:
        async def close(self) -> None:
            await asyncio.Event().wait()

    async with asyncio.timeout(2), page() as browser:
        await fetch.close_context(StuckContext(), browser, fetch.recycle)
    await soon(lambda: chromium.browsers[0].closed)
    async with asyncio.timeout(2), page() as browser:
        assert browser is not chromium.browsers[0]


async def test_a_page_cannot_open_popups(monkeypatch, chromium):
    async with page():
        assert "--block-new-web-contents" in chromium.browsers[0].options["args"]
