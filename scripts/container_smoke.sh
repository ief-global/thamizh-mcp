#!/usr/bin/env bash
# Start the alpha API from its container image, as deploy/docker/compose.yml runs it, and check it with
# real requests. Build first:
#   docker compose -f deploy/docker/compose.yml build && scripts/container_smoke.sh
set -euo pipefail
cd "$(dirname "$0")/.."

export THAMIZH_API_PORT="${SMOKE_PORT:-18090}"
IMAGE="thamizh-mcp:${THAMIZH_TAG:-local}"
BASE="http://127.0.0.1:${THAMIZH_API_PORT}"
THAMIZH_CONFIG_DIR="$(mktemp -d)"
export THAMIZH_CONFIG_DIR
dc() { docker compose -p thamizh-smoke -f deploy/docker/compose.yml "$@"; }
cleanup() { dc down --timeout 5 >/dev/null 2>&1 || true; rm -rf "$THAMIZH_CONFIG_DIR"; }
trap cleanup EXIT
fail() { echo "FAIL: $*" >&2; dc logs --tail 20 api >&2 || true; exit 1; }
ok() { echo "ok: $*"; }

docker image inspect "$IMAGE" >/dev/null 2>&1 || { echo "FAIL: no image $IMAGE; build it first" >&2; exit 1; }
chmod 755 "$THAMIZH_CONFIG_DIR"
: > "$THAMIZH_CONFIG_DIR/tokens"

# Fails closed: no invites, no server.
if out="$(dc run --rm --no-deps -T api 2>&1)"; then fail "started without any invite"; fi
grep -q "no invite tokens" <<<"$out" || fail "unexpected refusal: $out"
ok "refuses to start without invites"

invite="$(docker run --rm --network none "$IMAGE" thamizh-api-token smoke)"
token="$(grep -o 'thz_[A-Za-z0-9_-]*' <<<"$invite")"
grep -oE 'smoke:[0-9a-f]{64}' <<<"$invite" > "$THAMIZH_CONFIG_DIR/tokens"
dc up -d --no-build --wait --wait-timeout 90 >/dev/null 2>&1 || fail "did not become healthy"
ok "healthy (Compose health check)"

post() { curl -sS -m 30 -H 'Content-Type: application/json' "$@" "$BASE/v1/analyze"; }
[ "$(post -o /dev/null -w '%{http_code}' -d '{"word":"மரம்"}')" = 401 ] || fail "no token should be 401"
ok "401 without a token"

# One word per data path: foma and the grammar tables, the classical verses, and the lexicon.
post -H "Authorization: Bearer $token" -d '{"word":"வந்தான்"}' | python3 -c '
import json, sys
a = json.load(sys.stdin)["analysis"]
assert a["lemma"] == "வா", a["lemma"]
assert a["formation"]["round_trip"]["holds"], a["formation"]
assert any(s["verse_text"] for s in a["formation"]["sources"]), "no verse is quoted"' || fail "morphology"
ok "morphology: root, formation and quoted verse"
post -H "Authorization: Bearer $token" -d '{"word":"ஜன்னல்"}' | python3 -c '
import json, sys
a = json.load(sys.stdin)["analysis"]
assert "பலகணி" in json.dumps(a["native_equivalent"], ensure_ascii=False), a["native_equivalent"]' || fail "lexicon"
ok "lexicon: native equivalent"

[ "$(dc exec -T api id -u)" = 10001 ] || fail "not the unprivileged user"
if dc exec -T api sh -c 'touch /app/x || touch /var/lib/thamizh/x || touch /tmp/x' 2>/dev/null; then
  fail "the file system is writable"
fi
ok "unprivileged, read-only file system"

[ -z "$(docker run --rm --network none "$IMAGE" find /app /var/lib/thamizh \
  \( -name '*.sqlite3*' -o -name '.env*' -o -name tokens \) -not -path '*/.venv/*')" ] \
  || fail "a store, .env or tokens file is in the image"
ok "no store or secrets in the image"

# Every pinned file, byte for byte: an answer from a source that went missing just looks like a gap.
git ls-files -z data schemas | xargs -0 sha256sum \
  | docker run --rm -i --network none "$IMAGE" sha256sum --check --quiet || fail "data differs from the repo"
ok "all pinned data files match the repo"

logs="$(dc logs --no-log-prefix api)"
grep -q "/v1/analyze" <<<"$logs" || fail "no request log lines"
if grep -qE "வந்தான்|ஜன்னல்|மரம்|\\\\u0b|%E0%AE|$token" <<<"$logs"; then fail "a word or token is in the logs"; fi
ok "no words or tokens in the logs"
echo "container smoke test passed"
