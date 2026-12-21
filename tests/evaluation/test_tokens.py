"""The tokenizers on scripts with combining marks and without spaces; the bag-of-words scorer cuts words by UAX #29
and the role words by the tokenizer named; a benchmark/2's tokenizer is read as that scorer; evidence compares the
word rules too."""
from __future__ import annotations

import pytest

from linecaster.data import Annotator, Source, Transcription
from linecaster.data.sample import listing_sha256
from linecaster.evaluation import WORDS_VERSION, role_words, score_page, tokens, words

IDS = ["library.test_item1_0001"]


@pytest.mark.parametrize("text,whole", [
    ("नमस्ते दुनिया", ["नमस्ते", "दुनिया"]),                # Devanagari: vowel signs and virama are marks
    ("كَتَبَ الوَلَدُ", ["كَتَبَ", "الوَلَدُ"]),                # Arabic with its vowel marks
    ("שָׁלוֹם עוֹלָם", ["שָׁלוֹם", "עוֹלָם"]),                # Hebrew with points
    ("สวัสดีครับ วันนี้", ["สวัสดีครับ", "วันนี้"]),          # Thai: vowels above and below are marks
    ("한국어 텍스트", ["한국어", "텍스트"]),
    ("The ship, x² a_b", ["The", "ship", "x²", "a_b"]),       # English as before: \w, the underscore
])
def test_whitespace_words_keep_their_marks(text, whole):
    assert tokens(text, "whitespace") == whole


def test_format_characters_stay_in_their_word_but_the_zero_width_space_separates():
    assert tokens("می\u200cخواهم", "whitespace") == ["می\u200cخواهم"]      # Persian: a zero-width non-joiner
    assert tokens("ᠪᠠᠢᠨ\u180eᠠ", "whitespace") == ["ᠪᠠᠢᠨ\u180eᠠ"]          # Mongolian: the vowel separator
    assert tokens("ไทย\u200bภาษา \u00ad", "whitespace") == ["ไทย", "ภาษา"] # a lone soft hyphen is no word


def test_whitespace_is_one_word_per_run_in_scripts_without_spaces():
    assert tokens("東京は晴れです", "whitespace") == ["東京は晴れです"]


def test_uax29_cuts_by_unicode_s_word_boundaries():
    assert tokens("東京は晴れです", "uax29") == ["東", "京", "は", "晴", "れ", "で", "す"]
    assert tokens("カタカナ と ひらがな", "uax29") == ["カタカナ", "と", "ひ", "ら", "が", "な"]
    assert tokens("The ship's log, 1887.", "uax29") == ["The", "ship's", "log", "1887"]
    assert tokens("नमस्ते दुनिया", "uax29") == ["नमस्ते", "दुनिया"]
    assert tokens("a�c ok", "uax29") == ["a�c", "ok"]       # an illegible character stays in its word


def test_characters_are_grapheme_clusters_with_a_letter_mark_or_digit():
    assert tokens("中文, 1!", "characters") == ["中", "文", "1"]
    assert tokens("हिन्दी", "characters") == ["हि", "न्दी"]


def test_an_unknown_tokenizer_is_refused():
    with pytest.raises(ValueError):
        tokens("x", "nowhere")


def test_words_leave_out_illegible_words_by_any_tokenizer():
    assert words("sh�p ship", tokenizer="uax29") == {"ship": 1}
    assert words("sh�p ship") == {"ship": 1}


def _page(lines, illegible=None) -> Transcription:
    t = Transcription(source=Source(image_width=1000, image_height=1000))
    a = t.add_annotator(Annotator(step="layout", name="test"))
    for k, (role, s) in enumerate(lines):
        t.add_region(a, f"r{k}", [0, 100 * k, 1000, 90], role=role)
        t.add_line(a, f"l{k}", region=f"r{k}", text=s)
    t.add_order(a, [r.id for r in t.regions], [ln.id for ln in t.lines])
    if illegible:
        t.classify(a, illegible, "status", "illegible")
    return t


def test_role_words_count_what_the_texts_count():
    t = _page([("header", "The ſhip"), ("paragraph", "sailed far")], illegible="l1[0:1]")
    assert role_words(t, lane="diplomatic") == {"header": {"The": 1, "ſhip": 1}, "paragraph": {"far": 1}}  # illegible
    assert role_words(t, lane="diplomatic", strategy="long-s")["header"] == {"The": 1, "ship": 1}


