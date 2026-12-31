#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["pdfminer.six==20250506"]
# ///
"""Pin the Pavanar–Neelambikai தனித்தமிழ் lexicon (D-032): two artifacts, one logical source.

  A  தேவநேய பாவாணரின் தூய தமிழ் சொற்கள் — Pavanar's words, COMPILED BY வள்ளுவர் வள்ளலார் வட்டம்
  B  வடசொல் தமிழ் அகர வரிசைச் சுருக்கம் — by தி. நீலாம்பிகையம்மையார், 1938 (not by Pavanar)

    uv run --script scripts/build_pavanar_neelambikai.py               # fetch, check, build
    uv run --script scripts/build_pavanar_neelambikai.py --verify      # rebuild and compare
    uv run --script scripts/build_pavanar_neelambikai.py --compare-ocr # rewrite ocr-differences.tsv
    ... --mirror DIR      # read DIR/A.pdf, DIR/B.pdf (and DIR/A_djvu.xml …) instead of archive.org

THE PAGE IS READ, NOT THE OCR. Both originals are born-digital PDFs (Word; Google Docs), not scans.
Their embedded text layers are unusable (A maps ே/ை/ெ/ற to the wrong letters, B has no mapping for
its ligatures), and archive.org's `_djvu.xml` is an OCR of the rendered pages. This builder uses
neither. It reads the glyph ids the page actually draws and turns each into Tamil through GLYPHS_A /
GLYPHS_B below, tables written by looking at every embedded glyph outline. A glyph that is not in
the table stops the build; nothing is guessed. The OCR never feeds the data. `--compare-ocr`
uses it once, as a second opinion: it lists every decoded line the OCR does not contain, for a reviewer
to read against the page (data/PINS.md).

LEAVES. Neither artifact prints page numbers (archive.org: page_number_confidence 0), so the citable
unit is archive.org's `leafNum`, counted from 0; PDF page = leaf + 1. LEAF_MAP was made by reading
the pages, and the build fails if the first or last headword on a leaf is not the one listed there.
"""
from __future__ import annotations

import argparse
import difflib
import hashlib
import io
import json
import re
import sys
import unicodedata
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

OUT_DIR = Path(__file__).resolve().parents[1] / "data" / "equivalents" / "pavanar-neelambikai"

CC0 = "CC0 1.0 Universal (http://creativecommons.org/publicdomain/zero/1.0/)"
LICENCE_BASIS = ("licenseurl in the archive.org item metadata, set by a third-party uploader; it is "
                 "not a release by the publisher")

SOURCES = {
    "A": {
        "file": "pavanar_thooya_tamil_sorkal.json",
        "title": "தேவநேய பாவாணரின் தூய தமிழ் சொற்கள்",
        "attribution": "Pavanar's words, compiled by வள்ளுவர் வள்ளலார் வட்டம்",
        "date": None,
        "archive_id": "20200702_20200702_0523",
        "ark": "ark:/13960/t5z69f74s",
        "pdf": "தேவநேய பாவாணரின் தூய தமிழ் சொற்கள்.pdf",
        "sha256": "4f843cd12434ad0e6d3bdf12203c69fd94be20f1ffd96c0efa754266abcee1e6",
        "ocr_sha256": "a845a3006a1cf9702969e6a0442969e21fbaa136f0ad49802c48cf755a6532ff",
        "scope": "Loanwords of several source languages (Sanskrit, English and others) with Tamil "
                 "alternatives. No per-entry citation to Pavanar's own books.",
        "separator": "-",
    },
    "B": {
        "file": "neelambikai_vadasol_surukkam_1938.json",
        "title": "வடசொல் தமிழ் அகர வரிசைச் சுருக்கம்",
        "attribution": "திருவாட்டி தி. நீலாம்பிகையம்மையார் (T. Neelambikai Ammaiyar); published by "
                       "தமிழ்ப் பாதுகாப்புக் கழகம், 1938; electronic compilation by இரா. துரைப்பாண்டி "
                       "and இரா. சுகுணா தேவி",
        "date": "1938",
        "archive_id": "vvv_20200701_20200701_2034",
        "ark": "ark:/13960/t8tc0165r",
        "pdf": "வடசொல் தமிழ் அகர வரிசைச் சுருக்கம் VVV.pdf",
        "sha256": "f58e7a6e03d8acbdd52b3416aac7a8ef6e5fc313cbb1e4d1c1b0a508723fbe7e",
        "ocr_sha256": "b760e1d0aeffa6c9109915d9696564b6c62144c92b854030c420a9b08de4394d",
        "scope": "The author's own abridgement of her larger வடசொல் lexicon: words in everyday use "
                 "that she treats as வடசொல், with Tamil alternatives.",
        "separator": "=",
    },
}

