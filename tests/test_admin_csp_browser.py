"""The built admin app in Chromium with the real CSP: no violation and no console error.

Vite dev injects style elements and sends no CSP, so this test needs the production build.
"""

import os

import pytest
from playwright.async_api import ConsoleMessage, Page, async_playwright

from pyscrap import owner, static_files
from pyscrap.config import settings

pytestmark = pytest.mark.browser

PASSWORD = "correct horse battery"
# The init script runs before the page scripts, so it sees each violation.
WATCH = """
window.violations = []
document.addEventListener('securitypolicyviolation', (event) =>
  window.violations.push(`${event.violatedDirective} ${event.blockedURI}`))
"""


@pytest.fixture
def built() -> None:
    if not (static_files.STATIC_DIR / "index.html").is_file():
        message = "The admin app is not built. Run: cd web && npm ci && npm run build"
        if os.environ.get("PYSCRAP_REQUIRE_BROWSERS") == "1":
            pytest.fail(message)
        pytest.skip(message)


async def test_setup_and_login_have_no_csp_violation_or_console_error(built, live_server):
    errors: list[str] = []

    def on_console(message: ConsoleMessage) -> None:
        # Before the login form shows, the app asks for the session. The 401 is the expected answer.
        if message.type == "error" and not message.location["url"].endswith("/admin/api/session"):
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
            token = owner.new_token(settings().data_dir)
            setup = await open_page(f"/setup?token={token}")
            await setup.get_by_label("Owner password").fill(PASSWORD)
            await setup.get_by_role("button", name="Save password").click()
            await setup.get_by_role("heading", name="Keys").wait_for()

            login = await open_page("/login")
            await login.get_by_label("Password").fill(PASSWORD)
            await login.get_by_role("button", name="Log in").click()
            await login.get_by_role("heading", name="Keys").wait_for()

            # Each page of the shell, the self-hosted fonts, and the theme group.
            for name in ("Playground", "Proxies", "Log", "Keys"):
                await login.get_by_role("link", name=name).click()
                await login.get_by_role("heading", name=name).wait_for()
            # Each dialog. Base UI moves the focus, hides the page and locks the scroll.
            await login.get_by_role("button", name="Create key").click()
            await login.get_by_label("Name").fill("csp")
            await login.get_by_role("button", name="Create", exact=True).click()
            await login.get_by_role("dialog", name="Your new key").get_by_role("button", name="Done").click()
            await login.get_by_role("button", name="Revoke csp").click()
            await login.get_by_role("dialog", name="Revoke key").get_by_role("button", name="Cancel").click()
            await login.get_by_role("link", name="Proxies").click()
            await login.get_by_role("button", name="Add proxy").click()
            await login.get_by_label("Label").fill("csp")
            await login.get_by_label("Proxy URL").fill("http://user:example-pass@proxy.example.com:8080")
            await login.get_by_role("dialog", name="Add proxy").get_by_role("button", name="Save").click()
            await login.get_by_role("button", name="Delete csp").click()
            await login.get_by_role("dialog", name="Delete proxy").get_by_role("button", name="Cancel").click()
            fonts = "document.fonts.ready.then((set) => [...set].filter((f) => f.status === 'loaded').length)"
            assert await login.evaluate(fonts) == 3
            await login.locator("label", has_text="Dark").click()
            assert await login.evaluate("document.documentElement.dataset.theme") == "dark"

            violations = [*await setup.evaluate("violations"), *await login.evaluate("violations")]
        finally:
            await browser.close()
    assert violations == []
    assert errors == []
