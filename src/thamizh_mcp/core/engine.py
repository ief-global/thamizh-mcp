"""Analysis core — the plain-Python engine every head (MCP/REST/CLI) sits on (blueprint §8).

Pipeline: morphology (stateless FST anchor) fills lemma/analyses/pos/grammar-case;
meaning follows the enrichment loop: store → evolving pull (if allowed) → write back.
Unfilled fields are explicit gaps — never guesses. Formation/origin/native-equivalent
decoding lands next (Phase 2/3).
"""
from __future__ import annotations

import datetime as _dt
from typing import Any, Optional, Sequence

from pydantic import BaseModel

from thamizh_mcp import config
from thamizh_mcp.adapters.base import AdapterResult, SourceAdapter
from thamizh_mcp.core import classifier, decoder
from thamizh_mcp.core import sources as sources_registry
from thamizh_mcp.schema import (
    STUB_NOTE, EquivalentCandidate, Gap, Grammar, Meaning, NativeEquivalent, Origin, Sense,
    SourceRef, WordAnalysis, empty_analysis,
)
from thamizh_mcp.store.knowledge import Claim, KnowledgeStore


class Engine:
    def __init__(
        self,
        morph: Optional[SourceAdapter] = None,
        meaning_sources: Sequence[SourceAdapter] = (),
        equivalent_sources: Sequence[SourceAdapter] = (),
        store: Optional[KnowledgeStore] = None,
        morph_fallback: Optional[SourceAdapter] = None,
        etymology_sources: Sequence[SourceAdapter] = (),
        loanword_sources: Sequence[SourceAdapter] = (),
        sense_alternatives: bool = True,
    ):
        self.morph = morph
        self.morph_fallback = morph_fallback   # curated paradigms — used only on an FST miss
        self.meaning_sources = list(meaning_sources)
        self.equivalent_sources = list(equivalent_sources)
        # Source-language evidence — the only signal that can name a provenance. Evolving tier, so
        # it is pulled under allow_enrichment and cached, exactly like meaning.
        self.etymology_sources = list(etymology_sources)
        # Attested-English-romanization evidence. Offline anchor artifact; consulted only
        # where orthography already proved non-nativeness (see core/classifier.py).
        self.loanword_sources = list(loanword_sources)
        # Per-sense `tamil_alternatives` mined from en.wiktionary synonyms. The alpha API switches
        # them off (product contract): its equivalents come only from the pinned lexicon.
        self.sense_alternatives = sense_alternatives
        self.store = store
        self._fixtures: Optional[frozenset] = None   # eval-fixture words, loaded lazily

    async def analyze(
        self, word: str, normalized: str,
        include: Optional[list[str]] = None, allow_enrichment: bool = True,
        force_refresh: bool = False, tool: str = "analyze_word",
    ) -> WordAnalysis:
        a = empty_analysis(word, normalized)
        a.gaps = []
        wants = set(include) if include else {"origin", "root", "meaning", "formation", "grammar", "native_equivalent"}

        morph_ran = bool({"root", "grammar", "formation"} & wants)
        if morph_ran:
            await self._fill_morphology(a, normalized, wants)

        # Origin is computed before native_equivalent so it can gate it (native word → no equivalent).
        origin = None
        if {"origin", "native_equivalent"} & wants:
            origin = await self._classify_origin(a, normalized, morph_ran, allow_enrichment,
                                                 force_refresh)
            if "origin" in wants:
                a.origin = origin
                a.sources.extend(origin.sources)
                if origin.class_ == "unknown":
                    a.gaps.append(Gap(field="origin", note=origin.evidence))

        if "meaning" in wants:
            await self._fill_meaning(a, normalized, allow_enrichment, force_refresh)
        if "native_equivalent" in wants:
            await self._fill_native_equivalent(a, normalized, allow_enrichment, origin)
        if "formation" in wants:
            self._fill_formation(a, normalized)
        _grade_sources(a)
        await self._log_transaction(a, word, normalized, tool)
        return a

    async def _log_transaction(self, a: WordAnalysis, word: str, normalized: str, tool: str) -> None:
        """Accumulate the resolved analysis as gold data (blueprint §12). On by default; a purely
        background side-output, so any failure is swallowed — logging must never break serving."""
        if not (config.TXN_LOG and self.store is not None):
            return
        if self._fixtures is None:
            self._fixtures = config.eval_fixture_words()
        try:
            await self.store.log_transaction(
                tool=tool, word=word, normalized=normalized,
                eval_fixture=normalized in self._fixtures, analysis_json=a.to_json())
        except Exception:
            pass

    async def _fill_morphology(self, a: WordAnalysis, normalized: str, wants: set) -> None:
        res = await self.morph.lookup(normalized) if self.morph is not None else None
        # FST miss (or no FST) → curated irregular-verb paradigms, an anchor rule table, never a guesser.
        if not isinstance(res, AdapterResult) and self.morph_fallback is not None:
            fb = await self.morph_fallback.lookup(normalized)
            if isinstance(fb, AdapterResult):
                res = fb
        if res is None:
            for f in ("lemma", "pos", "grammar"):
                a.gaps.append(Gap(field=f, note=STUB_NOTE))
            return
        if not isinstance(res, AdapterResult):
            for f in ("lemma", "pos", "grammar"):
                a.gaps.append(Gap(field=f, note=f"{res.source}: {res.reason} — {res.note}"))
            return

        analyses = res.fields["all_analyses"]
        a.all_analyses = analyses
        a.sources.extend(res.sources)

        lemmas = {m.lemma for m in analyses}
        if len(lemmas) == 1:
            a.lemma = analyses[0].lemma
        else:
            a.gaps.append(Gap(field="lemma",
                              note=f"ambiguous — {len(lemmas)} candidate lemmas, see all_analyses"))

        pos_set = {decoder.map_pos(m.pos) for m in analyses}
        if len(pos_set) == 1 and "unknown" not in pos_set:
            a.pos = pos_set.pop()
        else:
            a.gaps.append(Gap(field="pos", note="ambiguous or unmapped POS across analyses"))

        if "grammar" in wants:
            grammar = Grammar(word_class=decoder.word_class_of(a.pos),
                              authority="Tholkappiyam",
                              sources=[*res.sources,
                                       decoder.THOLKAPPIYAM_COLLATIKARAM,
                                       decoder.THOLKAPPIYAM_COLLATIKARAM_IDAI_URI])
            cases = {(m2.number, m2.name, m2.function)
                     for m in analyses if (m2 := decoder.map_case(m.tags))}
            if len(cases) == 1:
                n, name, fn = cases.pop()
                grammar.case = decoder.GrammarCase(number=n, name=name, function=fn)
                grammar.sources.append(decoder.THOLKAPPIYAM_VETRUMAI)
            elif len(cases) > 1:
                grammar.notes = ("case ambiguous across analyses: "
                                 + "; ".join(sorted(c[1] for c in cases))
                                 + " — disambiguation is downstream (blueprint §2)")
                grammar.sources.append(decoder.THOLKAPPIYAM_VETRUMAI)
            # Verb முற்று: tense (காலம்) + person-number-gender, decoded from the FST's =forms.
            if a.pos == "வினைச்சொல்":
                verb_an = next((m for m in analyses if decoder.map_pos(m.pos) == "வினைச்சொல்"), None)
                if verb_an is not None:
                    grammar.tense, grammar.person_number_gender = decoder.decode_verb_grammar(verb_an)
                    if grammar.tense or grammar.person_number_gender:
                        grammar.sources.append(decoder.THOLKAPPIYAM_VINAIYIYAL)
            a.grammar = grammar
            if grammar.word_class == "unknown":
                a.gaps.append(Gap(field="grammar", note="word class unmapped — see all_analyses"))

    def _fill_formation(self, a: WordAnalysis, normalized: str) -> None:
        """Decode பகுபத உறுப்பு Formation from the FST analysis. No analysis → honest gap
        (never an invented split). When analyses share one lemma the decode is unambiguous; a
        structural split (different lemma/pos) is decoded from the primary with a note."""
        if not a.all_analyses:
            a.gaps.append(Gap(field="formation",
                              note="no FST analysis — formation cannot be decoded (no invented split)"))
            return
        # D-023: decode from the first analysis whose split REBUILDS the word. The FST's order is
        # not a judgement (it lists செய்தான் as the noun செய் + a focus tag first, which cannot
        # account for -தான்), so a split that rebuilds its word is preferred over one that does not.
        decoded = [decoder.decode_formation(normalized, m) for m in a.all_analyses]
        a.formation = next((f for f in decoded if f.round_trip and f.round_trip.holds), decoded[0])
        a.sources.extend(a.formation.sources)
        rt = a.formation.round_trip
        if rt is not None and not rt.holds:
            a.gaps.append(Gap(field="formation", note=(
                f"the split does not rebuild the word: {rt.note}"
                + (f"; letters nothing accounts for: {rt.unaccounted}" if rt.unaccounted else ""))))
        if len({m.lemma for m in a.all_analyses}) > 1:
            a.gaps.append(Gap(field="formation",
                              note="structural ambiguity — formation shown for the primary analysis; "
                                   "see all_analyses"))

    async def _fill_meaning(self, a: WordAnalysis, normalized: str, allow_enrichment: bool,
                            force_refresh: bool = False) -> None:
        # 1) cache — skipped on a forced refresh so evolving sources are re-pulled and overwritten
        if self.store is not None and not force_refresh:
            cached = await self.store.get_claims(normalized, "meaning")
            if cached:
                senses, srcs = [], []
                for c in cached:
                    senses.extend(Sense(**s) for s in c.value.get("senses", []))
                    srcs.append(SourceRef(name=c.source, tier=c.tier, retrieved=c.retrieved))
                a.meaning = Meaning(senses=senses, sources=srcs)
                a.sources.extend(srcs)
                return
        # 2) evolving pull (anchor meaning source — Madras Lexicon — pending, blueprint §10)
        misses: list[str] = []
        if allow_enrichment:
            for src in self.meaning_sources:
                res = await src.lookup(normalized)
                if isinstance(res, AdapterResult):
                    senses = [Sense(**s) for s in res.fields["senses"]]
                    a.meaning = Meaning(senses=senses, sources=res.sources)
                    a.sources.extend(res.sources)
                    # 3) write back — the store enriches itself with use
                    if self.store is not None:
                        ref = res.sources[0]
                        await self.store.put_claims(normalized, [Claim(
                            field="meaning", value=res.fields, source=ref.name, tier=res.tier,
                            retrieved=ref.retrieved or _dt.date.today().isoformat())])
                    return
                # honest miss: keep the WHY so the gap is diagnosable, not mysterious
                misses.append(f"{res.source}: {res.reason} — {res.note}")
        note = "no cached claim; anchor lexicon pending (blueprint §10)"
        if not allow_enrichment:
            note += "; enrichment disabled"
        elif misses:
            note += "; evolving pull failed → " + " | ".join(misses)
        else:
            note += "; no evolving source configured"
        a.gaps.append(Gap(field="meaning", note=note))

    async def _classify_origin(
        self, a: WordAnalysis, normalized: str, morph_ran: bool, allow_enrichment: bool = True,
        force_refresh: bool = False,
    ) -> Origin:
        """Gather offline signals and classify origin (core/classifier.py holds the rules).

        FST native-parse signal: reuse the morphology run if it already happened; else query the
        FST directly. None means the FST is unavailable (no foma) — the native signal is absent,
        not False. A Pavanar–Neelambikai listing is the borrowed-attestation signal.
        """
        if a.all_analyses:
            fst_native: Optional[bool] = True
        elif morph_ran:
            fst_native = False if self.morph is not None else None
        elif self.morph is not None:
            res = await self.morph.lookup(normalized)
            fst_native = isinstance(res, AdapterResult) and bool(res.fields.get("all_analyses"))
            if not fst_native and self.morph_fallback is not None:
                fb = await self.morph_fallback.lookup(normalized)   # curated paradigms are native too
                fst_native = isinstance(fb, AdapterResult) and bool(fb.fields.get("all_analyses"))
        else:
            fst_native = None
        gold = await self._gold_listing(normalized)
        etymology = await self._etymology(a, normalized, allow_enrichment, force_refresh)
        if etymology is not None:
            a.sources.append(SourceRef(
                name="English Wiktionary (etymology)", tier="evolving",
                ref=etymology.get("citation"), retrieved=etymology.get("retrieved")))
        english_loan = await self._english_loan(a, normalized)
        origin = classifier.classify_origin(normalized, fst_native_parse=fst_native,
                                            gold_listing=gold, etymology=etymology,
                                            english_loan=english_loan)
        if not self.sense_alternatives:
            for sense in origin.senses:
                sense.tamil_alternatives = []
        return origin

    async def _english_loan(self, a: WordAnalysis, normalized: str) -> Optional[dict]:
        """Attested English romanization, or None. Offline artifact — no network, no cache needed."""
        for src in self.loanword_sources:
            res = await src.lookup(normalized)
            if isinstance(res, AdapterResult):
                a.sources.extend(res.sources)
                return res.fields["english_loan"]
        return None

    async def _etymology(self, a: WordAnalysis, normalized: str, allow_enrichment: bool,
                         force_refresh: bool = False) -> Optional[dict]:
        """Cached-then-pulled source-language evidence; None when unavailable.

        Same self-enriching shape as meaning: serve the cached claim, else pull once and write back,
        so the store gets better with use and a repeat query costs no network. Absence is never an
        error — the classifier simply falls back to the offline orthographic rules. A FAILED lookup
        is different from an absent entry: it is recorded as a gap, so that an origin resting on
        offline evidence alone does not look like one the etymology source had confirmed.
        """
        # force_refresh must reach here, not just meaning: a cached etymology is a PARSE of the
        # page, so an adapter upgrade (per-sense parsing, D-015) leaves old-shape dicts served
        # forever. refresh_sources silently did nothing for origin before this.
        if self.store is not None and not force_refresh:
            cached = await self.store.get_claims(normalized, "etymology")
            if cached:
                ety = dict(cached[0].value.get("etymology", {}))
                ety.setdefault("retrieved", cached[0].retrieved)
                return ety or None
        if not (allow_enrichment and self.etymology_sources):
            return None
        for src in self.etymology_sources:
            res = await src.lookup(normalized)
            if isinstance(res, AdapterResult):
                ety = res.fields["etymology"]
                ref = res.sources[0]
                ety.setdefault("retrieved", ref.retrieved)
                if self.store is not None:
                    await self.store.put_claims(normalized, [Claim(
                        field="etymology", value=res.fields, source=ref.name, tier=res.tier,
                        retrieved=ref.retrieved or _dt.date.today().isoformat())])
                return ety
            if res.reason in ("error", "timeout"):
                a.gaps.append(Gap(field="origin", note=(
                    f"{res.source}: lookup failed ({res.reason}); origin rests on offline "
                    "evidence only")))
        return None

    async def _gold_listing(self, normalized: str) -> Optional[dict]:
        """Where the pinned lexicon lists the word as a borrowing, or None."""
        for src in self.equivalent_sources:
            res = await src.lookup(normalized)
            if isinstance(res, AdapterResult) and res.fields.get("listings"):
                return {"listings": res.fields["listings"], "sources": res.sources}
        return None

    async def _fill_native_equivalent(
        self, a: WordAnalysis, normalized: str, allow_enrichment: bool,
        origin: Optional[Origin] = None,
    ) -> None:
        """Surface ATTESTED Tamil alternatives from the pinned lexicon (offline, so always run).

        A listed word returns its candidates whatever origin says: if origin is native and the
        lexicon lists the word as borrowed, the sources disagree and the reader is told so. An
        unlisted native word needs no equivalent: applicable=False, and NOT a gap (a resolved
        answer, not an unknown). Any other miss is an honest gap.
        """
        misses: list[str] = []
        for src in self.equivalent_sources:
            res = await src.lookup(normalized)
            if isinstance(res, AdapterResult):
                candidates = [EquivalentCandidate(**c) for c in res.fields["candidates"]]
                if candidates:
                    note = ("alternatives attested in the cited தனித்தமிழ் works, which are "
                            "prescriptive: not a claim about current usage or the only correct word")
                    if origin is not None and origin.is_native:
                        note += (f"; the sources disagree here, since origin is classed "
                                 f"{origin.class_} on other evidence")
                    a.native_equivalent = NativeEquivalent(
                        applicable=True, candidates=candidates, sources=res.sources, note=note)
                    a.sources.extend(res.sources)
                    return
            else:
                misses.append(f"{res.source}: {res.reason} — {res.note}")
        # A homograph is the exception: its headword class is native by the Thamizh-first ruling
        # (D-015), but a borrowed SENSE may still have alternatives (கார் 'car' → மகிழுந்து).
        has_borrowed_sense = any(s.is_native is False for s in origin.senses) if origin else False
        if origin is not None and origin.is_native and not has_borrowed_sense:
            a.native_equivalent = NativeEquivalent(
                applicable=False,
                note=f"word classified native ({origin.class_}) — no borrowed equivalent applies")
            return
        # Fall back to the per-sense equivalents the origin pass already resolved. The lexicon is
        # keyed on borrowed HEADWORDS, so it can miss a homograph such as கார், a native word that
        # merely shares its form with English 'car'. The page's own
        # synonyms under that borrowed sense do carry மகிழுந்து / சீருந்து / தானுந்து, and Saran's
        # ruling is that the reader should be handed them (2026-08-05).
        if origin is not None:
            from_senses = [c for sn in origin.senses for c in sn.tamil_alternatives]
            if from_senses:
                senses_named = ", ".join(f"'{sn.sense}'" for sn in origin.senses
                                         if sn.tamil_alternatives and sn.sense)
                a.native_equivalent = NativeEquivalent(
                    applicable=True, candidates=from_senses,
                    note=("Tamil alternatives for the BORROWED sense"
                          + (f" ({senses_named})" if senses_named else "")
                          + f" of a headword classed {origin.class_}; from en.wiktionary's own "
                            "synonym list, filtered by the orthographic rules. Those prove "
                            "non-nativeness only, so these are candidates at evolving tier — not "
                            "a curated தனித்தமிழ் list"),
                    sources=[SourceRef(name="English Wiktionary (synonyms)", tier="evolving")])
                return

        note = "no attested native equivalent found"
        if misses:
            note += " (" + " | ".join(misses) + ")"
        elif not self.equivalent_sources:
            note += "; no equivalent source configured"
        if origin is not None and origin.class_ == "unknown":
            note += "; origin undetermined"
        a.native_equivalent = NativeEquivalent(applicable=False, note=note)
        a.gaps.append(Gap(field="native_equivalent", note=note))

    async def enrich(
        self, word: str, normalized: str, include: Optional[list[str]] = None,
    ) -> tuple[WordAnalysis, list[Claim]]:
        """Force the self-enriching loop for a word (pull evolving sources, write back), then
        report what the knowledge store now holds. Unlike analyze, this is a WRITE: it exists to
        pre-warm / grow the cache. Only fields with an evolving source + write-back land in the
        store (today: meaning); rule-based and anchor fields (origin, morphology) are not cached.
        """
        a = await self.analyze(word, normalized, include=include, allow_enrichment=True,
                               tool="enrich_word")
        cached = await self.store.get_claims(normalized) if self.store is not None else []
        return a, cached

    async def refresh(
        self, words: Optional[Sequence[str]] = None, *, include: Optional[list[str]] = None,
        stale_days: Optional[int] = None, limit: int = 50,
    ) -> list[dict]:
        """Batch coverage-growth: force a fresh evolving pull (overwriting the cache) for the given
        words and/or store words whose evolving claim is older than `stale_days`. Sequential and
        capped at `limit` real refreshes to bound network cost. Returns a per-word report."""
        from thamizh_mcp.normalize import normalize
        include = include or ["meaning"]  # meaning is the only write-back field today
        targets = list(words or [])
        if stale_days is not None and self.store is not None:
            targets += await self.store.stale_words(stale_days)
        reports: list[dict] = []
        seen: set[str] = set()
        done = 0
        for raw in targets:
            if done >= limit:
                break
            try:
                normalized = normalize(raw)
            except ValueError as exc:
                reports.append({"word": raw, "error": str(exc)})
                continue
            if normalized in seen:
                continue
            seen.add(normalized)
            a = await self.analyze(raw, normalized, include=include,
                                   allow_enrichment=True, force_refresh=True, tool="refresh_sources")
            claims = await self.store.get_claims(normalized) if self.store is not None else []
            reports.append({
                "word": raw, "normalized": normalized,
                "refreshed": [{"field": c.field, "source": c.source, "tier": c.tier,
                               "retrieved": c.retrieved} for c in claims],
                "gaps": [g.field for g in a.gaps],
            })
            done += 1
        return reports


