"""Alpha REST API: contract, access control, limits, and the no-retention / no-network rules."""
import asyncio
import hashlib
import json
import logging
import socket
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pytest

pytest.importorskip("starlette", reason="web extra not installed (uv sync --extra web)")
from starlette.testclient import TestClient  # noqa: E402

from thamizh_mcp import api, config  # noqa: E402
from thamizh_mcp.adapters.base import NoEntry  # noqa: E402
from thamizh_mcp.core.engine import Engine, build_engine  # noqa: E402
from thamizh_mcp.schema import WordAnalysis  # noqa: E402

TOKEN = "thz_test-token"
WORD = "சந்திரன்"
AUTH = {"Authorization": f"Bearer {TOKEN}"}


def digest(token):
    return hashlib.sha256(token.encode()).digest()


def client(engine=None, **settings):
    settings.setdefault("tokens", {"dev": digest(TOKEN), "other": digest("second")})
    return TestClient(api.create_app(api.Settings(**settings), engine))


@pytest.fixture(scope="module")
def c():
    return client(rate_per_minute=10_000)


def post(c, body=None, headers=AUTH, **kw):
    if body is not None:
        kw["json"] = body
    return c.post("/v1/analyze", headers=headers, **kw)


def assert_error(r, status, code):
    assert r.status_code == status, r.text
    d = r.json()
    assert set(d) == {"api_version", "request_id", "error"}
    assert d["error"]["code"] == code and d["error"]["message"]
    assert d["request_id"] == r.headers["x-request-id"]


# --- success -------------------------------------------------------------------------------------

def test_success_envelope_carries_the_unchanged_analysis_schema(c):
    r = post(c, {"word": WORD})
    assert r.status_code == 200
    d = r.json()
    assert set(d) == {"api_version", "request_id", "analysis"}
    assert d["api_version"] == "0.1" and d["request_id"] == r.headers["x-request-id"]
    assert set(d["analysis"]) == set(json.loads(WordAnalysis(word="x", normalized="x").to_json()))
    assert r.headers["cache-control"] == "no-store"
    WordAnalysis.model_validate(d["analysis"])


def test_equivalents_trace_to_an_artifact_and_leaf(c):
    a = post(c, {"word": WORD, "sections": ["native_equivalent", "origin"]}).json()["analysis"]
    assert a["native_equivalent"]["candidates"]
    for cand in a["native_equivalent"]["candidates"]:
        assert cand["citation"].startswith(("artifact A, leaf ", "artifact B, leaf "))
    assert a["origin"]["borrowed_from"] is None


def test_unrequested_sections_are_explicit_gaps(c):
    a = post(c, {"word": WORD, "sections": ["origin"]}).json()["analysis"]
    notes = {g["field"]: g["note"] for g in a["gaps"]}
    for f in ("meaning", "formation", "grammar", "native_equivalent"):
        assert notes[f] == "not requested"
    assert "scaffold" not in json.dumps(a), "a placeholder note must not reach a caller"


def test_meaning_without_enrichment_is_a_gap_not_an_error(c):
    r = post(c, {"word": WORD, "sections": ["meaning"]})
    assert r.status_code == 200
    a = r.json()["analysis"]
    assert a["meaning"]["senses"] == []
    assert any(g["field"] == "meaning" for g in a["gaps"])


# --- input ---------------------------------------------------------------------------------------

@pytest.mark.parametrize("body, status, code", [
    ({"word": ""}, 422, "empty_word"),
    ({"word": "   "}, 422, "empty_word"),
    ({"word": "நல்ல மரம்"}, 422, "multiple_words"),
    ({"word": "computer"}, 422, "not_tamil"),
    ({"word": "மரம்x"}, 422, "not_tamil"),
    ({"word": "ம" * 101}, 422, "word_too_long"),
    ({"word": WORD, "sections": ["poetry"]}, 422, "unknown_section"),
    ({"word": WORD, "sections": []}, 422, "invalid_request"),
    ({"word": WORD, "sections": "origin"}, 422, "invalid_request"),
    ({"word": WORD, "allow_enrichment": "yes"}, 422, "invalid_request"),
    ({"word": WORD, "allow_enrichment": 1}, 422, "invalid_request"),
    ({"word": WORD, "compact": True}, 422, "invalid_request"),
    ({"word": 7}, 422, "invalid_request"),
    ({}, 422, "invalid_request"),
    ([WORD], 422, "invalid_request"),
])
def test_rejected_input(c, body, status, code):
    r = post(c, body)
    assert_error(r, status, code)
    assert "computer" not in r.text and WORD not in r.text, "errors never repeat the input"


