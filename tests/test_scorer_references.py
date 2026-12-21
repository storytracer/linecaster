# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = [
#     # the scorers under test; the rapidfuzz extra computes their edit distances
#     "linecaster[rapidfuzz]",
#     # what cer-codepoint is held against: its character alignment's counts
#     "jiwer==4.0.0",
#     # what ned, formula-ned and order-edit are held against: the function a document-parsing suite calls for its
#     # edit distance, at the version the suite pins
#     "levenshtein==0.25.1",
#     # what order-kendall is held against where the output ties no elements: Kendall's tau
#     "scipy",
#     "pytest>=8",
# ]
#
# [tool.uv.sources]
# linecaster = { path = "..", editable = true }
# ///
"""linecaster's own scorers against the outside code their catalog entries name (``implementation.equal_to``), where
that code is a library function: each optimization gives the function's number, and every difference its entry
states is pinned here with both numbers. (``cer`` against dinglehopper is tested in that scorer package's
environment, the table scores against their paper's code in ``tests/test_teds_reference.py``.)

Run with ``uv run tests/test_scorer_references.py``; in the core environment the tests are skipped.
"""
from __future__ import annotations

import random
import sys

import pytest

jiwer = pytest.importorskip("jiwer")
Levenshtein = pytest.importorskip("Levenshtein")
stats = pytest.importorskip("scipy.stats")

from linecaster.evaluation.api import ElementGroup, FormulaPair, Order, TextPair  # noqa: E402
from linecaster.evaluation.scorers import native  # noqa: E402

#: texts in several scripts, each as (reference, output); neither has whitespace at its ends
PAIRS = [("The quick brown fox", "The quiek brown fox"), ("été naïve", "ete naive"), ("été", "été"),
         ("Ἐν ἀρχῇ ἦν ὁ λόγος", "Εν αρχη ην ο λογος"), ("Въ началѣ бѣ Слово", "В начале бе Слово"),
         ("日本語のテキスト", "日本語テキスト"), ("בְּרֵאשִׁית בָּרָא", "בראשית ברא"), ("a\r\nb", "a\nb"), ("abc", ""),
         ("x", "xyz"), ("same", "same")]
#: those whose grapheme clusters are single code points on both sides (no combining mark, no CRLF)
PLAIN = [p for p in PAIRS if p[0] not in ("e\u0301te\u0301", "בְּרֵאשִׁית בָּרָא", "a\r\nb")]


def suite_edit_distance(gt, pred) -> float:
    """The suite's edit distance of one sample, as its code computes it: the distance over the longer length."""
    return Levenshtein.distance(pred, gt) / max(len(pred), len(gt))


# ----------------------------------------------------------------------------------------- cer-codepoint
@pytest.mark.parametrize("reference,output", PAIRS)
def test_cer_codepoint_counts_what_jiwer_counts(reference, output):
    ours = native("ocrd-cer-codepoint").score(TextPair(reference, output))
    theirs = jiwer.process_characters(reference, output)
    assert (ours["s"], ours["d"], ours["i"], ours["h"]) == (
        theirs.substitutions, theirs.deletions, theirs.insertions, theirs.hits)
    assert ours["n"] == theirs.hits + theirs.substitutions + theirs.deletions


def test_cer_codepoint_differs_from_jiwer_at_the_texts_ends_and_on_an_illegible_character():
    ours = native("ocrd-cer-codepoint").score(TextPair("  padded  ", "padded"))
    theirs = jiwer.process_characters("  padded  ", "padded")
    assert (ours["d"], theirs.deletions) == (4, 0)               # jiwer strips both texts; a lane has done so
    ours = native("ocrd-cer-codepoint").score(TextPair("sh�p ahoy", "ship ahoy"))
    theirs = jiwer.process_characters("sh�p ahoy", "ship ahoy")
    assert (ours["s"], ours["n"]) == (0, 8) and (theirs.substitutions, theirs.hits + theirs.substitutions) == (1, 9)


# --------------------------------------------------------------------------- ned, formula-ned, order-edit
@pytest.mark.parametrize("reference,output", [p for p in PLAIN if p[0] or p[1]])
def test_ned_is_the_suite_s_edit_distance_for_one_element_on_each_side(reference, output):
    (ours,) = native("omnidocbench-edit-element").score(ElementGroup((reference,), output))
    assert (ours["s"] + ours["d"] + ours["i"]) / ours["m"] == pytest.approx(suite_edit_distance(reference, output),
                                                                         abs=1e-12)
    formula = native("omnidocbench-edit-formula").score(FormulaPair(reference, output))
    assert (formula["s"] + formula["d"] + formula["i"]) / formula["m"] == pytest.approx(
        suite_edit_distance(reference, output), abs=1e-12)


