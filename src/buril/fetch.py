"""Fetch one target URL: plain HTTP with a Chrome TLS fingerprint, or a real Chromium."""

import asyncio
import contextlib
import hashlib
import logging
import os
import re
import secrets
import signal
import time
from collections.abc import AsyncGenerator, Awaitable, Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal, Protocol, cast
from urllib.parse import unquote, urljoin, urlsplit, urlunsplit

from curl_cffi import CurlECode, CurlError, CurlOpt
from curl_cffi.requests import AsyncSession, CookieTypes
from curl_cffi.requests import Response as CurlResponse
from curl_cffi.requests.exceptions import Timeout as CurlTimeout
from playwright.async_api import (
    Browser,
    BrowserContext,
    Page,
    Playwright,
    Request,
    Response,
    Route,
    WebSocketRoute,
    async_playwright,
)
from playwright.async_api import Error as PlaywrightError
from playwright.async_api import TimeoutError as PlaywrightTimeout

from . import charset, egress
from .config import settings
from .guard import (  # noqa: F401 (re-exports)
    HOST_CACHE_MAX,
    _host_ok,
    assert_public,
    public_addresses,
    resolve,
    resolve_public,
)
from .guard import ForbiddenTarget as ForbiddenTarget  # noqa: PLC0414 - a re-export for mypy
from .redact import redact

log = logging.getLogger("buril.fetch")

MAX_REDIRECTS = 10
# A larger target body is a fetch error. Each redirect hop has this cap.
MB, MAX_BODY_BYTES = egress.MB, egress.MAX_BODY_BYTES
# ScrapingBee blocks these resource types when block_resources is true (its default).
BLOCKED_TYPES = {"image", "media", "font", "stylesheet"}
# Routing and framing headers. A forward does not copy them, and neither does a Proxy-* name.
NOT_FORWARDED = {"host", "content-length", "transfer-encoding", "connection", "keep-alive", "te"}
NOT_FORWARDED |= {"trailer", "upgrade"}


# The outcome kinds. FetchError.kind and request_log.kind use the same words.
OK, TARGET_ERROR, BLOCKED = "ok", "target_error", "blocked"
TIMEOUT, CHALLENGE = "timeout", "challenge"
# The pool cannot serve the scrape: no proxy matches, or a proxy cannot be decrypted.
PROXY_ERROR = "proxy_error"


class FetchError(Exception):
    """The target could not be read. The API answers 500.

    `kind` is TIMEOUT, CHALLENGE, or TARGET_ERROR. It selects the error message.
    `via` is the label of the proxy that the failed request went through, or "".
    """

    def __init__(self, message: str, kind: str = TARGET_ERROR, via: str = "") -> None:
        super().__init__(message)
        self.kind, self.via = kind, via


class BadSelector(FetchError):
    """Playwright cannot parse the wait_for selector. The API answers 400."""


@dataclass(frozen=True)
class Proxy:
    """A user proxy. `id` keys the Cloudflare clearances. `url` can hold a password."""

    id: int
    url: str = field(repr=False)  # The repr is in logs and tracebacks, so it has no password.
    label: str = field(default="", compare=False)  # It names the proxy in an error text.

    def hide(self, text: str) -> str:
        """Replace the proxy password in `text` with ***, so a proxy URL shows `user:***@host`."""
        password = urlsplit(self.url).password
        for secret in {password, unquote(password)} if password else ():
            text = text.replace(secret, "***")
        return text

    def anonymize(self, text: str) -> str:
        """Hide the password, and replace the proxy host and port with the label."""
        parts, label = urlsplit(self.url), self.label or "proxy"
        for name in (parts.netloc.rpartition("@")[2], parts.hostname):
            if name:
                whole = rf"(?<![\w.-]){re.escape(name)}(?![\w-])"  # Not a part of a longer name.
                text = re.sub(whole, lambda _: label, text, flags=re.IGNORECASE)
        return self.hide(text)

    def playwright(self) -> dict[str, str]:
        """The `proxy` option of a Playwright context."""
        parts = urlsplit(self.url)
        server = f"{parts.scheme}://{parts.netloc.rpartition('@')[2]}"
        return {
            "server": server,
            "username": unquote(parts.username or ""),
            "password": unquote(parts.password or ""),
        }


# "Page.goto: " before a Playwright reason. The libcurl text around a curl reason.
_PLAYWRIGHT_CALL = re.compile(r"^\w+\.\w+: ")
_CURL_TEXT = re.compile(r"^Failed to perform, | See https://curl\.se/\S+ first for more details\.$")


