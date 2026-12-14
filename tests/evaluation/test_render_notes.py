"""The notes layer in a benchmark's texts and elements: after the body, where a page prints its footnotes."""
from linecaster.catalog.registry import rendering_policy
from linecaster.data import Annotator, Source, Transcription
from linecaster.data.policy import DEFAULT_POLICY
from linecaster.evaluation.elements import elements
from linecaster.evaluation.render import notes_last, text


def transcription_of(regions) -> Transcription:
    """A page of ``regions`` ((role, lines)), top to bottom in that order."""
    t = Transcription(source=Source(image_width=1000, image_height=2000))
    a = t.add_annotator(Annotator(step="layout", name="test"))
    y = 0
    for n, (role, lines) in enumerate(regions):
        t.add_region(a, f"r{n}", [0, y, 900, 30 * len(lines)], role=role)
        for k, line in enumerate(lines):
            t.add_line(a, f"r{n}l{k}", [0, y, 900, 30], region=f"r{n}", text=line)
            y += 30
        y += 30
    return t


def _page():
    """A page as a ground truth lists it: head, a paragraph, its footnote, a second paragraph, the page number."""
    return transcription_of([("header", ["HEAD"]), ("paragraph", ["first one", "goes on"]), ("footnote", ["1 a note"]),
                             ("paragraph", ["second"]), ("footnote_continued", ["and its end"]),
                             ("page_number", ["12"])])


def test_notes_follow_the_last_item_of_the_body_in_their_own_order():
    items = [("furniture", "h"), ("body", "a"), ("notes", "n1"), ("body", "b"), ("notes", "n2"), ("furniture", "f")]
    assert [x for _, x in notes_last(items, lambda i: i[0])] == ["h", "a", "b", "n1", "n2", "f"]
    plain = [("body", "a"), ("furniture", "f")]
    assert notes_last(plain, lambda i: i[0]) is plain
    only = [("notes", "n"), ("furniture", "f")]                    # no body to follow: as the order has them
    assert notes_last(only, lambda i: i[0]) is only


def test_the_default_policy_leaves_footnotes_where_the_reading_order_has_them():
    t = _page()
    assert text(t, "full", DEFAULT_POLICY).split("\n") == ["HEAD", "first one", "goes on", "1 a note", "second",
                                                         "and its end", "12"]
    assert [e.content for e in elements(t)][2] == "1 a note"


def test_footnotes_last_puts_them_after_the_body_in_both_texts_and_among_the_elements():
    t, policy = _page(), rendering_policy("page-layers-footnotes-last")
    assert text(t, "full", policy).split("\n") == ["HEAD", "first one", "goes on", "second", "1 a note",
                                                 "and its end", "12"]
    assert text(t, "body", policy).split("\n") == ["first one", "goes on", "second", "1 a note", "and its end"]
    es = elements(t, policy)
    assert [e.index for e in es] == list(range(len(es)))
    assert [(e.role, e.layer) for e in es][-3:] == [("footnote", "notes"), ("footnote_continued", "notes"),
                                                   ("page_number", "furniture")]


def test_a_page_with_its_footnotes_at_the_foot_scores_as_one_that_lists_them_beside_their_passage():
    listed = _page()
    printed = transcription_of([("header", ["HEAD"]), ("paragraph", ["first one", "goes on"]), ("paragraph", ["second"]),
                                ("footnote", ["1 a note"]), ("footnote_continued", ["and its end"]),
                                ("page_number", ["12"])])
    policy = rendering_policy("page-layers-footnotes-last")
    assert text(listed, "full", policy) == text(printed, "full", policy)
    assert text(listed, "full", DEFAULT_POLICY) != text(printed, "full", DEFAULT_POLICY)
