"""linecaster-dinglehopper: the two scorers on fixtures in several scripts, the equality of linecaster's own ``cer``
with ``dinglehopper-cer`` (and where the two differ by design), and a scoring's prepared pairs scored in this
environment. Run in an environment with the package (README: the test command)."""
import gzip
import hashlib
import json
import subprocess
import sys
import unicodedata
from importlib.metadata import version

import pytest

from linecaster.evaluation.api import Scorer, TextPair
from linecaster.testing.scorers import check_scorer
from linecaster_dinglehopper import DinglehopperCer, DinglehopperWer

#: name: (reference, output, distance, n_characters, word_distance, n_words); every string is NFC and no reference
#: holds a U+FFFD, so linecaster's own cer counts the same
FIXTURES = {
    "latin": ("Die Straße führt über Köln nach Zürich.", "Die Strasse fuhrt über Köln nach Zurich", 5, 39, 3, 7),
    # a combining e above, a long s, a combining tilde and macron: none has a composed form
    "latin_marks": ("Der Bruͤder gieng zuͤ dem Waſſer, m̃ x̄y.",
                    "Der Brüder gieng zů dem Wasser, m xy.", 6, 37, 5, 8),
    "punctuation": ("Hello, world! It's 3.14 – foo-bar_baz e.g. 1,000.5 a:b a/b U.S.A. can't § 5 $ 10 €",
                    "Hello world! Its 3,14 - foo bar_baz e.g 1.000,5 a:b a/b USA cant § 5 $ 10", 14, 82, 5, 15),
    "greek": ("Ἐν ἀρχῇ ἦν ὁ λόγος, καὶ ὁ λόγος ἦν πρὸς τὸν θεόν.",
              "Εν ἀρχῆ ἦν ὁ λόγος καὶ ὁ λογος ἦν πρὸς τὸν θεόν.", 4, 49, 3, 12),
    "cyrillic": ("Въ началѣ бѣ Слово, и Слово бѣ къ Богу; ёж и й.",
                 "Въ началъ бъ Слово, и Слово бѣ къ Богу; еж и и.", 4, 47, 4, 12),
    "chinese": ("天地玄黃，宇宙洪荒。日月盈昃，辰宿列張。", "天地玄黄，宇宙洪荒。日月盈昃辰宿列張。", 2, 20, 1, 16),
    "japanese": ("東京は晴れです。カタカナとひらがな、ｶﾀｶﾅ。", "東京は晴れてす。カタカナとひらかな、ｶﾀｶﾅ", 3, 23, 2, 14),
    "hebrew": ("בְּרֵאשִׁית בָּרָא אֱלֹהִים אֵת הַשָּׁמַיִם וְאֵת הָאָרֶץ׃",
               "בראשית בָּרָא אֱלֹהִים את הַשָּׁמַיִם וְאֵת הָאָרֶץ", 5, 35, 2, 7),
    "arabic": ("بِسْمِ اللَّهِ الرَّحْمَٰنِ الرَّحِيمِ، ١٢٣", "بسم اللَّهِ الرَّحْمَنِ الرحيم، 123", 10, 27, 4, 5),
    "devanagari": ("धर्मक्षेत्रे कुरुक्षेत्रे समवेता युयुत्सवः।", "धर्मक्षेत्र कुरुक्षेत्रे समवेता युयुत्सव।", 2, 20, 2, 4),
    "thai": ("ภาษาไทย เป็นภาษาราชการ", "ภาษาไทย เปนภาษาราชการ", 1, 21, 1, 20),
    "hangul": ("나라의 말이 중국과 달라", "나라의 말이 중국과 달아", 1, 13, 1, 4),
    # a family joined by zero width joiners and a flag are one grapheme cluster each, and no word
    "emoji": ("ok \U0001F468‍\U0001F469‍\U0001F467 \U0001F1E9\U0001F1EA fin",
              "ok \U0001F468 \U0001F1E9\U0001F1EA fin", 1, 10, 0, 2),
    # a CRLF is one grapheme cluster: against a line feed it is one substitution, and no word changes
    "crlf": ("erste Zeile\r\nzweite Zeile\r\n", "erste Zeile\nzweite Zeile\n", 2, 25, 0, 4),
    "whitespace": ("  a  b\n\nc\t", "a b c", 6, 10, 0, 3),
    "equal": ("gleich und gleich", "gleich und gleich", 0, 17, 0, 3),
    "empty_output": ("etwas Text", "", 10, 10, 2, 2),
    "empty_reference": ("", "etwas Text", 10, 0, 2, 0),
    "both_empty": ("", "", 0, 0, 0, 0),
    "reference_without_words": ("— — !", "Wort", 5, 5, 1, 0),
}
#: the grapheme clusters of each fixture's reference and output as uniseg 0.10.1 cuts them (the version of linecaster's
#: own lock), hashed (``digest``)
CLUSTERS = {
    "latin": "c443e25c72bc", "latin_marks": "b3e1c1eb2df9", "punctuation": "4c43338e6e70", "greek": "028b12b10968",
    "cyrillic": "e54cbc5111e8", "chinese": "76de29920d91", "japanese": "d1fbf27f5f50", "hebrew": "85736a41a002",
    "arabic": "71ce5422d81e", "devanagari": "bda0a81731c0", "thai": "2888ddc586ae", "hangul": "04b31baf977e",
    "emoji": "098619b2c0e0", "crlf": "11c7ddb88e13", "whitespace": "de6d93fceeb9", "equal": "c85f8866c22a",
    "empty_output": "d084ce99a6d4", "empty_reference": "9643ddb43216", "both_empty": "9652595f37ed",
    "reference_without_words": "ed8f736834d5",
}