_default: Optional[Engine] = None


def build_engine(store: Optional[KnowledgeStore], *, sense_alternatives: bool = True) -> Engine:
    """Every head's engine is wired here, so a head cannot quietly omit a source.

    store=None means nothing about a word is ever written to disk: no claim cache and no
    transaction log. That is the alpha API's configuration.
    """
    from thamizh_mcp.adapters.equivalents import PavanarNeelambikaiAdapter
    from thamizh_mcp.adapters.etymology import EnWiktionaryEtymologyAdapter
    from thamizh_mcp.adapters.loanwords import EnglishLoanwordAdapter
    from thamizh_mcp.adapters.paradigms import VerbParadigmAdapter
    from thamizh_mcp.adapters.thamizhimorph import ThamizhiMorphAdapter
    from thamizh_mcp.adapters.wiktionary import TamilWiktionaryAdapter
    return Engine(
        morph=ThamizhiMorphAdapter() if config.flookup_available() else None,
        morph_fallback=VerbParadigmAdapter(),
        meaning_sources=[TamilWiktionaryAdapter()],
        etymology_sources=[EnWiktionaryEtymologyAdapter()],
        loanword_sources=[EnglishLoanwordAdapter()],
        equivalent_sources=[PavanarNeelambikaiAdapter()],
        store=store,
        sense_alternatives=sense_alternatives,
    )


