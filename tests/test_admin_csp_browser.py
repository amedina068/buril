"""The built admin app in Chromium with the real CSP: no violation, no console error, no axe violation.

Vite dev injects style elements and sends no CSP, so these tests need the production build.
"""

import json
import os
from pathlib import Path

import pytest
from playwright.async_api import ConsoleMessage, Locator, Page, async_playwright

from buril import clock, db, owner, requestlog, static_files
from buril.config import settings

pytestmark = pytest.mark.browser

PASSWORD = "correct horse battery"
# The init script runs before the page scripts, so it sees each violation.
WATCH = """
window.violations = []
document.addEventListener('securitypolicyviolation', (event) =>
  window.violations.push(`${event.violatedDirective} ${event.blockedURI}`))
"""
# The npm package in web/. The init script runs through the DevTools protocol, so the CSP allows it.
AXE = Path(__file__).parents[1] / "web/node_modules/axe-core/axe.min.js"
AXE_RUN = """async () => {
  await document.fonts.ready
  await new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done)))
  const { violations } = await axe.run({ resultTypes: ['violations'] })
  const wide = document.documentElement.scrollWidth > innerWidth ? ['the page scrolls sideways'] : []
  const where = (v) => v.nodes.map((n) => `${n.target} ${n.any[0]?.message ?? ''}`).join(' | ')
  return [...wide, ...violations.map((v) => `${v.id} ${where(v)}`)]
}"""
# 640 px is a 1280 px window at 200 percent zoom. The page must not scroll sideways from there up.
WIDE = "document.documentElement.scrollWidth > innerWidth"
# The alpha of the header background, 0 to 255. Content must not show through the sticky header.
HEADER_ALPHA = """() => {
  const ctx = document.createElement('canvas').getContext('2d')
  ctx.fillStyle = getComputedStyle(document.querySelector('header')).backgroundColor
  ctx.fillRect(0, 0, 1, 1)
  return ctx.getImageData(0, 0, 1, 1).data[3]
}"""
# Move the focus to the start of the page. A blur() keeps the old focus point in Chromium.
TOP = """() => {
  document.body.tabIndex = -1
  document.body.focus()
  document.body.removeAttribute('tabindex')
}"""
# The focused element, or the label of a hidden radio, must have an outline in forced-colors mode.
# At the end of the tab order, the focus leaves the page. Then the body is the active element.
NO_OUTLINE = """() => {
  const focused = document.activeElement
  const shown = (focused.classList.contains('sr-only') && focused.closest('label')) || focused
  const none = focused !== document.body && getComputedStyle(shown).outlineStyle === 'none'
  return none ? focused.outerHTML.slice(0, 80) : null
}"""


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
        if os.environ.get("BURIL_REQUIRE_BROWSERS") == "1":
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
            await login.get_by_role("checkbox", name="Premium proxy").check()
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
            # The writer saves the row of the Playground run after about 1 s. The filter hides it.
            await login.get_by_label("Host", exact=True).fill("example.com")
            await login.get_by_role("button", name="Apply filters").click()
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


