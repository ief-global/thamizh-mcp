"""Native-equivalent source (objective 5) — the Pavanar–Neelambikai தனித்தமிழ் lexicon (D-032).

ANCHOR tier, offline: one logical source, two pinned artifacts, never merged into one citation.

  A  தேவநேய பாவாணரின் தூய தமிழ் சொற்கள் — Pavanar's words, compiled by வள்ளுவர் வள்ளலார் வட்டம்.
     Loanwords of several source languages.
  B  வடசொல் தமிழ் அகர வரிசைச் சுருக்கம் — தி. நீலாம்பிகையம்மையார், 1938. Not by Pavanar.

WHAT A LISTING MEANS. Two things only: these alternatives are attested in that edition, and that
edition treated the headword as a borrowing. It is NOT a meaning, NOT an etymology and NOT a source
language — B is a வடசொல் list and still labels some headwords உருது or அராபி. Nor is it a statement
about current usage: both are prescriptive works.

HARD RULE: every candidate cites its own artifact and leaf. When both artifacts list the same
alternative there are two candidates, one per witness. No entry → NoEntry, never an invention.
Pins, extraction and checks: data/PINS.md, scripts/build_pavanar_neelambikai.py.
"""
from __future__ import annotations

import json
import unicodedata
from pathlib import Path

from thamizh_mcp import config
from thamizh_mcp.adapters.base import AdapterResult, NoEntry, SourceAdapter
from thamizh_mcp.schema import SourceRef

LEXICON_NAME = "Pavanar–Neelambikai தனித்தமிழ் lexicon"
ARTIFACT_FILES = ("pavanar_thooya_tamil_sorkal.json", "neelambikai_vadasol_surukkam_1938.json")


def artifact_name(artifact: str, title: str) -> str:
    """The SourceRef name of one artifact. Registered in data/sources.json under `aliases`."""
    return f"{LEXICON_NAME} ({artifact}: {title})"


def _key(word: str) -> str:
    # ஶ்ரீ and ஸ்ரீ are two encodings of one written form; the pinned pages do not distinguish them.
    return unicodedata.normalize("NFC", word.strip()).replace("ஶ்ரீ", "ஸ்ரீ")


class _Artifact:
    def __init__(self, raw: dict):
        self.id: str = raw["artifact"]
        self.name = artifact_name(raw["artifact"], raw["title"])
        self.attribution: str = raw["attribution"]
        self.url: str = raw["archive_org"]
        self.pin = f"{raw['archive_org'].rsplit('/', 1)[1]} · sha256 {raw['pinned_file']['sha256'][:12]}…"
        self.index: dict[str, list[dict]] = {}
        for e in raw["entries"]:
            if e.get("withheld"):
                continue
            for k in e.get("keys", [e["head"]]):
                self.index.setdefault(_key(k), []).append(e)

    def leaf(self, n: int) -> str:
        return f"leaf {n} (PDF page {n + 1})"


def load_artifacts(data_dir: Path) -> list[_Artifact]:
    """Both artifacts, or [] if either is missing: a half-loaded lexicon would answer "not listed"
    for words it lists, so it is reported as unavailable instead."""
    try:
        return [_Artifact(json.loads((data_dir / f).read_text("utf-8"))) for f in ARTIFACT_FILES]
    except (OSError, ValueError, KeyError):
        return []


class PavanarNeelambikaiAdapter(SourceAdapter):
    """Attested தனித்தமிழ் alternatives for one word, each with its artifact and leaf."""

    name = LEXICON_NAME
    tier = "anchor"

    def __init__(self, data_dir: Path | None = None):
        self._artifacts = load_artifacts(Path(data_dir or config.EQUIVALENTS_DIR))

    @property
    def available(self) -> bool:
        return bool(self._artifacts)

    async def lookup(self, normalized_word: str) -> AdapterResult | NoEntry:
        if not self._artifacts:
            return NoEntry(source=self.name, reason="unavailable",
                           note="pinned lexicon files missing or unreadable — see data/PINS.md")
        key = _key(normalized_word)
        candidates: list[dict] = []
        sources: list[SourceRef] = []
        listings: list[dict] = []
        for art in self._artifacts:
            entries = art.index.get(key)
            if not entries:
                continue
            leaves: dict[str, list[int]] = {}        # equivalent → leaves, in printed order
            for e in entries:
                for eq in e["equivalents"]:
                    at = leaves.setdefault(eq, [])
                    if e["leaf"] not in at:
                        at.append(e["leaf"])
            head = " / ".join(dict.fromkeys(e["head"] for e in entries))
            for eq, at in leaves.items():
                where = ", ".join(art.leaf(n) for n in at)
                candidates.append({
                    "equivalent": eq, "source": art.name, "tier": "anchor", "attestation": "attested",
                    "citation": f"artifact {art.id}, {where}, headword “{head}”; {art.attribution}; "
                                f"{art.url}/page/n{at[0]}"})
            all_leaves = sorted({n for at in leaves.values() for n in at})
            where = ", ".join(art.leaf(n) for n in all_leaves)
            sources.append(SourceRef(
                name=art.name, tier="anchor", retrieved=art.pin,
                ref=f"{art.url} — {where}. {art.attribution}"))
            listings.append({
                "artifact": art.id, "name": art.name, "head": head, "where": where,
                # A's brackets restrict the entry to one sense: ஆடி (மாதம்) says nothing of ஆடி
                # 'mirror'. B's brackets are language notes and do not restrict it.
                "one_sense": art.id == "A" and all(e.get("qualifier") for e in entries)})
        if not candidates:
            return NoEntry(source=self.name, reason="no_entry",
                           note="not a headword in either pinned artifact (A Pavanar compilation, "
                                "B Neelambikai 1938)")
        return AdapterResult(fields={"candidates": candidates, "listings": listings},
                             sources=sources, tier="anchor")