# Glyph id → text, read from the embedded outlines by an AI agent (D-036). Signs drawn before their consonant
# (ெ ே ை) are moved after it in `to_unicode`.
GLYPHS_A = """
2923அ 2924ஆ 2925இ 2926ஈ 2927உ 2928ஊ 2929எ 2930ஏ 2931ஐ 2932ஒ 2933ஓ 2935க 2936ங 2937ச 2938ஜ 2939ஞ
2940ட 2941ண 2942த 2943ந 2944ன 2945ப 2946ம 2947ய 2948ர 2949ற 2950ல 2951ள 2952ழ 2953வ 2955ஷ 2956ஸ
2958க்ஷ 2959ா 2960ி 2961ீ 2966ெ 2967ே 2968ை 2972் 2973ௗ 2996கி 2997கீ 2998கு 2999கூ 3004சி 3005சீ
3006சு 3007சூ 3010டி 3012டு 3015ணு 3018தி 3019தீ 3020து 3021தூ 3022நு 3023நூ 3025னு 3026னூ 3028பி
3029பீ 3030பு 3031பூ 3032மி 3033மீ 3034மு 3035மூ 3036யி 3037யீ 3038யு 3039யூ 3040ரு 3041ரூ 3043றி
3045று 3047லி 3049லு 3050லூ 3052ளு 3053ளூ 3055ழி 3057ழு 3059வி 3060வீ 3061வு 3063ஜி 3064ஜீ 3069ஹி
3071க்ஷி 3073ஸ்ரீ
"""
GLYPHS_B = """
10' 11( 12) 15, 16- 17. 30; 32= 63\\ 294ஃ 295அ 296ஆ 297இ 298ஈ 299உ 300ஊ 301எ 302ஏ 303ஐ 304ஒ 305ஓ
306ஔ 307க 308ங 309ச 310ஜ 311ஞ 312ட 313ண 314த 315ந 316ன 317ப 318ம 319ய 320ர 321ற 322ல 323ள 324ழ
325வ 327ஷ 328ஸ 329ஹ 330ா 335ெ 336ே 337ை 341் 343ௗ 408க்ஷ 409கி 411சி 413டி 414ணி 415தி 416நி
417பி 418மி 419யி 420ரி 421லி 422வி 423ழி 424ளி 425றி 426னி 429ஷி 431ஹி 433கீ 435சீ 437டீ 438ணீ
439தீ 440நீ 441பீ 442மீ 443யீ 444ரீ 445லீ 446வீ 450னீ 453ஷீ 455ஹீ 457கு 459சு 461டு 462ணு 463து
464நு 465பு 466மு 467யு 468ரு 469லு 470வு 471ழு 472ளு 473று 474னு 481கூ 483சூ 485டூ 486ணூ 487தூ
488நூ 489பூ 490மூ 491யூ 492ரூ 493லூ 494வூ 497றூ 505ஸ்ரீ
"""


def glyph_table(spec: str) -> dict[int, str]:
    return {int(m[1]): m[2] for m in re.finditer(r"(?m)(?:^|\s)(\d+)(\D\S*)", spec)}


GLYPHS = {"NirmalaUI": glyph_table(GLYPHS_A), "HindMadurai-Regular": glyph_table(GLYPHS_B)}