async def test_each_page_and_dialog_has_no_axe_violation(built, live_server, target):
    """Light and dark theme, 1280 and 320 px. Set ADMIN_UI_SHOTS to a folder to keep screenshots."""
    if not AXE.is_file():
        # The image has no web dev packages. The CI gate has them and runs this test.
        pytest.skip("axe-core is not installed. Run: cd web && npm ci")
    shots = os.environ.get("ADMIN_UI_SHOTS")
    problems: list[str] = []
    async with async_playwright() as p:
        browser = await p.chromium.launch(executable_path=settings().chromium_path or None)
        try:
            page = await (await browser.new_context()).new_page()
            await page.add_init_script(path=AXE)

            async def check(name: str) -> None:
                for width in (640, 700):
                    await page.set_viewport_size({"width": width, "height": 400})
                    if await page.evaluate(WIDE):
                        problems.append(f"{name} {width}: the page scrolls sideways")
                for scheme in ("light", "dark"):
                    # 1280 px is last, so the next steps click in the desktop layout.
                    for width in (320, 1280):
                        # No transition, so axe reads the final colors.
                        await page.emulate_media(color_scheme=scheme, reduced_motion="reduce")
                        await page.set_viewport_size({"width": width, "height": 800})
                        found = await page.evaluate(AXE_RUN)
                        problems.extend(f"{name} {scheme} {width}: {line}" for line in found)
                        if shots:
                            path = f"{shots}/{name}-{scheme}-{width}.png"
                            await page.screenshot(path=path, full_page=True)

            def button(name: str) -> Locator:
                """A button of the open dialog."""
                dialog = page.get_by_role("dialog").or_(page.get_by_role("alertdialog"))
                return dialog.get_by_role("button", name=name, exact=True)

            async def go(name: str) -> None:
                await page.get_by_role("link", name=name).click()
                await page.get_by_role("heading", name=name).wait_for()

            await page.goto(live_server + "/setup?token=not-valid")
            await page.get_by_role("alert").wait_for()
            await check("setup-bad-link")
            await page.goto(f"{live_server}/setup?token={owner.new_token(settings().data_dir)}")
            await page.get_by_label("Owner password").fill("short")
            await page.get_by_role("button", name="Save password").click()
            await page.get_by_role("alert").wait_for()
            await check("setup-error")
            await page.get_by_label("Owner password").fill(PASSWORD)
            await page.get_by_role("button", name="Save password").click()
            await page.get_by_role("heading", name="Keys").wait_for()
            await check("keys-empty")
            assert await page.evaluate(HEADER_ALPHA) == 255

            # From the top of the page, the first Tab stop is the skip link, and it shows.
            # Enter moves the focus into main. The focus on the body is a Tab from the address bar.
            await page.evaluate(TOP)
            await page.keyboard.press("Tab")
            skip = page.get_by_role("link", name="Skip to main content")
            assert await skip.evaluate("(link) => link === document.activeElement")
            box = await skip.bounding_box()
            assert box is not None
            assert box["width"] > 100
            await page.keyboard.press("Enter")
            assert await page.evaluate("document.activeElement.closest('main') !== null")

            await page.get_by_role("button", name="Create key").first.click()
            await check("keys-create")
            await page.get_by_label("Name").fill("a11y")
            await page.get_by_role("button", name="Create", exact=True).click()
            await button("Done").wait_for()
            await check("keys-new-key")
            await button("Done").click()
            await check("keys")
            await page.get_by_role("button", name="Revoke a11y").first.click()
            await check("keys-revoke")
            await button("Cancel").click()

            await go("Proxies")
            await check("proxies-empty")
            await page.get_by_role("button", name="Add proxy").click()
            await page.get_by_label("Label").fill("a11y")
            await page.get_by_label("Proxy URL").fill("ftp://proxy.example.com")
            await button("Save").click()
            await page.get_by_role("dialog").get_by_role("alert").wait_for()
            await check("proxies-add-error")
            await page.get_by_label("Proxy URL").fill(
                "http://user:example-pass@proxy.example.com:8080"
            )
            await button("Save").click()
            await page.get_by_role("button", name="Edit a11y").first.click()
            await check("proxies-edit")
            await button("Cancel").click()
            await check("proxies")
            await page.get_by_role("button", name="Delete a11y").first.click()
            await check("proxies-delete")
            # Delete the proxy, so that the Playground run goes direct.
            await button("Delete").click()
            await page.get_by_text("No proxies yet.").wait_for()

            await go("Playground")
            await check("playground")
            await page.get_by_label("URL", exact=True).fill(f"{target.url}/html")
            await page.get_by_label("Render JavaScript").uncheck()
            await page.get_by_role("button", name="Run").click()
            await page.get_by_role("region", name="Result").get_by_text("Hello fixture").wait_for()
            await check("playground-result")
            await page.get_by_role("tab", name="Headers").click()
            await check("playground-headers")
            await page.get_by_label("URL", exact=True).fill("ftp://example.com")
            await page.get_by_role("button", name="Run").click()
            await page.get_by_role("status").get_by_text("only http and https").wait_for()
            await check("playground-error")

            add_log_rows()
            await go("Log")
            await page.get_by_text("Timed out.").wait_for()
            await check("log")
            # Each control on the Log page shows its focus in forced-colors mode.
            await page.emulate_media(forced_colors="active")
            for _ in range(24):
                await page.keyboard.press("Tab")
                if html := await page.evaluate(NO_OUTLINE):
                    problems.append(f"no focus outline: {html}")
            await page.emulate_media(forced_colors="none")

            await page.get_by_label("Host").fill("nothing.example.com")
            await page.get_by_role("button", name="Apply filters").click()
            await page.get_by_text("No rows match these filters.").wait_for()
            await check("log-no-match")

            await page.goto(live_server + "/no-such-page")
            await page.get_by_role("heading", name="Page not found").wait_for()
            await check("not-found")
            await page.get_by_role("button", name="Log out", exact=True).click()
            await page.get_by_role("button", name="Log in").wait_for()
            await check("login")
        finally:
            await browser.close()
    assert problems == []


