"""Run one scrape: pick the transport, read the target, build the response."""

import asyncio
import functools
import logging
import re
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from typing import Any, TypedDict
from urllib.parse import quote, urlsplit

from fastapi.responses import JSONResponse, Response
from lxml import etree
from lxml import html as lxml_html

from . import cloudflare, fetch, proxies, requestlog
from .config import settings
from .db import Database
from .extract import _SKIP_TEXT, RuleError, extract
from .params import ScrapeParams
from .redact import redact

log = logging.getLogger("buril")


# A scraped page must not run script on the origin of this server.
SANDBOX = {"Content-Security-Policy": "sandbox", "X-Content-Type-Options": "nosniff"}

# extract_rules and return_page_text run in these threads, so a large page or a slow
# XPath does not stop the event loop.
# A thread cannot be killed: past the deadline the request ends, but the XPath runs on.
_extract_pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="buril-extract")


def error_response(status: int, message: str) -> JSONResponse:
    headers = {"Spb-cost": "0", **SANDBOX}
    return JSONResponse({"message": message}, status_code=status, headers=headers)


@dataclass(frozen=True)
class Outcome:
    response: Response
    answered: bool  # the target sent an answer, with any status. Only then usage counts.
    kind: str  # one of the kind words in fetch.py
    transport: str  # http, chromium, or camoufox
    error: str | None = None


def _failed(status: int, message: str, kind: str, transport: str) -> Outcome:
    message = redact(message)  # The text can hold the URL of a redirect hop.
    return Outcome(error_response(status, message), False, kind, transport, message)


def _answered(response: Response, transport: str, error: str | None = None) -> Outcome:
    kind = fetch.OK if response.status_code < 400 else fetch.TARGET_ERROR
    return Outcome(response, True, kind, transport, error)


async def run_scrape(
    p: ScrapeParams,
    headers: dict[str, str],
    key_label: str,
    key_id: int | None = None,
    *,
    database: Database | None,
) -> Outcome:
    """Fetch the target of checked params. `headers` go to the target.

    `database` holds the proxy pool. None means no pool, so the fetch is direct.

    The finally queues one log row on every exit, also on a cancel.
    """
    started = time.monotonic()
    host = urlsplit(p.url).hostname or ""
    proxy = None
    # Only a cancel keeps this outcome. 499 is the status for a request the client closed.
    transport = _transport(p, host, proxy)
    outcome = _failed(499, "The request was cancelled", fetch.TARGET_ERROR, transport)
    try:
        try:
            if database is not None:
                proxy = await proxies.pick(
                    database, premium=p.premium_proxy, country=p.country_code
                )
        except proxies.PoolError as exc:
            outcome = _failed(exc.status, str(exc), fetch.PROXY_ERROR, transport)
            return outcome
        transport = _transport(p, host, proxy)
        outcome = replace(outcome, transport=transport)
        outcome = await _scrape(p, headers, proxy)
    except Exception as exc:  # noqa: BLE001 - an unexpected error is a 500 with a log line
        message = f"buril failed: {type(exc).__name__}: {exc}"
        message = proxy.hide(message) if proxy else message
        # No traceback: its text can hold a secret that redact() cannot reach.
        log.error("unexpected error js=%s transport=%s %s", p.render_js, transport, redact(message))
        outcome = _failed(500, message, fetch.TARGET_ERROR, transport)
    finally:
        requestlog.put(
            {
                "key_id": key_id,
                "key_label": key_label,
                "url": p.url,
                "render_js": int(p.render_js),
                "transport": outcome.transport,
                "proxy_id": proxy.id if proxy else None,
                "status": outcome.response.status_code,
                "kind": outcome.kind,
                "duration_ms": round((time.monotonic() - started) * 1000),
                "bytes": len(outcome.response.body) if outcome.answered else 0,
                "error": outcome.error,
            }
        )
    return outcome


class _PageOptions(TypedDict):
    wait_for: str | None
    wait_ms: int
    block_resources: bool
    proxy: fetch.Proxy | None


def _with_cookies(headers: dict[str, str], cookies: str | None) -> dict[str, str]:
    """Add the cookies param after a forwarded cookie.

    The cookies go with the forwarded headers, so they also go only to the origin of url.
    """
    if not cookies:
        return headers
    forwarded = [v for k, v in headers.items() if k.lower() == "cookie"]
    others = {k: v for k, v in headers.items() if k.lower() != "cookie"}
    return {**others, "cookie": "; ".join([*forwarded, cookies])}


def _transport(p: ScrapeParams, host: str, proxy: fetch.Proxy | None) -> str:
    if not p.render_js:
        return "http"
    return "camoufox" if cloudflare.is_stealth_host(host, proxy) else "chromium"


