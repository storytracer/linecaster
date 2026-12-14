"""dinglehopper's character and word error rates as linecaster scorers (``linecaster.evaluation.api``, the ``text``
slot): the two strings of a comparison go to dinglehopper's own string functions as they are, and a row holds the
counts those functions give. dinglehopper normalizes both strings to NFC and nothing else; the substitutions of its
file readers are not applied. dinglehopper is imported when a scorer is built, not with this module."""
from __future__ import annotations

import math
from typing import ClassVar

from linecaster.evaluation.api import TextPair, Values

__version__ = "0.1.0"


def _rate(value: float) -> float | None:
    """dinglehopper's rate as a JSON value: ``None`` where it is infinite (an empty reference with an output)."""
    return float(value) if math.isfinite(value) else None


class DinglehopperCer:
    """dinglehopper's character error rate: ``distance`` (its Levenshtein distance of the two strings in extended
    grapheme clusters), ``n_characters`` (the reference's grapheme clusters, whitespace included) and ``cer``
    (its own rate of the pair: ``distance / n_characters``, 0 for two equal strings, ``None`` for an empty
    reference with an output)."""

    slot: ClassVar[str] = "text"

    def __init__(self):
        from dinglehopper import character_error_rate_n, distance

        self._rate_n, self._distance = character_error_rate_n, distance

    def score(self, pair: TextPair) -> Values:
        cer, n = self._rate_n(pair.reference, pair.output)
        return {"distance": int(self._distance(pair.reference, pair.output)), "n_characters": int(n),
                "cer": _rate(cer)}


class DinglehopperWer:
    """dinglehopper's word error rate: ``word_distance`` (its Levenshtein distance of the two strings' words),
    ``n_words`` (the reference's words) and ``wer`` (its own rate of the pair: ``word_distance / n_words``, 0 for
    the same words, ``None`` for a reference without words and an output with some). Words are dinglehopper's:
    Unicode's word boundaries (UAX #29), without the segments that hold only punctuation, symbols, marks,
    separators and control or format characters."""

    slot: ClassVar[str] = "text"

    def __init__(self):
        from dinglehopper import distance, word_error_rate_n
        from dinglehopper.word_error_rate import words_normalized

        self._rate_n, self._distance, self._words = word_error_rate_n, distance, words_normalized

    def score(self, pair: TextPair) -> Values:
        wer, n = self._rate_n(pair.reference, pair.output)
        distance = self._distance(list(self._words(pair.reference)), list(self._words(pair.output)))
        return {"word_distance": int(distance), "n_words": int(n), "wer": _rate(wer)}


__all__ = ["DinglehopperCer", "DinglehopperWer"]