# Read from the page images, 2026-12-30: leaf → (first headword, last headword) beginning on it.
# Not entries: A leaf 0 (cover); B leaf 0 (title page), 1 (the author's முகவுரை, dated 18-9-1938),
# 47 (back cover).
LEAF_MAP: dict[str, dict[int, tuple[str, str]]] = {
    "A": {
        1: ("அகதி", "அபாயம்"),
        2: ("அபிப்ராயம்", "அவயவம்"),
        3: ("அற்புதம்", "ஆடி (மாதம்)"),
        4: ("ஆட்சேபனை", "ஆலோசனை"),
        5: ("ஆவணி (மாதம்)", "இருதயம்"),
        6: ("இலட்சியம்", "உல்லாசம்"),
        7: ("உற்சாகம்", "கஷ்டம்"),
        8: ("காரணம்", "சகோதரன்"),
        9: ("சக்கரவர்த்தி", "சந்நிதி"),
        10: ("சந்நியாசி", "சர்வதேசம்"),
        11: ("சல்லாபம்", "சித்தரிரை (மாதம்)"),
        12: ("சித்தாந்தம்", "சுபம்"),
        13: ("சுபாவம்", "சேஷ்டை"),
        14: ("சைவ உணவு", "தந்திரம்"),
        15: ("தயவு", "திரிமூர்த்தி"),
        16: ("திருப்தி", "நடராசன்"),
        17: ("நட்சத்திரம்", "நித்திரை"),
        18: ("நியதி", "பக்ஷி"),
        19: ("பங்குனி (மாதம்)", "பரமாத்மா"),
        20: ("பரம்பரை", "பிரசன்னம்"),
        21: ("பிரசாதம்", "பூசுரர்"),
        22: ("பூமத்திய ரேகை", "மாத்திரை (மருந்து)"),
        23: ("மார்கழி (மாதம்)", "யதார்த்தம்"),
        24: ("யாகம்", "ராணி"),
        25: ("ராவ்சாஹிப்", "வம்சம்"),
        26: ("வயது", "விசாரி"),
        27: ("விசித்திரம்", "விஷேசம்"),
        28: ("வீதம்", "ஜாதி"),
        29: ("ஜாமம்", "ஷோக்கு"),
    },
    "B": {
        2: ("அகங்காரம்", "அங்குசம்"),
        3: ("அங்குசம்", "அத்தம்"),
        4: ("அத்தி", "அநேகம்"),
        5: ("அந்தகன்", "அபிடேகம்"),
        6: ("அபிநயம்", "அருணோதயம்"),
        7: ("அருணோதயம்", "அஸ்தமனம்"),
        8: ("அஸ்தம்", "ஆதாரம்"),
        9: ("ஆதி", "ஆரோகம்"),
        10: ("ஆரோக்கியம்", "இரகசியம்"),
        11: ("இரகசியம்", "இலஞ்சம்"),
        12: ("இலட்சணம்", "உதரம்"),
        13: ("உதாரகுணம்", "உபாயம்"),
        14: ("உபேட்சை", "ஏதம்"),
        15: ("ஏது", "கருத்தா"),
        16: ("கருத்தா", "கிரகித்தல்"),
        17: ("கிரந்தம்", "குன்மம்"),
        18: ("குஷ்டம்", "சங்கடம்"),
        19: ("சங்கதி", "சந்திரன்"),
        20: ("சந்திரன்", "சமுகம்"),
        21: ("சமுச்சயம்", "சர்வமானியம்"),
        22: ("சர்வேஸ்வரன்", "சாந்திரம்"),
        23: ("சாந்திரம்", "சித்திரவதை"),
        24: ("சிநேகம்", "சுகிர்தம்"),
        25: ("சுக்கிரவாரம்", "சேவகன்"),
        26: ("சேவகன்", "தசாவதாரம்"),
        27: ("தட்சிணாமூர்த்தம்", "தருணம்"),
        28: ("தருணம்", "திராசு"),
        29: ("திராட்சை", "தூதர்"),
        30: ("தூதர்", "நந்தனவனம்"),
        31: ("நபர் (அராபி)", "நிமித்தம்"),
        32: ("நிமித்தம்", "பங்கம்"),
        33: ("பங்கம்", "பரிசம்"),
        34: ("பரிசுத்தம்", "பாலப்பருவம்"),
        35: ("பால்யர்", "பிரதி தினம்"),
        36: ("பிரதி தினம்", "பிரவேசம்"),
        37: ("பிரளயம்", "புருடன்"),
        38: ("புருடார்த்தம்", "போஷணை"),
        39: ("பௌதிகசாஸ்திரம்", "மாதாந்தம்"),
        40: ("மாத்சரியம். மாற்சரியம்", "யதார்த்தம்"),
        41: ("யதேச்சை", "வச்சிரம்"),
        42: ("வண்ணம்", "வாக்கு"),
        43: ("வாக்கு", "விஞ்ஞாபனம்"),
        44: ("விஞ்ஞாபனம்", "விரோதம்"),
        45: ("விரோதம்", "ஸ்திரீ"),
        46: ("ஸ்திரீதனம்", "ஹிதம்"),
    },
}

