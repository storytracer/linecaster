"""The scorer: lanes on fixed strings, edit counts with the U+FFFD convention, the texts rendered under a policy,
role words and box-matched confusion, corpus rates and their bootstrap."""
from __future__ import annotations

import pytest

pytest.importorskip("rapidfuzz")

from linecaster.data import Annotator, Source, Transcription  # noqa: E402
from linecaster.evaluation import (confusion, edit_counts, normalize, rates, role_rates, score_page,  # noqa: E402
                                text, words)
from linecaster.evaluation.aggregate import spec  # noqa: E402


@pytest.mark.parametrize("lane,raw,want", [
    ("diplomatic", "  The  ſhip\n of\tSteers ", "The ſhip of Steers"),
    ("diplomatic", "Café", "Café"),
    ("reading", "The \u2018ſhip\u2019 \u2014 co-\noperative\u00ad", "the 'ship' - co- operative"),
    ("reading", "\u201cquoted\u201d \u2212 1", '"quoted" \u2212 1'),
    ("reading", "## A *b* <b>c</b> $x$ <Hand>", "a b c x <hand>"),
    ("reading", "ﬁne", "fine"),
    ("alnum-nonmark", "Hello, World! 3rd—ed.", "hello world 3rd ed"),
    ("alnum-nonmark", "a\ufffdc!", "a\ufffdc"),
    ("ascii-alnum", "The <b>Café</b>, 3rd—ſhip", "the caf 3rd hip"),
    ("alnum", "The <b>Café</b>, 3rd—ſhip", "the café 3rd ship"),
    ("alnum", "\ufb01ne Stra\u00dfe", "fine strasse"),
    ("alnum", "cafe\u0301 na\u0131\u0308ve", "café naı\u0308ve"),
    ("alnum", "\u1f08\u03b8\u1fc6\u03bd\u03b1\u03b9, x\u00b2", "\u1f00\u03b8\u1fc6\u03bd\u03b1\u03b9 x2"),
    ("alnum", "\u0939\u093f\u0928\u094d\u0926\u0940 \u092d\u093e\u0937\u093e", "\u0939\u093f\u0928\u094d\u0926\u0940 \u092d\u093e\u0937\u093e"),
    ("alnum", "a\ufffdc! $\\frac{a}{b}$ <br/>x", "a\ufffdc a b x"),
    ("alnum", "co\u00adop\u200bera", "coopera"),
    ("alnum", "x", "x"),
])
def test_lanes(lane, raw, want):
    assert normalize(raw, lane) == want


def test_alnum_nonmark_splits_words_at_combining_marks():
    assert normalize("\u0939\u093f\u0928\u094d\u0926\u0940", "alnum-nonmark") != "\u0939\u093f\u0928\u094d\u0926\u0940"


def test_the_default_lane_and_the_lane_names_from_before_0_10():
    """Lanes are comparison strategies of the catalog; a name from before 0.10 is the strategy that does the same,
    with a warning (reading@1 without its hyphen join: no dehyphenation by default)."""
    from linecaster.catalog.registry import EditionWarning
    from linecaster.evaluation import DEFAULT_LANE, lane

    assert DEFAULT_LANE == "diplomatic" == lane("diplomatic")
    for old, new in (("alnum@2", "alnum"), ("alnum@1", "alnum-nonmark"), ("reading@1", "reading"),
                     ("diplomatic@1", "diplomatic"), ("ascii-alnum@1", "ascii-alnum")):
        with pytest.warns(EditionWarning, match=old):
            assert lane(old) == new


def test_a_character_is_a_grapheme_cluster_unless_the_unit_says_code_point():
    """OCR-D counts grapheme clusters: a letter with a combining mark is one character, one error."""
    from linecaster.evaluation import edit_counts

    g, c = edit_counts("a\u0308bc", "abc"), edit_counts("a\u0308bc", "abc", unit="codepoint")
    assert (g.s, g.d, g.n) == (1, 0, 3) and (c.s, c.d, c.n) == (0, 1, 4)
    assert edit_counts("x\ufffd\u0301y", "xzy").errors == 0          # an illegible cluster counts nowhere


