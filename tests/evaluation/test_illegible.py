"""The rule for an illegible character of a ground truth lives in one place (``linecaster.evaluation.illegible``)."""
from __future__ import annotations

import re
from pathlib import Path

import linecaster.evaluation as evaluation
from linecaster.evaluation.illegible import REPLACEMENT, STATEMENT, encode, keeps_word, wild

#: the character, or a way to write it in Python source
_SPELLED = re.compile("�|\\\\ufffd|\\\\N\\{REPLACEMENT CHARACTER\\}|\\\\U0000fffd", re.I)


def test_only_the_rule_s_module_names_the_character():
    root = Path(evaluation.__file__).parent
    naming = sorted(p.relative_to(root).as_posix() for p in root.rglob("*.py") if _SPELLED.search(p.read_text("utf-8")))
    assert naming == ["illegible.py"]


def test_the_rule():
    assert REPLACEMENT == "\N{REPLACEMENT CHARACTER}"
    assert wild(["a", "b�", "�", "c"]) == {1, 2}
    assert keeps_word("word") and not keeps_word("w�rd")
    ids: dict[str, int] = {}
    assert encode(["a", "�", "a", "b"], ids, -1) == [0, -1, 0, 1]
    # the statement every evidence record names: a change makes records of earlier releases incomparable
    assert STATEMENT == ("uncounted: a U+FFFD of the ground truth is neither an error nor a character, whatever it is "
                         "aligned with, and a word holding one is no word")