def digest(*texts: str) -> str:
    from uniseg.graphemecluster import grapheme_clusters

    return hashlib.sha256("\x1e".join("\x1f".join(grapheme_clusters(t)) for t in texts).encode()).hexdigest()[:12]


@pytest.fixture(scope="module")
def cer():
    return DinglehopperCer()


@pytest.fixture(scope="module")
def wer():
    return DinglehopperWer()


def test_the_environment_holds_the_pinned_reference():
    """The versions the package pins: with a later uniseg or multimethod dinglehopper's words differ or fail."""
    assert (version("dinglehopper"), version("uniseg"), version("multimethod")) == ("0.11.0", "0.10.0", "2.0.2")


def test_importing_the_package_does_not_import_dinglehopper():
    code = "import sys, linecaster_dinglehopper; raise SystemExit('dinglehopper' in sys.modules or 'numpy' in sys.modules)"
    assert subprocess.run([sys.executable, "-c", code]).returncode == 0


def test_the_scorers_follow_the_scorer_api_and_their_entries(cer, wer):
    for scorer in (cer, wer):
        assert isinstance(scorer, Scorer) and scorer.slot == "text"
    assert set(check_scorer("ocrd-cer-dinglehopper", cer)) == {"distance", "n_characters", "cer"}
    assert set(check_scorer("ocrd-wer-dinglehopper", wer)) == {"word_distance", "n_words", "wer"}


def test_the_fixtures_are_nfc_without_illegible_characters():
    for name, (reference, output, *_) in FIXTURES.items():
        assert unicodedata.is_normalized("NFC", reference) and unicodedata.is_normalized("NFC", output), name
        assert "�" not in reference, name


@pytest.mark.parametrize("name", FIXTURES)
def test_cer(cer, name):
    import dinglehopper

    reference, output, distance, n, _, _ = FIXTURES[name]
    row = cer.score(TextPair(reference, output))
    assert set(row) == {"distance", "n_characters", "cer"}
    assert (row["distance"], row["n_characters"]) == (distance, n)
    own = dinglehopper.character_error_rate(reference, output)                 # dinglehopper's own rate of the pair
    if n:
        assert row["cer"] == own == distance / n                                # the counts reproduce it exactly
    else:
        assert row["cer"] == (0 if distance == 0 else None) and own == (0 if distance == 0 else float("inf"))
    json.dumps(row, allow_nan=False)