# Typing defects in the source files: a space inside a word, or a stray mark. Only spaces and stray
# marks may change (checked in `repair`), never a letter; the printed form stays in the entry.
# Suspected misspellings (இவநன்மை, உணமை, சித்தரிரை …) are NOT corrected: they are served as printed.
SPACING = {
    "துய்த்த ல்": "துய்த்தல்", "எண் ணம்": "எண்ணம்", "ஆக் கம்": "ஆக்கம்", "விடி யல்": "விடியல்",
    "மட் டற்றது": "மட்டற்றது", "மேன் மை": "மேன்மை", "விளை யாட்டு": "விளையாட்டு",
    "மன் றல்": "மன்றல்", "இழுத் தல்": "இழுத்தல்", "உட னுறைதல்": "உடனுறைதல்",
    "இணக் கம்": "இணக்கம்", "வலுகட்டா யம்": "வலுகட்டாயம்", "எண்ண ம்": "எண்ணம்",
    "வண்ண ம்": "வண்ணம்", "மங்கை பங் கன்": "மங்கை பங்கன்", "கொள் ளையிடல்": "கொள்ளையிடல்",
    "மண மாகாப் பெண்": "மணமாகாப் பெண்", "வாள் )": "வாள்", "வீடுபேறு \\": "வீடுபேறு",
    "ஒன் றினின்று பிறிதொன்றின் கட் செல்லல்": "ஒன்றினின்று பிறிதொன்றின் கட் செல்லல்",
}

# Printed forms that are not possible Tamil spellings. We cannot say what was meant, so the entry is
# recorded and never served.
WITHHELD = {"ஓாவு": "misprint: a vowel letter followed by a vowel sign; the intended word is unknown"}

# Headword fields that print two forms of one word. A bracket otherwise holds a qualifier
# (மாதம், நோய், உருது …), which is kept in `qualifier` and never used as an origin label.
TWO_FORMS = {
    "மாத்சரியம். மாற்சரியம்": ["மாத்சரியம்", "மாற்சரியம்"],
    "வதநம் வதனம்": ["வதநம்", "வதனம்"],
    "ஆன்மா (ஆத்மா)": ["ஆன்மா", "ஆத்மா"],
}

PREFIX = "ெேை"
UNIT = re.compile(r"([ெேை])(க்ஷ|ஸ்ரீ|[க-ஹ])([ாௗ]?)")
JOIN = {("ெ", "ா"): "ொ", ("ே", "ா"): "ோ", ("ெ", "ௗ"): "ௌ"}


