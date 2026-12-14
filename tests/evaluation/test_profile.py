"""The page profile (``linecaster.evaluation.profile``): each dimension on transcriptions built by hand, in several
scripts; its values as page values."""
from __future__ import annotations

import pytest

from linecaster.data import Page
from linecaster.data.refs import span
from linecaster.data.transcription import Annotator, Cell, Formula, Link, Source, Table, Transcription
from linecaster.evaluation.profile import PROFILE, page_profile, profile_value


def truth(*regions: tuple[str, str, list[str]], language: str | None = None) -> Transcription:
    """A ground truth of regions ``(id, role, lines' texts)``; a region id ``""`` holds lines without a region."""
    t = Transcription(source=Source(kind="ground_truth"))
    a = t.add_annotator(Annotator(step="import", name="test", kind="human"))
    for rid, role, texts in regions:
        if rid:
            t.add_region(a, rid, role=role)
        for n, text in enumerate(texts):
            t.add_line(a, f"{rid or 'free'}_l{n}", region=rid or None, text=text)
    if language:
        t.classify(a, "", "language", language)
    return t


def test_the_profile_has_every_dimension_in_order():
    got = page_profile(truth(("p", "paragraph", ["A plain page of text."])), "en")
    assert list(got) == list(PROFILE)
    assert got == {"blank": False, "picture_only": False, "data_tables": 0, "formulas": 0, "footnotes": 0,
                   "digit_share": 0.0, "other_script_characters": 0, "long_tail_characters": 0}


def test_a_blank_page_has_no_text_no_picture_and_no_formula():
    assert page_profile(truth())["blank"] is True
    assert page_profile(truth(("p", "paragraph", ["", "  "])))["blank"] is True
    assert page_profile(truth(("s", "separator", [])))["blank"] is True          # a rule across the page: not shown
    assert page_profile(truth(("f", "picture", [])))["blank"] is False
    assert page_profile(truth(("h", "page_number", ["12"])))["blank"] is False   # a page number is text
    t = truth(("p", "paragraph", ["struck"]))
    t.classify(0, "p", "status", "removed")                                       # text the rendering leaves out
    assert page_profile(t)["blank"] is True


def test_a_picture_only_page_has_a_picture_and_no_body_text_of_its_own():
    assert page_profile(truth(("f", "picture", [])))["picture_only"] is True
    plate = truth(("h", "header", ["PLATE IV."]), ("f", "picture", ["Fig. 2"]), ("c", "caption", ["The harbor."]),
                  ("k", "credit", ["Engraved by A. Smith"]), ("n", "page_number", ["44"]))
    assert page_profile(plate)["picture_only"] is True
    assert page_profile(truth(("m", "chart", [])))["picture_only"] is True
    assert page_profile(truth(("f", "picture", []), ("p", "paragraph", ["Text beside it."])))["picture_only"] is False
    assert page_profile(truth(("f", "picture", []), ("", "", ["A line of no region."])))["picture_only"] is False
    assert page_profile(truth(("p", "paragraph", ["Only text."])))["picture_only"] is False
    assert page_profile(truth())["picture_only"] is False


def _table(target: str, rows: list[list[str]]) -> Table:
    cells = [Cell(start_row=i, end_row=i + 1, start_col=j, end_col=j + 1, text=s)
             for i, row in enumerate(rows) for j, s in enumerate(row)]
    return Table(annotator=0, target=target, num_rows=len(rows), num_cols=max(len(r) for r in rows), cells=cells)


