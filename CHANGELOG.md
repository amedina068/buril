# Changelog

All notable changes to this project are in this file. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.2.3] - 2026-12-31

**This version has a security correction. Update as soon as possible.** Version 0.2.2 and earlier have the fault.

It has no migration and no new setting. To upgrade, pull the new image and start it again. If you set `BURIL_CHROMIUM_PATH`, read the first line below.

### Security

- A page can no longer stop the browser requests of the server. The Chromium of buril now opens no popup. A full Chromium from `BURIL_CHROMIUM_PATH` still opens them. If a page does not close in 10 seconds, buril starts a new browser for the next request.

### Changed

- The image build uses Node 26 for the admin app. The runtime image does not contain Node.
- A source install accepts uv 0.14.x. The minimum is uv 0.13.4.
- The admin app uses Base UI 1.10.0, TanStack Query 5.108.9 and lucide-react 1.96.0.

## [0.2.2] - 2026-12-29

This release has fixes for the scrape answers, the request log and the server start. It has no migration and no new setting. To upgrade, pull the new image and start it again.

### Fixed

- `return_page_text` dropped the text after 255 levels of elements, with no error. The limit is now 2048 levels, the same as `extract_rules`.
- `return_page_text` gave 500 for a page with a control character. buril now removes the character.
- With `render_js=false`, a page with its charset only in a meta tag lost its accents, for example an ISO-8859-1 page. If the page is not valid UTF-8, buril now reads it with this charset. The `Content-Type` of the answer also names the charset.
- `extract_rules` gave 400 with "nested too deeply" for a page with many levels of elements. The rules were correct.
- `extract_rules` with an XPath that selects text and an `@attr` output gave 500. The value is now `null`.
- `extract_rules` on a JSON answer gave 400 with a message about a selector that is not valid. The message now says that the target sent JSON.
- A 204 answer with `extract_rules` sent a body, which broke the connection of the client. The answer now has no body.
- A lone surrogate in `extract_rules` gave 500 after the fetch. It now gives 400 before the fetch.
- With `render_js=false`, a redirect to a URL with a raw space gave 400. buril now sends the space as `%20`.
- A redirect to a URL that is not valid now gives a target error, not an internal error of buril.
- A `Content-Type` with characters outside latin-1 gave 500. buril now removes these characters.
- `country_code` now ignores the spaces around the value.
- When the queue of the request log was full, buril lost rows with no message. The server log now has a warning with the number of lost rows, at most one time each minute.
- The setup URL is now valid when `BURIL_HOST` is an IPv6 address.
- A new publish of an old release moved the `latest` image tag back to that release. Only the newest release now moves `latest`.
- The warning about short env keys now also shows for a bind to `::`.
- The log filter now finds a request whose host has a trailing dot.
- `HEAD /health` gave 405. It now gives the same status as `GET /health`, with no body.

### Security

- The request log now also hides the values of params with `pwd`, `passwd`, `passphrase`, `jwt` or `credential` in the name.

## [0.2.1] - 2026-12-28

This release has fixes for clients that move from ScrapingBee. It has no migration and no new setting. To upgrade, pull the new image and start it again.

### Fixed

- A `url` with a raw space gave 400. buril now sends each space as `%20`, the same as ScrapingBee. A space in the host still gives 400.
- An object rule in `extract_rules` with `selector` set to `"a@href"` and no `output` gave 400. buril now reads the part after `@` as the attribute, the same as the short string form. An XPath selector does not change.
- A `render_js` page whose server sends part of the HTML and keeps the connection open gave 500 after the deadline. buril now reads the page when its markup has not grown for 10 seconds and no other request is open. Chromium and Camoufox both use this rule.

## [0.2.0] - 2026-12-28

### Upgrade from pyscrap