def test_a_hundred_characters_is_accepted(c):
    assert post(c, {"word": "ம" * 100, "sections": ["origin"]}).status_code == 200


@pytest.mark.parametrize("raw", [b"{", b"\xff\xfe", b"[" * 4000])
def test_malformed_json(c, raw):
    r = post(c, content=raw, headers={**AUTH, "Content-Type": "application/json"})
    assert_error(r, 400, "invalid_json")


def test_body_limit_and_media_type(c):
    big = json.dumps({"word": "x" * 5000}).encode()
    assert_error(post(c, content=big, headers={**AUTH, "Content-Type": "application/json"}),
                 413, "body_too_large")
    assert_error(post(c, content=b"word=x", headers={**AUTH, "Content-Type": "text/plain"}),
                 415, "unsupported_media_type")


def test_unknown_routes_and_methods_are_json(c):
    assert_error(c.get("/"), 404, "not_found")
    assert_error(c.get("/docs"), 404, "not_found")
    assert_error(c.post("/v1/analyze/", headers=AUTH), 404, "not_found")
    r = c.get("/v1/analyze", headers=AUTH)
    assert_error(r, 405, "method_not_allowed")
    assert "POST" in r.headers["allow"]


# --- access --------------------------------------------------------------------------------------

@pytest.mark.parametrize("headers", [
    {}, {"Authorization": "Bearer wrong"}, {"Authorization": "Bearer "}, {"Authorization": TOKEN},
    {"Authorization": f"Basic {TOKEN}"}])
def test_no_valid_token_no_answer(c, headers):
    r = post(c, {"word": WORD}, headers=headers)
    assert_error(r, 401, "unauthorized")
    assert r.headers["www-authenticate"] == "Bearer"


def test_an_app_without_tokens_admits_nobody():
    assert_error(post(client(tokens={}), {"word": WORD}), 401, "unauthorized")


def test_token_file_holds_digests_and_a_bad_line_stops_the_server(tmp_path):
    f = tmp_path / "tokens"
    f.write_text(f"# invites\n\ndev:{digest(TOKEN).hex()}\n")
    assert api.load_tokens(f) == {"dev": digest(TOKEN)}
    for bad in (f"dev:{TOKEN}\n", f"dev:{'0' * 64}\ndev:{'1' * 64}\n", "nonsense\n"):
        f.write_text(bad)
        with pytest.raises(ValueError) as e:
            api.load_tokens(f)
        assert TOKEN not in str(e.value)


def test_token_command_round_trips(monkeypatch, capsys, tmp_path):
    monkeypatch.setattr(sys, "argv", ["thamizh-api-token", "alice"])
    api.token_main()
    lines = capsys.readouterr().out.splitlines()
    f = tmp_path / "tokens"
    f.write_text(lines[3])
    assert api.load_tokens(f) == {"alice": digest(lines[1].strip())}


def test_the_server_refuses_to_start_without_tokens(monkeypatch):
    monkeypatch.delenv("THAMIZH_API_TOKENS_FILE", raising=False)
    with pytest.raises(SystemExit) as e:
        api.main()
    assert "no invite tokens" in str(e.value)


def test_rate_limit_is_per_token_and_says_when_to_retry():
    c = client(rate_per_minute=2)
    body = {"word": WORD, "sections": ["native_equivalent"]}
    assert [post(c, body).status_code for _ in range(2)] == [200, 200]
    r = post(c, body)
    assert_error(r, 429, "rate_limited")
    assert 1 <= int(r.headers["retry-after"]) <= 61
    assert post(c, body, headers={"Authorization": "Bearer second"}).status_code == 200


def test_rate_limit_window_slides():
    now = [0.0]
    lim = api.RateLimiter(1, clock=lambda: now[0])
    lim.check("a")
    now[0] = 59.9
    with pytest.raises(api.ApiError):
        lim.check("a")
    now[0] = 60.0
    lim.check("a")


# --- failure -------------------------------------------------------------------------------------

class SlowEngine(Engine):
    """Blocks in a thread, as flookup does, so the work outlives the request."""

    def __init__(self):
        super().__init__(sense_alternatives=False)
        self.release = threading.Event()

    async def analyze(self, *a, **kw):
        import anyio
        await anyio.to_thread.run_sync(self.release.wait, 5)


def test_timeout_answers_on_time_and_abandoned_work_keeps_its_slot():
    engine = SlowEngine()
    with client(engine, timeout_s=0.2, max_concurrency=1) as c:
        start = time.monotonic()
        assert_error(post(c, {"word": WORD}), 504, "timeout")
        assert time.monotonic() - start < 2
        assert_error(post(c, {"word": WORD}), 503, "overloaded")
        engine.release.set()


