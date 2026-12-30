# buril

Your own scraping API, cut to the line.

[![ci](https://github.com/amedina068/buril/actions/workflows/ci.yml/badge.svg)](https://github.com/amedina068/buril/actions/workflows/ci.yml)

A self-hosted scraper API that accepts the ScrapingBee HTML API contract, with an admin for keys, quotas and proxies. It has best-effort browser challenge handling: if a site shows the Cloudflare "Just a moment..." page, buril tries to pass it in a browser.

```sh
docker run -d --name buril --restart unless-stopped -p 127.0.0.1:8080:8080 -v pyscrap:/data --shm-size=1g --memory 3g --pids-limit 1024 --tmpfs /tmp:size=512m ghcr.io/amedina068/buril
docker logs buril 2>&1 | tail -2
#   ✓ buril is ready (3.1s)
#   → Open http://localhost:8080/setup?token=... (valid for 1 hour, until you set a password)
```

Open the setup URL. Set a password of 12 to 1024 characters that is not only spaces. Then create an API key on the Keys page. Send a request with the key:

```sh
curl "http://localhost:8080/api/v1/?api_key=YOUR_API_KEY&url=https://example.com"
```

Chromium needs more than the default 64 MB of `/dev/shm`, so keep `--shm-size=1g`. The memory, process and `/tmp` limits fit one Chromium and one Camoufox at the default concurrency. If you raise `BURIL_BROWSER_CONCURRENCY`, raise `--memory` too. The image is for `linux/amd64` only. It is about a 1.1 GB download and takes about 2.8 GB of disk. It has the Chromium headless shell, not the full Chromium. To use another Chromium in the container, mount its binary and set `BURIL_CHROMIUM_PATH` to it. If you lose the setup URL, run `docker exec buril buril setup-url`. While no owner exists, buril makes a new setup URL at each start and for each `install`, `setup-url` or `owner:reset`. The new URL replaces the older one, so the older setup URL stops working. After the setup, log in at `http://localhost:8080/login`. To install with an AI agent, give it [INSTALL.md](INSTALL.md).

buril is not affiliated with ScrapingBee. buril is compatible with the ScrapingBee HTML API for the parameters in the [Supported params](#supported-params) table.

### With Docker Compose or the install script

- `install.sh` runs the image with the options of the quick start. It also drops all capabilities, sets `no-new-privileges`, and gives buril 30 s to stop. Then it prints the setup URL. Run `./install.sh --dry-run` to see the commands.
- `docker compose -f docker-compose.image.yml up -d` runs the published image. Set `BURIL_VERSION=0.2.2` to pin a release.
- `docker compose up -d` builds the image from this checkout and runs it.

All three bind to `127.0.0.1:8080` and set the same limits as the quick start.

## Migrate from ScrapingBee

Change the base URL from `https://app.scrapingbee.com/api/v1/` to `http://localhost:8080/api/v1/`, and use a buril key. The official Python SDK has no base URL argument, so set the attribute after you create the client:

```python
client = ScrapingBeeClient(api_key="YOUR_API_KEY")
client.HTML_API_URL = "http://localhost:8080/api/v1/"
```

## What buril is

A client of the ScrapingBee HTML API changes only the base URL and the key. The code of the client does not change. buril fetches a page with a Chrome TLS fingerprint, or in Chromium when `render_js` is on. If the page shows a Cloudflare challenge, buril opens it in Camoufox and keeps the clearance cookie. This challenge handling is best effort. Some challenges do not finish.

| Tool | What it gives |
|---|---|
| buril | The ScrapingBee HTML API contract, browser challenge handling, and an admin for keys, quotas and proxies |
| Firecrawl | Its own API |
| FlareSolverr, Byparr | Cloudflare challenge handling only |
| Browserless | Headless browsers with its own REST API |

## Supported params

| Param | v0.2 |
|---|---|
| `api_key`, `url`, `render_js`, `wait`, `wait_for`, `extract_rules`, `forward_headers`, `block_resources`, `timeout`, `return_page_source`, `cookies`, `return_page_text` | Supported |
| `premium_proxy`, `country_code` | Select from the proxy pool. No effect when the pool is empty. |
| `return_page_markdown`, `screenshot`, `screenshot_full_page`, `screenshot_selector`, `js_scenario`, `json_response`, `session_id`, `own_proxy`, `stealth_proxy`, `ai_query`, `ai_extract_rules` | 400 when the value is not empty, `0`, `false`, `no` or `off` |
| `device`, `window_width`, `window_height`, `block_ads`, `transparent_status_code`, `custom_google`, and any other param | Ignored. No error. The answer lists the param in `Spb-ignored-params`. |

- buril sends each space in `url` as `%20`, as ScrapingBee does. A space in the host, a backslash, a tab, another white space character or a control character gives 400.
- `wait` and `timeout` take ASCII digits only. buril ignores a value with other characters or with more than 9 digits.
- A flag with no value or an empty value gets its default. A flag is false for `0`, `false`, `no` and `off`. Every other value counts as true, for example `render_js=maybe`.
- An ignored param has no effect, so the page can differ from the ScrapingBee page. A target answer has the header `Spb-ignored-params`, for example `device,block_ads`, when the request has an ignored param. Each name is percent-encoded. The list stops at 1024 characters.
- `render_js` and `block_resources` are on by default, as in ScrapingBee.
- `return_page_source=true` gives 400 when `render_js` is on. With `render_js=false`, the body is already the HTML of the server, so buril accepts it.
- `forward_headers` sends the `Spb-` headers only to the scheme, host and port of `url`. buril does not forward `Host`, `Content-Length`, the hop-by-hop headers, or `Proxy-*` headers. With `render_js=false`, a redirect hop to the same origin also gets the headers. With `render_js=true`, a redirect hop gets no forwarded header, also on the same host. With `render_js=true`, buril sends each request to that origin with curl, so its TLS fingerprint is not the one of Chromium. When Camoufox opens a Cloudflare challenge, it sends no forwarded header, and `block_resources` has no effect.
- `cookies` takes the ScrapingBee format, for example `a=1;b=2,path=/`. buril sends the cookies only to the scheme, host and port of `url`, with the same rules as `forward_headers`. It does not use the `domain`, `path` and `expires` attributes. A name must be a token, and a value must be printable ASCII. The cap is 8192 characters.
- With `forward_headers`, a `Spb-Cookie` header goes first, then the `cookies` param. When Camoufox opens a Cloudflare challenge, it sends no cookie, and `Spb-ignored-params` lists `cookies`.
- `return_page_text=true` gives the text of the page as `text/plain; charset=utf-8`, with the status of the target. Each block, for example a paragraph or a list item, is one line. The text has no script, style, noscript or template content. It cannot go with `extract_rules`.
- `wait` and `timeout` are in milliseconds. buril uses a `wait` of 35000 at most.
- A `timeout` below 1000 is ignored, and the default timeout applies. This includes `0`, a negative value and a value that is not a number. buril never waits longer than `BURIL_TIMEOUT`.
- A target answer has the header `Spb-resolved-url`, the final URL after the redirects. The header `Spb-initial-status-code` gives the status of the first answer, for example `302` for a redirect.
- The key can also come in an `Authorization: Bearer <key>` header. The `api_key` param wins.

## Status codes

Each error of buril has the JSON body `{"message": "<text>"}` and the header `Spb-cost: 0`.

| Status | Body or cause |
|---|---|
| The status of the target | The target answered. A 4xx or 5xx of the target passes through. |
| 400 | A missing `url`, `extract_rules` that is not valid JSON, an unsupported param, `the host <host> is not a public address`, `only http and https URLs are allowed: <url>`, `The URL has a backslash, a space or a control character. Percent-encode it`, another URL that is not valid (`The URL has no host`, a bad port or a bad host), `wait_for '<selector>' is not a valid selector`, or `No proxy matches premium_proxy=<v> country_code=<cc>` |
| 400 after the target answered | An extract rule failed, or `<param> needs a text response, and the target sent binary data` for `extract_rules` or `return_page_text`. The request counts as usage. |
| 401 | `Invalid api_key`, or `Monthly API calls limit reached: <quota>`. A 401 can mean that the key reached its quota. |
| 429 | `Too many concurrent requests` |
| 404, 405 | A path or a method under `/api/` that buril does not have, for example `POST /api/v1/` |
| 500 | `The target did not answer in <n> s`, `The target could not be read: <reason>`, `The Cloudflare challenge did not finish`, or `Cannot decrypt this proxy. Add it again.` |

If the request went through a proxy from the pool, a timeout or a read error names the proxy, for example `The target did not answer in 5 s through the proxy <label>`.

A request line of more than 64 KB gets 400 with a plain-text body from the HTTP server, not JSON. Send a shorter URL.

## Admin pages

After the setup, open `http://localhost:8080/login` and log in with the owner password. The admin app has these pages:

- **Keys**: create an API key, see its use this month, and revoke it. buril shows a new key one time only.
- **Playground**: run one scrape from the browser, with no API key. It takes the same params as `/api/v1/`. It does not count as usage, and the log shows the key `playground`. The page shows the status, the `Spb-` headers, the body (cut at 2 MB) and the same request as a `curl` command.
- **Proxies**: add, test, edit, turn on or off, and delete the proxies of the pool.
- **Log**: one row for each scrape that buril started, newest first, 50 rows for each page. You can filter by key, by host and by errors only (status 400 or more). The log keeps each row for the days in `BURIL_LOG_RETENTION_DAYS` (14 by default).

"Log out" ends the session of this browser only. A copy of its cookie also stops working. `buril owner:reset` ends all sessions. If you forget the password, read the [CLI](#cli) section.

## API keys and quotas

Create keys on the Keys page or with `buril key:create --name <name> [--quota N] [--concurrency N]`. buril stores only a hash of each key. A key can have a monthly quota (UTC months) and a limit of requests in flight (`max_concurrency`).

Usage counts only a request that the target answered, with any status. A key with a quota reserves one request before the fetch. If the target does not answer, buril gives the request back. Thus parallel requests cannot go past the quota. A request in flight shows in the usage.

You can also set keys in the environment: `BURIL_API_KEYS='["<a long random key>"]'`. Env keys have no quota and no concurrency limit. buril does not hash env keys, so anyone who can read the environment can read them. Use long random values. <!-- gitleaks:allow (a placeholder, not a key) -->

## Proxy pool

Add proxies on the Proxies page, with a country and a premium flag. buril encrypts each proxy URL with a key in `/data/.secrets`.

- With no enabled proxy, buril fetches direct. `premium_proxy` and `country_code` have no effect.
- With enabled proxies, `premium_proxy=true` selects a premium proxy, else a standard proxy. `country_code` selects the country. buril uses the matches in turn.
- If no proxy matches, buril returns 400. It never falls back to a direct fetch, because that shows the IP of your server.

A proxy URL must start with `http://` or `https://`. A user name needs a password of 8 or more characters. If the user name or the password has an `@`, write it as `%40`. The URL must not have a path, a query, or a fragment. SOCKS proxies are not supported. `own_proxy` is not supported, so add your proxy to the pool.

buril checks that the target name resolves to a public address. Without a proxy, a filter in buril connects the browsers only to the checked address. A proxy from the pool replaces this filter, and the proxy resolves the name again. Thus split-horizon DNS and DNS rebinding are not covered through a proxy. A proxy inside a private network voids the guard for the names that it resolves. Add only proxies that you trust and that cannot reach your private network.

Without a proxy, the filter also closes a browser response after 50 MB. A request through a proxy from the pool does not go through the filter, so this byte cap does not apply. The 50 MB cap on the page HTML and the memory limit of the container still apply.

## Run on a server

The quick start binds to `127.0.0.1`. Do not publish port 8080 to the internet, because a stranger can open `/setup` before you.

1. Find the address of your reverse proxy, as the container sees it. For a proxy on the same host, this is usually the Docker gateway, for example `172.17.0.1`.
2. Start the container with the quick start command plus `-e FORWARDED_ALLOW_IPS=<that address>`. Keep `--shm-size=1g`.
3. Add `-e BURIL_ALLOWED_HOSTS=<your domain>`, for example `scrape.example.com`. Without it, login and setup return 421.
4. Put an HTTPS reverse proxy (Caddy or nginx) in front of `127.0.0.1:8080`.
5. Open the setup URL with your HTTPS host in place of `http://localhost:8080`.
6. To stop the container, use `docker stop -t 30 buril`. buril needs up to 15 s to finish the open requests and write the log.

For nginx, use a server block like this one:

```nginx
server {
    listen 443 ssl;
    server_name scrape.example.com;
    # Add your ssl_certificate and ssl_certificate_key lines here.

    location / {
        proxy_pass http://127.0.0.1:8080;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 150s;
    }
}
```

- `Host $host` is necessary. The admin app compares the Origin with the Host. Without this line, setup and login return 403.
- `proxy_read_timeout 150s` is longer than the 140 s scrape timeout. The nginx default of 60 s ends long scrapes with a 504.

For Caddy, `reverse_proxy 127.0.0.1:8080` in your site block is sufficient. Caddy passes the original Host and the forwarded headers, and it has no read timeout by default.

By default, buril trusts no proxy headers. If you run buril from source behind a reverse proxy on the same host, set `FORWARDED_ALLOW_IPS=127.0.0.1`.

Without `FORWARDED_ALLOW_IPS`, all clients have the IP of the reverse proxy. Then 5 failed logins from anyone lock out the owner for up to 15 minutes. Also, the session cookie loses the `Secure` flag, because buril sees HTTP.

Do not set `FORWARDED_ALLOW_IPS=*`. With `*`, any client can send a false `X-Forwarded-For` header and get around the login limit.

`GET /health` answers `{"status": "ok"}` with no login. The image health check uses it. `HEAD /health` gives the same status with no body. `GET /health?deep=1` needs the admin session cookie, else it returns 401. It shows the server memory and each browser: its state (`open` or `closing`), its pages since the launch, its open pages (`in_flight`), its process count and its RSS in bytes. Without `/proc`, the counts are `null`.

## Settings

| Variable | Default | Effect |
|---|---|---|
| `BURIL_API_KEYS` | `[]` | Env keys as a JSON list |
| `BURIL_HOST`, `BURIL_PORT` | `0.0.0.0`, `8080` in the image. `127.0.0.1`, `8080` from source | The bind address |
| `BURIL_DATA_DIR` | `/data` in the image. `./data` from source | The database and the secrets |
| `BURIL_TIMEOUT` | `140` | The default target timeout in seconds |
| `BURIL_BROWSER_CONCURRENCY` | `3` | Chromium pages at one time |
| `BURIL_STEALTH_CONCURRENCY` | `2` | Camoufox pages at one time |
| `BURIL_HTTP_CONCURRENCY` | `16` | Plain HTTP requests at one time |
| `BURIL_BROWSER_MAX_PAGES` | `200` | The pages of one browser. Then a new browser starts, and the old browser closes after its last page. `0` keeps the browser. |
| `BURIL_BROWSER_IDLE_SECONDS` | `300` | The seconds with no page before a browser closes. The next page starts it again. `0` keeps it open. |
| `BURIL_PER_HOST_INTERVAL` | `0.5` | The minimum seconds between two requests to one host |
| `BURIL_LOG_RETENTION_DAYS` | `14` | The days that the request log keeps a row |
| `BURIL_PROXY_CHECK_URL` | `https://api.ipify.org?format=json` | The URL of the proxy test |
| `BURIL_CHROMIUM_PATH` | empty (the Playwright Chromium) | Another Chromium binary |
| `TZ` | `UTC` in the image | The time zone of the server. Camoufox claims it. If it is UTC, Camoufox claims `Europe/London`, because Cloudflare sends a UTC browser to a manual check. |
| `FORWARDED_ALLOW_IPS` | empty (trust no proxy) | The reverse proxies that buril trusts |
| `BURIL_ALLOWED_HOSTS` | empty (only IP addresses and `localhost`) | The host names that the admin app accepts, comma-separated. The case and the port have no effect. If you open buril with a host name (a reverse proxy with a domain, or a tailnet name), add the name here. Without it, login, setup and each admin change return 421. This rule blocks DNS-rebinding pages. |

Version 0.2 also reads the old `PYSCRAP_*` names, with a warning. A `BURIL_*` name wins. Read "Upgrade from pyscrap" in [INSTALL.md](INSTALL.md).

`BURIL_ALLOW_PRIVATE` is for the tests only. It turns off the guard against private targets. Never set it on an instance.

## CLI

Run each command in the container with `docker exec buril buril <command>`. With `--json`, a command prints one JSON object on stdout. The exit codes are `0` (success), `1` (failed), `2` (bad input) and `3` (conflict).

`serve` (the default), `install`, `status`, `doctor [--fix]`, `setup-url`, `owner:reset`, `key:create`, `key:list`, `key:revoke <id or prefix>`.

- `status` also counts the browser processes on the machine and their memory (`browser_processes`, `browser_rss_mb`).
- `install` prints a new setup URL while no owner exists. When an owner exists, it prints the login URL.
- `key:create` needs a name of 1 to 100 characters. `--quota` and `--concurrency` take a whole number of 1 or more.
- `key:revoke` takes the id or the 8-character prefix that `key:list` shows. It refuses a full key with the error code `full_key`, and revokes nothing.

If you forget the password, run `docker exec buril buril owner:reset`. It removes the owner, ends all sessions, and prints a new setup URL. The keys and the proxies stay.

## Upgrade

To upgrade from pyscrap 0.1, read "Upgrade from pyscrap" in [INSTALL.md](INSTALL.md). The product name changed, and the env variables start with `BURIL_` now.

Back up the volume first. Add the same `-e` options that you used before. If you open buril with a host name, add `-e BURIL_ALLOWED_HOSTS=<that name>`. Without it, version 0.1.0 refuses login and setup with 421. buril migrates the database when it starts, and an older version refuses a newer database.

Each release has an image tag with its version, for example `ghcr.io/amedina068/buril:0.2.2`. To pin a release, use that tag in place of the image name below.

```sh
docker pull ghcr.io/amedina068/buril
docker stop -t 30 buril && docker rm buril
docker run -d --name buril --restart unless-stopped -p 127.0.0.1:8080:8080 -v pyscrap:/data --shm-size=1g --memory 3g --pids-limit 1024 --tmpfs /tmp:size=512m ghcr.io/amedina068/buril
```

To roll back, stop and remove the container. Restore the backup of the volume (read [Backup](#backup)). Then run the command above with the tag of the older version. Without the backup, the older version refuses the migrated database.

## Backup

The volume holds the database and `/data/.secrets`. Back up both. Without `/data/.secrets`, buril cannot decrypt the proxies, and you must add them again.

```sh
docker stop -t 30 buril
docker run --rm -v pyscrap:/data -v "$PWD":/backup alpine tar czf /backup/buril.tgz -C /data .
docker start buril
```

To restore the backup, stop the container. Then replace the files of the volume with the files of the backup:

```sh
docker run --rm -v pyscrap:/data -v "$PWD":/backup alpine sh -c 'find /data -mindepth 1 -delete && tar xzf /backup/buril.tgz -C /data'
```

## Run from source

Read [CONTRIBUTING.md](CONTRIBUTING.md). In short: `uv sync`, `uv run playwright install chromium`, `uv run camoufox fetch`, `(cd web && npm ci && npm run build)`, then `uv run buril serve`.

## Responsible use

Use buril for your own sites and for data that you have permission to access. Obey the terms of each target site and its `robots.txt`. buril comes with no warranty. The maintainer does not handle abuse reports about the use of buril by other people.

## License

buril is licensed under the [AGPL-3.0](LICENSE). If you change buril and let other people use it over a network, you must offer them the changed source. A program that only sends requests to the buril API does not become AGPL.