def wrap_error(
    exc: Exception, timeout_kind: str = TIMEOUT, proxy: Proxy | None = None
) -> FetchError:
    """Make a one-line FetchError from a curl_cffi or Playwright error.

    A timeout gets `timeout_kind`. The Playwright call log after the first line is not kept.
    """
    kind = timeout_kind if isinstance(exc, CurlTimeout | PlaywrightTimeout) else TARGET_ERROR
    message = str(exc).strip().split("\n", 1)[0]
    if isinstance(exc, PlaywrightError):
        message = _PLAYWRIGHT_CALL.sub("", message)
    elif isinstance(exc, CurlError):
        message = _CURL_TEXT.sub("", message)
    else:
        message = f"{type(exc).__name__}: {message}"
    via = proxy.label if proxy else ""
    return FetchError(proxy.anonymize(message) if proxy else message, kind, via)


async def check_target(url: str) -> list[str]:
    """Run the guard. Return the checked addresses, or [] when the guard is off.

    A host with no address is a fetch error (500), so a proxy never resolves a name
    that the guard did not check. A private address is a ForbiddenTarget (400).
    """
    await assert_public(url)
    if settings().allow_private:
        return []
    host = urlsplit(url).hostname or ""
    addresses = await public_addresses(host)
    if not addresses:
        raise FetchError(f"the host {host} has no address")
    return addresses


def ms_left(deadline: float, kind: str = TIMEOUT) -> float:
    """Return the ms until `deadline` (time.monotonic). Raise a FetchError of `kind` after it."""
    left = (deadline - time.monotonic()) * 1000
    if left <= 0:
        raise FetchError("the request deadline passed", kind)
    return left


async def until[*Ts, T](
    deadline: float | None, step: Callable[[*Ts], Awaitable[T]], *args: *Ts
) -> T:
    """Await `step(*args)`. At `deadline`, cancel it and raise a timeout FetchError.

    With no deadline, the step can wait with no limit.
    """
    if deadline is None:
        return await step(*args)
    try:
        async with asyncio.timeout(ms_left(deadline) / 1000):
            return await step(*args)
    except TimeoutError:
        raise FetchError("the request deadline passed", TIMEOUT) from None


@contextlib.asynccontextmanager
async def slot(
    lock: asyncio.Lock | asyncio.Semaphore, deadline: float | None
) -> AsyncGenerator[None]:
    """Hold `lock`. Wait for it only until `deadline`."""
    await until(deadline, lock.acquire)
    try:
        yield
    finally:
        lock.release()


class _Closable(Protocol):
    async def close(self) -> None: ...


async def within[C: _Closable](
    deadline: float, kind: str, step: Callable[..., Awaitable[C]], *args: object, **kwargs: object
) -> C:
    """Await a browser step that has no timeout. A page or context that comes too late is closed."""
    timeout = ms_left(deadline, kind) / 1000  # Past the deadline, the step does not start.
    return await _bounded(asyncio.ensure_future(step(*args, **kwargs)), timeout, kind, _close_late)


def _close_late[C: _Closable](task: asyncio.Future[C]) -> None:
    """Close the page or context of a step that ended after its deadline."""
    if not task.cancelled() and task.exception() is None:
        _keep(asyncio.ensure_future(task.result().close()))


async def ready[T](deadline: float, kind: str, get_browser: Callable[[], Awaitable[T]]) -> T:
    """Wait for the shared browser until `deadline`. A late cold launch goes on for the next request."""
    timeout = ms_left(deadline, kind) / 1000
    return await _bounded(asyncio.ensure_future(get_browser()), timeout, kind, _read_error)


async def _bounded[T](
    task: asyncio.Future[T], timeout: float, kind: str, late: Callable[[asyncio.Future[T]], object]
) -> T:
    """Await `task` until `timeout`. After a timeout or a cancel, the task goes on, and `late` gets it."""
    _keep(task)
    try:
        done, _ = await asyncio.wait([task], timeout=timeout)
    except asyncio.CancelledError:
        task.add_done_callback(late)
        raise
    if not done:
        task.add_done_callback(late)
        raise FetchError("the request deadline passed", kind)
    return task.result()


def _read_error(task: asyncio.Future[Any]) -> None:
    """Read the error of a late task, so that asyncio does not log it with a traceback."""
    _ = task.cancelled() or task.exception()


# The steps that go on after a deadline. The event loop keeps only a weak reference to a task.
_background: set[asyncio.Future[Any]] = set()


def _keep(task: asyncio.Future[Any]) -> None:
    """Hold a strong reference to `task` until it ends."""
    _background.add(task)
    task.add_done_callback(_background.discard)


@dataclass
class Result:
    status: int
    url: str
    content: bytes
    content_type: str
    text: str | None = None
    initial_status: int = 0  # The status of the first answer of a redirect chain.
    transport: str | None = None  # The browser that served the page. None: the picked transport.

    def __post_init__(self) -> None:
        self.initial_status = self.initial_status or self.status