def default_engine() -> Engine:
    """The MCP, web and CLI heads' engine: every source, plus the self-enriching store."""
    global _default
    if _default is None:
        _default = build_engine(KnowledgeStore(config.DEFAULT_DB))
    return _default


def _grade_sources(a: WordAnalysis) -> None:
    """Stamp every SourceRef reachable from `a` with its D-017 registry grade and licence.

    Deliberately a single sweep over the finished object rather than a call inside each adapter:
    SourceRefs are built in adapters, in the decoder and in the classifier, and requiring each
    author to remember one more line is how a licence gap once survived for weeks. Walking the
    result means a source can only ship ungraded by being absent from the registry — which is what tests/test_sources_registry.py fails on.
    """
    seen: set[int] = set()

    def walk(obj: Any) -> None:
        if id(obj) in seen:
            return
        seen.add(id(obj))
        if isinstance(obj, SourceRef):
            sources_registry.annotate(obj)
            return
        if isinstance(obj, BaseModel):
            for name in type(obj).model_fields:
                walk(getattr(obj, name, None))
        elif isinstance(obj, (list, tuple)):
            for item in obj:
                walk(item)

    walk(a)

async def analyze_word(
    word: str, normalized: str,
    include: Optional[list[str]] = None, allow_enrichment: bool = True,
) -> WordAnalysis:
    """Module-level entry point used by the MCP head (server.py)."""
    return await default_engine().analyze(word, normalized, include=include,
                                          allow_enrichment=allow_enrichment)


