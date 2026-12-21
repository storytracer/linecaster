"""Scoring transcriptions against ground truths: the texts a benchmark scores, rendered under a rendering policy
(``render``), normalized by lanes (comparison strategies of the catalog, ``lanes``), compared by the scorers the
benchmark names (``api``, ``scorers``, ``metrics``; reference code in its scorer package's environment, ``outside``)
and aggregated into corpus rates with bootstrap intervals over items (``aggregate``). A score record names its
scorer with the hash, and the linecaster that made it (``scorer()``). Import-light, like ``linecaster.data``: the
alignment needs ``rapidfuzz`` (the extra ``linecaster[rapidfuzz]``), imported when counting."""
from linecaster.evaluation.aggregate import rates, role_rates
from linecaster.evaluation.counts import UNITS, EditCounts, edit_counts
from linecaster.evaluation.elements import ELEMENTS_VERSION
from linecaster.evaluation.illegible import REPLACEMENT
from linecaster.evaluation.lanes import DEFAULT_LANE, LEGACY, lane, normalize
from linecaster.evaluation.metrics import confusion, role_words, score_page, words
from linecaster.evaluation.render import scored_text, text
from linecaster.evaluation.tokens import WORDS, WORDS_VERSION, tokens


def scorer() -> str:
    """The linecaster that scored: its release and commit (``linecaster.data.transcription.producer``), in every
    score record (``linecaster``) and evidence record (``scoring.scorer``)."""
    from linecaster.data.transcription import producer

    return f"linecaster {producer()}"


__all__ = ["DEFAULT_LANE", "ELEMENTS_VERSION", "LEGACY", "REPLACEMENT", "UNITS", "EditCounts", "confusion",
           "edit_counts", "lane", "normalize", "rates", "role_rates", "role_words", "score_page", "scored_text", "scorer", "text",
           "tokens", "WORDS", "WORDS_VERSION", "words"]