def test_ned_differs_from_the_suite_s_function_where_a_cluster_is_several_code_points_or_a_group_several_elements():
    reference, output = "été", "ete"               # two letters with a combining mark
    (ours,) = native("omnidocbench-edit-element").score(ElementGroup((reference,), output))
    assert (ours["s"] + ours["d"] + ours["i"], ours["m"]) == (2, 3)             # two clusters of three
    assert suite_edit_distance(reference, output) == pytest.approx(2 / 5)       # two code points of five
    rows = native("omnidocbench-edit-element").score(ElementGroup(("The quick", "brown fox"), "The quiek brown fox"))
    errors, m = sum(r["s"] + r["d"] + r["i"] for r in rows), sum(r["m"] for r in rows)
    assert (errors, m) == (1, 19) and errors / m == pytest.approx(
        suite_edit_distance("The quick brown fox", "The quiek brown fox"))      # pooled, the group as one sample
    assert [r["m"] for r in rows] == [10, 9]                                    # but divided element by element


@pytest.mark.parametrize("reference,output", [p for p in PAIRS if p[0] or p[1]])
def test_the_text_edit_distance_is_the_suite_s_on_every_pair(reference, output):
    ours = native("omnidocbench-edit-text").score(TextPair(reference, output))
    assert (ours["s"] + ours["d"] + ours["i"]) / ours["m"] == pytest.approx(suite_edit_distance(reference, output),
                                                                         abs=1e-12)
    assert ours["s"] + ours["d"] + ours["i"] == Levenshtein.distance(output, reference)


def test_the_text_edit_distance_differs_from_the_suite_s_on_an_illegible_character_only():
    assert native("omnidocbench-edit-text").score(TextPair("", ""))["m"] == 0          # no value, as the suite's
    ours = native("omnidocbench-edit-text").score(TextPair("sh\ufffdp ahoy", "ship ahoy"))
    assert (ours["s"] + ours["d"] + ours["i"], ours["m"]) == (0, 8)          # the illegible character: in neither
    assert suite_edit_distance("sh\ufffdp ahoy", "ship ahoy") == pytest.approx(1 / 9)


def test_order_edit_is_the_suite_s_edit_distance_of_the_two_orders():
    rnd = random.Random(7)
    for _ in range(200):
        k = rnd.randint(1, 12)
        positions = tuple(rnd.sample(range(k), k))
        ours = native("omnidocbench-edit-order").score(Order(positions))
        truth_order = list(range(k))
        output_order = sorted(range(k), key=lambda i: (positions[i], i))
        assert ours["order_edits"] / ours["order_len"] == pytest.approx(
            suite_edit_distance(truth_order, output_order), abs=1e-12)


# ------------------------------------------------------------------------------------------ order-kendall
def test_order_kendall_is_half_of_one_minus_tau_where_the_output_ties_nothing():
    rnd = random.Random(1)
    checked = 0
    for _ in range(300):
        k = rnd.randint(2, 12)
        positions = tuple(rnd.sample(range(k), k))
        ours = native("kendall-tau-order").score(Order(positions))
        tau = stats.kendalltau(range(k), positions).statistic
        assert ours["order_discordant"] / ours["order_pairs"] == pytest.approx((1 - tau) / 2, abs=1e-12)
        checked += 1
    assert checked == 300


def test_order_kendall_with_ties_is_no_quantity_of_the_public_function():
    positions = (0, 0, 1, 0)                                    # three elements merged into one output element
    ours = native("kendall-tau-order").score(Order(positions))
    assert (ours["order_discordant"], ours["order_pairs"]) == (1, 3)            # ties count as neither
    tau = stats.kendalltau(range(4), positions).statistic                       # tau-b: another denominator
    assert (1 - tau) / 2 != pytest.approx(1 / 3, abs=1e-6)


if __name__ == "__main__":
    raise SystemExit(pytest.main([*(sys.argv[1:] or [__file__]), "-q", "-p", "no:cacheprovider"]))