async def suggest_native_equivalent(
    word: str, normalized: str, allow_enrichment: bool = True,
) -> WordAnalysis:
    """Focused entry point for the suggest_native_equivalent MCP tool: only the equivalent
    section is computed (the full analysis is skipped). Returns the WordAnalysis so the head
    can serialize native_equivalent plus its honest gap when nothing is attested."""
    return await default_engine().analyze(word, normalized, include=["native_equivalent"],
                                          allow_enrichment=allow_enrichment,
                                          tool="suggest_native_equivalent")


async def classify_origin(word: str, normalized: str) -> WordAnalysis:
    """Focused entry point for the classify_origin MCP tool: computes only the origin section
    (இயற்சொல்/வடசொல்/loanword, or honest unknown). Returns the WordAnalysis so the head can
    serialize origin plus its honest gap when no signal grounds a class."""
    return await default_engine().analyze(word, normalized, include=["origin"],
                                          tool="classify_origin")


async def get_root(word: str, normalized: str) -> WordAnalysis:
    """Focused entry point for the get_root MCP tool: runs only the morphology anchor and
    returns lemma + POS + every valid analysis. Ambiguous morphology leaves lemma empty and
    records the candidates in all_analyses — never silently disambiguated."""
    return await default_engine().analyze(word, normalized, include=["root"], tool="get_root")


