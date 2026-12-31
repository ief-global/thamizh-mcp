# Anchor version pins (blueprint §4 — reproducibility is part of authenticity)

> **Licence and grade now live in [`data/sources.json`](sources.json)** — the D-017 source registry,
> read at runtime by `core/sources.py` and enforced by `tests/test_sources_registry.py`. The pins
> below remain authoritative for *which bytes* we ship; the registry is authoritative for what each
> source is worth and what we may do with it. Do not restate a licence in both places — update the
> registry and point here.

| Anchor | Pin | Retrieved | Licence |
|---|---|---|---|
| ThamizhiMorph FSTs (`data/fst/*.fst`) | github.com/sarves/thamizhi-morph @ `adbacceda5e8aa902e4b6ed58a3edf5f78cd46fb` | 2026-07-02 | Apache-2.0 |
| foma / flookup | 0.10.0 (Ubuntu jammy debs in `data/vendor/`) | 2026-07-02 | Apache-2.0 |

Citation: Sarveswaran, K., Dias, G., Butt, M. "ThamizhiMorph: A morphological parser for the Tamil
language", Machine Translation (Springer) 2021. DOI 10.1007/s10590-021-09261-5.

Sandbox note (no root): extract debs to ~/local and export
`PATH=$HOME/local/usr/bin:$PATH LD_LIBRARY_PATH=$HOME/local/usr/lib/x86_64-linux-gnu`.

Smoke test (2026-07-02): மரம்→`மரம்+noun+nom`; மரத்தில்→`மரம்+noun+infInc+loc|soc` (both analyses kept).

## Pavanar–Neelambikai தனித்தமிழ் lexicon (D-032) — pinned 2026-12-30

One logical source, two artifacts, always cited separately. Built by
`scripts/build_pavanar_neelambikai.py`; `--verify` downloads both PDFs, checks the hashes and compares
the result with the committed files.

| | A | B |
|---|---|---|
| Work | தேவநேய பாவாணரின் தூய தமிழ் சொற்கள் (compilation) | வடசொல் தமிழ் அகர வரிசைச் சுருக்கம் (T. Neelambikai Ammaiyar, 1938) |
| archive.org id | `20200702_20200702_0523` | `vvv_20200701_20200701_2034` |
| ARK | `ark:/13960/t5z69f74s` | `ark:/13960/t8tc0165r` |
| PDF sha256 (the pin) | `4f843cd12434ad0e6d3bdf12203c69fd94be20f1ffd96c0efa754266abcee1e6` | `f58e7a6e03d8acbdd52b3416aac7a8ef6e5fc313cbb1e4d1c1b0a508723fbe7e` |
| `_djvu.xml` sha256 (finding aid only) | `a845a3006a1cf9702969e6a0442969e21fbaa136f0ad49802c48cf755a6532ff` | `b760e1d0aeffa6c9109915d9696564b6c62144c92b854030c420a9b08de4394d` |
| `_page_numbers.json` sha256 | `0707d233b7d27085414d98e06d1aaeb01614262cf86a3e2569a5e2b1df47549e` | `ccec9fa7c5ff9b3be94bb11727b86340532d378831bc6de5821b2f8f12b91d61` |
| Leaves; leaves with entries | 30; 1–29 | 48; 2–46 |
| Entries in the derived file | 514 | 2729 |
| Licence | CC0 1.0 per item metadata | CC0 1.0 per item metadata |

**Leaves.** A leaf is archive.org's leafNum, counted from 0; the PDF page is leaf + 1. Neither file
prints page numbers, and the automated page numbers have confidence 0, so the leaf map is ours: the
first and last headword of every leaf, read from the page images and checked at every build.

**Extraction. Not OCR.** Both PDFs are typeset files, not scans: the text is drawn with embedded fonts
whose character codes are wrong. The builder reads which glyph the page draws and translates it with a
table made by looking at each glyph's outline.

**Checks.** The page readers were AI agents, not people: Claude Code (developer) and the DSH critic. No
human has read these pages (D-036). Claude Code read every glyph in both tables from its outline. The decoded text was compared line by line with
the archive's OCR: 474 of 514 lines agree in A and 2881 of 2999 in B. The 158 lines that disagree are listed
in `data/equivalents/pavanar-neelambikai/ocr-differences.tsv`, which `--compare-ocr` rebuilds from the
pinned files. Claude Code read each one on the page image on 2026-12-30, and all 24 repaired or withheld
entries on 2026-12-31; the decoded text matched the page every time. The critic read 8 of the 74 leaves
with entries and found no mismatch. The script reproduces the list; the reading was done once and is not
recorded line by line. Other lines where decoder and OCR agree were not each read again on the image.