# --- Politeness ---------------------------------------------------------------

_host_locks: dict[str, asyncio.Lock] = {}
_host_last: dict[str, float] = {}


async def wait_turn(host: str, deadline: float | None = None) -> None:
    """Keep at least `per_host_interval` seconds between two starts on one host.

    A turn that comes after `deadline` is a timeout FetchError.
    """
    _forget_old_turns()
    lock = _host_locks.setdefault(host, asyncio.Lock())
    try:
        await until(deadline, _take_turn, host, lock)
    finally:
        if host not in _host_last and not lock.locked():
            del _host_locks[host]  # A first turn that did not start keeps no lock.


async def _take_turn(host: str, lock: asyncio.Lock) -> None:
    async with lock:
        gap = settings().per_host_interval - (time.monotonic() - _host_last.get(host, 0.0))
        if gap > 0:
            await asyncio.sleep(gap)
        # Insert again at the end, so the oldest turn is always first.
        _host_last.pop(host, None)
        _host_last[host] = time.monotonic()


def _forget_old_turns() -> None:
    """Forget the oldest hosts whose interval is over. Leave room for one more host under HOST_CACHE_MAX.

    A host with a held lock stays, because its holder moves it to the end.
    """
    now, interval = time.monotonic(), settings().per_host_interval
    while _host_last:
        host = next(iter(_host_last))
        if now - _host_last[host] < interval and len(_host_last) < HOST_CACHE_MAX:
            return
        if (lock := _host_locks.get(host)) and lock.locked():
            return
        del _host_last[host]
        _host_locks.pop(host, None)


def forwardable(name: str) -> bool:
    """Return False for a routing or framing header, which a forward must not copy."""
    name = name.lower()
    return name not in NOT_FORWARDED and not name.startswith(("proxy-", ":"))


# --- Plain HTTP ---------------------------------------------------------------

_http_slots: asyncio.Semaphore | None = None


async def fetch_http(
    url: str,
    headers: dict[str, str],
    timeout: float,
    cookies: CookieTypes | None = None,
    impersonate: str = "chrome",
    proxy: Proxy | None = None,
) -> Result:
    global _http_slots
    _http_slots = _http_slots or asyncio.Semaphore(settings().http_concurrency)

    deadline = time.monotonic() + timeout  # One deadline for all the redirects.
    async with (
        slot(_http_slots, deadline),
        AsyncSession(impersonate=impersonate, cookies=cookies) as session,
    ):
        current, first_status = url, 0
        for _ in range(MAX_REDIRECTS + 1):
            # The forwarded headers are for the target origin. Another origin gets none.
            sent = headers if same_origin(current, url) else {}
            response = await _send(session, current, sent, deadline, proxy)
            first_status = first_status or response.status_code
            location = response.headers.get("location")
            if response.status_code in (301, 302, 303, 307, 308) and location:
                current = _next_hop(current, location)
                continue

            # The answer of buril sends this header, and a header must be latin-1.
            content_type = response.headers.get("content-type") or ""
            content_type = content_type.encode("latin-1", "ignore").decode("latin-1")
            text = None
            if name := charset.of_page(content_type, response.content):
                text = response.content.decode(name, "replace")
                # With no charset here, the answer of buril says UTF-8.
                content_type = content_type and f"{content_type.rstrip('; ')}; charset={name}"
            elif is_text(content_type):
                text = response.text
            return Result(
                status=response.status_code,
                url=browser_form(current),
                content=response.content,
                content_type=content_type,
                text=text,
                initial_status=first_status,
            )
        raise FetchError(f"more than {MAX_REDIRECTS} redirects")


def _next_hop(url: str, location: str) -> str:
    """The URL of a redirect. A raw space becomes %20, as in a browser."""
    try:
        return urljoin(url, location.replace(" ", "%20"))
    except ValueError:
        raise FetchError("the target sent a redirect that is not a valid URL") from None