async def test_long_names_keep_the_phone_page_and_its_dialogs_on_screen(built, live_server):
    """A key name of 87 and a proxy label of 100 characters with no space, on a 360 px touch phone."""
    name, label = "qa-key-" + "x" * 80, "P" * 100
    wide = "document.documentElement.scrollWidth - document.documentElement.clientWidth"
    async with async_playwright() as p:
        browser = await p.chromium.launch(executable_path=settings().chromium_path or None)
        try:
            # A phone grows its layout viewport to the page width. Then it centers a dialog off screen.
            context = await browser.new_context(
                viewport={"width": 360, "height": 740}, is_mobile=True, has_touch=True
            )
            page = await context.new_page()

            async def on_screen(role: str, button_name: str) -> None:
                button = page.get_by_role(role).get_by_role("button", name=button_name, exact=True)
                box = await button.bounding_box()
                assert box, button_name
                assert box["x"] >= 0, (button_name, box)
                assert box["x"] + box["width"] <= 360, (button_name, box)
                await page.get_by_role(role).get_by_role("button", name="Cancel").click()

            await page.goto(f"{live_server}/setup?token={owner.new_token(settings().data_dir)}")
            await page.get_by_label("Owner password").fill(PASSWORD)
            await page.get_by_role("button", name="Save password").click()
            await page.get_by_role("heading", name="Keys").wait_for()
            await page.get_by_role("button", name="Create key").first.click()
            await page.get_by_label("Name").fill(name)
            await page.get_by_role("button", name="Create", exact=True).click()
            await page.get_by_role("button", name="Done").click()
            await page.reload()
            await page.get_by_role("heading", name=name).wait_for()
            assert await page.evaluate(wide) == 0
            await page.get_by_role("button", name="Create key").click()
            await on_screen("dialog", "Create")
            await page.get_by_role("button", name=f"Revoke {name}").click()
            await on_screen("alertdialog", "Revoke key")

            await page.goto(f"{live_server}/proxies")
            await page.get_by_role("button", name="Add proxy").click()
            await page.get_by_label("Label").fill(label)
            await page.get_by_label("Proxy URL").fill(
                "http://user:example-pass@proxy.example.com:8080"
            )
            await page.get_by_role("button", name="Save").click()
            await page.reload()
            await page.get_by_role("heading", name=label).wait_for()
            assert await page.evaluate(wide) == 0
            await page.get_by_role("button", name=f"Edit {label}").click()
            await on_screen("dialog", "Save")
            await page.get_by_role("button", name=f"Delete {label}").click()
            await on_screen("alertdialog", "Delete")

            # On a desktop, the long name wraps, and the prefix of the key stays on one line.
            await page.set_viewport_size({"width": 1280, "height": 800})
            await page.goto(f"{live_server}/keys")
            prefix = page.get_by_role("region", name="Keys").locator("code")
            # The "…" can be a second box on the same line, so the test counts the line tops.
            tops = "(code) => new Set([...code.getClientRects()].map((box) => box.top)).size"
            assert await prefix.evaluate(tops) == 1
        finally:
            await browser.close()


async def test_a_long_word_in_the_playground_status_line_wraps_in_the_card(built, live_server):
    """A failed run names a proxy label of 100 characters with no space. The answer is a fake."""
    message = f"The proxy {'P' * 100} did not answer."
    result = {"status": 502, "headers": {}, "duration_ms": 900, "truncated": False}
    result |= {"binary": False, "body": json.dumps({"message": message})}
    async with async_playwright() as p:
        browser = await p.chromium.launch(executable_path=settings().chromium_path or None)
        try:
            context = await browser.new_context(
                viewport={"width": 360, "height": 740}, is_mobile=True, has_touch=True
            )
            page = await context.new_page()
            await page.route("**/admin/api/playground", lambda r: r.fulfill(json=result))
            await page.goto(f"{live_server}/setup?token={owner.new_token(settings().data_dir)}")
            await page.get_by_label("Owner password").fill(PASSWORD)
            await page.get_by_role("button", name="Save password").click()
            await page.get_by_role("heading", name="Keys").wait_for()
            await page.goto(f"{live_server}/playground")
            await page.get_by_label("URL").fill("https://example.com")
            await page.get_by_role("button", name="Run", exact=True).click()
            status = page.get_by_role("status").filter(has_text="did not answer")
            await status.wait_for()
            inside = """(line) => {
              const card = line.closest('[class*="rounded-xl"]').getBoundingClientRect()
              const box = line.getBoundingClientRect()
              return line.scrollWidth <= line.clientWidth && box.right <= card.right
            }"""
            assert await status.evaluate(inside)
        finally:
            await browser.close()