class BrokenEngine(Engine):
    def __init__(self):
        super().__init__(sense_alternatives=False)

    async def analyze(self, word, *a, **kw):
        raise RuntimeError(f"secret {word}")


def test_a_crash_is_a_json_500_that_leaks_nothing(caplog, capfd):
    caplog.set_level(logging.DEBUG)
    r = post(client(BrokenEngine()), {"word": WORD})
    assert_error(r, 500, "internal_error")
    out = capfd.readouterr()
    assert not any(WORD in text or "secret" in text for text in (r.text, caplog.text, out.out, out.err))


def test_healthz_needs_no_token_and_degrades_to_503(c, monkeypatch, tmp_path):
    r = c.get("/healthz")
    assert set(r.json()) == {"api_version", "request_id", "status", "checks"}
    if config.flookup_available():
        assert r.status_code == 200 and r.json()["status"] == "ok"
    monkeypatch.setattr(config, "EQUIVALENTS_DIR", tmp_path)
    r = client().get("/healthz")
    assert r.status_code == 503 and r.json()["checks"]["lexicon"] is False


# --- no retention, no network --------------------------------------------------------------------

def test_the_app_refuses_an_engine_that_could_store_words(tmp_path):
    from thamizh_mcp.store.knowledge import KnowledgeStore
    with pytest.raises(ValueError):
        api.create_app(api.Settings(), build_engine(KnowledgeStore(tmp_path / "k.sqlite3"),
                                                    sense_alternatives=False))


def test_logs_hold_only_route_status_timing_and_request_id(caplog):
    caplog.set_level(logging.DEBUG)
    c = client()
    ok = post(c, {"word": WORD})
    c.get(f"/v1/{WORD}?word={WORD}")
    post(c, {"word": WORD}, headers={"Authorization": "Bearer leaked-token"})
    ours = [json.loads(r.getMessage()) for r in caplog.records if r.name == "thamizh_mcp.api"]
    assert [(x["route"], x["status"]) for x in ours] == [
        ("/v1/analyze", 200), ("unmatched", 404), ("/v1/analyze", 401)]
    assert all(set(x) == {"route", "status", "request_id", "ms"} for x in ours)
    assert ours[0]["request_id"] == ok.json()["request_id"]
    from urllib.parse import quote
    for secret in (WORD, quote(WORD), TOKEN, "leaked-token"):
        assert not any(secret in r.getMessage() for r in caplog.records)


def test_nothing_is_written_to_disk(monkeypatch):
    """Python's audit hook sees every open() for writing and every sqlite connection."""
    writes, active = [], [True]

    def hook(event, args):
        if not active[0]:
            return
        if event == "sqlite3.connect":
            writes.append(args)
        elif event == "open" and isinstance(args[1], str) and set(args[1]) & set("wax+"):
            if args[0] != "/dev/null" and not isinstance(args[0], int):   # ints: subprocess pipes
                writes.append(args)
    c = client()
    sys.addaudithook(hook)
    try:
        assert post(c, {"word": WORD}).status_code == 200
    finally:
        active[0] = False
    assert writes == []


class SpyNetworkSource:
    name, tier = "Tamil Wiktionary", "evolving"

    def __init__(self):
        self.calls = 0

    async def lookup(self, word):
        self.calls += 1
        return NoEntry(source=self.name, note="spy")


def test_no_network_unless_enrichment_is_requested(monkeypatch):
    engine = build_engine(None, sense_alternatives=False)
    spy_m, spy_e = SpyNetworkSource(), SpyNetworkSource()
    engine.meaning_sources, engine.etymology_sources = [spy_m], [spy_e]
    c = client(engine)
    assert post(c, {"word": WORD}).status_code == 200
    assert post(c, {"word": WORD, "allow_enrichment": False}).status_code == 200
    assert (spy_m.calls, spy_e.calls) == (0, 0)
    assert post(c, {"word": WORD, "allow_enrichment": True}).status_code == 200
    assert spy_m.calls and spy_e.calls, "the switch must actually switch something"


def test_the_real_sources_open_no_socket_by_default(monkeypatch):
    engine = build_engine(None, sense_alternatives=False)

    def refuse(*a, **kw):
        raise AssertionError("network used without allow_enrichment")
    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)
    a = asyncio.run(engine.analyze(WORD, WORD, allow_enrichment=False))
    assert a.native_equivalent.candidates