async def _send(
    session: AsyncSession[CurlResponse],
    url: str,
    headers: dict[str, str],
    deadline: float,
    proxy: Proxy | None,
    method: str = "GET",
    data: bytes | None = None,
) -> CurlResponse:
    """Send one request with no redirect. curl connects only to the address that the guard checked."""
    addresses = await until(deadline, check_target, url)
    # With a proxy, the proxy resolves the name, so there is no pin.
    pin = _pin(url, [] if proxy else addresses)
    # curl stops a body past the cap, also a chunked body with no Content-Length.
    session.curl_options = {**pin, CurlOpt.MAXFILESIZE_LARGE: MAX_BODY_BYTES}
    left = ms_left(deadline) / 1000  # Before the try, so it stays a timeout.
    try:
        return await session.request(
            # curl_cffi sends any method name. Its type lists only the common names.
            method,  # type: ignore[arg-type]
            url,
            headers=headers,
            data=data,
            timeout=left,
            allow_redirects=False,
            proxy=proxy.url if proxy else None,
        )
    except Exception as exc:  # curl_cffi raises one class per curl error
        if getattr(exc, "code", None) == CurlECode.FILESIZE_EXCEEDED:
            raise too_large() from exc
        raise wrap_error(exc, proxy=proxy) from exc


def too_large() -> FetchError:
    return FetchError(f"the target sent more than {MAX_BODY_BYTES // MB} MB")


def encode_page(html: str) -> bytes:
    """Return the page HTML as UTF-8. A page larger than MAX_BODY_BYTES is a FetchError."""
    # A str has at most as many characters as bytes, so a long str fails before the copy.
    if len(html) > MAX_BODY_BYTES or len(content := html.encode()) > MAX_BODY_BYTES:
        raise too_large()
    return content


def _pin(url: str, addresses: list[str]) -> dict[CurlOpt, list[str]]:
    """Make curl connect only to the checked addresses, so a second DNS answer has no effect."""
    parts = urlsplit(url)
    host = parts.hostname or ""
    if not addresses or addresses == [host]:
        return {}  # The guard is off, or the host is an IP address.
    port = parts.port or (443 if parts.scheme == "https" else 80)
    ips = ",".join(f"[{a}]" if ":" in a else a for a in addresses)
    return {CurlOpt.RESOLVE: [f"{host}:{port}:{ips}"]}


def browser_form(url: str) -> str:
    """Return the URL as a browser shows it: an empty path becomes "/"."""
    parts = urlsplit(url)
    return url if parts.path else urlunsplit(parts._replace(path="/"))


def same_origin(url: str, target: str) -> bool:
    """Return True when both URLs have the same scheme, host name and port. Case does not count."""
    a, b = urlsplit(url), urlsplit(target)
    port_a, port_b = (p.port or {"http": 80, "https": 443}.get(p.scheme) for p in (a, b))
    return (a.scheme, a.hostname, port_a) == (b.scheme, b.hostname, port_b)


def is_text(content_type: str) -> bool:
    ct = content_type.lower()
    return ct == "" or ct.startswith("text/") or "json" in ct or "xml" in ct or "javascript" in ct


# --- Browser recycle ----------------------------------------------------------

# A launch puts MARK=<id> in the browser environment and command line, to find its processes.
# The id starts with the instance id, so that each service on a host finds only its own browsers.
MARK, CLOSE_SECONDS = "BURIL_BROWSER", 10
_MARKED = re.compile(rb"BURIL_BROWSER=(\w+)")
Row = tuple[int, int, int]  # A process: pid, start time, RSS bytes.


def instance() -> str:
    """The id of this instance: a hash of the absolute data dir."""
    return hashlib.sha256(str(settings().data_dir.resolve()).encode()).hexdigest()[:16]


def new_mark() -> str:
    """A browser mark for one launch: the instance id, then a random part."""
    return f"{instance()}_{secrets.token_hex(8)}"


def _stat(pid: int) -> list[bytes]:
    """The fields of /proc/<pid>/stat after the process name."""
    return Path(f"/proc/{pid}/stat").read_bytes().rsplit(b")", 1)[1].split()


def browser_processes() -> dict[str, list[Row]] | None:
    """Group the processes by browser mark. "server" is this process. None without /proc.

    A process belongs to a mark when its command line or environment holds the mark, or
    when its parent belongs to it.
    """
    if not Path("/proc/self/stat").exists():
        return None
    page = os.sysconf("SC_PAGE_SIZE")
    parents: dict[int, int] = {}
    rows: dict[int, Row] = {}
    marks = {os.getpid(): "server"}
    for pid in (int(entry.name) for entry in Path("/proc").iterdir() if entry.name.isdigit()):
        try:
            fields = _stat(pid)
            parents[pid], rows[pid] = int(fields[1]), (pid, int(fields[19]), int(fields[21]) * page)
            text = b"".join(
                Path(f"/proc/{pid}/{name}").read_bytes() for name in ("cmdline", "environ")
            )
        except (OSError, IndexError, ValueError):  # The process ended, or another user owns it.
            continue
        if found := _MARKED.search(text):
            marks.setdefault(pid, found[1].decode())
    groups: dict[str, list[Row]] = {}
    for pid, row in rows.items():
        owner = pid
        while owner not in marks and owner in parents:
            owner = parents[owner]
        if owner in marks:
            groups.setdefault(marks[owner], []).append(row)
    return groups


