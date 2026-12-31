# Runbook: alpha API on your own VM

For the person who runs the server. It assumes Debian or Ubuntu with systemd. The names used here
(`/opt/thamizh-mcp`, user `thamizh`) are examples.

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
4. `journalctl -u thamizh-api -n 20` shows route, status, duration and `request_id`, and no words.

## Update and roll back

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