**Known misprints in the works.** Served as printed: `இவநன்மை` and `உணமை` (B, leaf 40), `சித்தரிரை` (A,
leaf 11). Withheld: `ஓாவு`, given for ஆலோசனை (B, leaf 10), which is not a possible Tamil spelling.

| English-loanword artifact (`data/loanwords/english_loans.json`) | Derived from **Google Dakshina v1.0** (2020-05-27) + `dwyl/english-words`; built 2026-08-08 by `scripts/build_english_loans.py` (source checksums inside the artifact's `_meta`) | 2026-08-08 | **CC BY-SA 4.0** — inherited from Dakshina, **NOT Apache-2.0**, never relicensed. Attribution travels with every claim. Wordlist is Unlicense. Rebuild/verify: `--verify`. |

## Classical grammar texts (D-011) — pinned 2026-08-02

### ⚠️ Running heads absorbed into Nannūl verses — 2 ruled, 15 awaiting ruling

Project Madurai's Nannūl text sometimes carries the NEXT section's subject word at the end of the
preceding நூற்பா. This matters now that the runtime QUOTES verses to users (D-018).

**Ruled 2026-08-08 (Saran):** நூற்பா **133** (trailing `பகுதி`) and **140** (trailing `இடைநிலை`) are
running heads and are trimmed by `scripts/build_classical.py`. நூற்பா **142** is GENUINE — its
trailing `இடைநிலை` is the verse's own predicate (`…தரும் தொழில் இடைநிலை`) — and must never be trimmed.

**No heuristic can separate these**, which is why the trim list is curated per verse: the
discriminator is whether the verse's sentence completes without the term, a reading judgement.

The remaining candidates are **NOT trimmed** pending ruling — quoting one extra word is a smaller
error than silently deleting scripture. The verdict column is *our reading, offered as a proposal*,
not an authority:

| நூற்பா | trailing term | our reading | verse tail |
|---|---|---|---|
| 1 | `பாயிரம்` | **GENUINE?** | …ை நூன்முகம் புறவுரை தந்துரை புனைந்துரை பாயிரம் |
| 3 | `பாயிரம்` | **GENUINE?** | …்றாம் ஐந்தும் எல்லாநூற்கும் இவை பொதுப் பாயிரம் |
| 61 | `பெயர்` | **TRIM?** | …ு விரி ஒன்று ஒழி முந்நூற்று எழுபான் என்ப பெயர் |
| 139 | `விகுதி` | **GENUINE?** | …விளம்பிய பகுதி வேறு ஆதலும் விதியே விகுதி |
| 143 | `இடைநிலை` | **GENUINE** | … இடத்தின் ஐம்பால் நிகழ்பொழுது அறை வினை இடைநிலை |
| 145 | `வடமொழியாக்கம்` | **TRIM?** | …திர்மறை மும்மையும் ஏற்கும் ஈங்கே வடமொழியாக்கம் |
| 151 | `புணர்ப்பே` | **GENUINE** | …ரு மொழிகள் இயல்பொடு விகாரத்து இயைவது புணர்ப்பே |
| 181 | `அல்வழி` | **GENUINE?** | …வன்தொடர் அல்லன முன்மிகா அல்வழி |
| 182 | `வேற்றுமை` | **TRIM?** | …ின் மிகாநெடில் உயிர்த்தொடர் முன்மிகா வேற்றுமை |
| 203 | `வேற்றுமை` | **GENUINE?** | …ம் அட்டு உறின் ஐ கெட்டு அந்நீள்வுமாம் வேற்றுமை |
| 242 | `சாரியை` | **TRIM?** | …்கும் மன் அப்பெயர் வேற்றுமைப் புணர்ப்பே சாரியை |
| 274 | `சொல்` | **GENUINE?** | …னும் ஈர் எழுத்தானும் இயைவன வடசொல் பெயர்ச் சொல் |
| 290 | `வேற்றுமை` | **TRIM?** | … பிறிதைத் தொல்முறை உரைப்பன ஆகு பெயரே வேற்றுமை |
| 291 | `வேற்றுமை` | **GENUINE** | … ஈறாய்ப் பொருள் வேற்றுமை செய்வன எட்டே வேற்றுமை |
| 322 | `வினை` | **GENUINE** | …ி ஒன்றற்கு உரியவும் பொதுவும் ஆகும் முற்று வினை |

To rule one: add it to `NANNUL_RUNNING_HEADS` in `scripts/build_classical.py`, re-run the build, and
re-sync any verbatim quote in `data/grammar/concept_map.json` (the citation guard will fail until you
do, which is intended).


Built by `scripts/build_classical.py` into `data/classical/{tholkappiyam,nannul,tholkappiyam_eluthu_urai}.json`. Re-run with
`--verify` to detect upstream drift; the `source_sha256` below is over the raw fetched bytes.

| Anchor | Pin | Retrieved | Licence |
|---|---|---|---|
| Tholkappiyam — all three அதிகாரம் (Project Madurai's own etext, D-024) | projectmadurai.org/pm_etexts/utf8/pmuni0100.html · sha256 `cb039426f90d…` | 2026-11-24 | Project Madurai — free distribution with header intact |
| Nannūl — primary (rev. 2021-08-31) | projectmadurai.org/pm_etexts/utf8/pmuni0147.html · sha256 `bfc865ddc2e4…` | 2026-08-02 | ″ |
| Nannūl — supplement (rev. 2002-05-15), gap-fill only | projectmadurai.org/pm_etexts/utf8/pmuni0152.html · sha256 `fde8734d0b8b…` | 2026-08-02 | ″ |
| Tholkappiyam எழுத்ததிகாரம் — நச்சினார்க்கினியர் உரை, part 1 (D-024) | projectmadurai.org/pm_etexts/utf8/pmuni0516_01.html · sha256 `1b58e190f6a3…` | 2026-11-24 | ″ (header © 1998-2015, reproduced in the artifact) |
| ″ part 2 | projectmadurai.org/pm_etexts/utf8/pmuni0516_02.html · sha256 `00e249e8f3a3…` | 2026-11-24 | ″ |

Attribution (required, travels with the text). Each artifact reproduces the header of ITS OWN
source file verbatim in its `attribution` field: the three files carry different dates. The Nannūl
header:

> © Project Madurai 1999-2001. Project Madurai is an open, voluntary, worldwide initiative devoted
> to preparation of electronic texts of tamil literary works and to distribute them free on the
> Internet. Details at http://www.projectmadurai.org — You are welcome to freely distribute this
> file, provided this header page is kept intact.

Edition credits: Tholkappiyam — etext Dr. K. Kalyanasundaram, proof-reading N. D. Logasundaram.
Commentary — the South India Saiva Siddhanta Works Publishing Society (கழகம்) edition with footnotes
by புலவர் ஞா. தேவநேயப் பாவாணர்; scan from the Digital Library of India; Project Madurai Distributed
Proof-reading volunteers; HTML by Dr. K. Kalyanasundaram.
Nannūl — etext Dr. Thomas Malten (Univ. of Köln), conforming to the edition of Mani
Thirunavukkarasu Mudaliar (Vavilla Ramasamy Sastrulu & Sons, Madras, 1926); proof-reading
N. D. Logasundaram.

**Coverage.** Tholkappiyam **1602** நூற்பா across 3 அதிகாரம் / 27 இயல் (எழுத்து 483 · சொல் 463 ·
பொருள் 656), every இயல் gap-free. **Re-pinned 2026-11-24 (D-024)** from Project Madurai's own etext.
The tamilnation.org mirror pinned 2026-08-02 was lossy, and against this etext it had: ஃ lost both
as U+FFFD (repaired then) and as a literal `?` (21 verses, never repaired); the vowel sign ொ dropped
(85 verses); ~130 verses missing other characters; four verses glued into a neighbour; and மரபியல்
filed under செய்யுளியல், with the real செய்யுளியல் absent. **Every character of the old pin is present
in the new one.** The mirror also returned HTTP 503 on the day it was retired.

**Commentary.** `tholkappiyam_eluthu_urai.json`: நச்சினார்க்கினியர் on எழுத்ததிகாரம், 480 units, 373+
with worked examples. Its numbers are CONTINUOUS and two இயல் are divided differently, so units are
aligned to our verses **by text**, never by number: 479 of our 483 aligned (median similarity 0.98),
பிறப்பியல் 21 printed merged with 20, and three verses (its 132, 219, 391) absent from the etext. Its
unit 441 has no counterpart in our text. Runtime: `classical.tholkappiyam_urai(அதிகாரம், இயல், n)`.

**சொல்லதிகாரம் commentaries (D-027, D-028).** Built by `scripts/build_sol_urai.py` (not `build_classical.py`)
into `data/classical/tholkappiyam_sol_urai_{nacchinarkkiniyar,ilampuranar,senavaraiyar}.json`. All are
Tamil Digital Library items in TVA's archive.org collection, **CC BY-SA 4.0** under D-021. The text is
archive.org's **OCR, not proof-read**: each unit names its scan leaf and printed page, and a passage
is citable by a rule only once it has been read against the page image and listed in
`data/classical/verified_quotations.json`. A mirror of every pinned file, scans included, is kept in the
design repo at `sources/classical/sol-urai/` (PDFs gitignored for size); build from it with
`--mirror`. archive.org's own MD5s matched every file on download.

| Commentary | File | sha256 | Retrieved |
|---|---|---|---|
| நச்சினார்க்கினியர் — சரசுவதி மகால் நூலகம், தஞ்சாவூர், 1999 · archive.org `dli.jZY9lup2kZl6TuXGlZQdjZM3kZpy.TVA_BOK_0008472` | `_djvu.xml` (OCR, read by the build) | `a9e7819f5b9e…` | 2026-11-25 |
| ″ | `_page_numbers.json` (leaf → printed page) | `a6be52bceec7…` | 2026-11-25 |
| ″ | `.pdf` (scan, 766 leaves, 267,617,873 bytes; for checking quotations) | `8e71d5a3f7b9…` | 2026-11-25 |
| இளம்பூரணர் — தமிழ்ப் பல்கலைக்கழகம், தஞ்சாவூர், 1988 · archive.org `dli.jZY9lup2kZl6TuXGlZQdjZMdlupy` | `_djvu.xml` | `92f1d32b660a…` | 2026-11-25 |
| ″ | `_page_numbers.json` | `ae3c88f34e05…` | 2026-11-25 |
| ″ | `.pdf` (scan, 526 leaves, 211,340,206 bytes) | `3a731b6b3f44…` | 2026-11-25 |
| சேனாவரையர் vol. 1 (கிளவியாக்கம் … பெயரியல்) — தொல்காப்பிய உரைத்தொகை 6, தமிழ்மண் பதிப்பகம், 2018 (சி. கணேசையர்'s 1938 edition reprinted) · archive.org `tdl.49552-6-1` | `_djvu.xml` | `6475353d5b1b…` | 2026-11-25 |
| ″ | `_page_numbers.json` | `1fea04f99697…` | 2026-11-25 |
| ″ | `.pdf` (typeset, not a scan; 385 pages, 10,184,202 bytes) | `aedd5ceb6020…` | 2026-11-25 |
| சேனாவரையர் vol. 2 (வினையியல் … எச்சவியல்) — தொல்காப்பிய உரைத்தொகை 7 · archive.org `tdl.49554-7-2` | `_djvu.xml` | `1b3d3fcdd6ff…` | 2026-11-25 |
| ″ | `_page_numbers.json` | `87daf0514313…` | 2026-11-25 |
| ″ | `.pdf` (typeset; 409 pages, 10,071,951 bytes) | `2f98b6632fb7…` | 2026-11-25 |

Full hashes are in `scripts/build_sol_urai.py` (`SOURCES`), which refuses to build from changed bytes.
**Coverage:** நச்சினார்க்கினியர் 463/463 of our சொல்லதிகாரம் verses aligned; இளம்பூரணர் 462/463
(உரியியல் 68 not found by text); சேனாவரையர் 461/463 (விளிமரபு 13, உரியியல் 27). Alignment is by consonant skeleton, monotonic, median similarity
above 0.9. Where an edition prints two of our verses as one, the first carries
`urai_in_next_unit`. Each book's back matter is cut at its colophon ("சொல்லதிகாரம் முற்றும்" /
"சொல்லதிகாரம் உண்மைப் பொருளும் உதாரணமும் முடிந்தன" / "எச்சவியல் முற்றிற்று"). The சேனாவரையர்
edition prints சி. கணேசையர்'s notes after each இயல், so a unit also stops at "… முற்றிற்று" and at his
note headings; the notes and his running heads are not in any unit. Its PDF is the publisher's typeset
file, so its OCR is cleaner than the other two, and pages are read by rendering, not image extraction.

**Nannūl commentaries, cited pages (D-029, D-030).** Built by `scripts/build_nannul_uraivalam.py` into
`data/classical/nannul_uraivalam_padaviyal.json`: archive.org's OCR of ONLY the leaves a verified
quotation cites (114, 117, 125, 144, 145, 150, 228), from நன்னூல் உரைவளம் தொகுதி 5 (பதவியல்), ed. இரா. கண்ணன்,
உலகத் தமிழாராய்ச்சி நிறுவனம், 2010, archive.org `tdl.6041-5` (TVA collection, CC BY-SA 4.0 under D-021).
Mirror: design repo `sources/classical/nannul-urai/`. archive.org's MD5s matched on download.

| File | sha256 | Retrieved |
|---|---|---|
| `_djvu.xml` (OCR, read by the build) | `3fbda381be96…` | 2026-11-25 |
| `_page_numbers.json` (leaf = printed page in this volume) | `53a82da4cd8b…` | 2026-11-25 |
| `.pdf` (scan, 152,227,490 bytes; for checking quotations) | `299da0ea203d…` | 2026-11-25 |

**தேவநேயப் பாவாணர் (D-031).** Built by `scripts/build_pavanar.py`. Saran ruled that his statements
break ties where the classical sources are silent or disagree. All from the TVA collection on
archive.org (CC BY-SA 4.0 under D-021); mirror: design repo `sources/classical/pavanar/`. Only
களஞ்சியம் 25 has cited pages so far (leaves 49, 54, 83, 84 → `pavanar_iyatramil_ilakkanam.json`);
the other two are pinned by checksum for later use.

| Book | archive.org | `_djvu.xml` sha256 | `_page_numbers.json` sha256 | scan sha256 |
|---|---|---|---|---|
| களஞ்சியம் 25, இயற்றமிழ் இலக்கணம் | `tdl.48547-25` | `75451b84f4d9…` | `e9bd60aea79d…` | `210d80888e06…` (3,167,501 B, typeset) |
| களஞ்சியம் 19, வேர்ச்சொற் கட்டுரைகள் 3 | `tdl.48510-19-3` | `742d102db8f9…` | `11e4170be590…` | `f9788f679849…` (3,982,121 B) |
| எழுத்ததிகாரம், நச்சினார்க்கினியர் உரை, his footnotes (கழகம் 1972) | `dli.jZY9lup2kZl6TuXGlZQdjZMdl0Uy` | `161eb84f2a1a…` | `5db55fa17a3b…` | `0ffd2fa2e02a…` (395,251,979 B) |

archive.org's MD5s matched on download. The 1972 book's footnotes are mostly glosses; none falls on a
verse our rules cite, so none is excerpted yet.

⚠️ **Nannūl upstream was REVISED after we pinned it** (primary sha256 `bfc865ddc2e4…` → `b970b4ee13b4…`,
seen 2026-11-24). The parser reads the new page into a different text for all but 14 verses, so the
builder now REFUSES to overwrite `nannul.json` and keeps the verified pin. Adopting the revision is
open work: diff it verse by verse, as was done for Tholkappiyam, before switching.

**Nannūl is complete — all 462.** நூற்பா 73 and 176 are absent from the primary etext (72→74,
175→177) and are filled from Project Madurai's older Nannūl page, marked per-verse in
`supplemented`. The primary is deliberately NOT switched: pmuni0147 is the 2021 revision with
modern word-split orthography, pmuni0152 is 2002 with the older joined orthography, so those two
verses differ in style from the rest by design rather than by accident.

**Page furniture.** The Nannūl source's markup leaks into verse text in three ways, all stripped by
the build and guarded by `tests/test_citations.py`: the table of contents mimics verse openers
(`1.0 …`), section headings repeat mid-body with verse ranges (`2. எழுத்ததிகாரம் 56 - 257`) and
would otherwise OVERWRITE the real நூற்பா 2 and 3, and the colophon + webpage footer are glued onto
நூற்பா 462. The colophon (`நன்னூல் முற்றிற்று`) is kept as artifact metadata — not as a verse,
since Nannūl has exactly 462.

**Upstream repair.** The three Tholkappiyam pages declare `charset=windows-1252` while serving UTF-8;
the mis-transcode baked U+FFFD into the text. `build_classical.py` repairs it mechanically — every
Tamil-context U+FFFD is **ஃ** (the only character that transcode lost: அஃறிணை, னஃகான், அஃது,
ஒன்பஃது) and the header one is ©. 25 ஃ and 3 © restored; counts recorded in the artifact. No other
substitution is made. Nannūl needed no repair.

⚠️ **Numbering.** Tholkappiyam நூற்பா RESTART per இயல் — always cite அதிகாரம் › இயல் › நூற்பா.
Nannūl is continuous 1–462, so a bare number suffices. **Secondary sources renumber:** the TVA
course books give the இர்/ஈர் verse as 336 and the தெரிநிலை-வினை verse as 319, where this edition
has **337** and **320**. `tests/test_citations.py` enforces that every cited verse resolves here.