def test_data_tables_formulas_and_footnotes_are_counted():
    t = truth(("t1", "table", ["Schools Teachers", "University 13", "College 9"]), ("t2", "table", ["a"]),
              ("m", "formula", ["E = mc2"]), ("p", "paragraph", ["where x2 is small.1"]),
              ("n1", "footnote", ["1 A note."]), ("n2", "endnote", ["2 Another."]))
    t.tables += [_table("t1", [["Schools", "Teachers"], ["University", "13"], ["College", "9"]]),
                 _table("t2", [["a"], ["b"], ["c"]])]                              # one column: layout
    t.formulas += [Formula(annotator=0, target="m", latex="E = mc^2"),
                   Formula(annotator=0, target=span("p_l0", 6, 8), latex="x^2")]
    t.links.append(Link(annotator=0, kind="note_of", source="n1", target=span("p_l0", 18, 19)))
    got = page_profile(t, "en")
    assert (got["data_tables"], got["formulas"], got["footnotes"]) == (1, 2, 3)


def test_the_share_of_digits_is_over_the_characters_that_are_not_spaces():
    assert page_profile(truth(("p", "paragraph", ["12 ab", "3 c"])))["digit_share"] == 0.5
    assert page_profile(truth(("p", "paragraph", ["٣٤ اب"])))["digit_share"] == 0.5     # any script's decimal digits
    assert page_profile(truth(("p", "paragraph", ["ⅣⅦ ab"])))["digit_share"] == 0.0     # roman numerals are not
    assert page_profile(truth())["digit_share"] == 0.0


def test_letters_of_another_script_than_the_language_s():
    latin_greek = truth(("p", "paragraph", ["The word λόγος means reason, 1 + 1."]))
    assert page_profile(latin_greek, "en")["other_script_characters"] == 5
    assert page_profile(latin_greek, "el")["other_script_characters"] == 18          # the Latin letters
    # without a language: the letters outside the page's dominant script
    assert page_profile(latin_greek)["other_script_characters"] == 5
    japanese = truth(("p", "paragraph", ["日本語のテキストと English"]), language="ja")
    assert page_profile(japanese)["other_script_characters"] == 7                    # Han and both kana are its own
    assert page_profile(truth(("p", "paragraph", ["日本語のテキスト"])))["other_script_characters"] == 0


def test_a_passage_s_own_language_does_not_exempt_its_letters_of_another_script():
    """The page's language decides what another script is: a quotation counts whether the source marked it or not."""
    unmarked = truth(("p", "paragraph", ["The word λόγος means reason."]), ("q", "paragraph", ["Ἐν ἀρχῇ ἦν ὁ λόγος"]),
                     language="en")
    marked = truth(("p", "paragraph", ["The word λόγος means reason."]), ("q", "paragraph", ["Ἐν ἀρχῇ ἦν ὁ λόγος"]),
                   language="en")
    marked.classify(0, span("p_l0", 9, 14), "language", "el")
    marked.classify(0, "q", "language", "el")
    assert page_profile(unmarked)["other_script_characters"] == 19
    assert page_profile(marked)["other_script_characters"] == 19
    # the page's own language holds before the one given; the one given holds where the page records none
    assert page_profile(marked, "el")["other_script_characters"] == 19
    regions_only = truth(("p", "paragraph", ["The word means reason."]), ("q", "paragraph", ["Ἐν ἀρχῇ ἦν ὁ λόγος"]))
    regions_only.classify(0, "p", "language", "en")
    regions_only.classify(0, "q", "language", "el")
    assert page_profile(regions_only, "en")["other_script_characters"] == 14
    assert page_profile(regions_only, "el")["other_script_characters"] == 18


def test_long_tail_letters_are_judged_in_their_passage_s_language():
    t = truth(("p", "paragraph", ["He wrote бѣ and λόγος."]), ("q", "paragraph", ["Εν αρχή ην ο λόγος"]), language="en")
    assert page_profile(t)["long_tail_characters"] == 0               # unmarked: other scripts, not judged
    t.classify(0, span("p_l0", 9, 11), "language", "ru")
    t.classify(0, "q", "language", "el")
    got = page_profile(t)
    assert got["long_tail_characters"] == 1                          # the yat, as Russian; the Greek is usual Greek
    assert got["other_script_characters"] == 2 + 5 + 14              # and all of it is another script on the page