def to_unicode(visual: str) -> str:
    """Visual glyph order → Unicode order. Raises if a sign is left without its consonant."""
    def fix(m: re.Match) -> str:
        sign, cons, tail = m.groups()
        if not tail:
            return cons + sign
        if (sign, tail) not in JOIN:
            raise SystemExit(f"impossible vowel sign {sign}+{tail} in {visual!r}")
        return cons + JOIN[sign, tail]
    out = UNIT.sub(fix, visual)
    bad = re.search(r"(?:^|[\s,(=-])[\u0bbe-\u0bcd\u0bd7]|\u0bd7|[\u0bbe-\u0bcc][\u0bbe-\u0bcd]", out)
    if bad:
        raise SystemExit(f"unattached vowel sign in {visual!r} → {out!r}")
    return unicodedata.normalize("NFC", out)


def fetch(key: str, mirror: Path | None, ocr: bool = False) -> bytes:
    src = SOURCES[key]
    name = src["pdf"].removesuffix(".pdf") + "_djvu.xml" if ocr else src["pdf"]
    pinned = src["ocr_sha256" if ocr else "sha256"]
    if mirror:
        raw = (mirror / (f"{key}_djvu.xml" if ocr else f"{key}.pdf")).read_bytes()
    else:
        url = f"https://archive.org/download/{src['archive_id']}/{urllib.parse.quote(name)}"
        req = urllib.request.Request(url, headers={"User-Agent": "thamizh-mcp build script"})
        with urllib.request.urlopen(req, timeout=120) as r:
            raw = r.read()
    got = hashlib.sha256(raw).hexdigest()
    if got != pinned:
        raise SystemExit(f"{key}: upstream changed — {name} sha256 {got}, pinned {pinned}")
    return raw


def page_chars(pdf: bytes):
    """Yield (leaf, [(x, y, text)]) with every drawn glyph decoded."""
    from pdfminer.converter import PDFLayoutAnalyzer
    from pdfminer.pdffont import PDFCIDFont
    from pdfminer.pdfinterp import PDFPageInterpreter, PDFResourceManager
    from pdfminer.pdfpage import PDFPage

    class Glyphs(PDFLayoutAnalyzer):
        def __init__(self, rm):
            super().__init__(rm)
            self.chars: list = []
            self.unknown: set = set()

        def render_char(self, matrix, font, fontsize, scaling, rise, cid, ncs, gs):
            name = re.sub(r"^[A-Z]{6}\+", "", str(getattr(font, "basefont", font.fontname)))
            table = GLYPHS.get(name)
            if isinstance(font, PDFCIDFont) and table is not None:
                t = " " if cid == 3 else table.get(cid)
            elif isinstance(font, PDFCIDFont):
                t = " " if cid == 3 else None
            else:
                t = chr(cid)
            if t is None:
                self.unknown.add((name, cid))
            else:
                self.chars.append((matrix[4], matrix[5], t))
            return font.char_width(cid) * fontsize * scaling

        def receive_layout(self, ltpage):
            pass

    rm = PDFResourceManager()
    dev = Glyphs(rm)
    interp = PDFPageInterpreter(rm, dev)
    for leaf, page in enumerate(PDFPage.get_pages(io.BytesIO(pdf))):
        dev.chars, dev.unknown = [], set()
        interp.process_page(page)
        yield leaf, dev.chars, dev.unknown


def lines_of(chars, column_x: float | None) -> list[str]:
    """Text lines in reading order: left column top to bottom, then the right column."""
    rows: dict[tuple[int, float], list] = {}
    for i, (x, y, t) in enumerate(chars):
        col = 0 if column_x is None or x < column_x else 1
        rows.setdefault((col, -round(y, 1)), []).append((x, i, t))
    out = []
    for k in sorted(rows):
        # Drawing order IS reading order on these pages. Sorting by x would misplace the zero-width
        # signs, so only check that the order never runs backwards by more than a sign's width.
        run = rows[k]
        for (x0, _, _), (x1, _, t1) in zip(run, run[1:]):
            if x1 < x0 - 6:
                raise SystemExit(f"glyphs drawn out of order near {t1!r}: {''.join(r[2] for r in run)}")
        # B draws a zero-width joiner with the space glyph (க்ஷ kept apart): no advance, no space.
        s = "".join("" if t == " " and i + 1 < len(run) and run[i + 1][0] - x < 0.5 else t
                    for i, (x, _, t) in enumerate(run))
        s = re.sub(r"\s+", " ", s).strip()
        if s:
            out.append(to_unicode(s))
    return out


