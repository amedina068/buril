"""The built admin app in Chromium with the real CSP: no violation and no console error.

Vite dev injects style elements and sends no CSP, so this test needs the production build.
"""

import os

import pytest
from playwright.async_api import ConsoleMessage, Locator, Page, async_playwright

from pyscrap import clock, db, owner, requestlog, static_files
from pyscrap.config import settings

pytestmark = pytest.mark.browser

PASSWORD = "correct horse battery"
# The init script runs before the page scripts, so it sees each violation.
WATCH = """
window.violations = []
document.addEventListener('securitypolicyviolation', (event) =>
  window.violations.push(`${event.violatedDirective} ${event.blockedURI}`))
"""


def add_log_rows() -> None:
    """Write an ok row, a blocked row and a timeout, so that the Log shows its table."""
    row = dict.fromkeys(requestlog.COLUMNS, 0) | {"created_at": clock.iso(clock.now())}
    row |= {"key_id": None, "key_label": "playground", "host": "example.com"}
    row |= {"url": "https://example.com/", "transport": "http", "proxy_id": None}
    row |= {"duration_ms": 1204}
    states = [(200, "ok", None), (403, "challenge", "Blocked."), (0, "timeout", "Timed out.")]
    rows = [row | {"status": code, "kind": kind, "error": error} for code, kind, error in states]
    conn = db.connect(settings().db_path)
    conn.executemany(requestlog.INSERT, [[r[c] for c in requestlog.COLUMNS] for r in rows])
    conn.close()


@pytest.fixture
def built() -> None:
    if not (static_files.STATIC_DIR / "index.html").is_file():
        message = "The admin app is not built. Run: cd web && npm ci && npm run build"
        if os.environ.get("PYSCRAP_REQUIRE_BROWSERS") == "1":
            pytest.fail(message)
        pytest.skip(message)


async def test_setup_and_login_have_no_csp_violation_or_console_error(built, live_server, target):
    errors: list[str] = []

    def on_console(message: ConsoleMessage) -> None:
        # Before the login form shows, the app asks for the session. The 401 is the expected answer.
        # The Playground run with an ftp URL gets the expected 400.
        expected = ("/admin/api/session", "/admin/api/playground")
        if message.type == "error" and not message.location["url"].endswith(expected):
            errors.append(message.text)

    async def open_page(path: str) -> Page:
        page = await (await browser.new_context()).new_page()
        await page.add_init_script(WATCH)
        page.on("console", on_console)
        page.on("pageerror", lambda error: errors.append(str(error)))
        await page.goto(live_server + path)
        return page

    async with async_playwright() as p:
        browser = await p.chromium.launch(executable_path=settings().chromium_path or None)
        try:
            # The error states of setup: a bad link, then a password that is too short.
            bad_link = await open_page("/setup?token=not-valid")
            await bad_link.get_by_role("alert").wait_for()
            token = owner.new_token(settings().data_dir)
            setup = await open_page(f"/setup?token={token}")
            await setup.get_by_label("Owner password").fill("short")
            await setup.get_by_role("button", name="Save password").click()
            await setup.get_by_role("alert").wait_for()
            await setup.get_by_label("Show password").check()
            await setup.get_by_label("Owner password").fill(PASSWORD)
            await setup.get_by_role("button", name="Save password").click()
            await setup.get_by_role("heading", name="Keys").wait_for()

            login = await open_page("/login?reason=expired")
            await login.get_by_role("status").wait_for()
            await login.get_by_label("Password").fill(PASSWORD)
            await login.get_by_role("button", name="Log in").click()
            await login.get_by_role("heading", name="Keys").wait_for()

            # Each page of the shell, the self-hosted fonts, and the theme group. The Log has rows.
            add_log_rows()
            for name in ("Playground", "Proxies", "Log", "Keys"):
                await login.get_by_role("link", name=name).click()
                await login.get_by_role("heading", name=name).wait_for()

            # Each dialog. Base UI moves the focus, hides the page and locks the scroll.
            def button(dialog: str, name: str) -> Locator:
                return login.get_by_role("dialog", name=dialog).get_by_role("button", name=name)

            await login.get_by_role("button", name="Create key").first.click()
            await login.get_by_label("Name").fill("csp")
            await login.get_by_role("button", name="Create", exact=True).click()
            await button("Your new key", "Done").click()
            await login.get_by_role("button", name="Revoke csp").click()
            revoke = login.get_by_role("alertdialog", name="Revoke key")
            await revoke.get_by_role("button", name="Cancel").click()
            await login.get_by_role("link", name="Proxies").click()
            await login.get_by_role("button", name="Add proxy").click()
            await login.get_by_label("Label").fill("csp")
            await login.get_by_label("Proxy URL").fill(
                "http://user:example-pass@proxy.example.com:8080"
            )
            await login.get_by_role("switch", name="Premium").check()
            await button("Add proxy", "Save").click()
            await login.get_by_role("button", name="Delete csp").click()
            # Delete the proxy, so that later scrapes go direct.
            delete = login.get_by_role("alertdialog", name="Delete proxy")
            await delete.get_by_role("button", name="Delete", exact=True).click()
            await login.get_by_text("No proxies yet.").wait_for()

            # A Playground run with the result tabs, then an API error.
            await login.get_by_role("link", name="Playground").click()
            await login.get_by_label("URL", exact=True).fill(f"{target.url}/html")
            await login.get_by_label("Render JavaScript").uncheck()
            await login.get_by_role("button", name="Run").click()
            await login.get_by_role("region", name="Result").get_by_text("Hello fixture").wait_for()
            for tab in ("Headers", "curl"):
                await login.get_by_role("tab", name=tab).click()
                await login.get_by_role("tabpanel", name=tab).wait_for()
            await login.get_by_label("URL", exact=True).fill("ftp://example.com")
            await login.get_by_role("button", name="Run").click()
            await login.get_by_role("status").get_by_text("only http and https").wait_for()
            fonts = "document.fonts.ready.then((set) => [...set].filter((f) => f.status === 'loaded').length)"
            assert await login.evaluate(fonts) == 3
            # The dense Log table: the status dots, and an error that opens on a click.
            await login.get_by_role("link", name="Log").click()
            await login.get_by_text("3 rows shown.").wait_for()
            await login.get_by_text("Timed out.").click()
            await login.locator("label", has_text="Dark").click()
            assert await login.evaluate("document.documentElement.dataset.theme") == "dark"

            pages = (bad_link, setup, login)
            violations = [v for page in pages for v in await page.evaluate("violations")]
        finally:
            await browser.close()
    assert violations == []
    assert errors == []
