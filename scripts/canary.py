#!/usr/bin/env python3
"""The challenge canary. Scrape public bot-check test pages and report the pass rate.

With no --base, start `pyscrap serve` from this checkout on a free 127.0.0.1 port with a new
data dir. With --base, use that server and the API key in CANARY_API_KEY. Print the pass rate
and write each result to --out. Exit codes: 0 all passed, 1 a page failed, 2 no server or bad input.
"""

import argparse
import json
import os
import secrets
import socket
import subprocess
import sys
import tempfile
import time
import tomllib
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Generator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

PAGES = Path(__file__).with_name("canary-pages.toml")
KEYS = {"name": str, "url": str, "render_js": bool, "expect": str}
# More than the default pyscrap timeout of 140 s, so pyscrap ends a slow request first.
REQUEST_TIMEOUT = 170


def load_pages(text: str) -> list[dict[str, Any]]:
    pages: list[dict[str, Any]] = tomllib.loads(text).get("page", [])
    if not pages:
        raise ValueError("The page list has no page.")
    for page in pages:
        types = {key: type(value) for key, value in page.items()}
        if types != KEYS or not page["url"].startswith("https://") or not page["expect"]:
            raise ValueError(
                f"Bad page {page!r}. Give each page only these keys: name, url (https),"
                " render_js (true or false) and expect (text that is not empty)."
            )
    return pages


def judge(page: dict[str, Any], status: int, body: str) -> str:
    """Return an empty text when the page passed, else the reason."""
    if status != 200:
        return f"status {status}: {body[:120]}"
    return "" if page["expect"] in body else "the expected text is not in the page"


def scrape(base: str, key: str, page: dict[str, Any]) -> tuple[int, str]:
    render_js = "true" if page["render_js"] else "false"
    query = urllib.parse.urlencode({"api_key": key, "url": page["url"], "render_js": render_js})
    try:
        with urllib.request.urlopen(f"{base}/api/v1/?{query}", timeout=REQUEST_TIMEOUT) as answer:  # noqa: S310 (the caller sets the base URL)
            return answer.status, answer.read().decode(errors="replace")
    except urllib.error.HTTPError as exc:
        with exc:
            return exc.code, exc.read().decode(errors="replace")
    except OSError as exc:  # No answer: a refused connection or a timeout.
        return 0, f"{type(exc).__name__}: {exc}"


def ready(base: str, server: subprocess.Popen[bytes] | None) -> bool:
    """Wait 90 s or less until /health answers. Stop early when the server process ends."""
    end = time.monotonic() + 90
    while time.monotonic() < end and (server is None or server.poll() is None):
        try:
            with urllib.request.urlopen(f"{base}/health", timeout=2):  # noqa: S310 (the caller sets the base URL)
                return True
        except OSError:
            time.sleep(1)
    return False


@contextmanager
def local_server(data_dir: Path) -> Generator[tuple[str, str, subprocess.Popen[bytes]]]:
    """Run `pyscrap serve` on a free loopback port. Drop its output: it holds a setup token."""
    key = secrets.token_urlsafe(24)
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    env = os.environ | {"PYSCRAP_HOST": "127.0.0.1", "PYSCRAP_PORT": str(port)}
    env |= {"PYSCRAP_DATA_DIR": str(data_dir), "PYSCRAP_API_KEYS": json.dumps([key])}
    serve = "import sys; from pyscrap.cli import main; sys.exit(main(['serve']))"
    quiet = subprocess.DEVNULL
    # The data dir is the working dir, so the server reads no .env file of a checkout.
    server = subprocess.Popen(  # noqa: S603 (a fixed command)
        [sys.executable, "-c", serve], cwd=data_dir, env=env, stdout=quiet, stderr=quiet
    )
    try:
        yield f"http://127.0.0.1:{port}", key, server
    finally:
        server.terminate()
        try:
            server.wait(30)
        except subprocess.TimeoutExpired:
            server.kill()
            server.wait()


def run(base: str, key: str, pages: list[dict[str, Any]], out: Path) -> int:
    results: list[dict[str, Any]] = []
    for page in pages:
        started = time.monotonic()
        status, body = scrape(base, key, page)
        seconds = round(time.monotonic() - started, 1)
        reason = judge(page, status, body)
        mark = "✗" if reason else "✓"
        print(f"{mark} {seconds:5.1f} s  {page['name']}  {reason}", file=sys.stderr)
        results.append(
            page | {"status": status, "seconds": seconds, "passed": not reason, "reason": reason}
        )
    passed = sum(result["passed"] for result in results)
    rate = passed / len(results)
    date = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    report = {"date": date, "passed": passed, "total": len(results), "rate": round(rate, 3)}
    out.write_text(json.dumps(report | {"pages": results}, indent=2) + "\n")
    print(f"canary: {passed}/{len(results)} pages passed ({rate:.0%})")
    return 0 if passed == len(results) else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, required=True, help="the JSON result file")
    parser.add_argument("--base", help="the URL of a running pyscrap, for example an image")
    args = parser.parse_args(argv)
    try:
        pages = load_pages(PAGES.read_text())
    except (OSError, ValueError) as exc:
        print(f"canary: {exc}", file=sys.stderr)
        return 2
    key = os.environ.get("CANARY_API_KEY", "")
    if args.base and not key:
        print("canary: set CANARY_API_KEY to an API key of the server.", file=sys.stderr)
    elif args.base and ready(args.base, None):
        return run(args.base, key, pages, args.out)
    elif args.base:
        print(f"canary: {args.base}/health did not answer.", file=sys.stderr)
    else:
        with (
            tempfile.TemporaryDirectory(prefix="pyscrap-canary-") as folder,
            local_server(Path(folder)) as (base, key, server),
        ):
            if ready(base, server):
                return run(base, key, pages, args.out)
        print("canary: pyscrap serve did not start. Run it alone to see why.", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