def test_an_unknown_lane_is_refused():
    with pytest.raises(KeyError):
        normalize("x", "nowhere")


def test_edit_counts():
    c = edit_counts("kitten", "sitting")
    assert (c.s, c.d, c.i, c.h, c.n) == (2, 0, 1, 4, 6) and c.cer == pytest.approx(3 / 6)
    assert edit_counts("abc", "") == edit_counts("abc", "") and edit_counts("abc", "").d == 3
    assert edit_counts("", "xy").i == 2 and edit_counts("", "").cer is None


def test_an_illegible_character_is_never_an_error_nor_counted():
    c = edit_counts("ab�d", "abxd")
    assert (c.s, c.d, c.i, c.h, c.n) == (0, 0, 0, 3, 3)
    assert edit_counts("ab�d", "abd").errors == 0        # deleted: free too
    assert edit_counts("ab�d", "abxyd").i == 1           # an extra character is still inserted


def _page(lines: list[tuple[str, str]], boxes: bool = True) -> Transcription:
    t = Transcription(source=Source(image_width=1000, image_height=1000))
    a = t.add_annotator(Annotator(step="layout", name="test"))
    for k, (role, s) in enumerate(lines):
        rid = f"r{k}"
        t.add_region(a, rid, [0, 100 * k, 1000, 90] if boxes else None, role=role)
        t.add_line(a, f"l{k}", region=rid, text=s)
    t.add_order(a, [r.id for r in t.regions], [ln.id for ln in t.lines])
    return t


def test_the_full_text_keeps_the_furniture_and_the_body_text_leaves_it_out():
    t = _page([("header", "THE HISTORY"), ("paragraph", "Body text."), ("page_number", "12")])
    assert text(t, "full") == "THE HISTORY\nBody text.\n12"
    assert text(t, "body") == "Body text."


def test_a_removed_region_is_in_no_text_and_illegible_spans_are_replaced():
    t = _page([("paragraph", "keep this"), ("paragraph", "drop this")])
    t.classify(0, "r1", "status", "removed")
    t.classify(0, "l0[5:7]", "status", "illegible")
    assert text(t, "full") == "keep \ufffd\ufffdis"


def test_a_formula_region_is_its_latex_in_reading_order_with_or_without_lines():
    """A layout's formula read by a formula model is ``$LaTeX$`` in place of what the line recogniser read; one
    without lines takes its place in the regions' order (before the next region's first line)."""
    from linecaster.data.transcription import Formula

    t = _page([("paragraph", "the equations"), ("formula", "F1 d . . . Fn"), ("paragraph", "where e denotes")])
    t.formulas.append(Formula(annotator=0, target="r1", latex="F_{1}dq_{1}+F_{n}dq_{n}"))
    t.add_region(0, "r3", [0, 250, 1000, 40], role="formula")              # no lines, before the last paragraph
    t.formulas.append(Formula(annotator=0, target="r3", latex=" p_{1}=\\frac{d\\epsilon}{dq} "))
    t.orders.clear()
    t.add_order(0, ["r0", "r1", "r3", "r2"], ["l0", "l1", "l2"])
    assert text(t, "full") == ("the equations\n$F_{1}dq_{1}+F_{n}dq_{n}$\n$p_{1}=\\frac{d\\epsilon}{dq}$\n"
                               "where e denotes")
    t.formulas.append(Formula(annotator=0, target="l0[4:9]", latex="x"))  # an inline formula: the line's own text
    assert text(t, "body").startswith("the equations\n")


def test_a_page_is_in_every_slice_its_ground_truth_meets():
    from linecaster.data.transcription import Cell, Formula, Table
    from linecaster.evaluation.slices import page_slices

    t = _page([("paragraph", "Body text."), ("table", "x")])
    assert page_slices(t) == ["plain"]
    grid = [Cell(start_row=r, end_row=r + 1, start_col=c, end_col=c + 1, text=f"cell {r}{c}")
            for r in range(3) for c in range(2)]
    t.tables.append(Table(annotator=0, target="r1", num_rows=3, num_cols=2, cells=grid))
    assert page_slices(t) == ["tables"]                                  # a data table: 3 x 2 cells of text
    t.formulas.append(Formula(annotator=0, target="l0[0:4]", latex="x"))
    assert page_slices(t) == ["tables", "formulas"]