def test_the_bag_of_words_scorer_cuts_by_uax29_and_the_tokenizer_named_cuts_the_role_words():
    t = _page([("paragraph", "東京は晴れです")])
    o = _page([("paragraph", "東京は晴れでず")])
    for tokenizer in ("uax29", "whitespace"):                    # the scorer's words are its entry's setting
        got = score_page(t, o, scorers=("ocrd-bag-of-words",), tokenizer=tokenizer, texts=("full", "body"))
        (row, _body) = got["rows"]
        # seven ideographs and kana a side, the last one differing: 7 + 7 - 2 x 6 = 2
        assert (row["words_true"], row["words_output"], row["words_both"], row["words_differing"]) == (7, 7, 6, 2)
        assert "words" not in row
    assert score_page(t, o, tokenizer="uax29", texts=("full", "body"))["roles"]["paragraph"] == {"true": 7, "output": 7, "both": 6}
    assert got["roles"]["paragraph"] == {"true": 1, "output": 1, "both": 0}      # whitespace: one word per run
    assert score_page(t, o, texts=("full", "body"))["roles"] == score_page(t, o, tokenizer="uax29", texts=("full", "body"))["roles"]    # the default


def _bench(**fields):
    from linecaster.evaluation.benchmark import Benchmark

    fields.setdefault("measures", {"cer": "ocrd-cer", "bag_of_words": "ocrd-bag-of-words"})
    fields["measures"] = {m: {"scorer": sid, "pooling": "micro"} for m, sid in fields["measures"].items()}
    return Benchmark.model_validate({"schema": "linecaster.benchmark/5", "id": "b",
                                     "dataset": {"repo": "x@1", "importer": "alto"},
                                     "pages": {"ids": IDS, "sha256": listing_sha256(IDS)}, "texts": ["full", "body"], "lanes": ["diplomatic"],
                                     "bootstrap": {"over": "items"}, **fields})


def _bench_2(**fields):
    from linecaster.evaluation.benchmark import read_benchmark

    return read_benchmark({"schema": "linecaster.benchmark/2", "id": "b",
                           "dataset": {"repo": "x@1", "importer": "alto"},
                           "pages": {"ids": IDS, "sha256": listing_sha256(IDS)}, **fields})


def test_a_benchmark_2_s_tokenizer_is_read_as_the_bag_of_words_scorer_which_cuts_by_uax29():
    """A benchmark names no tokenizer any more (it is a scorer's setting): an older file's is dropped, with a warning
    where it was not the one the scorer has."""
    import warnings

    from linecaster.evaluation.benchmark import BenchmarkWarning

    old = ["cer", "token_recall", "over_extraction"]
    with pytest.warns(BenchmarkWarning, match="bag_of_words") as caught:
        default = _bench_2(metrics=old, words="uax29")
    assert not any("cuts words by UAX #29" in str(w.message) for w in caught)
    with pytest.warns(BenchmarkWarning) as caught:
        other = _bench_2(metrics=old, words="whitespace")
    assert any("words whitespace: bag-of-words cuts words by UAX #29" in str(w.message) for w in caught)
    assert default.bound == other.bound == {"cer": "ocrd-cer", "bag_of_words": "ocrd-bag-of-words"}
    assert not hasattr(default, "words") and default.sha256 == other.sha256 == _bench().sha256
    with warnings.catch_warnings():
        warnings.filterwarnings("error", ".*word", BenchmarkWarning)      # no word scorer: nothing to say of words
        assert _bench_2(metrics=["cer"], words="whitespace").bound == {"cer": "ocrd-cer"}
    with pytest.raises(ValueError):
        _bench(words="uax29")                                             # benchmark/5 has no such field


def test_a_benchmark_s_hash_covers_its_measures_and_their_scorers():
    assert _bench().sha256 == _bench(description="another").sha256
    assert _bench(measures={"cer": "ocrd-cer"}).sha256 != _bench().sha256
    assert _bench(measures={"cer": "ocrd-cer-codepoint", "bag_of_words": "ocrd-bag-of-words"}).sha256 != _bench().sha256
    assert _bench(measures={"char": "ocrd-cer", "bag_of_words": "ocrd-bag-of-words"}).sha256 != _bench().sha256


def test_an_output_strategy_that_changes_structure_is_refused():
    with pytest.raises(ValueError, match="structure"):
        _bench(output="divided-words")


def test_evidence_compares_the_word_metrics():
    from linecaster.evaluation.evidence_format import Evidence3

    def ev(words=None):
        named = {"id": "x", "sha256": "sha256:" + "1" * 64}
        scoring = {"policy": named, "output": named, "lanes": [named], "unit": "grapheme", "scorer": "linecaster x"}
        if words is not None:
            scoring["words"] = words
        return Evidence3.model_validate({"schema": "linecaster.evidence/3", "recipe": "r", "source": "own-run",
                                         "benchmark": {"ref": "b@1", "sha256": "sha256:" + "0" * 64},
                                         "scoring": scoring, "metrics": {}, "date": "2026-11-16"})

    now = {"tokenizer": "whitespace", "version": WORDS_VERSION}
    assert ev(now).comparable(ev(now))
    assert not ev(now).comparable(ev())                           # before 0.11: marks dropped (version 1)
    assert not ev(now).comparable(ev({"tokenizer": "uax29", "version": WORDS_VERSION}))