Version 0.2.0 changes the product name from pyscrap to buril. Before you upgrade, read "Upgrade from pyscrap" in [INSTALL.md](INSTALL.md#upgrade-from-pyscrap). These changes can break an install:

- The image is `ghcr.io/amedina068/buril`. The tags of version 0.1 stay at `ghcr.io/amedina068/pyscrap`.
- The CLI command is `buril`.
- The env variables start with `BURIL_`. For one release, buril also reads each old `PYSCRAP_*` name and logs one warning line for it. If both names are set, the `BURIL_*` value wins.
- In the image, `PYSCRAP_HOST`, `PYSCRAP_PORT` and `PYSCRAP_DATA_DIR` have no effect, because the image sets the `BURIL_*` names. Rename them.
- The compose service is `buril`. Run `docker compose up -d --remove-orphans` one time. Without it, the old `pyscrap` container keeps port 8080.
- The volume name stays `pyscrap`, so an upgrade keeps its data. An install from 0.1 keeps `/data/pyscrap.db`. A new install uses `/data/buril.db`.
- The admin session cookie has a new name and a session id. Log in again one time after the upgrade.
- The database migration 003 adds the table of ended sessions. Version 0.1 refuses the migrated database, so back up the volume first. A rollback to 0.1 needs that backup.

### Added

- **Admin app on the new design**: its own fonts, a light and a dark theme with a theme choice, and new Login, Setup, Keys, Proxies, Playground and Log pages.
- On a phone, the admin app nav is a tab bar at the bottom of the screen. Keys and Proxies show one card for each row.
- Keys, Proxies and Log have the same loading, empty and error states. An error has a "Try again" button.
- The admin footer shows the server version.
- The `cookies` param takes the ScrapingBee format. buril sends the cookies only to the scheme, host and port of `url`.
- `return_page_text=true` gives the text of the page as `text/plain`, one line for each block.
- A target answer has the header `Spb-ignored-params` when the request has a param that buril does not read.
- `BURIL_BROWSER_MAX_PAGES` and `BURIL_BROWSER_IDLE_SECONDS`. buril starts a new browser after a number of pages and closes a browser that has no open page. After a close, buril stops the browser processes that still run.
- `GET /health?deep=1` shows the server memory and the state, pages, processes and memory of each browser. It needs the admin session.
- `scripts/canary.py` scrapes a short list of public bot-check test pages and reports the pass rate. A workflow runs it on the image each week and on demand.
- A weekly workflow builds the image and scans it with Grype. It fails on a HIGH or CRITICAL finding that has a fix.
- The published image has a signed SLSA provenance and an SBOM. To verify an image, run `gh attestation verify oci://ghcr.io/amedina068/buril:<version> --owner amedina068`.
- **CI gate**: `uv audit` of the locked runtime Python packages, an offline zizmor audit of the workflows, and a test run on Python 3.14. The audit skips an advisory only while no fix exists.
- **Admin app gates**: the build fails when the JS, CSS or fonts are over the size budget, or when `index.html` has an inline style or script. A browser test opens the built admin app with the real CSP. axe checks each page and dialog in both themes.
- New tests cover the scrape params, the extract rules, the redaction of secrets and the URL checks with generated input. The branch coverage floor is 92 percent.

### Changed

- The image download is about 1.1 GB, from 2.1 GB in 0.1. The image has only the Chromium headless shell and only the Linux fonts of Camoufox. To use another Chromium with `BURIL_CHROMIUM_PATH`, mount its binary in the container.
- Camoufox always claims Linux. Before, it chose Windows, macOS or Linux at random for each launch.
- Log out ends only the session of this browser. Before, it ended all sessions. `owner:reset` still ends all sessions.
- `PUT /admin/api/proxies/<id>` replaces the whole proxy, and a missing field gives 422. An empty `url` keeps the stored URL. An empty `country` means any country.
- The admin API takes only a JSON boolean for `premium` and `enabled`, and only a JSON integer or null for `monthly_quota` and `max_concurrency`.
- `return_page_markdown` gives 400. `return_page_source=true` gives 400 when `render_js` is on.
- A path that is not an admin app route gets 404. The app still shows "Page not found", with a link to Keys.
- The `/health?deep=1` errors have the admin error shape: `{"message": ..., "field": ...}`.
- The admin dialogs use Base UI. Tab stays in the dialog, Escape closes only the top dialog, and the page behind the dialog does not scroll.
- Each admin page loads as a separate file. The login page loads less code.
- Keys, Proxies, Playground and Log use one page header layout, so the page does not move at a navigation.
- The Keys empty state has one "Create key" button. The proxy dialog uses the name "Premium proxy" and check boxes, the same as the Playground.
- The Log shows the Status column second at each width.
- The Playground shows a duration of 1000 ms or more in seconds, for example "11.3 s". It shows "The body is empty." for an empty body. The curl tab puts each argument on its own line.
- Each time in the admin app shows the short name of the local time zone.
- The login page says that the person who runs the server can reset the password with `buril owner:reset`, and links to the steps.
- The start screen shows "Loading…" only after 300 ms.
- Dependabot shows the playwright and camoufox updates in a separate pull request. It no longer ignores them.
- A source install needs uv 0.13.x. A manual lock update waits 7 days after a release.

### Fixed

- On a server in the UTC time zone, Camoufox claims Europe/London. Cloudflare sends a UTC browser to the interactive check, so the 0.1 image failed Cloudflare pages that a local run passed.
- When the plain HTTP retry with a kept clearance gets a challenge again, buril returns the page that Camoufox served, not the 403 challenge page.
- Camoufox waits for a challenge page with a title in another language.
- A page that has the Cloudflare bot script is not a challenge.
- After a challenge, the clearance cookies and the `cookies` param go in one Cookie line.
- When Camoufox serves a plain fetch, `Spb-ignored-params` and the request log name Camoufox as the transport.
- A request that is cancelled during a browser launch or a new context does not leave the context open.
- The server closes the browsers, the request log and the database when an error stops it during shutdown.
- `key:revoke --json` shows `revoked_at` on the first revoke.
- `buril status` counts only the browsers of its own data dir.
- An error for a bad value in an old `PYSCRAP_*` variable names that variable and the new `BURIL_*` name.
- The proxy pool refuses a proxy URL with a raw `@` or an encoded control character in the user name or the password. An example is `%0A`. Write `@` as `%40`.
- When the session ends during a write or a list reload, the page and the form values stay. The error has a login link that opens in a new tab.
- A long key name, proxy label or status text wraps and does not make the phone page wider than the screen. The masked proxy URL breaks only after `/`, `:` or `@`.
- The app header fits at 640 px, has a solid background, and has a "Skip to main content" link as the first focus stop.
- On a touch screen, the theme choices, the check boxes and the Log error summary have a target of 44 px.
- The README gives the version of the params table. It says that a request line of more than 64 KB gets a plain-text 400 from the HTTP server.
- The INSTALL.md upgrade steps stop and back up the 0.1 container `pyscrap`. CONTRIBUTING.md describes the Dependabot browsers pull request.

### Security

- `redact()` hides the password of a percent-encoded nested URL in logs and errors.
- The request log writes one redacted line for a purge or insert failure, not a traceback.
- Only the publish job can write packages. The workflows have read access by default.
- New regression tests cover 100.64.0.0/10 and 64:ff9b:1::/48 targets, secrets in logs and errors, and sessions after a password change. They also cover target HTML in the Playground and the Log.

## [0.1.1] - 2026-12-24

### Security

- `extract_rules` refuses an XPath that uses the EXSLT `re:` or `set:` functions, with 400. Before, a crafted regex in an XPath used the CPU for minutes and stopped the server. Upgrade if you give API keys to other people.

## [0.1.0] - 2026-12-16

### Added

- **Scrape API** at `/api/v1/` with the ScrapingBee HTML API contract for the params in the README table. Only the params in the README 400 row return 400. Other params are ignored.
- **API keys** in SQLite, with an optional monthly quota and an optional limit of requests in flight.
- **Request log** with one row for each scrape and a retention setting.
- **Proxy pool** with a country, a premium flag, a connection test and URLs encrypted at rest.
- **Admin app** with setup, login, keys, playground, proxies and the request log.
- **CLI** with `--json`: `serve`, `install`, `status`, `doctor`, `setup-url`, `owner:reset`, `key:create`, `key:list` and `key:revoke`.
- **Image** for `linux/amd64` with Chromium and Camoufox, one `/data` volume and port 8080.
- **SSRF filter** for all browser traffic, and `Content-Security-Policy: sandbox` on the scrape responses.
- **CI gate** in `scripts/ci-local.sh`: ruff with an extended rule set, mypy in strict mode, a branch coverage floor of 91 percent, `npm audit`, and admin API types that come from the server schema.

### Security

- `forward_headers` with `render_js=true` no longer sends the headers to a redirect host. pyscrap no longer forwards routing or framing headers.
- Admin writes now refuse a Host that is not an IP address, `localhost` or a name in the new `PYSCRAP_ALLOWED_HOSTS` (421). Installs reached by a host name must set it. The login lockout 429 now sends `Retry-After`.
- The scrape API refuses a URL with a backslash, a space or a control character, and a URL with no host or a bad port, before the fetch (400).
- Each fetch path stops at 50 MB: the plain HTTP path, the egress proxy of the browsers, and the page that Chromium or Camoufox returns. A request through a pool proxy skips the egress byte cap, but the page cap and the container memory limit still apply.
- `extract_rules` runs outside the event loop, and the request ends at its deadline. A slow XPath no longer stops the server.
- Each wait of a request ends at its deadline: the turn of the host, the HTTP, browser and stealth slots, the challenge lock and the DNS check.
- An admin API body over 64 KB gets 413 (4 MB for the playground). The setup token has a limit of 128 characters.
- The owner password hash uses scrypt with N=2^17. A good login replaces an older hash.
- A key with a quota reserves one request before the fetch, so parallel requests cannot go past the quota.
- The kept Cloudflare cookies go only to their own domain.
- An error text names a pool proxy by its label, not by its host and port.
- The compose files and `install.sh` give the container a 3 GB memory limit, a 1024 process limit and a 512 MB tmpfs on `/tmp`. The image build checks the Camoufox build and its sha256.

### Upgrade

- The default port is now 8080. To keep an old port, set `PYSCRAP_PORT`.
- `PYSCRAP_CHROMIUM_PATH` is now empty by default, which means the Playwright Chromium. To keep a system Chromium, set the path.
- Env keys in `PYSCRAP_API_KEYS` keep working, with no quota.
- `PYSCRAP_DATA_DIR` holds the new database. Its default is `./data`, relative to the working directory. For a source install, set an absolute path.
- A source install that uses the default Chromium must run `uv run playwright install chromium` one time.
- If you open pyscrap with a host name, for example behind a reverse proxy with a domain, set `PYSCRAP_ALLOWED_HOSTS` to that name. Without it, login and setup return 421.
- A `timeout` below 1000 ms is now ignored, and the default timeout applies.
- pyscrap refuses a setting out of range when it starts, and prints the variable with a fix (exit 2). Examples are a concurrency below 1, a port above 65535 and a timeout of 0.
- `wait` and `timeout` take ASCII digits only. pyscrap ignores a value with other characters or with more than 9 digits.

[Unreleased]: https://github.com/amedina068/buril/compare/v0.2.3...HEAD
[0.2.3]: https://github.com/amedina068/buril/compare/v0.2.2...v0.2.3
[0.2.2]: https://github.com/amedina068/buril/compare/v0.2.1...v0.2.2
[0.2.1]: https://github.com/amedina068/buril/compare/v0.2.0...v0.2.1
[0.2.0]: https://github.com/amedina068/buril/compare/v0.1.1...v0.2.0
[0.1.1]: https://github.com/amedina068/pyscrap/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/amedina068/pyscrap/releases/tag/v0.1.0
