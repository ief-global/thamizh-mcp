"""Pavanar–Neelambikai lexicon (D-032): adapter contract, pinned-data integrity, engine wiring.

Offline: small synthetic artifacts for the contract, then the real pinned files. No network, no foma.
"""
import asyncio
import json
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from thamizh_mcp import config
from thamizh_mcp.adapters.base import AdapterResult, NoEntry
from thamizh_mcp.adapters.equivalents import ARTIFACT_FILES, PavanarNeelambikaiAdapter
from thamizh_mcp.core.engine import Engine
from thamizh_mcp.schema import SourceRef


def _fixture_dir(tmp_path: Path) -> Path:
    def write(name, artifact, entries):
        (tmp_path / name).write_text(json.dumps({
            "artifact": artifact, "title": f"title {artifact}", "attribution": f"credit {artifact}",
            "archive_org": f"https://archive.org/details/item{artifact}",
            "pinned_file": {"sha256": "0" * 64}, "entries": entries}), encoding="utf-8")
    write(ARTIFACT_FILES[0], "A", [
        {"head": "அகராதி", "equivalents": ["அகரவரிசை"], "leaf": 1},
        {"head": "ஆடி (மாதம்)", "keys": ["ஆடி"], "qualifier": "மாதம்", "equivalents": ["கடகம்"], "leaf": 3}])
    write(ARTIFACT_FILES[1], "B", [
        {"head": "அகராதி", "equivalents": ["அகரவரிசை", "அகரமுதலி"], "leaf": 2},
        {"head": "ஆலோசனை", "equivalents": ["ஓாவு"], "leaf": 10, "withheld": "misprint"}])
    return tmp_path


def _lookup(word, data_dir=None):
    return asyncio.run(PavanarNeelambikaiAdapter(data_dir).lookup(word))


# --- adapter contract ---

def test_each_artifact_is_its_own_witness(tmp_path):
    """The same alternative in both artifacts is two candidates, never one merged citation."""
    res = _lookup("அகராதி", _fixture_dir(tmp_path))
    assert isinstance(res, AdapterResult) and res.tier == "anchor"
    got = [(c["equivalent"], c["citation"].split(",")[0]) for c in res.fields["candidates"]]
    assert got == [("அகரவரிசை", "artifact A"), ("அகரவரிசை", "artifact B"), ("அகரமுதலி", "artifact B")]
    assert "leaf 2 (PDF page 3)" in res.fields["candidates"][1]["citation"]
    assert "credit B" in res.fields["candidates"][1]["citation"]
    assert len(res.sources) == 2


def test_an_unlisted_word_is_an_honest_noentry(tmp_path):
    res = _lookup("மரம்", _fixture_dir(tmp_path))
    assert isinstance(res, NoEntry) and res.reason == "no_entry"


def test_a_withheld_misprint_is_never_served(tmp_path):
    assert isinstance(_lookup("ஆலோசனை", _fixture_dir(tmp_path)), NoEntry)


def test_a_qualified_headword_covers_one_sense_only(tmp_path):
    assert _lookup("ஆடி", _fixture_dir(tmp_path)).fields["listings"][0]["one_sense"] is True


def test_a_missing_artifact_makes_the_lexicon_unavailable_not_empty(tmp_path):
    """Half a lexicon would answer "not listed" for words it lists."""
    _fixture_dir(tmp_path)
    (tmp_path / ARTIFACT_FILES[1]).unlink()
    ad = PavanarNeelambikaiAdapter(tmp_path)
    assert ad.available is False
    assert asyncio.run(ad.lookup("அகராதி")).reason == "unavailable"


# --- the pinned files ---

ARTIFACTS = {f: json.loads((config.EQUIVALENTS_DIR / f).read_text("utf-8")) for f in ARTIFACT_FILES}


@pytest.mark.parametrize("name, sha, count", [
    (ARTIFACT_FILES[0], "4f843cd12434ad0e6d3bdf12203c69fd94be20f1ffd96c0efa754266abcee1e6", 514),
    (ARTIFACT_FILES[1], "f58e7a6e03d8acbdd52b3416aac7a8ef6e5fc313cbb1e4d1c1b0a508723fbe7e", 2729)])
def test_pinned_file_matches_the_pin(name, sha, count):
    art = ARTIFACTS[name]
    assert art["pinned_file"]["sha256"] == sha and sha in (config.REPO_ROOT / "data" / "PINS.md").read_text("utf-8")
    assert len(art["entries"]) == count


