"""Tamil letters (எழுத்து): split a word into letters, and split or join an உயிர்மெய்.

Built from the Unicode character names, so there is no letter table to keep: TAMIL LETTER AA (ஆ) and
TAMIL VOWEL SIGN AA (ா) are the same vowel, standing alone and attached to a consonant. Input is NFC, as
`normalize()` returns it.

It replaced open-tamil, whose package mixes GPL files into an MIT library (see LICENSING.md).
"""
from __future__ import annotations

import unicodedata
from typing import Optional

PULLI = "்"

_BLOCK = {unicodedata.name(c, ""): c for c in map(chr, range(0x0B80, 0x0C00))}
_SIGN = "TAMIL VOWEL SIGN "
_LETTER = "TAMIL LETTER "

# உயிர் → its sign. அ has none: a bare consonant letter already carries it.
_SIGN_OF = {_BLOCK[_LETTER + n[len(_SIGN):]]: c for n, c in _BLOCK.items() if n.startswith(_SIGN)}
_SIGN_OF["அ"] = ""
_SIGNS = frozenset(_SIGN_OF.values()) - {""}

UYIR = frozenset(_SIGN_OF)
# Every other letter is a consonant, Grantha ones included. The sign ஃ is named TAMIL SIGN VISARGA.
CONSONANTS = frozenset(c for n, c in _BLOCK.items() if n.startswith(_LETTER)) - UYIR


def split_letters(word: str) -> list[str]:
    """The word's letters: each base character with the signs that follow it. படித்தான் → ப டி த் தா ன்"""
    letters: list[str] = []
    for ch in word:
        if letters and unicodedata.category(ch).startswith("M"):
            letters[-1] += ch
        else:
            letters.append(ch)
    return letters


def mei_of(letter: str) -> Optional[str]:
    """The consonant of a letter, with its pulli (தா → த்), or None if it has none or is malformed.

    Real input has malformed letters, such as நுா (two vowel signs). They carry no reliable signal, so
    the honest answer is None, not an error.
    """
    base, signs = letter[:1], letter[1:]
    if base in CONSONANTS and (signs in _SIGNS or signs in ("", PULLI)):
        return base + PULLI
    return None


def join_mei_uyir(mei: str, uyir: str) -> str:
    """One உயிர்மெய் from a consonant with pulli and a vowel: ன் + ஆ → னா."""
    if len(mei) != 2 or mei[0] not in CONSONANTS or mei[1] != PULLI or uyir not in UYIR:
        raise ValueError("expected a consonant with pulli and a vowel")
    return mei[0] + _SIGN_OF[uyir]