def test_score_page_counts_each_text_and_lane_by_each_scorer_and_the_roles():
    truth = _page([("header", "THE HISTORY"), ("paragraph", "The ship sailed."), ("page_number", "12")])
    out = _page([("paragraph", "THE HISTORY"), ("paragraph", "The shjp sailed."), ("footer", "12")])
    got = score_page(truth, out, lanes=("diplomatic", "alnum-nonmark"), scorers=("ocrd-cer", "ocrd-bag-of-words"), texts=("full", "body"))
    assert len(got["rows"]) == 2 * 2 * 2                                  # one per text, lane and scorer
    assert all(r["slot"] == "text" and "unit" not in r and "words" not in r for r in got["rows"])
    rows = {(r["text"], r["lane"]): r for r in got["rows"] if r["scorer"] == "ocrd-cer"}
    assert rows[("full", "diplomatic")]["s"] == 1 and set(rows[("full", "diplomatic")]) >= set("sdihn")
    assert "words_true" not in rows[("full", "diplomatic")]              # a row holds its own scorer's values
    assert rows[("body", "diplomatic")]["i"] == len("THE HISTORY\n")      # its head read as body text
    bag = {(r["text"], r["lane"]): r for r in got["rows"] if r["scorer"] == "ocrd-bag-of-words"}
    # full: THE HISTORY The ship sailed 12 against THE HISTORY The shjp sailed 12: ship and shjp differ
    assert {k: v for k, v in bag[("full", "diplomatic")].items() if k.startswith("words_")} == {
        "words_true": 6, "words_output": 6, "words_both": 5, "words_differing": 2}
    assert got["roles"]["header"] == {"true": 2, "output": 0, "both": 0}
    assert got["roles"]["paragraph"]["output"] == 5
    conf = {(c["role_true"], c["role_output"]): c["count"] for c in got["confusion"]}
    assert conf == {("header", "paragraph"): 1, ("paragraph", "paragraph"): 1, ("page_number", "footer"): 1}


def test_score_page_without_scorers_has_no_rows_but_the_page_s_summaries():
    """linecaster prescribes no metric: nothing is counted that no scorer was named for."""
    truth = _page([("header", "THE HISTORY"), ("paragraph", "The ship sailed.")])
    got = score_page(truth, truth, texts=("full", "body"))
    assert got["rows"] == [] and got["roles"]["header"] == {"true": 2, "output": 2, "both": 2}


def test_a_scorer_may_be_given_as_a_measure_with_its_scorer_or_as_an_id():
    from linecaster.evaluation.scorers import Cer

    truth, out = _page([("paragraph", "q\u0308bc")]), _page([("paragraph", "qbc")])    # no composed form
    (full, _body) = score_page(truth, out, scorers=[("mine", Cer(unit="codepoint"))], texts=("full", "body"))["rows"]
    assert (full["measure"], full["scorer"], full["s"], full["d"], full["n"]) == ("mine", None, 0, 1, 4)
    (full, _body) = score_page(truth, out, scorers=("ocrd-cer-codepoint",), texts=("full", "body"))["rows"]
    assert (full["scorer"], full["d"], full["n"]) == ("ocrd-cer-codepoint", 1, 4)
    (full, _body) = score_page(truth, out, scorers=("ocrd-cer",), texts=("full", "body"))["rows"]
    assert (full["s"], full["d"], full["n"]) == (1, 0, 3)                # a grapheme cluster: one substitution


def test_a_failed_page_counts_as_empty():
    truth = _page([("paragraph", "abc")])
    (full, body) = score_page(truth, None, scorers=("ocrd-cer",), texts=("full", "body"))["rows"]
    assert full["d"] == 3 and full["n"] == 3