async def test_local_times_with_a_long_zone_name_keep_the_phone_page_on_screen(built, live_server):
    """A revoked key and the Log rows show a local time with its zone, for example "GMT+5:30"."""
    name = "qa-key-" + "x" * 80
    wide = "document.documentElement.scrollWidth - document.documentElement.clientWidth"
    async with async_playwright() as p:
        browser = await p.chromium.launch(executable_path=settings().chromium_path or None)
        try:
            context = await browser.new_context(
                viewport={"width": 360, "height": 740},
                is_mobile=True,
                has_touch=True,
                timezone_id="Asia/Kolkata",
            )
            page = await context.new_page()
            await page.goto(f"{live_server}/setup?token={owner.new_token(settings().data_dir)}")
            await page.get_by_label("Owner password").fill(PASSWORD)
            await page.get_by_role("button", name="Save password").click()
            await page.get_by_role("heading", name="Keys").wait_for()
            await page.get_by_role("button", name="Create key").first.click()
            await page.get_by_label("Name").fill(name)
            await page.get_by_role("button", name="Create", exact=True).click()
            await page.get_by_role("button", name="Done").click()
            await page.get_by_role("button", name=f"Revoke {name}").click()
            await page.get_by_role("alertdialog").get_by_role("button", name="Revoke key").click()
            # The phone cards show. The hidden desktop table has the same time.
            await page.locator("time:visible", has_text="GMT+5:30").wait_for()
            assert await page.evaluate(wide) == 0

            add_log_rows()
            await page.goto(f"{live_server}/log")
            await page.get_by_text("3 rows shown.").wait_for()
            times = page.locator("time:visible", has_text="GMT+5:30")
            assert await times.count() == 3
            assert await page.evaluate(wide) == 0
            # In a table cell, the time and its zone stay on one line.
            tops = "(time) => new Set([...time.getClientRects()].map((box) => box.top)).size"
            assert await times.first.evaluate(tops) == 1
        finally:
            await browser.close()


# On or open: a check box, a radio, or the details of a summary.
STATE = "(el) => el.matches('summary') ? el.parentElement.open : el.checked"


async def test_each_small_control_has_a_touch_target_of_44_px(built, live_server):
    """On a 360 px touch phone, the label row or the summary is the target, and a tap on its edge works."""
    async with async_playwright() as p:
        browser = await p.chromium.launch(executable_path=settings().chromium_path or None)
        try:
            # No zoom-in of the dialog, so the test measures the final size.
            context = await browser.new_context(
                viewport={"width": 360, "height": 740},
                is_mobile=True,
                has_touch=True,
                reduced_motion="reduce",
            )
            page = await context.new_page()

            async def target(control: Locator) -> None:
                name = await control.evaluate("(el) => el.closest('label, summary').textContent")
                hit = control.locator("xpath=ancestor-or-self::*[self::label or self::summary][1]")
                await hit.evaluate("(el) => el.scrollIntoView({block: 'center', inline: 'center'})")
                box = await hit.bounding_box()
                assert box, name
                assert box["width"] >= 44, (name, box)
                assert box["height"] >= 44, (name, box)
                # A tap 2 px above the bottom edge changes the control.
                before = await control.evaluate(STATE)
                await page.touchscreen.tap(box["x"] + 22, box["y"] + box["height"] - 2)
                await page.wait_for_function(
                    f"([el, before]) => ({STATE})(el) !== before",
                    arg=[await control.element_handle(), before],
                    timeout=2000,
                )

            await page.goto(f"{live_server}/setup?token={owner.new_token(settings().data_dir)}")
            await page.get_by_label("Owner password").fill(PASSWORD)
            await page.get_by_role("button", name="Save password").click()
            await page.get_by_role("heading", name="Keys").wait_for()
            # System is on at the start, so each tap turns a radio on.
            for theme in ("Light", "Dark", "System"):
                await target(page.get_by_role("radio", name=theme))

            await page.goto(f"{live_server}/playground")
            for name in ("Render JavaScript", "Block images and fonts", "Premium proxy"):
                await target(page.get_by_role("checkbox", name=name))

            add_log_rows()
            await page.goto(f"{live_server}/log")
            await target(page.get_by_role("checkbox", name="Errors only"))
            await target(page.locator("summary", has_text="Blocked."))

            # The Edit dialog has both check boxes. The Add dialog has no "Enabled".
            await page.goto(f"{live_server}/proxies")
            await page.get_by_role("button", name="Add proxy").click()
            await page.get_by_label("Label").fill("phone")
            await page.get_by_label("Proxy URL").fill("http://proxy.example.com:8080")
            await page.get_by_role("button", name="Save").click()
            await page.get_by_role("button", name="Edit phone").click()
            dialog = page.get_by_role("dialog")
            for name in ("Premium proxy", "Enabled"):
                await target(dialog.get_by_role("checkbox", name=name))
        finally:
            await browser.close()


