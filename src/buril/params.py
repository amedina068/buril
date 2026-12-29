"""Parse and check the query params of one scrape request.

The scrape route and the playground both use parse_scrape_params().
buril ignores the params that it does not read. The answer lists them in Spb-ignored-params.
"""

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote

from .guard import url_problem

# This server does not support these ScrapingBee params. Most of them change the body format.
UNSUPPORTED = (
    "return_page_markdown",
    "screenshot",
    "screenshot_full_page",
    "screenshot_selector",
    "js_scenario",
    "json_response",
    "session_id",
    "own_proxy",
    "stealth_proxy",
    "ai_query",
    "ai_extract_rules",
)
# The params that buril reads. Spb-ignored-params lists the other params of a request.
READ = {"api_key", "url", "extract_rules", "render_js", "forward_headers", "block_resources"}
READ |= {"wait_for", "wait", "timeout", "country_code", "premium_proxy", "return_page_source"}
READ |= {"cookies", "return_page_text"}
READ |= set(UNSUPPORTED)
# The cap of the Spb-ignored-params value, in characters.
MAX_IGNORED = 1024
# The cap of the cookies value, in characters. Many servers refuse a header line over 8 KB.
MAX_COOKIES = 8192
# A cookie name is an RFC 9110 token. A value is printable ASCII, so a header cannot break.
_COOKIE_NAME = re.compile(r"[!#$%&'*+.^_`|~0-9A-Za-z-]+")
_COOKIE_VALUE = re.compile(r"[ -~]*")


class ParamError(Exception):
    """A param is missing or not valid. The API answers 400 with this message."""


@dataclass(frozen=True)
class ScrapeParams:
    url: str
    rules: Any
    render_js: bool
    forward_headers: bool
    block_resources: bool
    wait_for: str | None
    wait_ms: int
    # The timeout of the caller in seconds, or None.
    timeout: float | None
    country_code: str
    premium_proxy: bool = False
    # The names of the ignored params, percent-encoded so that each one is safe in a header.
    ignored: tuple[str, ...] = ()
    # The Cookie header for the origin of url, or None.
    cookies: str | None = None
    page_text: bool = False


# A flag or a denylisted param with one of these values is off.
FALSY = ("", "0", "false", "no", "off")


def _flag(value: str | None, *, default: bool) -> bool:
    if value is None or value == "":
        return default
    return value.strip().lower() not in FALSY


def _number(value: str) -> int | None:
    """Return the value as a whole number, or None. Only ASCII digits count, up to 9 of them."""
    return int(value) if value.isascii() and value.isdigit() and len(value) <= 9 else None


def parse_scrape_params(params: Mapping[str, str]) -> ScrapeParams:
    """Return the checked params, or raise ParamError."""
    for name in UNSUPPORTED:
        if params.get(name, "").strip().lower() not in FALSY:
            raise ParamError(f"{name} is not supported by this server")

    # ScrapingBee renders JavaScript by default. Clients depend on that default.
    render_js = _flag(params.get("render_js"), default=True)
    if render_js and _flag(params.get("return_page_source"), default=False):
        message = "return_page_source is not supported with render_js. "
        raise ParamError(message + "Use render_js=false to get the HTML before JavaScript runs")

    url = params.get("url")
    if not url:
        raise ParamError("The url parameter is required")
    # ScrapingBee accepts a space in url. A space in the host stays an error, because "%" is
    # not valid in a host. Every later check reads the encoded URL.
    url = url.replace(" ", "%20")
    if problem := url_problem(url):
        raise ParamError(problem)

    rules = None
    if params.get("extract_rules"):
        try:
            rules = json.loads(params["extract_rules"])
            # JSON can hold a lone surrogate, which has no UTF-8 form for the answer.
            json.dumps(rules, ensure_ascii=False).encode()
        except (ValueError, RecursionError) as exc:
            raise ParamError(f"extract_rules is not valid JSON: {exc}") from exc

    page_text = _flag(params.get("return_page_text"), default=False)
    if page_text and rules is not None:
        raise ParamError("Send extract_rules or return_page_text, but not both")

    wait = _number(params.get("wait", ""))
    timeout = _number(params.get("timeout", ""))
    return ScrapeParams(
        url=url,
        rules=rules,
        render_js=render_js,
        forward_headers=_flag(params.get("forward_headers"), default=False),
        block_resources=_flag(params.get("block_resources"), default=True),
        wait_for=params.get("wait_for") or None,
        wait_ms=min(wait, 35000) if wait is not None else 0,
        # A timeout below 1000 ms is ignored, so the default timeout applies.
        timeout=timeout / 1000 if timeout is not None and timeout >= 1000 else None,
        country_code=params.get("country_code", "").strip().lower(),
        premium_proxy=_flag(params.get("premium_proxy"), default=False),
        ignored=_ignored(params),
        cookies=_cookie_header(params.get("cookies", "")),
        page_text=page_text,
    )


def _cookie_header(raw: str) -> str | None:
    """Return the Cookie header for the ScrapingBee cookies format: `a=1,path=/;b=2`.

    buril sends the cookies only to the origin of url. It does not use the attributes
    after a comma. An error text does not show the value, because a cookie can be a secret.
    """
    if len(raw) > MAX_COOKIES:
        raise ParamError(f"cookies is longer than {MAX_COOKIES} characters")
    pairs = []
    for cookie in (part.split(",", 1)[0] for part in raw.split(";")):
        name, equals, value = (text.strip() for text in cookie.partition("="))
        if not (name or equals or value):
            continue  # An empty part, for example after the last ";".
        if not (equals and _COOKIE_NAME.fullmatch(name) and _COOKIE_VALUE.fullmatch(value)):
            message = "cookies must be name=value pairs separated by ;, in printable ASCII"
            raise ParamError(message)
        pairs.append(f"{name}={value}")
    return "; ".join(pairs) or None


def _ignored(params: Mapping[str, str]) -> tuple[str, ...]:
    """Return the names that buril does not read, up to MAX_IGNORED characters in all."""
    names: list[str] = []
    size = 0
    for name in (quote(n, safe="") for n in params if n not in READ):
        size += len(name) + 1  # The comma between two names.
        if size > MAX_IGNORED + 1:
            break
        names.append(name)
    return tuple(names)
