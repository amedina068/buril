# Install buril: instructions for an AI agent

Do these steps in order. Each buril command takes `--json` and prints one object: `{"ok", "command", "schema", "data", "errors": [{"code", "message", "fix"}]}`. The exit codes are `0` (success), `1` (failed), `2` (bad input) and `3` (conflict).

## Rules

- Never set the owner password. Give the setup URL to the human.
- Show an API key to the human one time. Do not write it to a file or a log.
- Do not publish port 8080 to the internet. Keep the `127.0.0.1` bind.
- If a command fails, read `errors[].fix` and do that fix before you try again.

## Steps

1. Run `docker info`. If it fails, ask the human to install or start Docker.
2. Run `uname -m`. If the result is not `x86_64`, stop. The image is for `linux/amd64` only. It needs about 2.8 GB of disk.
3. Start the container. If port 8080 is in use, use `-p 127.0.0.1:<free port>:8080` and that port in each URL.

   ```sh
   docker run -d --name buril -p 127.0.0.1:8080:8080 -v pyscrap:/data --shm-size=1g --restart unless-stopped --memory 3g --pids-limit 1024 --tmpfs /tmp:size=512m ghcr.io/amedina068/buril
   ```

4. Poll `curl -fsS http://127.0.0.1:8080/health` every 2 s, for 60 s at most. If it fails, follow the `Fix:` line in `docker logs buril`.
5. Run `docker exec buril buril install --json`. If `data.status` is `needs_setup`, give `data.setup_url` to the human. The URL is valid for 1 hour. If you changed the host port in step 3, replace `:8080` in the URL with that port. Do not run `install` or `setup-url` again after you give the URL to the human. Each run makes a new setup URL, and the older setup URL stops working.
6. If `data.status` is `exists`, an owner exists. Tell the human to log in at `http://localhost:<host port>/login`.
7. Run `docker exec buril buril key:create --name <client name> --json`. The key is in `data.key`. If the human asks for limits, add `--quota N` or `--concurrency N`.
8. Send a test request. The answer must be `200`. A `401` means that the key is wrong.

   ```sh
   curl -sS -o /dev/null -w '%{http_code}\n' "http://127.0.0.1:8080/api/v1/?api_key=<key>&url=https://example.com&render_js=false"
   ```

9. Run `docker exec buril buril doctor --json`. It launches both browsers, so it can take 2 minutes. Each value in `data.checks` must be `ok`.
10. Report the setup URL (or "an owner exists"), the key name, the test result and the doctor result to the human.

For access from other hosts, point the human to "Run on a server" in [README.md](README.md). If the human lost the password, run `docker exec buril buril owner:reset --json` only after the human agrees.

## Upgrade from pyscrap

Version 0.2 changes the product name from pyscrap to buril. An install of version 0.1 keeps its volume, keys, owner, proxies and request log.

These names change:

- The image is `ghcr.io/amedina068/buril`. The tags of version 0.1 stay at `ghcr.io/amedina068/pyscrap`.
- The command is `buril`, and the container in the docs and in `install.sh` is `buril`.
- The env variables start with `BURIL_`, for example `BURIL_API_KEYS`.
- The compose service is `buril`.
- The admin session cookie has a new name, so the owner must log in again one time.
- The log lines show the logger name `buril`, and the ready line is `✓ buril is ready`.

These names stay the same:

- The volume `pyscrap`. A new volume name gives an empty `/data`, so the commands keep the old name.
- The database file `/data/pyscrap.db`. A new install uses `/data/buril.db`.
- The secret key in `/data/.secrets`, the API keys with the `psk_` prefix, the owner password and the proxies.
- The API, the `Spb-*` headers, the CLI subcommands and their JSON output.
- `FORWARDED_ALLOW_IPS`, because it has no prefix.

Version 0.2 also reads each old `PYSCRAP_*` variable, in the environment and in `.env`. It reads the old name only when the `BURIL_*` name is not set. For each old name, the log shows one warning line with the old and the new name. If both names are set, the `BURIL_*` value wins. Version 0.3 will not read the old names.

The image sets `BURIL_HOST`, `BURIL_PORT` and `BURIL_DATA_DIR`. Thus in the image, `PYSCRAP_HOST`, `PYSCRAP_PORT` and `PYSCRAP_DATA_DIR` have no effect. If you set one of them, rename it.

To upgrade a container that you started with `docker run`:

1. Stop the old container: `docker stop -t 30 pyscrap`.
2. Back up the volume: `docker run --rm -v pyscrap:/data -v "$PWD":/backup alpine tar czf /backup/pyscrap-0.1.tgz -C /data .`.
3. Remove the old container: `docker rm pyscrap`.
4. In each `-e` option, change the prefix `PYSCRAP_` to `BURIL_`.
5. Run the command of step 3 in "Steps" with your `-e` options. It uses the same volume `pyscrap`.
6. Run `docker logs buril`. If a line names a `PYSCRAP_` variable, rename that variable.
7. Tell the human to log in again at `http://localhost:<host port>/login`.

If the container `pyscrap` exists, `install.sh` stops. It prints the command that removes the container. The volume keeps the data.

To upgrade a compose install, get the new compose file. Then run `docker compose up -d --remove-orphans`, with `-f docker-compose.image.yml` for the published image. The service name is `buril` now. Without `--remove-orphans`, the old `pyscrap` container keeps port 8080, and the new container does not start.

To upgrade a source install, run `uv sync`. Then start the server with `uv run buril serve`. Rename the `PYSCRAP_` names in `.env` to `BURIL_`.

To roll back to version 0.1, restore the backup of the volume. Then run `ghcr.io/amedina068/pyscrap:0.1.1` with the `PYSCRAP_` names and the container name `pyscrap`.