def entries_of(key: str, pages: dict[int, list[str]]) -> list[dict]:
    sep = SOURCES[key]["separator"]
    out: list[dict] = []
    for leaf in sorted(pages):
        for line in pages[leaf]:
            if sep in line:
                head, _, rest = line.partition(sep)
                out.append({"head": head.strip(), "rest": rest.strip(), "leaf": leaf})
            elif out:                      # a wrapped line continues the entry above it
                out[-1]["rest"] = f"{out[-1]['rest']} {line}".strip()
            else:
                raise SystemExit(f"{key} leaf {leaf}: text before the first entry: {line!r}")
    return [finish(key, e) for e in out]


def repair(printed: str) -> str:
    fixed = SPACING.get(printed, printed)
    if re.sub(r"[ )\\]", "", printed) != re.sub(r"[ )\\]", "", fixed):
        raise SystemExit(f"SPACING may not change letters: {printed!r} → {fixed!r}")
    return fixed


def finish(key: str, e: dict) -> dict:
    """{head, rest, leaf} → the stored entry. `printed` appears only where something was repaired."""
    head, rest = e["head"], e["rest"]
    printed = [p.strip(" .") for p in re.split("[,;]", rest) if p.strip(" .")]
    if not head or not printed:
        raise SystemExit(f"{key} leaf {e['leaf']}: incomplete entry {e}")
    entry: dict = {"head": repair(head), "equivalents": [repair(p) for p in printed], "leaf": e["leaf"]}
    if entry["head"] != head or entry["equivalents"] != printed:
        entry["printed"] = f"{head} {SOURCES[key]['separator']} {rest}"
    if head in TWO_FORMS:
        entry["keys"] = TWO_FORMS[head]
    elif m := re.fullmatch(r"(.+?) \((.+)\)", head):
        entry["keys"], entry["qualifier"] = [m[1]], m[2]
    bad = [p for p in printed if p in WITHHELD]
    if bad:
        entry["withheld"] = WITHHELD[bad[0]]
    elif re.search(r"[\u0b85-\u0b94][\u0bbe-\u0bcd]", head + "|" + "|".join(printed)):
        raise SystemExit(f"{key} leaf {e['leaf']}: impossible spelling, add to WITHHELD: {entry}")
    return entry


def decoded_pages(key: str, mirror: Path | None) -> tuple[dict[int, list[str]], int]:
    """The decoded lines of every leaf with entries, and the number of leaves in the file."""
    body = LEAF_MAP[key]
    pages: dict[int, list[str]] = {}
    n = 0
    for leaf, chars, unknown in page_chars(fetch(key, mirror)):
        n += 1
        if leaf in body:
            if unknown:
                raise SystemExit(f"{key} leaf {leaf}: glyphs not in the table: {sorted(unknown)}")
            pages[leaf] = lines_of(chars, 215.0 if key == "B" else None)
    return pages, n


def _loose(key: str, s: str) -> str:
    """Ignore spacing, full stops and dash styles. In B also ignore the symbols the OCR often reads for
    its "=" separator, and two characters that look like the right one."""
    s = unicodedata.normalize("NFC", re.sub(r"[\s\u200c\u200d.]", "", s))
    if key == "A":
        return re.sub("[—–]", "-", s)
    return re.sub(r"[=\-—–௪₹௫ஈ*]", "=", s.replace("ெள", "ௌ").replace("௮", "அ"))


