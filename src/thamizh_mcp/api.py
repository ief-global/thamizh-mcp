"""Alpha 0.1 REST API — a token-gated research preview over the same engine as every other head.

    POST /v1/analyze    one Tamil word → {api_version, request_id, analysis}
    GET  /healthz       is this instance able to answer

Contract: docs/api.md here; the product contract is in the design repo. Three rules shape this file.

NO RETENTION. The engine is built with store=None, so there is no claim cache and no transaction log
to switch off. The only log line per request carries route, status, duration and request id. Anything
that could carry a word is kept out: exceptions are not logged, unmatched paths are logged as
"unmatched", and the HTTP client's loggers, which print full URLs, are silenced.

NO NETWORK unless the caller sends allow_enrichment=true.

TRUTHFUL ERRORS. Every failure is JSON with a stable `code`. An analysis the sources cannot support is
not an error: it is a 200 with entries in `analysis.gaps`.

Starlette, not FastAPI, is used directly: there are two routes, and FastAPI's automatic validation
errors would echo the submitted word.
"""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import logging
import os
import re
import secrets
import sys
import time
import uuid
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Optional

from starlette.applications import Starlette
from starlette.exceptions import HTTPException
from starlette.requests import ClientDisconnect, Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

from thamizh_mcp import config
from thamizh_mcp.core.engine import Engine, build_engine
from thamizh_mcp.normalize import WordError, normalize
from thamizh_mcp.schema import Gap, WordAnalysis

API_VERSION = "0.1"
SECTIONS = ("origin", "root", "meaning", "formation", "grammar", "native_equivalent")
MAX_WORD_CHARS = 100
MAX_BODY_BYTES = 4096

log = logging.getLogger("thamizh_mcp.api")

# code → (HTTP status, message). Messages are fixed text: they never quote the request.
ERRORS: dict[str, tuple[int, str]] = {
    "invalid_json": (400, "The request body is not valid UTF-8 JSON."),
    "unauthorized": (401, "Send a valid invite token as 'Authorization: Bearer <token>'."),
    "not_found": (404, "No such endpoint. This API has POST /v1/analyze and GET /healthz."),
    "method_not_allowed": (405, "This endpoint does not support that HTTP method."),
    "body_too_large": (413, f"The request body is larger than {MAX_BODY_BYTES} bytes."),
    "unsupported_media_type": (415, "Send the body as Content-Type: application/json."),
    "invalid_request": (422, "The body must be a JSON object with 'word' (string) and, optionally, "
                             "'sections' (non-empty array of strings) and 'allow_enrichment' "
                             "(boolean). No other fields are accepted."),
    "empty_word": (422, "'word' is empty. Send one Tamil word."),
    "word_too_long": (422, f"'word' is longer than {MAX_WORD_CHARS} characters."),
    "multiple_words": (422, "'word' contains more than one word. Send one Tamil word."),
    "not_tamil": (422, "'word' contains characters outside the Tamil script."),
    "unknown_section": (422, f"'sections' may contain only: {', '.join(SECTIONS)}."),
    "rate_limited": (429, "Too many requests for this token. Retry after the time in Retry-After."),
    "internal_error": (500, "The server failed to complete the request."),
    "overloaded": (503, "The server is busy. Retry shortly."),
    "timeout": (504, "The analysis did not finish in time."),
}


class ApiError(Exception):
    def __init__(self, code: str, headers: Optional[dict[str, str]] = None):
        super().__init__(code)
        self.code, self.headers = code, headers


# --- configuration -------------------------------------------------------------------------------

_LABEL = r"[A-Za-z0-9._-]+"