def usage(groups: dict[str, list[Row]] | None, mark: str) -> dict[str, int | None]:
    """The process count and the RSS bytes of `mark`. Both are None without /proc."""
    if groups is None:
        return {"processes": None, "rss_bytes": None}
    rows = groups.get(mark, [])
    return {"processes": len(rows), "rss_bytes": sum(row[2] for row in rows)}


def _kill(rows: list[Row]) -> None:
    """Kill each process that still runs. A pid with another start time is another process."""
    for pid, start, _ in rows:
        with contextlib.suppress(OSError, IndexError, ValueError):
            if int(_stat(pid)[19]) == start:
                os.kill(pid, signal.SIGKILL)


@dataclass(eq=False)
class _Run:
    """One launched browser."""

    stop: Callable[[], Awaitable[object]]
    mark: str
    pages: int = 0
    open: int = 0
    due: bool = False  # It takes no new page, and it closes after its last page.


class Recycle:
    """Close a shared browser after `browser_max_pages` pages, or when it is idle.

    A browser that is due takes no new page and closes when its last page ends. No
    request waits for another request, so a cancelled request cannot block a recycle.
    """

    def __init__(self) -> None:
        self.runs: dict[Browser, _Run] = {}
        self.timer: asyncio.TimerHandle | None = None

    def launched(self, browser: Browser, stop: Callable[[], Awaitable[object]], mark: str) -> None:
        self.runs[browser] = _Run(stop, mark)
        self._idle(browser)

    def due(self, browser: Browser) -> bool:
        """Return True when `browser` must not take a new page."""
        return browser not in self.runs or self.runs[browser].due

    @contextlib.asynccontextmanager
    async def page(
        self, deadline: float, kind: str, get: Callable[[], Awaitable[Browser]]
    ) -> AsyncGenerator[Browser]:
        """Lend the browser of `get` for one page. Wait for a launch only until `deadline`."""
        browser = await ready(deadline, kind, get)
        run = self.runs.get(browser)  # A test double of a browser has no run.
        if run:
            run.pages, run.open = run.pages + 1, run.open + 1
            if self.timer:
                self.timer.cancel()
            if 0 < settings().browser_max_pages <= run.pages:
                self.retire(browser)
        try:
            yield browser
        finally:
            if run:
                run.open -= 1
                if run.open == 0:
                    self.retire(browser) if run.due else self._idle(browser)

    def report(self, groups: dict[str, list[Row]] | None) -> list[dict[str, object]]:
        """Each browser: its state, its pages, its open pages and the use of its processes."""
        return [
            {
                "state": "closing" if run.due else "open",
                "pages": run.pages,
                "in_flight": run.open,
                **usage(groups, run.mark),
            }
            for run in self.runs.values()
        ]

    def _idle(self, browser: Browser) -> None:
        if self.timer:
            self.timer.cancel()
        if seconds := settings().browser_idle_seconds:
            self.timer = asyncio.get_running_loop().call_later(seconds, self.retire, browser)

    def retire(self, browser: Browser) -> None:
        """Take no new page on `browser`. Close it when it has no page open."""
        if (run := self.runs.get(browser)) is None:
            return
        run.due = True
        if run.open == 0:
            del self.runs[browser]
            _keep(asyncio.ensure_future(self._stop_or_log(run)))

    @staticmethod
    async def _stop(run: _Run) -> None:
        """Close the browser. Then kill each of its processes that still runs."""
        rows = ((await asyncio.to_thread(browser_processes)) or {}).get(run.mark, [])
        try:
            async with asyncio.timeout(CLOSE_SECONDS):
                await run.stop()
        finally:
            await asyncio.to_thread(_kill, rows)

    async def _stop_or_log(self, run: _Run) -> None:
        try:
            await self._stop(run)
        except Exception as exc:  # noqa: BLE001 - a background step has no caller
            log.warning("browser close failed: %s", redact(str(exc).split("\n", 1)[0]))

    async def close(self) -> None:
        """Close each browser now, also with a page open. The first error goes to the caller."""
        if self.timer:
            self.timer.cancel()
        runs, self.runs = list(self.runs.values()), {}
        errors = await asyncio.gather(*map(self._stop, runs), return_exceptions=True)
        if failed := next((e for e in errors if e), None):
            raise failed


# --- Chromium -----------------------------------------------------------------

_playwright: Playwright | None = None
_browser: Browser | None = None
_browser_lock = asyncio.Lock()
_browser_slots: asyncio.Semaphore | None = None
_egress: "egress.EgressProxy | None" = None
CONTEXT = {"locale": "en-US", "service_workers": "block"}