async def _scrape(p: ScrapeParams, headers: dict[str, str], proxy: fetch.Proxy | None) -> Outcome:
    host = urlsplit(p.url).hostname or ""
    headers = _with_cookies(headers, p.cookies)

    timeout = settings().timeout
    if p.timeout is not None:
        timeout = min(timeout, p.timeout)

    started = time.monotonic()
    deadline = started + timeout
    page_options: _PageOptions = {
        "wait_for": p.wait_for,
        "wait_ms": p.wait_ms,
        "block_resources": p.block_resources,
        "proxy": proxy,
    }
    transport = _transport(p, host, proxy)
    try:
        await fetch.wait_turn(host, deadline)
        if transport == "http":
            result = await cloudflare.fetch_plain(
                p.url, host, headers, timeout, proxy, deadline=deadline
            )
        elif transport == "camoufox":
            result = await cloudflare.browse(p.url, headers, deadline, **page_options)
        else:
            result = await fetch.fetch_browser(p.url, headers, deadline, **page_options)
            if cloudflare.is_challenge(result):
                log.info("challenge host=%s, opening Camoufox", host)
                cloudflare.mark_stealth_host(host, proxy)
                transport = "camoufox"
                result = await cloudflare.browse(p.url, headers, deadline, **page_options)
    except (fetch.ForbiddenTarget, fetch.FetchError) as exc:
        return _fetch_failed(exc, p, host, timeout, transport)
    # A plain fetch opens Camoufox for a challenge.
    transport = result.transport or transport

    log.info(
        "host=%s js=%s status=%s bytes=%s %.1fs",
        host,
        p.render_js,
        result.status,
        len(result.content),
        time.monotonic() - started,
    )

    out_headers = {
        # A header must be ASCII. "%" is safe, so an encoded %XX stays as it is.
        "Spb-resolved-url": quote(result.url, safe=":/?#[]@!$&'()*+,;=%~"),
        "Spb-initial-status-code": str(result.initial_status),
        "Spb-cost": "0",
        **SANDBOX,
    }
    # Camoufox sends no forwarded header, so it sends no cookie.
    ignored = [*p.ignored, *(["cookies"] if p.cookies and transport == "camoufox" else [])]
    if ignored:
        out_headers["Spb-ignored-params"] = ",".join(ignored)

    # A 204 answer has no body, so it cannot hold the JSON of extract_rules.
    has_rules = p.rules is not None and 200 <= result.status < 300 and result.status != 204
    if p.page_text or has_rules:
        name = "return_page_text" if p.page_text else "extract_rules"
        if result.text is None:
            message = f"{name} needs a text response, and the target sent binary data"
            return _answered(error_response(400, message), transport, message)
        job: Callable[[], Any] = (
            functools.partial(page_text, result.text)
            if p.page_text
            else functools.partial(extract, result.text, p.rules, base_url=result.url)
        )
        try:
            data = await fetch.until(deadline, _in_pool, job)
        except RuleError as exc:
            return _answered(error_response(400, str(exc)), transport, str(exc))
        except fetch.FetchError:
            # The target sent its answer, so the request counts.
            message = f"The target did not answer in {timeout:g} s"
            failed = error_response(500, message)
            return Outcome(
                failed, answered=True, kind=fetch.TIMEOUT, transport=transport, error=message
            )
        if p.page_text:
            media_type = "text/plain; charset=utf-8"
            text = Response(data.encode(), result.status, out_headers, media_type)
            return _answered(text, transport)
        return _answered(JSONResponse(data, result.status, headers=out_headers), transport)

    response = Response(
        content=result.content,
        status_code=result.status,
        media_type=result.content_type or "application/octet-stream",
        headers=out_headers,
    )
    return _answered(response, transport)


def _fetch_failed(
    exc: fetch.ForbiddenTarget | fetch.FetchError,
    p: ScrapeParams,
    host: str,
    timeout: float,
    transport: str,
) -> Outcome:
    """Give the status and the message for a target that could not be read."""
    if isinstance(exc, fetch.ForbiddenTarget):
        return _failed(400, str(exc), fetch.BLOCKED, transport)
    if isinstance(exc, fetch.BadSelector):
        return _failed(400, str(exc), fetch.TARGET_ERROR, transport)
    log.warning("fetch failed host=%s js=%s error=%s", host, p.render_js, redact(str(exc)))
    via = f" through the proxy {exc.via}" if exc.via else ""
    message = f"The target could not be read{via}: {exc}"
    if exc.kind == fetch.TIMEOUT:
        message = f"The target did not answer in {timeout:g} s{via}"
    if exc.kind == fetch.CHALLENGE:
        message = "The Cloudflare challenge did not finish"
    return _failed(500, message, exc.kind, transport)


def _in_pool[T](job: Callable[[], T]) -> asyncio.Future[T]:
    return asyncio.get_running_loop().run_in_executor(_extract_pool, job)


# A block element starts and ends a line of the page text.
_BLOCKS = {"address", "article", "aside", "blockquote", "br", "dd", "div", "dl", "dt", "figure"}
_BLOCKS |= {"footer", "form", "h1", "h2", "h3", "h4", "h5", "h6", "header", "hr", "li", "main"}
_BLOCKS |= {"nav", "ol", "p", "pre", "section", "table", "td", "th", "title", "tr", "ul"}
_WHITESPACE = re.compile(r"\s+")
# lxml reads these characters from a page, but it refuses them when buril sets a text.
_NOT_XML = re.compile(r"[\x00-\x08\x0e-\x1f\ufffe\uffff]")


def page_text(markup: str) -> str:
    """Return the text of a page with no script or style: one line for each block, no empty line."""
    # The text is UTF-8, so a charset in a meta tag must not change it. A parser is not
    # thread-safe, so each call makes its own. With no huge_tree, the parser stops at 255
    # levels of elements and drops the rest of the page. extract_rules also uses huge_tree.
    parser = lxml_html.HTMLParser(encoding="utf-8", huge_tree=True)
    try:
        root = lxml_html.document_fromstring(markup.encode(), parser=parser)
    except etree.ParserError:  # A page with no element, for example an empty page.
        return ""
    etree.strip_elements(root, *_SKIP_TEXT, with_tail=False)
    # A line break in the source is a space. Only a block makes a new line.
    for element in root.iter():
        block = "\n" if element.tag in _BLOCKS else ""
        element.text = block + _one_line(element.text)
        element.tail = block + _one_line(element.tail)
    lines = (" ".join(line.split()) for line in root.text_content().splitlines())
    return "\n".join(line for line in lines if line)


def _one_line(text: str | None) -> str:
    return _NOT_XML.sub("", _WHITESPACE.sub(" ", text or ""))