@pytest.mark.parametrize("name", FIXTURES)
def test_wer(wer, name):
    import dinglehopper

    reference, output, _, _, distance, n = FIXTURES[name]
    row = wer.score(TextPair(reference, output))
    assert set(row) == {"word_distance", "n_words", "wer"}
    assert (row["word_distance"], row["n_words"]) == (distance, n)
    own = dinglehopper.word_error_rate(reference, output)
    if n:
        assert row["wer"] == own == distance / n
    else:
        assert row["wer"] == (0 if distance == 0 else None) and own == (0 if distance == 0 else float("inf"))
    json.dumps(row, allow_nan=False)


def test_the_rates_sum_over_pages(cer, wer):
    """A corpus rate is the summed distances over the summed lengths (the entries' ``rates``): a page with an empty
    reference adds its distance and no length."""
    rows = [cer.score(TextPair(r, o)) for r, o, *_ in FIXTURES.values()]
    assert (sum(r["distance"] for r in rows), sum(r["n_characters"] for r in rows)) == (
        sum(f[2] for f in FIXTURES.values()), sum(f[3] for f in FIXTURES.values()))
    rows = [wer.score(TextPair(r, o)) for r, o, *_ in FIXTURES.values()]
    assert (sum(r["word_distance"] for r in rows), sum(r["n_words"] for r in rows)) == (
        sum(f[4] for f in FIXTURES.values()), sum(f[5] for f in FIXTURES.values()))


def test_dinglehoppers_words():
    """How dinglehopper cuts words: UAX #29 segments, without those of punctuation, symbols, marks and whitespace
    only; punctuation inside a word stays; Private Use Area characters are letters (its patch of uniseg, which
    uniseg 0.10.1 no longer applies); a U+FFFD is a symbol and divides a word."""
    from dinglehopper.word_error_rate import words_normalized

    def words(s):
        return list(words_normalized(s))

    assert words(FIXTURES["punctuation"][0]) == ["Hello", "world", "It's", "3.14", "foo", "bar_baz", "e.g", "1,000.5",
                                                 "a:b", "a", "b", "U.S.A", "can't", "5", "10"]
    assert words("天地 カタカナ ひら") == ["天", "地", "カタカナ", "ひ", "ら"]
    assert words("da  Wort") == ["da", "", "Wort"]
    assert words("ein W�rt") == ["ein", "W", "rt"]
    assert words("a ́ b") == ["a", "b"]                                    # a mark alone is no word
    assert words("Köln") == ["Köln"]                                 # NFC first


def test_only_nfc_is_applied(cer, wer):
    """The strings go to dinglehopper's string functions, which normalize to NFC only: the substitutions of its file
    readers (ligatures, a combining e above as an umlaut, lines stripped) are not applied."""
    assert cer.score(TextPair("é", "é"))["distance"] == 0
    for reference, output in (("ﬁsh", "fish"), ("Waſſer", "Wasser"), ("aͤ", "ä"),
                              ("  abc  ", "abc"), ("—", "–")):
        assert cer.score(TextPair(reference, output))["distance"] > 0, reference
    assert wer.score(TextPair("ﬁsh", "fish"))["word_distance"] == 1


# ------------------------------------------------------------------ linecaster's own cer against dinglehopper's


def native(reference: str, output: str) -> dict:
    from linecaster.evaluation.scorers import Cer

    return Cer(unit="grapheme").score(TextPair(reference, output))


@pytest.mark.parametrize("name", FIXTURES)
def test_linecasters_cer_equals_dinglehoppers(cer, name):
    """On two NFC strings without a U+FFFD in the reference, linecaster's ``cer`` counts
    what ``dinglehopper-cer`` counts on these fixtures: the same distance and the same reference length. A record of
    where the two agree: ``cer`` is tied to OCR-D's specification, not held equal to dinglehopper."""
    reference, output, *_ = FIXTURES[name]
    own, theirs = native(reference, output), cer.score(TextPair(reference, output))
    assert own["s"] + own["d"] + own["i"] == theirs["distance"]
    assert own["n"] == theirs["n_characters"] == own["h"] + own["s"] + own["d"]