async def _get_browser() -> Browser:
    global _playwright, _browser, _egress
    async with _browser_lock:
        if _browser is None or not _browser.is_connected() or recycle.due(_browser):
            if _browser:
                recycle.retire(_browser)  # Also a browser that crashed, so its processes end.
            # A page can open popups with no end, and buril returns only the first page. In the
            # Playwright headless shell, --block-new-web-contents makes each popup fail. Full
            # Chromium ignores it. Then only the limit in close_context helps.
            # WebRTC UDP does not go through a proxy, so WebRTC sends no UDP at all.
            # Full Chromium reads only --webrtc-ip-handling-policy. The headless shell reads
            # only --force-webrtc-ip-handling-policy. Each build ignores the other switch.
            args = [
                "--block-new-web-contents",
                "--webrtc-ip-handling-policy=disable_non_proxied_udp",
                "--force-webrtc-ip-handling-policy=disable_non_proxied_udp",
            ]
            if not settings().allow_private:
                # All traffic goes through the egress proxy. <-loopback> includes loopback.
                _egress = _egress or await egress.EgressProxy.start()
                args += [
                    f"--proxy-server=127.0.0.1:{_egress.port}",
                    "--proxy-bypass-list=<-loopback>",
                ]
            _playwright = _playwright or await async_playwright().start()
            mark = new_mark()
            _browser = await _playwright.chromium.launch(
                executable_path=settings().chromium_path or None,
                args=[*args, f"--{MARK}={mark}"],
                env={**os.environ, MARK: mark},
            )
            recycle.launched(_browser, _browser.close, mark)
        return _browser


recycle = Recycle()


async def close_browser() -> None:
    global _playwright, _browser, _egress
    # Hold the lock for the whole close. A launch that still runs ends first, and no
    # new launch can start with the closed egress proxy.
    # Each step runs, also after a step that fails. The first error goes to the caller.
    async with _browser_lock:
        steps: list[Callable[[], Awaitable[None]]] = []
        steps += [_egress.close] if _egress else []
        steps += [recycle.close]
        steps += [_playwright.stop] if _playwright else []
        _browser = _playwright = _egress = None
        failed = None
        for step in steps:
            try:
                await step()
            except Exception as exc:  # noqa: BLE001 - the first error is raised after all the steps
                failed = failed or exc
        if failed:
            raise failed


async def fetch_browser(
    url: str,
    headers: dict[str, str],
    deadline: float,
    wait_for: str | None,
    wait_ms: int,
    *,
    block_resources: bool,
    proxy: Proxy | None = None,
) -> Result:
    global _browser_slots
    _browser_slots = _browser_slots or asyncio.Semaphore(settings().browser_concurrency)
    await until(deadline, check_target, url)

    async with (
        slot(_browser_slots, deadline),
        recycle.page(deadline, TIMEOUT, _get_browser) as browser,
    ):
        options: dict[str, object] = dict(CONTEXT)
        if proxy:
            options["proxy"] = proxy.playwright()
        try:
            context = await within(deadline, TIMEOUT, browser.new_context, **options)
        except FetchError:
            raise
        except Exception as exc:  # A proxy error text can hold the proxy password.
            raise wrap_error(exc, proxy=proxy) from exc
        curl = PageCurl(deadline, proxy) if headers else None
        try:
            await context.route(
                "**/*",
                lambda r: _guard_route(
                    r,
                    block_resources=block_resources,
                    headers=headers,
                    target=url,
                    curl=curl,
                ),
            )
            await context.route_web_socket("**/*", guard_web_socket)
            try:
                page = await within(deadline, TIMEOUT, context.new_page)
                response = await open_page(page, url, deadline, TIMEOUT, "load")
                await page_steps(page, deadline, wait_for, wait_ms)
                html = await _settled_content(page, deadline)
                content = encode_page(html)
                await _check_final_url(page.url, url, deadline)
                initial_status = await _first_status(response)
            except FetchError:
                raise
            except Exception as exc:
                if curl and curl.failed:  # A curl error of the page has the better message.
                    raise curl.failed[0] from exc
                raise wrap_error(exc, proxy=proxy) from exc

            return Result(
                status=response.status if response else 200,
                url=page.url,
                content=content,
                content_type="text/html; charset=utf-8",
                text=html,
                initial_status=initial_status,
            )
        finally:
            try:
                if curl:
                    await curl.close()
            finally:
                await close_context(context, browser, recycle)