def load_tokens(path: Path) -> dict[str, bytes]:
    """{label: sha256 digest} from lines of `label:hexdigest`. '#' comments and blanks are skipped.

    Only digests are stored, so a leaked file does not leak a token. A malformed line stops the
    server: skipping it would leave an operator believing an invite works, or was revoked.
    """
    out: dict[str, bytes] = {}
    for n, line in enumerate(path.read_text("utf-8").splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        m = re.fullmatch(rf"({_LABEL}):([0-9a-f]{{64}})", line)
        if not m or m[1] in out:
            raise ValueError(f"{path}, line {n}: expected a unique 'label:sha256hex'")
        out[m[1]] = bytes.fromhex(m[2])
    return out


@dataclass(frozen=True)
class Settings:
    tokens: dict[str, bytes] = field(default_factory=dict, repr=False)
    rate_per_minute: int = 30
    max_concurrency: int = 4
    timeout_s: float = 25.0

    def __post_init__(self) -> None:
        if self.rate_per_minute < 1 or self.max_concurrency < 1 or self.timeout_s <= 0:
            raise ValueError("rate, concurrency and timeout must be positive")

    @classmethod
    def from_env(cls) -> "Settings":
        path = os.environ.get("THAMIZH_API_TOKENS_FILE")
        return cls(
            tokens=load_tokens(Path(path)) if path else {},
            rate_per_minute=int(os.environ.get("THAMIZH_API_RATE_PER_MINUTE", "30")),
            max_concurrency=int(os.environ.get("THAMIZH_API_MAX_CONCURRENCY", "4")),
            timeout_s=float(os.environ.get("THAMIZH_API_TIMEOUT_S", "25")),
        )


class RateLimiter:
    """At most `per_minute` requests in any 60 seconds, per token. In memory, so one process."""

    def __init__(self, per_minute: int, clock: Callable[[], float] = time.monotonic):
        self.per_minute, self.clock = per_minute, clock
        self._seen: dict[str, deque[float]] = {}

    def check(self, label: str) -> None:
        now, seen = self.clock(), self._seen.setdefault(label, deque())
        while seen and now - seen[0] >= 60:
            seen.popleft()
        if len(seen) >= self.per_minute:
            raise ApiError("rate_limited", {"Retry-After": str(int(60 - (now - seen[0])) + 1)})
        seen.append(now)


# --- request → analysis --------------------------------------------------------------------------

async def _read_body(request: Request) -> bytes:
    body = b""
    async for chunk in request.stream():
        body += chunk
        if len(body) > MAX_BODY_BYTES:
            raise ApiError("body_too_large")
    return body


def parse_request(body: bytes) -> tuple[str, str, Optional[list[str]], bool]:
    """(word as sent, normalized word, sections or None for all, allow_enrichment)."""
    try:
        data = json.loads(body.decode("utf-8"))
    except (ValueError, RecursionError):
        raise ApiError("invalid_json") from None
    if not isinstance(data, dict) or set(data) - {"word", "sections", "allow_enrichment"}:
        raise ApiError("invalid_request")
    word, sections = data.get("word"), data.get("sections")
    enrich = data.get("allow_enrichment", False)
    if not isinstance(word, str) or not isinstance(enrich, bool):
        raise ApiError("invalid_request")
    if sections is not None:
        if not isinstance(sections, list) or not sections or not all(isinstance(s, str) for s in sections):
            raise ApiError("invalid_request")
        if set(sections) - set(SECTIONS):
            raise ApiError("unknown_section")
    if len(word) > MAX_WORD_CHARS:
        raise ApiError("word_too_long")
    try:
        return word, normalize(word), sections, enrich
    except WordError as exc:
        raise ApiError(exc.code) from None


_SECTION_FIELDS = {"origin": ("origin",), "root": ("lemma", "pos"), "meaning": ("meaning",),
                   "formation": ("formation",), "grammar": ("grammar",),
                   "native_equivalent": ("native_equivalent",)}
_NOT_REQUESTED = "not requested"


def mark_unrequested(a: WordAnalysis, sections: Optional[list[str]]) -> None:
    """Say so, for each section the caller left out: an empty default must not read as a finding.

    `formation` and `grammar` include `root`: both are read off the same parse, so lemma and pos are
    filled, and their gaps (an ambiguous lemma, say) are real ones.
    """
    if sections is None:
        return
    asked = set(sections) | ({"root"} if {"formation", "grammar"} & set(sections) else set())
    for section in SECTIONS:
        if section in asked:
            continue
        if section == "origin":
            a.origin.is_native, a.origin.evidence = None, _NOT_REQUESTED
        elif section == "native_equivalent":
            a.native_equivalent.note = _NOT_REQUESTED
        fields = _SECTION_FIELDS[section]
        # An origin gap here is a failed etymology lookup that native_equivalent relied on: keep it.
        if section != "origin":
            a.gaps = [g for g in a.gaps if g.field not in fields]
        a.gaps.extend(Gap(field=f, note=_NOT_REQUESTED) for f in fields)


class AnalyzeService:
    def __init__(self, settings: Settings, engine: Engine):
        self.settings, self.engine = settings, engine
        self.limiter = RateLimiter(settings.rate_per_minute)
        self._slots = asyncio.Semaphore(settings.max_concurrency)
        self._running: set[asyncio.Task] = set()

    def authenticate(self, request: Request) -> str:
        scheme, _, token = request.headers.get("authorization", "").partition(" ")
        digest = hashlib.sha256(token.strip().encode("utf-8", "surrogateescape")).digest()
        found = None
        for label, known in self.settings.tokens.items():      # no early exit: constant work
            if hmac.compare_digest(digest, known):
                found = label
        if scheme.lower() != "bearer" or found is None:
            raise ApiError("unauthorized", {"WWW-Authenticate": "Bearer"})
        return found

    async def analyze(self, request: Request) -> WordAnalysis:
        deadline = time.monotonic() + self.settings.timeout_s
        self.limiter.check(self.authenticate(request))
        if request.headers.get("content-type", "").partition(";")[0].strip().lower() != "application/json":
            raise ApiError("unsupported_media_type")
        try:
            body = await asyncio.wait_for(_read_body(request), self.settings.timeout_s)
        except asyncio.TimeoutError:
            raise ApiError("timeout") from None
        word, normalized, sections, enrich = parse_request(body)
        try:
            await asyncio.wait_for(self._slots.acquire(), max(0.0, deadline - time.monotonic()))
        except asyncio.TimeoutError:
            raise ApiError("overloaded") from None

        # On timeout, answer now and let the task finish behind us. It is deliberately not cancelled:
        # the FST runs in a thread that cancelling would not stop, and the slot would be freed while
        # the work went on. Every step inside has its own timeout, so the slot always comes back.
        task = asyncio.ensure_future(self.engine.analyze(
            word, normalized, include=sections, allow_enrichment=enrich, tool="api"))
        self._running.add(task)
        task.add_done_callback(self._finished)
        done, _ = await asyncio.wait({task}, timeout=max(0.0, deadline - time.monotonic()))
        if not done:
            raise ApiError("timeout")
        analysis = task.result()
        mark_unrequested(analysis, sections)
        return analysis

    def _finished(self, task: asyncio.Task) -> None:
        self._slots.release()
        self._running.discard(task)
        if not task.cancelled():
            task.exception()       # retrieved, so asyncio never logs a traceback holding the word


# --- the ASGI app --------------------------------------------------------------------------------

def _respond(request_id: str, payload: dict[str, Any], status: int = 200,
             headers: Optional[dict[str, str]] = None) -> Response:
    return JSONResponse({"api_version": API_VERSION, "request_id": request_id, **payload},
                        status_code=status, headers=headers)


def _error(request_id: str, code: str, headers: Optional[dict[str, str]] = None) -> Response:
    status, message = ERRORS[code]
    return _respond(request_id, {"error": {"code": code, "message": message}}, status, headers)


class _Envelope:
    """Outermost layer: request id, no-store, the one log line, and a JSON 500 for anything missed.

    Nothing propagates to the ASGI server, whose own handler would log the traceback.
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        rid = uuid.uuid4().hex
        scope.setdefault("state", {})["request_id"] = rid
        start, status = time.perf_counter(), 0

        async def send_(message):
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                message = {**message, "headers": [*message.get("headers", []),
                                                  (b"x-request-id", rid.encode()),
                                                  (b"cache-control", b"no-store")]}
            await send(message)

        try:
            await self.app(scope, receive, send_)
        except Exception:
            if not status:
                await _error(rid, "internal_error")(scope, receive, send_)
        finally:
            route = scope["path"] if scope["path"] in ("/v1/analyze", "/healthz") else "unmatched"
            log.info(json.dumps({"route": route, "status": status, "request_id": rid,
                                 "ms": round((time.perf_counter() - start) * 1000)}))


def create_app(settings: Optional[Settings] = None, engine: Optional[Engine] = None):
    settings = settings or Settings.from_env()
    engine = engine or build_engine(store=None, sense_alternatives=False)
    if engine.store is not None or engine.sense_alternatives:
        raise ValueError("the alpha API needs an engine with no store and no sense_alternatives")
    # httpx logs every request URL at INFO, and an enrichment URL contains the word.
    for name in ("httpx", "httpcore"):
        logging.getLogger(name).setLevel(logging.CRITICAL)
    service = AnalyzeService(settings, engine)

    async def analyze(request: Request) -> Response:
        rid = request.state.request_id
        try:
            analysis = await service.analyze(request)
        except ApiError as exc:
            return _error(rid, exc.code, exc.headers)
        except ClientDisconnect:
            return Response(status_code=499)       # nobody is listening; recorded in the log only
        return _respond(rid, {"analysis": json.loads(analysis.to_json())})

    async def healthz(request: Request) -> Response:
        checks = {
            "morphology": config.flookup_available(),
            "lexicon": bool(engine.equivalent_sources)
                       and all(getattr(s, "available", True) for s in engine.equivalent_sources),
        }
        ok = all(checks.values())
        return _respond(request.state.request_id,
                        {"status": "ok" if ok else "degraded", "checks": checks}, 200 if ok else 503)

    async def http_error(request: Request, exc: HTTPException) -> Response:
        code = {404: "not_found", 405: "method_not_allowed"}.get(exc.status_code, "internal_error")
        return _error(request.state.request_id, code, exc.headers)

    async def crashed(request: Request, exc: Exception) -> Response:
        return _error(request.state.request_id, "internal_error")

    app = Starlette(
        routes=[Route("/v1/analyze", analyze, methods=["POST"]),
                Route("/healthz", healthz, methods=["GET"])],
        exception_handlers={HTTPException: http_error, Exception: crashed})
    app.router.redirect_slashes = False
    return _Envelope(app)


# --- entry points --------------------------------------------------------------------------------

def main() -> None:
    """`thamizh-api`: serve on THAMIZH_API_HOST:THAMIZH_API_PORT. Refuses to start half-configured."""
    import uvicorn
    try:
        settings = Settings.from_env()
    except (OSError, ValueError) as exc:
        sys.exit(f"thamizh-api: {exc}")
    if not settings.tokens:
        sys.exit("thamizh-api: no invite tokens. Set THAMIZH_API_TOKENS_FILE (see docs/runbook-alpha.md).")
    if not config.flookup_available():
        sys.exit("thamizh-api: the ThamizhiMorph FST is unavailable. Install the `foma` package.")
    app = create_app(settings)
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(message)s"))
    log.addHandler(handler)
    log.setLevel(logging.INFO)
    log.propagate = False
    # access_log off: ours is the only request log. One worker: the rate limiter is in memory.
    uvicorn.run(app, host=os.environ.get("THAMIZH_API_HOST", "127.0.0.1"),
                port=int(os.environ.get("THAMIZH_API_PORT", "8090")),
                access_log=False, server_header=False, workers=1, lifespan="off")


def token_main() -> None:
    """`thamizh-api-token LABEL`: print a new invite token, and the line for the tokens file."""
    if len(sys.argv) != 2 or not re.fullmatch(_LABEL, sys.argv[1]):
        sys.exit("usage: thamizh-api-token LABEL   (letters, digits, '.', '_' and '-')")
    token = "thz_" + secrets.token_urlsafe(32)
    print(f"Token, to send to the developer once (it is not stored):\n  {token}\n"
          f"Line to add to the tokens file:\n"
          f"  {sys.argv[1]}:{hashlib.sha256(token.encode()).hexdigest()}")


if __name__ == "__main__":
    main()