def test_difference_an_illegible_character_in_the_reference(cer):
    """By design (linecaster's ``cer``, its entry's ``differs``): a U+FFFD in the reference counts neither as an error nor
    in the length for linecaster; for dinglehopper it is a character like any other."""
    pair = TextPair("ein W�rt hier", "ein Wort hier")
    theirs, own = cer.score(pair), native(pair.reference, pair.output)
    assert (theirs["distance"], theirs["n_characters"]) == (1, 13)
    assert (own["s"] + own["d"] + own["i"], own["n"]) == (0, 12)
    same = TextPair(pair.reference, pair.reference)                              # the length differs without any error too
    assert cer.score(same)["n_characters"] == 13 and native(same.reference, same.output)["n"] == 12


def test_difference_dinglehopper_normalizes_to_nfc(cer):
    """By design: dinglehopper normalizes both strings to NFC, linecaster's ``cer`` compares them as they are (a
    scoring's lane has normalized them before). After NFC on both sides the two count the same."""
    pair = TextPair("Köln été", "Köln été")
    theirs, own = cer.score(pair), native(pair.reference, pair.output)
    assert (theirs["distance"], theirs["n_characters"]) == (0, 8)
    assert (own["s"] + own["d"] + own["i"], own["n"]) == (3, 8)
    own = native(unicodedata.normalize("NFC", pair.reference), unicodedata.normalize("NFC", pair.output))
    assert (own["s"] + own["d"] + own["i"], own["n"]) == (0, 8)


def test_this_unisegs_clusters_are_the_main_environments():
    """Both sides of the comparison run on this environment's uniseg here (0.10.0, dinglehopper's pin), while a
    scoring's own process has the version of linecaster's lock: both cut the fixtures into the same grapheme
    clusters (``CLUSTERS``, made with uniseg 0.10.1)."""
    from uniseg.graphemecluster import grapheme_clusters

    assert version("uniseg") == "0.10.0"
    assert {name: digest(reference, output) for name, (reference, output, *_) in FIXTURES.items()} == CLUSTERS
    assert list(grapheme_clusters("éa\r\n\U0001F468‍\U0001F469\U0001F1E9\U0001F1EAक्षे각")) == [
        "é", "a", "\r\n", "\U0001F468‍\U0001F469", "\U0001F1E9\U0001F1EA", "क्षे", "각"]


# ------------------------------------------------------------------------------- a scoring's prepared pairs


def test_prepared_pairs_are_scored_in_this_environment(tmp_path):
    """What ``linecaster scorers run`` does in this environment: the catalog's two entries name the package's
    scorers, and every prepared pair gets a row of each."""
    from linecaster.evaluation.outside import installed, run_here, write_prepared

    assert {"dinglehopper.cer", "dinglehopper.wer"} <= set(installed())
    names = ("latin", "greek", "empty_reference")
    pages = [{"page_id": f"item-1/{i}", "item_id": "item-1",
              "prepared": [{"text": "printed", "lane": "literal", "reference": FIXTURES[n][0],
                            "output": FIXTURES[n][1], "conventions": []}]} for i, n in enumerate(names)]
    write_prepared(pages, tmp_path / "prepared")
    out = tmp_path / "outside" / "dinglehopper.jsonl.gz"
    assert run_here(["ocrd-cer-dinglehopper", "ocrd-wer-dinglehopper"], tmp_path / "prepared", out) == 6
    with gzip.open(out, "rt", encoding="utf-8") as fh:
        rows = [json.loads(line) for line in fh]
    assert [(r["scorer"], r["page_id"]) for r in rows] == [(s, f"item-1/{i}") for s in ("ocrd-cer-dinglehopper", "ocrd-wer-dinglehopper")
                                                           for i in range(3)]
    for r in rows:
        assert (r["level"], r["slot"], r["item_id"], r["text"], r["lane"]) == ("page", "text", "item-1", "printed", "literal")
    for r, n in zip(rows[:3], names):
        assert (r["distance"], r["n_characters"]) == FIXTURES[n][2:4]
    for r, n in zip(rows[3:], names):
        assert (r["word_distance"], r["n_words"]) == FIXTURES[n][4:6]
    assert rows[2]["cer"] is None and rows[5]["wer"] is None                   # an empty reference: no rate of its own