async def close_context(context: BrowserContext, browser: Browser, recycle: Recycle) -> None:
    """Close the context of a page. Retire the browser when the close does not end.

    A hostile page can keep the browser so busy that it answers no command. Then the request
    must still end, and the next request must get a new browser.
    """
    try:
        async with asyncio.timeout(CLOSE_SECONDS):
            await context.close()
    except TimeoutError:
        log.warning("a page did not close in %g s. buril starts a new browser.", CLOSE_SECONDS)
        recycle.retire(browser)


async def _check_final_url(final: str, url: str, deadline: float) -> None:
    """Refuse a page that a redirect took to a host that the guard refuses.

    Some Chromium builds show the empty 403 of the egress proxy as the page.
    """
    if final != url and final.startswith(("http:", "https:")):
        try:
            await until(deadline, check_target, final)
        except ForbiddenTarget as exc:
            raise FetchError(str(exc)) from exc


async def _first_status(response: Response | None) -> int:
    """The status of the first answer. A route that curl fulfilled is also in the chain."""
    if response is None:
        return 200
    request = response.request
    while request.redirected_from:
        request = request.redirected_from
    first = await request.response()
    return first.status if first else response.status


# Some targets stop in the middle of the HTML and keep the connection open. Then the browser
# never ends the navigation. After this many seconds with no new markup, buril reads the page.
STALL_S = 10.0
_DOCUMENT_STATE = "[document.readyState, document.documentElement?.outerHTML.length]"


async def open_page(
    page: Page, url: str, deadline: float, kind: str, state: Literal["domcontentloaded", "load"]
) -> Response | None:
    """Open `url` and wait for the load `state` until `deadline`.

    While the document loads, stop the wait when its markup does not grow for STALL_S
    and the page has no other open request. A slow script keeps the wait.
    """
    requests: set[Request] = set()

    def opened(request: Request) -> None:
        requests.add(request)

    def closed(request: Request) -> None:
        requests.discard(request)

    page.on("request", opened)
    page.on("requestfinished", closed)
    page.on("requestfailed", closed)
    loaded: asyncio.Future[None] | None = None
    try:
        response = await page.goto(url, wait_until="commit", timeout=ms_left(deadline, kind))
        document = response.request if response else None
        timeout = ms_left(deadline, kind)
        loaded = asyncio.ensure_future(page.wait_for_load_state(state, timeout=timeout))
        loaded.add_done_callback(_read_error)
        last, since = None, time.monotonic()
        while not (await asyncio.wait([loaded], timeout=min(1, STALL_S)))[0]:
            # A navigation can replace the document. At the deadline, `loaded` ends the wait.
            try:
                left = ms_left(deadline) / 1000
                now = await asyncio.wait_for(page.evaluate(_DOCUMENT_STATE), left)
            except (PlaywrightError, FetchError, TimeoutError):
                now = None
            busy = any(request is not document for request in requests)
            if busy or now is None or now != last or now[0] != "loading":
                last, since = now, time.monotonic()
            elif time.monotonic() - since >= STALL_S:
                return response
        loaded.result()
        return response
    finally:
        if loaded:
            loaded.cancel()
        page.remove_listener("request", opened)
        page.remove_listener("requestfinished", closed)
        page.remove_listener("requestfailed", closed)


# The Playwright texts for a selector that its parser refuses.
_BAD_SELECTOR = re.compile(r"while parsing|is not a valid (?:selector|XPath)")


async def page_steps(page: Page, deadline: float, wait_for: str | None, wait_ms: int) -> None:
    """Run the wait steps after the page loads. Each step ends at `deadline`."""
    page.set_default_timeout(ms_left(deadline))
    if wait_for:
        try:
            await page.wait_for_selector(wait_for, state="attached", timeout=ms_left(deadline))
        except PlaywrightError as exc:
            if _BAD_SELECTOR.search(str(exc).split("\n", 1)[0]):
                raise BadSelector(f"wait_for '{wait_for}' is not a valid selector") from exc
            raise
    if wait_ms:
        await page.wait_for_timeout(min(wait_ms, ms_left(deadline)))


async def _guard_route(
    route: Route,
    *,
    block_resources: bool,
    headers: dict[str, str] | None = None,
    target: str = "",
    curl: "PageCurl | None" = None,
) -> None:
    """Block a private host. Add the forwarded `headers` only to a request for the `target` origin.

    With `curl`, curl sends a request that gets the headers. Chromium keeps the headers
    of a continued route on a redirect, so the route cannot add them.
    """
    request = route.request
    if block_resources and request.resource_type in BLOCKED_TYPES:
        await route.abort()
        return
    if not request.url.startswith(("http:", "https:")):
        # data: and blob: URLs never leave the browser.
        await route.continue_()
        return
    try:
        await check_target(request.url)
    except (ForbiddenTarget, FetchError):
        await route.abort()
        return
    if headers and same_origin(request.url, target):
        if curl is None:
            await route.continue_(headers={**request.headers, **headers})
            return
        try:
            await _curl_route(route, headers, curl)
        except (ForbiddenTarget, FetchError) as exc:
            if request.is_navigation_request():
                curl.failed.append(exc)
            with contextlib.suppress(PlaywrightError):  # The page can be closed.
                await route.abort()
        except asyncio.CancelledError:
            if not curl.closed:  # Else the page closed, and PageCurl.close stopped the request.
                raise
        return
    await route.continue_()


