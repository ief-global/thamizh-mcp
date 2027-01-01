# Runbook: alpha API on your own VM

For the person who runs the server. There are two ways to run it, and one is enough:

- **Docker** (next section): Docker with Compose, and nothing else to install.
- **systemd:** Debian or Ubuntu, without Docker. Start at [Install](#install).

[Put TLS in front](#put-tls-in-front) and the checks after a deploy apply to both.

## Docker

```bash
git clone https://github.com/ief-global/thamizh-mcp && cd thamizh-mcp
git checkout <commit to deploy>
cd deploy/docker
echo "THAMIZH_TAG=$(git rev-parse --short HEAD)" > .env    # names the image after the commit
mkdir config && touch config/tokens                        # neither is ever committed
docker compose build
docker compose run --rm --no-deps api thamizh-api-token dev-1
```

The last command prints a token and a line for the tokens file. Send the token to the developer over a
private channel; it cannot be shown again. Add the line to `config/tokens`. Use a label that does not
identify the person. Then start it:

```bash
docker compose up -d --wait
curl -sS http://127.0.0.1:8090/healthz                     # expect "status":"ok"
```

- The container runs as user 10001, so it must be able to read `config/tokens` (mode 644). The file holds
  only digests, not tokens.
- **After changing the tokens file, run `docker compose restart api`.** Tokens are read only at start.
- Other settings go in `.env`: `THAMIZH_API_PORT` (the port on this machine) and the rate, concurrency and
  timeout from [Settings](#settings).
- To check the image before you start it, run `scripts/container_smoke.sh` from the top of the repo.
  `SMOKE_NETWORK=1` adds one live Wiktionary lookup.
- Request logs: `docker compose logs api`. They hold route, status, duration and `request_id`, no words.

**Update:** note the current `THAMIZH_TAG`, check out the new commit, set the new tag in `.env`, then
`docker compose build && docker compose up -d --wait`.

**Roll back:** put the old tag back in `.env` and run `docker compose up -d --wait`. The old image is still
on the machine, so nothing is rebuilt. Do not prune images until you are happy with an update.

**Shut down:** `docker compose down`.

## Install

```bash
sudo apt install foma git                      # `foma`, not `foma-bin`
# install uv: https://docs.astral.sh/uv/
sudo useradd --system --home-dir /opt/thamizh-mcp --shell /usr/sbin/nologin thamizh
sudo git clone https://github.com/ief-global/thamizh-mcp /opt/thamizh-mcp
cd /opt/thamizh-mcp
sudo git checkout <commit to deploy>
sudo env UV_PYTHON_INSTALL_DIR=/opt/uv-python uv sync --frozen --no-dev --extra web
```

The code stays owned by root; the service only reads it.

## Create invites

```bash
sudo install -d -m 0750 -g thamizh /etc/thamizh-api
sudo install -m 0640 -g thamizh /dev/null /etc/thamizh-api/tokens
/opt/thamizh-mcp/.venv/bin/thamizh-api-token dev-1
```

The last command prints a token and a line for the tokens file. Send the token to the developer over a
private channel; it cannot be shown again. Add the line to `/etc/thamizh-api/tokens`. Use a label that
does not identify the person.

To revoke an invite, delete its line and restart the service. Tokens are read only at start.

## Start

```bash
sudo cp deploy/thamizh-api.service /etc/systemd/system/
sudo cp deploy/thamizh-api.env.example /etc/thamizh-api/env     # then review it
sudo systemctl daemon-reload
sudo systemctl enable --now thamizh-api
curl -sS http://127.0.0.1:8090/healthz                          # expect "status":"ok"
```

The service stops with a clear message if there are no tokens, a token line is malformed, or foma is
missing. See `systemctl status thamizh-api`.

## Put TLS in front

The service speaks plain HTTP and listens only on the local machine. **Do not expose port 8090.** Tokens
would travel unencrypted. Put a reverse proxy with a certificate in front, and in that proxy:

- set a header timeout and a body timeout (about 10 seconds) and a body limit (8 KB); the service does
  not limit slow headers itself;
- limit requests per client address, because the service only limits requests with a valid token;
- do not log request bodies or the `Authorization` header. A mistyped URL can contain a word, so prefer
  to turn off access logs for this site;
- set the proxy's own timeout above `THAMIZH_API_TIMEOUT_S`.

With Docker, the stack publishes the API on `127.0.0.1` only. A proxy installed on the host can use that; a
proxy that is itself a container cannot. For that, put the proxy in this stack's network with a
`compose.override.yml` next to `compose.yml`, and let it forward to `http://api:8090`:

```yaml
services:
  api:
    ports: !reset []        # nothing published; only the proxy can reach the API
  proxy:
    image: <your proxy image>
    depends_on: [api]
```

The proxy's own error pages (such as 502 when the service is down) are not our JSON errors.

## Settings

| Variable | Default | Meaning |
|---|---|---|
| `THAMIZH_API_TOKENS_FILE` | none, required | Path of the tokens file |
| `THAMIZH_API_HOST`, `THAMIZH_API_PORT` | `127.0.0.1`, `8090` | Where to listen |
| `THAMIZH_API_RATE_PER_MINUTE` | `30` | Requests per minute for each token |
| `THAMIZH_API_MAX_CONCURRENCY` | `4` | Analyses at the same time |
| `THAMIZH_API_TIMEOUT_S` | `25` | Seconds before a request gets a 504 |
| `THAMIZH_HTTP_UA` | project default | User agent for Wiktionary lookups. Set your own contact |

Run one process. The rate limit is held in memory, so two processes would allow twice the rate.

## Check after every deploy

1. `/healthz` returns 200.
2. A call without a token returns 401.
3. A call with a token returns an analysis.
4. `journalctl -u thamizh-api -n 20` (or `docker compose logs api`) shows route, status, duration and `request_id`, and no words.

## Update and roll back (systemd)

```bash
cd /opt/thamizh-mcp
git rev-parse HEAD                      # write this down: it is the rollback target
sudo git fetch origin && sudo git checkout <new commit>
sudo env UV_PYTHON_INSTALL_DIR=/opt/uv-python uv sync --frozen --no-dev --extra web
sudo systemctl restart thamizh-api
```

To roll back, do the same with the commit you wrote down. There is no database, so nothing needs to be
migrated or restored. To shut the preview down, run `sudo systemctl disable --now thamizh-api`.

## If something goes wrong

| Symptom | Likely cause |
|---|---|
| `/healthz` 503, `morphology: false` | foma or `data/fst` is missing |
| `/healthz` 503, `lexicon: false` | `data/equivalents/pavanar-neelambikai/` is missing or unreadable |
| Many 503 `overloaded` | Too many slow requests; check CPU, then raise the concurrency |
| Many 504 `timeout` with enrichment only | Wiktionary is slow or rate-limiting this server |
| A token leaked | Delete its line, restart, and issue a new one |
