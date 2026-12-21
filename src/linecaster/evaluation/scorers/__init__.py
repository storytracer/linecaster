"""linecaster's own scorers (the kinds ``optimization`` and ``definition``, ``linecaster.evaluation.api``): each computes one published
measure on its slot's comparison and returns the values a score record holds. Their catalog entries
(``scorers/<id>.yaml``) name the definition, the reference each is tested equal to, and how the values become rates.

``native(id)`` builds the scorer of a catalog entry (one that runs in linecaster's process: an optimization, a definition or library code) with its settings.
"""
from __future__ import annotations

from functools import lru_cache
from typing import ClassVar

from linecaster.evaluation.api import ElementGroup, FormulaPair, Order, TablePair, TextPair, Values, load


def _edits(c) -> Values:
    return {"s": c.s, "d": c.d, "i": c.i, "h": c.h, "n": c.n}


class Cer:
    """Character error rate: the edit counts of the output against the reference (Levenshtein; substitutions,
    deletions, insertions, hits and the reference's length), in ``unit``s (``grapheme``: extended grapheme
    clusters; ``codepoint``). A U+FFFD in the reference (an illegible character) is excluded from the errors and
    the length (``linecaster.evaluation.counts``)."""

    slot: ClassVar[str] = "text"

    def __init__(self, unit: str = "grapheme"):
        self.unit = unit

    def score(self, pair: TextPair) -> Values:
        from linecaster.evaluation.counts import edit_counts

        return _edits(edit_counts(pair.reference, pair.output, self.unit))


class TextEdits:
    """The edit counts of the output against the reference (Levenshtein, in ``unit``s: ``codepoint`` by default, as
    the OmniDocBench suite counts), with ``m`` = max(reference length, alignment length) = the longer text's length,
    for the normalized edit distance; two empty texts give ``m`` 0 (no value). A U+FFFD in the reference (an
    illegible character) is excluded from the errors and the length (``linecaster.evaluation.counts``)."""

    slot: ClassVar[str] = "text"

    def __init__(self, unit: str = "codepoint"):
        self.unit = unit

    def score(self, pair: TextPair) -> Values:
        from linecaster.evaluation.counts import edit_counts

        c = edit_counts(pair.reference, pair.output, self.unit)
        return {**_edits(c), "m": max(c.n, c.h + c.s + c.i)}


class Wer:
    """Word error rate: the edit counts of the output's words against the reference's (Levenshtein over words;
    substitutions, deletions, insertions, hits and the reference's words), the words of the tokenizer ``words``
    (``linecaster.evaluation.tokens``). A word of the reference with a U+FFFD (an illegible character) is excluded
    from the errors and the length (``linecaster.evaluation.counts.word_edit_counts``)."""

    slot: ClassVar[str] = "text"

    def __init__(self, words: str = "uax29"):
        self.words = words

    def score(self, pair: TextPair) -> Values:
        from linecaster.evaluation.counts import word_edit_counts

        return _edits(word_edit_counts(pair.reference, pair.output, self.words))


class BagOfWords:
    """Bag-of-words error: the words of both texts as multisets (``words``: the tokenizer,
    ``linecaster.evaluation.tokens``; a word with a U+FFFD left out), the words of the reference
    (``words_true``), of the output (``words_output``), those in both (``words_both``, the multisets'
    intersection) and those in one only (``words_differing``, the summed differences of the two multisets)."""

    slot: ClassVar[str] = "text"

    def __init__(self, words: str = "uax29"):
        self.words = words

    def score(self, pair: TextPair) -> Values:
        from collections import Counter

        from linecaster.evaluation.illegible import keeps_word
        from linecaster.evaluation.tokens import tokens

        a = Counter(w for w in tokens(pair.reference, self.words) if keeps_word(w))
        b = Counter(w for w in tokens(pair.output, self.words) if keeps_word(w))
        true, output, both = sum(a.values()), sum(b.values()), sum((a & b).values())
        return {"words_true": true, "words_output": output, "words_both": both,
                "words_differing": true + output - 2 * both}


class ElementEdits:
    """The edit counts of a matched group's output against its reference segments, attributed to the segments
    (``linecaster.evaluation.counts.edit_counts_by``), with ``m`` = max(reference length, alignment length) for the
    normalized edit distance; for a group without segments, the output's units as insertions."""

    slot: ClassVar[str] = "element"

    def __init__(self, unit: str = "grapheme"):
        self.unit = unit

    def score(self, group: ElementGroup) -> list[Values]:
        from linecaster.evaluation.counts import edit_counts_by, units

        if not group.segments:
            n = len(units(group.output, self.unit))
            return [{"s": 0, "d": 0, "i": n, "h": 0, "n": 0, "m": n}]
        return [{**_edits(c), "m": max(c.n, c.h + c.s + c.i)}
                for c in edit_counts_by(list(group.segments), group.output, self.unit)]


class Teds:
    """Tree-edit-distance similarity of two tables (``linecaster.evaluation.teds``): ``teds``, or with
    ``structure_only`` ``teds_s``, the cells' contents ignored. A table without an output table scores 0."""

    slot: ClassVar[str] = "table"

    def __init__(self, unit: str = "grapheme", structure_only: bool = False):
        self.unit, self.structure_only = unit, structure_only

    def score(self, pair: TablePair) -> Values:
        from linecaster.evaluation.teds import teds

        name = "teds_s" if self.structure_only else "teds"
        if pair.output is None:
            return {name: 0.0}
        if self.structure_only:
            return {name: teds(pair.truth, pair.output, structure_only=True)}
        return {name: teds(pair.truth, pair.output, pair.text, self.unit)}


class FormulaEdits:
    """The edit counts of two cleaned LaTeX strings, with ``m`` for the normalized edit distance."""

    slot: ClassVar[str] = "formula"

    def __init__(self, unit: str = "grapheme"):
        self.unit = unit

    def score(self, pair: FormulaPair) -> Values:
        from linecaster.evaluation.counts import edit_counts

        c = edit_counts(pair.reference, pair.output, self.unit)
        return {**_edits(c), "m": max(c.n, c.h + c.s + c.i)}


class OrderEdit:
    """The reading order's index edit distance (``linecaster.evaluation.order.index_edits``)."""

    slot: ClassVar[str] = "order"

    def score(self, order: Order) -> Values:
        from linecaster.evaluation.order import index_edits

        edits, length = index_edits(list(order.positions))
        return {"order_edits": edits, "order_len": length}


class OrderKendall:
    """The reading order's Kendall distance (``linecaster.evaluation.order.kendall``)."""

    slot: ClassVar[str] = "order"

    def score(self, order: Order) -> Values:
        from linecaster.evaluation.order import kendall

        discordant, pairs = kendall(list(order.positions))
        return {"order_discordant": discordant, "order_pairs": pairs}


@lru_cache(maxsize=None)
def _built(spec: str, settings: tuple):
    return load(spec)(**dict(settings))


def native(scorer_id: str):
    """The scorer of the catalog entry ``scorer_id``, built with its settings; an entry whose implementation is
    reference code (a scorer package's, run in its environment) is a ``ValueError``."""
    from linecaster.catalog.registry import catalog

    content = catalog().scorer(scorer_id).content
    spec = content["implementation"].get("class")
    if spec is None:
        raise ValueError(f"scorer {scorer_id} is reference code of {content['implementation']['package']}: it runs "
                         f"in that package's environment")
    return _built(spec, tuple(sorted(content["settings"].items())))


__all__ = ["BagOfWords", "Cer", "ElementEdits", "FormulaEdits", "OrderEdit", "OrderKendall", "Teds", "TextEdits",
           "Wer", "native"]