def test_confusion_without_boxes_is_empty_and_unmatched_regions_count_against_none():
    assert confusion(_page([("paragraph", "a")], boxes=False), _page([("paragraph", "a")], boxes=False)) == []
    t = _page([("paragraph", "a")])
    assert confusion(t, Transcription()) == [{"role_true": "paragraph", "role_output": "none", "count": 1}]


def test_words_drop_punctuation_and_illegible_words_and_follow_the_lane():
    assert words("The ship, the SHIP; sh�p.", "alnum") == {"the": 2, "ship": 2}         # alnum folds case
    assert words("The ship, the SHIP; sh�p.") == {"The": 1, "ship": 1, "the": 1, "SHIP": 1}   # diplomatic keeps it


def test_macro_pooling_is_the_mean_of_the_pages_rates_and_clusters_are_resampled_whole():
    # two pages: 1 error in 10, 3 in 2 (two rows); a page with nothing to divide by counts for neither pooling
    recs = [{"page_id": "a", "item_id": "x", "s": 1, "d": 0, "i": 0, "n": 10},
            {"page_id": "b", "item_id": "x", "s": 1, "d": 0, "i": 0, "n": 1},
            {"page_id": "b", "item_id": "x", "s": 2, "d": 0, "i": 0, "n": 1},
            {"page_id": "c", "item_id": "y", "s": 0, "d": 0, "i": 0, "n": 0}]
    cer = spec("ocrd-cer", "cer")
    assert rates(recs, cer, resamples=0, pooling="micro") == {"value": pytest.approx(4 / 12), "n": 3}
    # n: the pages in the mean (those with a denominator), not the pages with rows
    assert rates(recs, cer, resamples=0, pooling="macro") == {"value": pytest.approx((0.1 + 1.5) / 2), "n": 2}
    with pytest.raises(TypeError, match="pooling"):
        rates(recs, cer, resamples=0)                                           # no default: the caller names it
    with pytest.raises(ValueError, match="pooling 'mean'"):
        rates(recs, cer, pooling="mean")
    # the default cluster is the item; a mapping of pages to the same clusters draws the same resamples
    by_item = rates(recs, cer, seed=3, resamples=100, pooling="micro")
    assert rates(recs, cer, seed=3, resamples=100, cluster_of={"a": "x", "b": "x", "c": "y"}, pooling="micro") == by_item
    assert rates(recs, cer, seed=3, resamples=100, cluster_of=lambda r: r["item_id"], pooling="micro") == by_item
    # one cluster: every resample is the whole set
    one = rates(recs, cer, seed=3, resamples=100, cluster_of=lambda r: "all", pooling="macro")
    assert one["lo"] == one["hi"] == one["value"]


def test_corpus_rates_pool_the_counts_and_the_bootstrap_is_deterministic():
    recs = [{"page_id": f"p{k}", "item_id": f"i{k % 3}", "s": k % 2, "d": 0, "i": 0, "h": 9, "n": 10,
             "words_true": 4, "words_output": 4, "words_both": 3, "words_differing": 2} for k in range(30)]
    cer = spec("ocrd-cer", "cer")
    assert cer == (("s", "d", "i"), ("n",))                               # the catalog entry's rate
    a = rates(recs, cer, seed=0, resamples=200, pooling="micro")
    assert a["value"] == pytest.approx(15 / 300) and a["n"] == 30
    assert a == rates(recs, cer, seed=0, resamples=200, pooling="micro") and a["lo"] <= a["value"] <= a["hi"]
    # the bag-of-words error: 30 x 2 differing words over 30 x (4 + 4) words of both texts = 60 / 240
    assert rates(recs, spec("ocrd-bag-of-words", "bag_of_words"), resamples=0, pooling="micro") == {"value": 0.25, "n": 30}
    assert rates(recs, (("words_both",), ("words_true",)), resamples=0, pooling="micro")["value"] == 0.75    # any rate of the values
    assert rates(recs, (("s",), 1), resamples=0, pooling="micro")["value"] == pytest.approx(15 / 30)           # a denominator of 1: a mean
    assert role_rates([{"header": {"true": 2, "output": 4, "both": 2}}]) == {"header": {"precision": 0.5,
                                                                                         "recall": 1.0}}
