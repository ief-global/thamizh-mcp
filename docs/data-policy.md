# Alpha API: data policy and attribution

## What the server keeps

It does not store or log the words you send, the answers, or your token.

- There is no database: no word cache and no transaction log. The API refuses to start with an engine
  that has one.
- The log has one line per request: route, status, duration and `request_id`. A path that does not exist
  is logged as `unmatched`, not as typed. When something crashes, the details are not logged.
- The server's token file holds a label and a SHA-256 digest for each invite, not the token.
- Rate limits are counted in memory and are lost on restart.

## What leaves the server

Nothing by default. If you send `allow_enrichment: true`, the word goes to Tamil Wiktionary and English
Wiktionary, which have their own logs and policies.

## What this policy does not cover

It describes this software. The person who runs the server also controls the reverse proxy, the network
and backups; the [runbook](runbook-alpha.md) tells them how to keep words out of those.

## Crediting the sources

Every answer lists its sources with their licence. If you show or republish an answer:

- **Tamil and English Wiktionary** (only with enrichment): CC BY-SA 4.0. Credit them and keep the licence.
- **Google Dakshina** (evidence for English loanwords): CC BY-SA 4.0. Credit Roark et al. 2020.
- **Project Madurai** (Tholkappiyam and Nannūl verses): keep the credit that comes with the text.
- **ThamizhiMorph** (morphology): Apache-2.0. Cite Sarveswaran, Dias and Butt 2021.
- **Pavanar–Neelambikai lexicon** (native equivalents): CC0 1.0 according to the archive.org item
  metadata, which a third party set. Please still name the works:
  - A: தேவநேய பாவாணரின் தூய தமிழ் சொற்கள் — Pavanar's words, compiled by வள்ளுவர் வள்ளலார் வட்டம்.
  - B: வடசொல் தமிழ் அகர வரிசைச் சுருக்கம் — T. Neelambikai Ammaiyar, 1938.

The full position is in [`LICENSING.md`](../LICENSING.md).
