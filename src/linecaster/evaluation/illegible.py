"""The rule for an illegible character of a ground truth, in one place: a ground truth marks one character it cannot
read as U+FFFD (``REPLACEMENT``; a span of a line with ``status`` ``illegible`` becomes one per character when a
text is rendered, ``linecaster.evaluation.render``). The rule is linecaster's (no outside code decides it), and every
scoring of this release applies it, whatever its measures:

* **characters** (``linecaster.evaluation.counts``): a unit of the reference that holds U+FFFD matches any one unit
  of the output and is neither an error nor part of the reference's length, whatever it is aligned with (``wild``);
* **words** (``ocrd-wer``, ``ocrd-bag-of-words``, a page's role words): a word that holds one is no word
  (``keeps_word``); in an alignment of words it stays in place and is neither an error nor a word;
* **matching** (``linecaster.evaluation.matching``): such a unit equals nothing on either side (``encode``).

An evidence record states the rule by its statement (``STATEMENT``, ``scoring.illegible``). A reference scorer
counts U+FFFD as its own code does; each entry of linecaster's scorers states the rule as a difference from the
outside code it equals or the specification it implements. This module is the only one of the scoring that names
the character: every other one takes it from here (``tests/evaluation/test_illegible.py``)."""
from __future__ import annotations

from collections.abc import Iterable, Sequence

#: the character a ground truth writes for one it cannot read
REPLACEMENT = "�"
#: the rule's id
RULE = "uncounted"
#: the rule, as an evidence record states it (``scoring.illegible``)
STATEMENT = ("uncounted: a U+FFFD of the ground truth is neither an error nor a character, whatever it is aligned "
             "with, and a word holding one is no word")


def illegible(unit: str) -> bool:
    """Whether ``unit`` (a character, a grapheme cluster or a word) holds an illegible character."""
    return REPLACEMENT in unit


def wild(units: Iterable[str]) -> set[int]:
    """The positions of ``units`` that hold an illegible character: they match anything and count for nothing."""
    return {k for k, u in enumerate(units) if REPLACEMENT in u}


def keeps_word(word: str) -> bool:
    """Whether ``word`` counts as a word: one with an illegible character does not (no output can be required to
    have it)."""
    return REPLACEMENT not in word


def encode(units: Sequence[str], ids: dict[str, int], value: int) -> list[int]:
    """``units`` as numbers of one alphabet (``ids``, filled as it goes), an illegible unit as ``value`` (a number
    no other unit has, so that it equals nothing)."""
    return [value if REPLACEMENT in u else ids.setdefault(u, len(ids)) for u in units]


__all__ = ["REPLACEMENT", "RULE", "STATEMENT", "encode", "illegible", "keeps_word", "wild"]