@pytest.mark.parametrize("name", ARTIFACT_FILES)
def test_every_entry_is_clean_and_inside_its_leaf_map(name):
    """Assert the text is clean, not that a repair ran: no stray Latin, mark or empty cell."""
    art = ARTIFACTS[name]
    by_leaf: dict[str, list[str]] = {}
    for e in art["entries"]:
        by_leaf.setdefault(str(e["leaf"]), []).append(e["head"])
        assert e["equivalents"] and all(e["equivalents"])
        for text in [e["head"], *e["equivalents"], *e.get("keys", [])]:
            assert text == text.strip() and "  " not in text
            assert re.fullmatch(r"[\u0b80-\u0bff\u200c ()\-,.’‘'/]+", text), (e["leaf"], text)
            assert not re.match(r"[\u0bbe-\u0bcd]", text), f"starts with a bare sign: {text}"
    assert set(by_leaf) == set(art["leaf_map"])
    for leaf, (first, last) in art["leaf_map"].items():
        assert (by_leaf[leaf][0], by_leaf[leaf][-1]) == (first, last)


@pytest.mark.parametrize("word, artifact, leaf, equivalent", [
    ("சந்திரன்", "A", 9, "மதி"), ("லுங்கி", "A", 25, "மூட்டி"), ("அகராதி", "B", 2, "அகரவரிசை")])
def test_page_checked_entries(word, artifact, leaf, equivalent):
    """Each row was read against its page image."""
    assert any(c["equivalent"] == equivalent and c["citation"].startswith(f"artifact {artifact}, leaf {leaf} ")
               for c in _lookup(word).fields["candidates"])


def test_the_known_misprint_is_withheld():
    held = [(e["head"], e["leaf"]) for a in ARTIFACTS.values() for e in a["entries"] if e.get("withheld")]
    assert held == [("ஆலோசனை", 10)]


# --- engine wiring ---

def _run(engine, word, include):
    return asyncio.run(engine.analyze(word, word, include=include))


def test_engine_hit_surfaces_applicable_equivalents(tmp_path):
    e = Engine(equivalent_sources=[PavanarNeelambikaiAdapter(_fixture_dir(tmp_path))])
    a = _run(e, "அகராதி", ["native_equivalent"])
    assert a.native_equivalent.applicable is True
    assert a.native_equivalent.candidates[0].attestation == "attested"
    assert "prescriptive" in a.native_equivalent.note
    assert not any(g.field == "native_equivalent" for g in a.gaps)


def test_real_lexicon_sources_carry_their_registry_grade():
    e = Engine(equivalent_sources=[PavanarNeelambikaiAdapter()])
    a = _run(e, "சந்திரன்", ["origin", "native_equivalent"])
    assert [s.grade for s in a.native_equivalent.sources] == ["B", "B"]
    assert a.origin.is_native is False and a.origin.borrowed_from is None


def test_engine_miss_is_applicable_false_with_gap(tmp_path):
    e = Engine(equivalent_sources=[PavanarNeelambikaiAdapter(_fixture_dir(tmp_path))])
    a = _run(e, "மரம்", ["native_equivalent"])
    assert a.native_equivalent.applicable is False
    assert any(g.field == "native_equivalent" for g in a.gaps)


def test_engine_no_source_still_gaps():
    a = _run(Engine(), "அகராதி", ["native_equivalent"])
    assert a.native_equivalent.applicable is False
    assert any(g.field == "native_equivalent" for g in a.gaps)


# --- homograph gating (D-015, Session 3) -------------------------------------------------------

class _StubEtymology:
    """An etymology source with a fixed answer — keeps these tests offline."""
    name, tier = "stub etymology", "evolving"

    def __init__(self, ety):
        self._ety = ety

    async def lookup(self, normalized_word):
        return AdapterResult(
            fields={"etymology": self._ety}, tier="evolving",
            sources=[SourceRef(name=self.name, tier="evolving", ref="u", retrieved="2026-08-05")])


_AMBIGUOUS = {
    "relation": "ambiguous", "is_native": None, "citation": "u",
    "senses": [
        {"relation": "inherited", "source_lang": "dra-pro", "sense": "native sense",
         "source_lang_name": "Proto-Dravidian", "source_word": "*x"},
        {"relation": "borrowed", "source_lang": "sa", "sense": "borrowed sense",
         "source_lang_name": "Sanskrit", "source_word": "y"},
    ]}

_INHERITED = {"relation": "inherited", "is_native": True, "source_lang": "dra-pro",
              "source_lang_name": "Proto-Dravidian", "source_word": "*x", "template": "inh",
              "certainty": "stated", "citation": "u"}


def _engine(tmp_path, ety, **kw):
    return Engine(equivalent_sources=[PavanarNeelambikaiAdapter(_fixture_dir(tmp_path))],
                  etymology_sources=[_StubEtymology(ety)], **kw)