def test_long_tail_letters_are_those_outside_the_language_s_exemplar_characters():
    english = truth(("p", "paragraph", ["Bleſſed café, naïve Æsop; x̄ and 12."]))
    assert page_profile(english, "en")["long_tail_characters"] == 3                  # two long s and x with macron
    assert page_profile(english, "en-Latf")["long_tail_characters"] == 3             # a tag falls back to its language
    russian = truth(("p", "paragraph", ["Въ началѣ бѣ Слово, и Слово бѣ къ Богу"]), language="ru")
    assert page_profile(russian)["long_tail_characters"] == 3                        # pre-reform yat
    chinese = truth(("p", "paragraph", ["天地玄黃𠀀"]), language="zh")
    assert page_profile(chinese)["long_tail_characters"] == 1                        # a rare character
    # letters of other scripts are counted there, not here
    assert page_profile(truth(("p", "paragraph", ["word λόγος"])), "en")["long_tail_characters"] == 0


def test_without_a_language_cldr_describes_long_tail_letters_are_not_judged():
    t = truth(("p", "paragraph", ["Gallia est omnis divisa in partes tres"]))
    assert page_profile(t)["long_tail_characters"] is None
    assert page_profile(t, "la")["long_tail_characters"] is None                     # CLDR has no exemplars for Latin
    assert page_profile(t, "la")["other_script_characters"] == 0                     # but it lists its script
    assert page_profile(truth(), "en")["long_tail_characters"] is None               # no letter to judge


def test_profile_values_as_page_values():
    p = {"blank": True, "picture_only": False, "data_tables": 2, "formulas": 0, "digit_share": 0.25,
         "long_tail_characters": None}
    assert [profile_value(p, d) for d in ("blank", "picture_only", "data_tables", "formulas")] == ["yes", "no", "yes",
                                                                                                 "no"]
    assert profile_value(p, "digit_share") == "0.2" and profile_value({"digit_share": 1.0}, "digit_share") == "1.0"
    assert profile_value({"digit_share": 0.3}, "digit_share") == "0.3"
    assert profile_value(p, "long_tail_characters") is None and profile_value(None, "blank") is None
    with pytest.raises(ValueError, match="not a dimension"):
        profile_value(p, "density")


def test_a_ground_truth_page_answers_profile_dimensions():
    from linecaster.evaluation.strata import page_values as summary_values
    from linecaster.evaluation.truth import page_values

    page = Page(page_id="library.test_item1_0001", item_id="library.test_item1",
                transcriptions={"ground_truth": truth(("p", "paragraph", ["Bleſſed 1234"]))})
    assert page_values(page, "profile.blank") == "no"
    assert page_values(page, "profile.digit_share") == "0.3"
    assert page_values(page, "profile.long_tail_characters") is None
    assert page_values(page, "profile.long_tail_characters", language="en") == "yes"
    summary = {"profile": page_profile(page.transcriptions["ground_truth"], "en"), "stratum": "numeric"}
    assert summary_values(summary, "profile.long_tail_characters") == ["yes"]
    assert summary_values(summary, "stratum") == ["numeric"]
    assert summary_values({}, "profile.blank") == ["unrecorded"] and summary_values({}, "stratum") == ["unrecorded"]


def test_the_page_s_language_and_where_it_comes_from():
    from linecaster.evaluation.profile import page_language, passage_languages

    t = truth(("p", "paragraph", ["The word λόγος."]), ("q", "paragraph", ["Εν αρχή"]))
    assert page_language(t) == (None, "none") and page_language(t, "en") == ("en", "given")
    t.classify(0, "q", "language", "el")
    t.classify(0, span("p_l0", 9, 14), "language", "grc")
    assert page_language(t, "en") == ("en", "given")                  # a passage's language is not the page's
    assert passage_languages(t) == ["el", "grc"]
    t.classify(0, "", "language", "de")
    assert page_language(t, "en") == ("de", "recorded") and passage_languages(t) == ["el", "grc"]
