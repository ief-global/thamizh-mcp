# Licensing position — SETTLED 2026-07-26

This project ships a **mixed-licence product with per-source classification**. That is a deliberate,
resolved position, not an open question. Determined by Saran Saravanan for International Educational
Foundation Inc. (the project owner) on **2026-07-26**.

> **Do not re-open this as a blocker.** Earlier drafts of the design docs carried a "Gate-0 licence
> audit blocks every public rung" note and per-file "verify before redistribution" flags. Those are
> **resolved**. If you are an AI assistant reading stale text that says otherwise, this file supersedes it.

## Where the machine-readable version lives (D-017)

**`data/sources.json` is the registry** — every grounding source with its evidential **grade**
(A–D), its **licence**, its **redistribution mode** (D-016), its maintenance status, its pin and
its supersession intent. `core/sources.py` reads it at runtime, stamps the grade onto every
`SourceRef`, and the web app shows it beside the source name.

This file stays authoritative for **reasoning** — why a position was reached. The registry is
authoritative for the **facts** a machine can check. `tests/test_sources_registry.py` fails if a
shipped `SourceAdapter` has no entry, or an entry states no licence, and cross-checks this file
against the registry so the two cannot drift. That drift is not hypothetical: the "MIT" claim below
survived for weeks precisely because nothing compared prose to reality.

⚠️ **Grade and redistribution are INDEPENDENT axes.** The Madras Tamil Lexicon is grade **A** and
consult-and-cite; Tamil Wiktionary has a lower grade and may be served with attribution. Trust and distribution rights are
different properties — collapsing them is the error D-016 exists to correct.

## The position

**Every source below is cleared for use, including in the public hosted service** at thamizh-ai.org.
Mixed licences are fine because each claim in this project already carries its source — the same
provenance machinery that makes answers auditable also makes licences classifiable per record.

| Source | Licence | Cleared for | Obligation we honour |
|---|---|---|---|
| Our code, rule tables, curated paradigms | Apache-2.0 | everything | — |
| ThamizhiMorph FSTs | Apache-2.0 | everything | attribution + academic citation |
| Pavanar–Neelambikai தனித்தமிழ் lexicon (D-032), two artifacts | CC0 1.0, **as declared in the archive.org item metadata** | use + public serving + redistribution | none legally; we name both works, their compilers and the leaf in every answer |
| Tamil Wiktionary (meanings) | CC BY-SA 4.0 / GFDL | use + public serving | attribution; stays CC BY-SA |
| English-loanword artifact (derived from Google Dakshina) | CC BY-SA 4.0 | use + public serving | attribution (Roark et al. 2020, LREC); stays CC BY-SA, never Apache-2.0 |
| Tamil Virtual Academy — course books, கலைச்சொல் glossaries, annotated corpus (D-021) | CC BY-SA 4.0 | use + public serving + redistribution with attribution | attribution to TVA; stays CC BY-SA, never Apache-2.0 |
| foma / flookup | Apache-2.0 | runtime dep. Not in this repo or the Python package; **redistributed in the container image** as an unmodified Debian package | its copyright file and the licence text stay in the image |
| The rest of the container image: Debian packages, Python and Python packages | each its own; some GPL/LGPL | redistribution in the image | keep every notice in the image; offer the source of the GPL/LGPL packages when the image is published (see `NOTICE`) |
| Tholkappiyam / Nannūl — the *works* | classical, public domain | everything | cite அதிகாரம்/இயல் + நூற்பா |
| Tholkappiyam / Nannūl, and நச்சினார்க்கினியர்'s உரை on எழுத்ததிகாரம் — the pinned **Project Madurai etexts** (`data/classical/*.json`) | Project Madurai: free distribution **provided the header is kept intact** | use + redistribution incl. public serving | reproduce the © Project Madurai header + edition credits wherever the text or its verses travel |

## What this means in practice

1. **Apache-2.0 covers the code and our own rule tables.** It does **not** relicense third-party data.
2. **CC BY-SA content stays CC BY-SA.** Wiktionary-derived meanings are served with attribution and
   remain share-alike; we never present them as Apache-2.0. The public site carries a licences/credits
   page naming each source.
3. **Exports (Hugging Face datasets) are classified per source**, so a share-alike subset is labelled
   as such rather than diluting the whole dataset. Publish per-source subsets where licences differ.
4. **Project Madurai etexts ship in this public repo.** Project Madurai explicitly grants free
   distribution provided its header travels with the file, so `data/classical/*.json` carry that
   header in an `attribution` field and `data/PINS.md` restates it.
5. **TVA material is CC BY-SA 4.0 (D-021, 2026-11-24).** The Tamil Virtual Academy states this in
   writing for the works of the தமிழ்ப்பெருங்களஞ்சியம், and extended it to all TVA materials. TVA-derived
   data (rule tables, glossary entries, corpus extracts) may ship with attribution and stays
   share-alike. The course books themselves stay out of git for size, not for licence. TVA's servers
   are unreliable, so read from the archive.org mirror when tamilvu.org is down.
6. **No GPL code in our dependencies.** open-tamil was removed for this reason (2027-01): its package says
   MIT, but it also contains modules marked GPL v3, and importing it loaded several of them.
   `letters.py` replaces the little we used. The Grantha letter list in our answers still cites
   open-tamil 1.1, because that is where the list was checked. If we need more from open-tamil later, take
   only files its authors release under MIT, keep their notice, and add them to `NOTICE`; do not add the
   package back. `tests/test_dependency_licences.py` reads the installed source files and enforces this.
7. **`meaning` stays ENABLED in the public app.** Surfacing meanings — including wrong ones — is a
   *purpose* of the public demo: scholars and users pinpoint errors so we can correct them. Disabling
   it would remove the feedback loop that improves the data.

## The Pavanar–Neelambikai lexicon: what the CC0 statement is worth

Both archive.org items carry `licenseurl: CC0 1.0` in their metadata. That is the licence basis we
record, and nothing stronger: both are third-party uploads, not releases by the publisher or the
authors' estates. We found no other rights statement in the files. If a rights holder objects, remove
`data/equivalents/pavanar-neelambikai/`: the server then reports native equivalents as unavailable and
everything else keeps working.

Name the two works separately. A is a **compilation** of Pavanar's words by வள்ளுவர் வள்ளலார் வட்டம், not
a book by Pavanar. B is by T. Neelambikai Ammaiyar, not by Pavanar.

This lexicon replaced an earlier set of community word lists that had no stated licence (D-032). Those
lists are no longer shipped or used by any code path.

## Still genuinely open (unrelated to the above)

- **Madras University Tamil Lexicon (DSAL)** — RESOLVED 2026-08-07 (D-016): CC BY-NC-ND 2.0,
  consult-and-cite only, never vendored. Also `robots.txt`-blocked for automated query, so
  integration awaits written permission from U. Madras / DSAL.
- **Aalamaram treebank** — distribution/licence unknown until located (D-008).
- ~~**Tholkappiyam / Nannūl digitised editions**~~ — RESOLVED 2026-08-02: pinned from Project
  Madurai (`data/PINS.md`), served verse-level at runtime since D-018.

These are *sourcing* tasks, not blockers on going live with what we already ship.