def ocr_differences(mirror: Path | None) -> str:
    """TSV of each decoded line that archive.org's OCR of the same leaf does not contain."""
    rows = ["artifact\tleaf\tdecoded line\tnearest OCR line"]
    for key in SOURCES:
        pages, _ = decoded_pages(key, mirror)
        ocr = ET.fromstring(fetch(key, mirror, ocr=True)).findall(".//OBJECT")
        before = len(rows)
        for leaf, lines in sorted(pages.items()):
            seen = [" ".join(w.text or "" for w in ln.iter("WORD")) for ln in ocr[leaf].iter("LINE")]
            whole = "".join(_loose(key, s) for s in seen)
            for line in lines:
                if _loose(key, line) not in whole:
                    near = max(seen, default="", key=lambda s: difflib.SequenceMatcher(
                        None, _loose(key, line), _loose(key, s), autojunk=False).ratio())
                    rows.append(f"{key}\t{leaf}\t{line}\t{' '.join(near.split())}")
        total = sum(map(len, pages.values()))
        print(f"{key}: {total} lines, {len(rows) - before} differ from the OCR")
    return "\n".join(rows) + "\n"


def build(key: str, mirror: Path | None) -> dict:
    src = SOURCES[key]
    body = LEAF_MAP[key]
    pages, n = decoded_pages(key, mirror)
    entries = entries_of(key, pages)
    for leaf, (first, last) in body.items():
        heads = [e["head"] for e in entries if e["leaf"] == leaf]
        if (heads[0], heads[-1]) != (first, last):
            raise SystemExit(f"{key} leaf {leaf}: leaf map says {first} … {last}, page decodes to "
                             f"{heads[0]} … {heads[-1]}")
    return {
        "source_id": "pavanar_neelambikai",
        "artifact": key,
        "title": src["title"],
        "attribution": src["attribution"],
        "date": src["date"],
        "scope": src["scope"],
        "licence": CC0,
        "licence_basis": LICENCE_BASIS,
        "archive_org": f"https://archive.org/details/{src['archive_id']}",
        "ark": src["ark"],
        "pinned_file": {"name": src["pdf"], "sha256": src["sha256"], "leaves": n},
        "extraction": "Decoded from the glyphs each PDF page draws, with a table an AI agent read from the "
                      "embedded outlines. Not OCR. See scripts/build_pavanar_neelambikai.py.",
        "leaf_note": "leaf = archive.org leafNum, from 0; PDF page = leaf + 1. No printed page numbers.",
        "leaf_map": {str(k): list(v) for k, v in body.items()},
        "entry_count": len(entries),
        "entries": entries,
    }


def dump(art: dict) -> str:
    """One entry per line, so a change to one entry is a one-line diff."""
    head = {k: v for k, v in art.items() if k != "entries"}
    rows = ",\n".join("  " + json.dumps(e, ensure_ascii=False) for e in art["entries"])
    return json.dumps(head, ensure_ascii=False, indent=1)[:-2] + ',\n "entries": [\n' + rows + "\n ]\n}\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mirror", type=Path)
    ap.add_argument("--verify", action="store_true")
    ap.add_argument("--compare-ocr", action="store_true",
                    help="write ocr-differences.tsv, or compare with it when --verify is given")
    a = ap.parse_args()
    if a.compare_ocr:
        out, text = OUT_DIR / "ocr-differences.tsv", ocr_differences(a.mirror)
        if not a.verify:
            out.write_text(text, "utf-8")
        same = out.exists() and out.read_text("utf-8") == text
        print(("ok: " if same else "DRIFT: ") + out.name)
        return 0 if same else 1
    status = 0
    for key, src in SOURCES.items():
        blob = dump(build(key, a.mirror))
        out = OUT_DIR / src["file"]
        if a.verify:
            same = out.exists() and out.read_text("utf-8") == blob
            print(("ok: " if same else "DRIFT: ") + out.name)
            status |= 0 if same else 1
        else:
            OUT_DIR.mkdir(parents=True, exist_ok=True)
            out.write_text(blob, "utf-8")
            print(f"wrote {out.name}: {json.loads(blob)['entry_count']} entries")
    return status


if __name__ == "__main__":
    sys.exit(main())