def test_homograph_keeps_the_equivalents_of_its_borrowed_sense(tmp_path):
    """A homograph's headword leads Tamil (Saran's ruling), but its BORROWED sense still has
    attested equivalents — கார் leads native yet its English 'car' sense has மகிழுந்து.
    Short-circuiting on is_native alone dropped those silently."""
    a = asyncio.run(_engine(tmp_path, _AMBIGUOUS).analyze(
        "அகராதி", "அகராதி", include=["origin", "native_equivalent"]))
    assert a.origin.class_ == "இயற்சொல்", "headword leads with the Tamil sense"
    assert a.native_equivalent.applicable is True, "the borrowed sense keeps its equivalents"
    assert a.native_equivalent.candidates[0].equivalent == "அகரவரிசை"


def test_an_unlisted_native_word_needs_no_equivalent(tmp_path):
    a = _run(_engine(tmp_path, _INHERITED), "மரம்", ["origin", "native_equivalent"])
    assert a.origin.is_native is True and a.origin.senses == []
    assert a.native_equivalent.applicable is False
    assert "no borrowed equivalent applies" in a.native_equivalent.note
    assert not any(g.field == "native_equivalent" for g in a.gaps)


def test_a_listed_word_with_a_native_etymology_shows_both(tmp_path):
    """Hiding the candidates would hide that the sources disagree."""
    a = _run(_engine(tmp_path, _INHERITED), "அகராதி", ["origin", "native_equivalent"])
    assert a.origin.is_native is True
    assert a.native_equivalent.applicable is True
    assert "sources disagree" in a.native_equivalent.note


def test_homograph_headword_falls_back_to_its_borrowed_senses_equivalents(tmp_path):
    """The lexicon is keyed on borrowed HEADWORDS, so it can miss கார் — கார் is a native word that
    merely shares its form with English 'car'. suggest_native_equivalent must still answer, from
    the synonyms listed under that borrowed sense (Saran's ruling, 2026-08-05)."""
    ety = dict(_AMBIGUOUS)
    ety["senses"] = [dict(_AMBIGUOUS["senses"][0], synonyms=[]),
                     dict(_AMBIGUOUS["senses"][1], synonyms=["மகிழுந்து", "ரோடு"])]
    # "மரம்" is deliberately NOT in the lexicon fixture, so the fallback is what answers
    a = asyncio.run(_engine(tmp_path, ety).analyze(
        "மரம்", "மரம்", include=["origin", "native_equivalent"]))
    assert a.origin.class_ == "இயற்சொல்"
    assert a.native_equivalent.applicable is True
    assert [c.equivalent for c in a.native_equivalent.candidates] == ["மகிழுந்து"], \
        "ரோடு is itself English and must not surface"
    assert not any(g.field == "native_equivalent" for g in a.gaps)


def test_sense_alternatives_can_be_switched_off(tmp_path):
    """The alpha contract: equivalents come only from the pinned lexicon."""
    ety = dict(_AMBIGUOUS)
    ety["senses"] = [_AMBIGUOUS["senses"][0], dict(_AMBIGUOUS["senses"][1], synonyms=["மகிழுந்து"])]
    a = _run(_engine(tmp_path, ety, sense_alternatives=False), "மரம்", ["origin", "native_equivalent"])
    assert a.origin.senses and all(s.tamil_alternatives == [] for s in a.origin.senses)
    assert a.native_equivalent.candidates == []


def test_a_failed_etymology_lookup_is_a_visible_gap():
    """A 429 from Wiktionary must not look like "no etymology exists"."""
    class Failing:
        name, tier = "stub etymology", "evolving"

        def __init__(self, reason):
            self.reason = reason

        async def lookup(self, word):
            return NoEntry(source=self.name, reason=self.reason)

    for reason, visible in (("error", True), ("timeout", True), ("no_entry", False)):
        a = _run_enriched(Engine(etymology_sources=[Failing(reason)]), "மரம்")
        assert any("lookup failed" in g.note for g in a.gaps) is visible


def _run_enriched(engine, word):
    return asyncio.run(engine.analyze(word, word, include=["origin"], allow_enrichment=True))


def test_every_line_that_differs_from_the_ocr_is_listed_and_matches_the_data():
    """data/PINS.md rests on this list of 158 lines, so it must stay in step with the shipped entries."""
    folder = config.EQUIVALENTS_DIR
    rows = [r.split("\t") for r in
            (folder / "ocr-differences.tsv").read_text("utf-8").splitlines()[1:]]
    assert [sum(r[0] == k for r in rows) for k in "AB"] == [40, 118]
    arts = {}
    for path in folder.glob("*.json"):
        art = json.loads(path.read_text("utf-8"))
        arts[art["artifact"]] = art["entries"]
    for key, leaf, line, _ in rows:
        sep = {"A": "-", "B": "="}[key]
        if sep in line:                     # the others are wrapped lines, with no headword
            head = line.partition(sep)[0].strip()
            assert any(e["head"] == head and e["leaf"] == int(leaf) for e in arts[key]), line