class PageCurl:
    """The curl requests of one page: one session, PAGE_SLOTS slots, and the page deadline.

    A page cannot take the slots of plain HTTP. `close` stops the requests that still run.
    """

    PAGE_SLOTS = 6  # Chromium also opens at most 6 connections to one host.

    def __init__(self, deadline: float, proxy: Proxy | None) -> None:
        self.deadline, self.proxy = deadline, proxy
        # All the requests go to one origin, so they share the pin in the session options.
        self.session = AsyncSession(impersonate="chrome")
        self.slots = asyncio.Semaphore(self.PAGE_SLOTS)
        self.tasks: set[asyncio.Task[CurlResponse]] = set()
        self.failed: list[Exception] = []
        self.closed = False

    async def send(
        self, url: str, headers: dict[str, str], method: str, data: bytes | None
    ) -> CurlResponse:
        task = asyncio.ensure_future(self._send(url, headers, method, data))
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)
        return await task

    async def _send(
        self, url: str, headers: dict[str, str], method: str, data: bytes | None
    ) -> CurlResponse:
        try:
            await asyncio.wait_for(self.slots.acquire(), ms_left(self.deadline) / 1000)
        except TimeoutError:
            raise FetchError("the request deadline passed", TIMEOUT) from None
        try:
            return await _send(self.session, url, headers, self.deadline, self.proxy, method, data)
        finally:
            self.slots.release()

    async def close(self) -> None:
        self.closed = True
        tasks = list(self.tasks)
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await self.session.close()


# curl decodes the body and sets these headers itself.
CURL_SETS = {"accept-encoding", "content-encoding", "content-length", "set-cookie"}


async def _curl_route(route: Route, headers: dict[str, str], curl: PageCurl) -> None:
    """Send the request of `route` with curl and the forwarded `headers`. Fulfill the route.

    Chromium follows a redirect in the answer outside the route and through the egress proxy.
    The next hop gets no forwarded header. curl has the guard, the body cap, and the deadline.
    """
    request = route.request
    sent = {k: v for k, v in (await request.all_headers()).items() if forwardable(k)}
    sent = {k: v for k, v in sent.items() if k not in CURL_SETS}
    # A forwarded cookie goes with the cookies of the browser.
    cookie = "; ".join(c for c in (sent.get("cookie"), headers.get("cookie")) if c)
    sent = {**sent, **headers, **({"cookie": cookie} if cookie else {})}
    data = request.post_data_buffer
    response = await curl.send(request.url, sent, request.method, data)
    # curl_cffi reads each header from a "Name: Value" line, so no value is None.
    answer = {
        k: cast(str, v)
        for k, v in response.headers.items()
        if forwardable(k) and k.lower() not in CURL_SETS
    }
    # Playwright splits a Set-Cookie value on new lines.
    if cookies := cast(list[str], response.headers.get_list("set-cookie")):
        answer["set-cookie"] = "\n".join(cookies)
    with contextlib.suppress(PlaywrightError):  # The page can be closed.
        await route.fulfill(status=response.status_code, headers=answer, body=response.content)


async def guard_web_socket(ws: WebSocketRoute) -> None:
    """Close a WebSocket to a private address. The HTTP route guard does not see WebSockets."""
    try:
        # ws:// becomes http://, and wss:// becomes https://.
        await check_target("http" + ws.url.removeprefix("ws"))
    except (ForbiddenTarget, FetchError):
        await ws.close()
        return
    ws.connect_to_server()


async def _settled_content(page: Page, deadline: float) -> str:
    # A page that redirects with JavaScript can be in the middle of a
    # navigation when the content is read. Wait for it, then try again.
    for _ in range(5):
        try:
            return await page.content()
        except PlaywrightError:
            await page.wait_for_load_state("load", timeout=ms_left(deadline))
    return await page.content()


def reset_state() -> None:
    """Forget the host cache, the host turns, the slots, and the browser lock. Tests call it."""
    global _http_slots, _browser_slots, _browser_lock
    _host_ok.clear()
    _host_locks.clear()
    _host_last.clear()
    _http_slots = _browser_slots = None
    _browser_lock = asyncio.Lock()
    recycle.runs.clear()