async def test_a_session_that_ends_in_the_create_dialog_keeps_the_name(built, live_server):
    """The cookies go, Create keeps the dialog and links to the login, and Create works after it."""
    async with async_playwright() as p:
        browser = await p.chromium.launch(executable_path=settings().chromium_path or None)
        try:
            context = await browser.new_context()
            page = await context.new_page()
            await page.goto(f"{live_server}/setup?token={owner.new_token(settings().data_dir)}")
            await page.get_by_label("Owner password").fill(PASSWORD)
            await page.get_by_role("button", name="Save password").click()
            await page.get_by_role("heading", name="Keys").wait_for()
            await page.get_by_role("button", name="Create key").first.click()
            await page.get_by_label("Name").fill("expiry-key")
            await context.clear_cookies()
            await page.get_by_role("button", name="Create", exact=True).click()
            alert = page.get_by_role("dialog").get_by_role("alert")
            await alert.get_by_text("Your session ended.").wait_for()
            assert await alert.inner_text() == (
                "Your session ended. Log in again in a new tab, then select Create again."
            )
            assert await page.get_by_label("Name").input_value() == "expiry-key"
            assert page.url == f"{live_server}/keys"
            # The link opens the login page in a second page. The two pages share the new cookie.
            async with context.expect_page() as opened:
                await alert.get_by_role("link", name="Log in again in a new tab").click()
            login = await opened.value
            await login.get_by_label("Password").fill(PASSWORD)
            await login.get_by_role("button", name="Log in").click()
            await login.get_by_role("heading", name="Keys").wait_for()
            await page.bring_to_front()
            await page.get_by_role("button", name="Create", exact=True).click()
            await page.get_by_role("dialog", name="Your new key").wait_for()
        finally:
            await browser.close()


# The page y of the title, the subtitle, the header action and the first block after the header.
HEADER_TOPS = """async () => {
  await document.fonts.ready
  const main = document.querySelector('main')
  const title = main.querySelector('h1')
  const subtitle = title.nextElementSibling
  let block = subtitle
  while (block.parentElement !== main) block = block.parentElement
  const top = (element) => element && element.getBoundingClientRect().top + scrollY
  const tops = { title: top(title), subtitle: top(subtitle), content: top(block.nextElementSibling) }
  return { ...tops, action: top(block.querySelector('button')), focused: document.activeElement === title }
}"""


async def test_each_page_has_the_same_header_layout(built, live_server):
    """At 1440 x 900, the header parts and the content start at the same y on each page."""
    async with async_playwright() as p:
        browser = await p.chromium.launch(executable_path=settings().chromium_path or None)
        try:
            page = await (
                await browser.new_context(viewport={"width": 1440, "height": 900})
            ).new_page()
            await page.goto(f"{live_server}/setup?token={owner.new_token(settings().data_dir)}")
            await page.get_by_label("Owner password").fill(PASSWORD)
            await page.get_by_role("button", name="Save password").click()
            await page.get_by_role("heading", name="Keys").wait_for()
            tops = {}
            for name in ("Proxies", "Playground", "Log", "Keys"):
                await page.get_by_role("link", name=name).click()
                await page.get_by_role("heading", name=name).wait_for()
                tops[name] = await page.evaluate(HEADER_TOPS)
        finally:
            await browser.close()
    # After a route change, the h1 has the focus.
    assert all(top.pop("focused") for top in tops.values()), tops
    actions = [tops[name].pop("action") for name in ("Keys", "Proxies")]
    assert None not in actions, tops
    assert abs(actions[0] - actions[1]) <= 1, tops
    for part in ("title", "subtitle", "content"):
        values = [top[part] for top in tops.values()]
        assert max(values) - min(values) <= 1, (part, tops)
