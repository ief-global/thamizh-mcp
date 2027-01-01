"""letters.py: the Tamil letter helpers that replaced open-tamil. Expected values are written out, so the
tests do not repeat the code's own logic."""
import pytest

from thamizh_mcp.letters import CONSONANTS, UYIR, join_mei_uyir, mei_of, split_letters


def test_the_letter_sets_are_complete():
    assert UYIR == set("அஆஇஈஉஊஎஏஐஒஓஔ")
    assert CONSONANTS == set("கஙசஞடணதநபமயரலவழளறன") | set("ஜஶஷஸஹ")


@pytest.mark.parametrize("word, letters", [
    ("படித்தான்", ["ப", "டி", "த்", "தா", "ன்"]),
    ("கௌரவம்", ["கௌ", "ர", "வ", "ம்"]),
    ("அஃது", ["அ", "ஃ", "து"]),
    ("பக்ஷி", ["ப", "க்", "ஷி"]),
    ("நுா", ["நுா"]),                  # malformed: two vowel signs stay on their consonant
    ("க௧", ["க", "௧"]),               # a numeral is not part of the letter before it
    ("", []),
])
def test_split_letters(word, letters):
    assert split_letters(word) == letters


@pytest.mark.parametrize("letter, mei", [
    ("தா", "த்"), ("த", "த்"), ("த்", "த்"), ("கௌ", "க்"), ("ஸ்", "ஸ்"),
    ("ஆ", None), ("ஃ", None), ("௧", None), ("நுா", None), ("", None),
])
def test_mei_of(letter, mei):
    assert mei_of(letter) == mei


def test_join_gives_one_letter():
    row = [join_mei_uyir("ன்", u) for u in "அஆஇஈஉஊஎஏஐஒஓஔ"]
    assert row == ["ன", "னா", "னி", "னீ", "னு", "னூ", "னெ", "னே", "னை", "னொ", "னோ", "னௌ"]
    for bad in (("ன", "ஆ"), ("ன்", "ா"), ("ஆ்", "ஆ"), ("", "ஆ")):
        with pytest.raises(ValueError):
            join_mei_uyir(*bad)
