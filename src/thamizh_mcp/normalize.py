"""Input normalization — runs before every lookup (bad normalization corrupts everything).

v0: NFC + trim + Tamil-block validation. Phase 3: open-tamil get_letters for grapheme-aware
handling; reject/route non-Tamil scripts explicitly.
"""
from __future__ import annotations

import unicodedata

_TAMIL_LO, _TAMIL_HI = 0x0B80, 0x0BFF
_ALLOWED_JOINERS = {0x200C, 0x200D}  # ZWNJ / ZWJ — strip, never reject


class WordError(ValueError):
    """Rejected input. `code` is stable and machine-readable; the message is for people and may
    quote the input, so a head that must not repeat user text uses the code."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def normalize(word: str) -> str:
    """NFC-normalize one Tamil word. Raises WordError (a ValueError) otherwise."""
    w = unicodedata.normalize("NFC", word.strip())
    w = "".join(c for c in w if ord(c) not in _ALLOWED_JOINERS)
    if not w:
        raise WordError("empty_word", "Empty input: provide one Tamil word, e.g. மரம்.")
    if any(c.isspace() for c in w):
        raise WordError(
            "multiple_words", "Multiple tokens received: v1 analyzes a single Tamil word at a time.")
    if not all(_TAMIL_LO <= ord(c) <= _TAMIL_HI for c in w):
        raise WordError(
            "not_tamil",
            f"Input {w!r} contains non-Tamil characters. Provide the word in Tamil script "
            "(romanized input is out of scope for v1 — see blueprint §1)."
        )
    return w
