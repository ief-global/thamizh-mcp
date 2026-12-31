# Thamizh MCP alpha API (v0.1)

A small, invite-only REST API. Send one Tamil word and get its word-grammar analysis. Every claim
carries a source; anything the sources cannot support is listed as a gap.

This is a research preview. There is no uptime promise, and the output may change between versions.

## First call

You need a base URL and a token from the person who invited you.

```bash
curl -sS "$BASE_URL/v1/analyze" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"word": "சந்திரன்", "sections": ["origin", "native_equivalent"]}'
```

```json
{
  "api_version": "0.1",
  "request_id": "5b0c…",
  "analysis": {"word": "சந்திரன்", "origin": {"…": "…"}, "native_equivalent": {"…": "…"}, "gaps": []}
}
```

(Shortened. The full shape of `analysis` is in
[`schemas/word_analysis_schema.json`](../schemas/word_analysis_schema.json).)

## `POST /v1/analyze`

| Field | Type | Meaning |
|---|---|---|
| `word` | string, required | One Tamil word, at most 100 characters |
| `sections` | array, optional | Any of `origin`, `root`, `meaning`, `formation`, `grammar`, `native_equivalent`. Leave it out for all |
| `allow_enrichment` | boolean, optional | Default `false`. See below |

Any other field is rejected.

**`allow_enrichment`.** With `false`, the answer comes only from data on the server and no outside
service is contacted. With `true`, the server also looks the word up on Tamil Wiktionary (meanings) and
English Wiktionary (etymology), so **the word is sent to Wikimedia**. Without it, `meaning` is always a
gap, and the source language of a borrowed word is usually unknown.

### Reading the answer

- **`gaps` is part of the answer.** It lists each field we could not fill, and why. A section you did
  not ask for appears there as `not requested`. `formation` and `grammar` include `root`, because all
  three are read from the same parse.
- **`sources`** lists every source consulted. `native_equivalent` first checks whether the word is
  borrowed, so it can list an origin source even if you did not ask for `origin`.
- **`origin.class: "unknown"` with `is_native: false`** means the word is treated as borrowed but we
  cannot say from which language. `is_native: null` means undecided.
- **`native_equivalent.candidates`** come only from two pinned works, and each cites its work (artifact
  A or B) and leaf. The works are prescriptive: a candidate is an alternative printed there, not a claim
  about current usage or the only correct word.
- **`sources[].grade`** (A to D) says how much weight a source bears. `licence` says how you may reuse it.

## `GET /healthz`

No token needed. Returns 200 with `"status": "ok"`, or 503 with `"degraded"` and the failing check.

## Errors

Errors are always JSON. Use `code`; the message text may change.

```json
{"api_version": "0.1", "request_id": "…", "error": {"code": "empty_word", "message": "…"}}
```

| Status | `code` | What to do |
|---|---|---|
| 400 | `invalid_json` | Send valid UTF-8 JSON |
| 401 | `unauthorized` | Check the token |
| 404 | `not_found` | Check the path |
| 405 | `method_not_allowed` | Use the method in the `Allow` header |
| 413 | `body_too_large` | Keep the body under 4096 bytes |
| 415 | `unsupported_media_type` | Send `Content-Type: application/json` |
| 422 | `invalid_request` | Fix the field names or types |
| 422 | `empty_word`, `word_too_long`, `multiple_words`, `not_tamil`, `unknown_section` | Fix the input |
| 429 | `rate_limited` | Wait for the number of seconds in `Retry-After` |
| 500 | `internal_error` | Report the `request_id` |
| 503 | `overloaded` | Retry shortly |
| 504 | `timeout` | Retry, or ask for fewer sections |

A word we cannot analyse is not an error. It is a 200 with gaps.

If you close the connection before sending the whole request, there is no one to answer: the server sends
no body and logs status 499.

## Known wrong answers

- **Offline, some borrowed words are called native.** காலம், காபி, பட்டன் and சாவி are examples. When no
  source on the server says a word is borrowed, it is assumed to be native.
- **Some names and Sanskrit or Arabic words are called English.** கிருஷ்ணா, ஷங்கர், இஸ்லாம், முஸ்லிம் and ராஜீவ்
  are examples. The evidence is that people write them in English letters as an English word, which shows
  the spelling and not where the word came from. Treat `borrowed_from: "English"` as weak evidence when
  the cited source is Google Dakshina.

## Limits

30 requests per minute for each token, 4 analyses at a time on the server, and 25 seconds per request.
These are defaults and your host may change them. Any request with a valid token counts, including one
that is then rejected.

What we keep and how to credit the sources: [`data-policy.md`](data-policy.md).