async def get_meaning(word: str, normalized: str, allow_enrichment: bool = True) -> WordAnalysis:
    """Focused entry point for the get_meaning MCP tool: runs only the meaning enrichment loop
    (store → evolving pull → write-back). Returns the WordAnalysis so the head can serialize the
    senses with provenance, or an honest gap when no source can ground a meaning."""
    return await default_engine().analyze(word, normalized, include=["meaning"],
                                          allow_enrichment=allow_enrichment, tool="get_meaning")


async def enrich_word(
    word: str, normalized: str, include: Optional[list[str]] = None,
) -> tuple[WordAnalysis, list[Claim]]:
    """Entry point for the enrich_word MCP tool: forces the enrichment loop and returns the
    analysis plus the store's claims for the word so the head can report what is now cached."""
    return await default_engine().enrich(word, normalized, include=include)


async def refresh_sources(
    words: Optional[Sequence[str]] = None, *, include: Optional[list[str]] = None,
    stale_days: Optional[int] = None, limit: int = 50,
) -> list[dict]:
    """Entry point for the refresh_sources MCP tool: batch force-refresh of evolving claims."""
    return await default_engine().refresh(words, include=include, stale_days=stale_days, limit=limit)


async def explain_formation(word: str, normalized: str) -> WordAnalysis:
    """Focused entry point for the explain_formation MCP tool: decodes only the பகுபத உறுப்பு
    Formation (Nannūl six-part labels + Tholkappiyam sandhi) from the FST analysis."""
    return await default_engine().analyze(word, normalized, include=["formation"],
                                          tool="explain_formation")


async def explain_grammar(word: str, normalized: str) -> WordAnalysis:
    """Focused entry point for the explain_grammar MCP tool: word class + வேற்றுமை + verb
    tense/முற்று, Tholkappiyam-first with authority recorded."""
    return await default_engine().analyze(word, normalized, include=["grammar"],
                                          tool="explain_grammar")
