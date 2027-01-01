# CLAUDE.md — Thamizh MCP

Guidance for AI coding agents (and humans) working in this repository. It describes the project,
not anyone's machine. Personal or machine-specific notes go in `CLAUDE.local.md`, which is
gitignored and loaded automatically by Claude Code if you create it.

## What this is

Thamizh MCP is a [Model Context Protocol](https://modelcontextprotocol.io) server for Tamil
word-grammar (சொல் இலக்கணம்) analysis: root, formation (பகுபத உறுப்பு), grammar, origin, meaning and
the Tamil equivalent of a borrowed word. **Every claim it returns carries a source the user can
check**, and when it does not know, it returns a gap instead of a guess.

- Licence: Apache-2.0 for code; data is mixed-licence and classified per source (`LICENSING.md`,
  `data/sources.json`). Maintained under the International Educational Foundation.
- Design documents, the decision log and measured quality live in a separate public repo:
  [`ief-global/thamizh-mcp-design`](https://github.com/ief-global/thamizh-mcp-design)
  (`DECISIONS.md`, `CODE-STATUS.md`, `DESIGN.md`). Decision IDs like **D-023** in code comments
  and data files refer to entries in that `DECISIONS.md`. Do not copy design docs into this repo.

## Setup and commands

Requires Python 3.10+, [uv](https://docs.astral.sh/uv/), and `foma` for the morphological analyzer.

```bash
sudo apt install foma          # Debian/Ubuntu. The package is `foma`, NOT `foma-bin` (empty).
uv sync                        # runtime + dev deps;  `uv sync --extra web` for the web head
uv run pytest -q               # full suite; FST tests skip if `flookup` is not on PATH
uv run thamizh-web             # web UI + REST at http://127.0.0.1:8080 (needs --extra web)
uv run python scripts/demo.py வந்தான்      # readable analysis of one word
uv run python scripts/analyze.py வந்தான்   # raw JSON
uv run python scripts/quality_sweep.py     # 108-word quality sweep; needs network, ~3 min
```

The quality sweep is the honest read on quality. Its expected labels are assessments, not
authority. It must build the engine with `default_engine()`: a hand-built `Engine` omits the verb
paradigm fallback and irregular verbs then look like FST gaps.

`deploy/` holds a Docker stack for the alpha API (`deploy/docker/`) and example systemd units; adjust
user and paths for your host. After changing the `Dockerfile` or the stack, build it and run
`scripts/container_smoke.sh`; CI does the same. The API's runbook is `docs/runbook-alpha.md`.

## Layout

```
src/thamizh_mcp/
  server.py        MCP head: the tool definitions
  api.py           alpha REST API: token-gated, no retention, no network by default (docs/api.md)
  web.py, static/  web/REST head (same engine, no engine-specific code)
  schema.py        the output contract (WordAnalysis, Formation, Origin, SourceRef, Gap …)
  core/            engine.py (orchestration), punarchi.py (round-trip join/split),
                   classical.py (verse lookup), sources.py (grade/licence registry),
                   classifier.py (origin), decoder.py (FST tags → grammar)
  adapters/        one per source: thamizhimorph.py (FST), paradigms.py, wiktionary.py,
                   etymology.py, equivalents.py (Pavanar–Neelambikai), loanwords.py …
  letters.py       Tamil letters: split a word, split or join an உயிர்மெய்
  store/           SQLite knowledge cache with per-claim provenance
data/
  classical/       pinned Tholkappiyam, Nannūl and commentaries (verse-addressable JSON)
  grammar/         cited rule tables: punarchi.json, vikuthi.json, idainilai.json …
  sources.json     every source's evidential grade and redistribution licence
  PINS.md          checksums and provenance of pinned artifacts
scripts/           CLIs, quality sweep, builders that (re)produce data/classical/*
tests/             pytest; guards that enforce the design rules below
```

One engine, four heads (MCP, web/REST, alpha API, CLI), all wired by `engine.build_engine()`. A feature
belongs in the engine; a head only serializes.

**MCP tools:** `analyze_word` (entry point) · `get_root` · `explain_formation` · `explain_grammar` ·
`classify_origin` · `get_meaning` · `suggest_native_equivalent` · `enrich_word` · `refresh_sources`.

## How an answer is grounded

| Tier | Sources | Used for |
|---|---|---|
| Anchor | ThamizhiMorph FST (`flookup`), curated verb paradigms, pinned classical texts, cited rule tables, Pavanar–Neelambikai lexicon | root, grammar, formation, citations, equivalents |
| Evolving | ta.wiktionary (meanings), en.wiktionary (etymology) | meaning, origin — evidence, not authority |
| Store | local SQLite (`data/knowledge.sqlite3`, gitignored) | per-claim cache with source, tier, retrieval date |

- Every `SourceRef` carries a **grade** (A–D, evidential) and a **redistribution** mode (legal). These
  are independent axes: never derive one from the other. A low-grade source is fine to ship as long
  as the answer says so.
- Classical verses are quoted **at runtime** from `data/classical/` (`core/classical.py`), so a
  citation carries the நூற்பா text, not just its number.

### Formation: the round-trip rule

A word split is valid only if joining its parts back, under the same rule tables, rebuilds the word
exactly. `core/punarchi.py` searches the joins in `data/grammar/punarchi.json` at each boundary of the
FST's parts and keeps only splits that rebuild. `Formation.round_trip` reports `holds`, `rebuilt`,
every `JoinStep`, and on failure the `unaccounted` letters. A split that does not rebuild is a gap; it
never drops letters silently. Changes to a பகுதி (root) are **rules** in a catalogue
(`pakuthi_vikaram`), never a per-verb list, so unseen verbs decode the same way.

Each join step has a status, ranked by authority: `classical` (a நூற்பா states it) > `urai` (a
classical commentary states it) > `scholar` (தேவநேயப் பாவாணர், used to break ties) > `textbook`
(a Tamil Virtual Academy course book) > `parked` (named, never applied as a label).

### Origin

Orthography (Grantha letters, initial/final letter rules) can prove a word is **not native**, but
never which language it came from; that needs an attested source (en.wiktionary etymology
templates). A listing in the Pavanar–Neelambikai lexicon is evidence that a word was treated as
borrowed; it never sets `borrowed_from` (D-032). Origin is per-**sense**: one headword can have a
native and a borrowed sense, and both are reported (`Origin.senses[]`), with the Tamil sense leading
at headword level. A word with no evidence either way is currently assumed native; that is a known
weakness (see Open work).

## Design rules — do not violate

1. **Cite every claim.** No grammatical or lexical claim without a `SourceRef`. Build classical refs
   with `classical.cite_*`, never by hand.
2. **Tholkappiyam first**, then Nannūl, then commentaries and later authorities. Every
   `data/grammar/*.json` carries a `source_priority` block; `tests/test_citations.py` enforces it.
3. **Honest gaps over guesses.** Unknown → `Gap`, never a fabricated answer.
4. **Round-trip validity** (above). Split and join use one rule set.
5. **Rules come from texts.** Resolve a grammatical ambiguity by finding the rule in a cited source,
   not by assumption. If no source is found, park it and open an issue; do not pick an answer.
6. **A commentary passage is quoted only after it has been read against its scan page** and listed in
   `data/classical/verified_quotations.json`. The pinned commentaries are OCR and not proof-read.
7. **Every source is registered.** A new adapter needs an entry in `data/sources.json` with grade and
   licence (`"unstated"` is allowed; silence is not). `tests/test_sources_registry.py` enforces it.
8. **No static dictionary.** Fill gaps from live sources and cache per claim with provenance.
9. **Respect source licences.** Wiktionary-derived text is CC BY-SA: serve with attribution, never
   relabel it Apache-2.0. Quoting Project Madurai texts requires showing its credit
   (`classical.attribution`).

## Gotchas

- **Never write a நூற்பா number from memory or from a secondary source.** Editions renumber (Tamil
  Virtual Academy's 336/319/136 are 337/320/137 in the pinned edition). Look it up in
  `data/classical/*.json`.
- **Tholkappiyam verse numbers restart in every இயல்.** Cite அதிகாரம் › இயல் › நூற்பா; there is
  deliberately no bare-number API. Nannūl is numbered 1–462 continuously.
- The எழுத்ததிகாரம் commentary is numbered continuously and is aligned to our verses **by text**
  (`aligned_to`), never by number. The Nannūl உரைவளம் edition numbers one lower in places; quote
  with our number.
- When checking pinned text, assert the text is clean rather than that a repair ran — a repair
  counter cannot see a corruption nobody wrote a repair for.
- Project Madurai revised its Nannūl page after we pinned it. `scripts/build_classical.py` refuses to
  overwrite the verified pin; adopting the revision needs a verse-by-verse diff first.
- Never point the Tholkappiyam build at a mirror; it uses Project Madurai's own etext.
- Wikimedia blocks generic user agents; the adapter sends a descriptive one (`THAMIZH_HTTP_UA`
  overrides).
- `--include meaning` skips morphology by design; an empty lemma there is not a bug.
- tamilvu.org is often down. The same Tamil Virtual Academy material (CC BY-SA 4.0) is on
  archive.org's `TamilVirtualAcademy` collection; look there first for sources, and pin what you use.

## Contributing

- **Two branches.** Push to `develop`, then open a PR from `develop` into `main`, which is protected
  (PR-only) and is what gets deployed. CI must pass (`ci-ok`). While that PR is in review, push only its
  fixes to `develop`: anything else would join the PR. Merge with a merge commit, not a squash, so the two
  branches stay in step. Outside contributors open a PR from a fork into `develop`.
- Every fix or feature comes with a test; parser and data changes come with a fixture of the real
  input. Run `uv run pytest -q` before pushing.
- Imperative commit subjects ("Add …", not "Added …"). Use your own git identity; never commit a
  personal email address or machine-specific path.
- A change that alters what the server claims about Tamil grammar needs its source cited in the PR.
  Grammar decisions are recorded in the design repo's `DECISIONS.md`; propose new ones there.
- **Critic review (D-035).** A PR that changes product behaviour needs the critic's sign-off before it
  merges. Write the review request in the PR description or first comment (the parts are listed in the
  design repo's `docs/critique/README.md`) and add the `critic:ready` label. The critic answers with a
  review on the PR. Act on each finding or say why not, reply in its thread, then add `dev:fixed`. The
  project owner merges. The product contract (`docs/product/PRODUCT-CONTRACT.md` there) is never changed
  silently: question it with a reason, in the PR.

See `CONTRIBUTING.md` for the full guide.

## Open work

Current priorities and measured quality are tracked in the design repo (`CODE-STATUS.md`). Known
open areas: non-finite verb forms (கொடுக்க, கொடுத்து, கொடுக்கும்) are not decoded; noun joins with
இன் சாரியை (வீட்டிற்கு) are not covered; origin falls back to native-by-default when no source
attests a borrowing (needs a loanword lexicon, e.g. the Madras Tamil Lexicon); the en.wiktionary
parser does not yet read `{{af|…}}` / `{{ety|…}}` etymology templates; the knowledge store is
SQLite-only (the MCP product must stay zero-config — never require Postgres or containers).
