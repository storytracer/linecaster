"""Two transcriptions of one edition compared word by word (``linecaster.evaluation.comparison``): the alignment, the
classes of small differences, the edition test, large differences, the record, and the normalizations ``ae-oe`` and
``primes``, on texts written for these tests."""
import json

import pyarrow.parquet as pq
import pytest

from linecaster.catalog.registry import catalog
from linecaster.data import Annotator, Transcription
from linecaster.data.page import Page
from linecaster.evaluation.comparison import alignment_anchors, classify, compare, opcodes, words, write

WORDS = ("the quick brown fox jumps over a lazy dog while seven bright stars rise above the quiet hills of an old "
         "country where rivers run slowly to the wide grey sea and every evening birds sing their long songs").split()


def page(pid: str, text: str, seq: int, role: str = "paragraph") -> Page:
    t = Transcription()
    who = t.add_annotator(Annotator(kind="human", step="transcription", name="example"))
    regions = []
    for k, block in enumerate(text.split("\n\n")):
        rid = f"r{k}"
        t.add_region(who, rid, role=role if k == 0 else "paragraph")
        t.add_line(who, f"{rid}_l0", region=rid, text=block)
        regions.append(rid)
    t.add_order(who, regions, [f"{r}_l0" for r in regions])
    return Page(page_id=pid, item_id="example", sequence=seq, transcriptions={"ground_truth": t})


def pages(chunks: list[list[str]], prefix: str) -> list[Page]:
    return [page(f"{prefix}{k}", " ".join(c), k) for k, c in enumerate(chunks)]


def split(ws: list[str], sizes: list[int]) -> list[list[str]]:
    out, i = [], 0
    for n in sizes:
        out.append(ws[i:i + n])
        i += n
    return out


def test_words_and_anchors():
    assert words("It's a dog's life—don't stop. 1,234!") == ["It's", "a", "dog's", "life", "don't", "stop", "1", "234"]
    # combining marks belong to their word: casefolding writes some precomposed letters with them
    assert words("ὔστερα".casefold()) == ["ὔστερα".casefold()]
    assert words("nai\u0308ve") == ["nai\u0308ve"]
    a = "a b c d e f g h".split()
    b = "x a b c d e f g h".split()
    assert alignment_anchors(a, b, 3) == [(0, 1), (1, 2), (2, 3), (3, 4), (4, 5), (5, 6)]
    assert ("insert", 0, 0, 0, 1) in opcodes(a, b, 3)
    # an n-gram twice on one side is no anchor
    assert alignment_anchors("a b a b".split(), "a b".split(), 2) == []


@pytest.mark.parametrize("a, b, before, after, cls", [
    (["1834"], ["1843"], ("", ""), ("", ""), "numbers_math"),
    (["e"], ["c"], ("", ""), ("", ""), "letters"),
    (["i"], [], ("", ""), ("", ""), "word_missing_or_extra"),          # "i" is a word, case-insensitively
    (["to", "day"], ["today"], ("", ""), ("", ""), "join_split"),
    (["de"], ["depends"], ("", ""), ("pends", "the"), "page_divided"),
    (["fore"], ["foreground"], ("", ""), ("ground", "is"), "page_divided"),
    (["naïve"], ["naive"], ("", ""), ("", ""), "diacritics"),
    (["dogs"], ["dog's"], ("", ""), ("", ""), "join_split"),             # apostrophes aside, the same
    (["dog"], ["dogs"], ("", ""), ("", ""), "apostrophe_plural"),
    (["house"], ["horse"], ("", ""), ("", ""), "word_substitution"),
    (["illustration"], [], ("", ""), ("", ""), "word_missing_or_extra"),
])
def test_classes(a, b, before, after, cls):
    assert classify(a, b, before, after) == cls


def test_markers_are_a_class_only_where_named():
    assert classify(["Illustration"], [], markers=frozenset({"illustration"})) == "markers"


def test_the_same_edition_and_its_differences():
    ws = WORDS * 3                                       # 3 x 40 words; n-grams repeat, so the test uses unique ones
    ws = [f"{w}{k // len(WORDS)}" if k % 7 == 0 else w for k, w in enumerate(ws)]
    sizes = [12] * 10
    a = pages(split(ws, sizes), "a")
    changed = list(ws)
    changed[30] = "Elephant"                             # a substitution on a's third page
    del changed[60]                                      # a word missing on the sixth
    b = pages(split(changed, [12] * 9 + [11]), "b")
    r = compare(a, b, strategy="reading")
    s = r.summary
    assert s["verdict"] == "same edition" and s["breaks"] == 9 and s["breaks_land"] == 1.0
    assert s["substantive"] == 2 and s["large"] == 0
    subs = {(d["page_id"], d["cls"], d["a"], d["b"]) for d in r.differences}
    assert ("a2", "word_substitution", ws[30].casefold(), "elephant") in subs
    assert ("a5", "word_missing_or_extra", ws[60].casefold(), "") in subs
    by_page = {p["page_id"]: p for p in r.pages}
    assert by_page["a2"]["substantive"] == 1 and by_page["a0"]["equal"] == 12
    assert r.record["policy"]["id"] == "editions"
    assert r.record["policy"]["sha256"] == catalog().comparison("editions").sha256
    assert r.record["strategy"]["sha256"] == catalog().strategy("reading").sha256


def test_another_setting_and_too_few_pages():
    ws = [f"{w}{k}" for k, w in enumerate(WORDS * 3)]   # every word unique
    a = pages(split(ws, [12] * 10), "a")
    other = pages(split(ws, [7] + [12] * 9 + [5]), "b")  # the same text set on other pages
    assert compare(a, other).summary["verdict"] == "same text, other setting"
    few = pages(split(ws, [60, 60]), "b")
    assert compare(a, few).summary["verdict"] == "same text, no page test"
    unrelated = pages([[f"x{k}" for k in range(100)]] * 1, "b")
    assert compare(a, unrelated).summary["verdict"] == "other text"


def test_a_large_difference_and_text_outside_a():
    ws = [f"{w}{k}" for k, w in enumerate(WORDS * 3)]
    a = pages(split(ws, [12] * 10), "a")
    b_words = ["licence"] * 20 + ws[:50] + ws[58:] + ["more"] * 10      # 8 words missing: a large difference
    b = pages([b_words], "b")
    r = compare(a, b)
    assert len(r.large) == 1 and r.large[0]["a_words"] == 8 and r.large[0]["b_words"] == 0
    assert r.summary["small"] == 0                         # b's words before a's first and after its last are none
    assert sum(p["large"] for p in r.pages) == 8


def test_the_running_text_leaves_notes_out():
    a = [page("a0", "Body text of the page here and more of it to read.\n\nA footnote.", 0)]
    a[0].transcriptions["ground_truth"].classify(0, "r1", "role", "footnote")
    b = [page("b0", "Body text of the page here and more of it to read.", 0)]
    assert compare(a, b).summary["small"] == 0


def test_the_normalizations_for_comparing():
    c = catalog()
    assert c.strategy("ae-oe").text("Æsop's fœtus æ") == "Aesop's foetus ae"
    assert c.strategy("primes").text("5′ 6″ F′t") == "5' 6\" F't"
    assert c.strategy("reading+primes").text("F″") == "f''"          # NFKC writes ″ as two primes
    with pytest.raises(Exception):
        c.strategy("ae-oe", use="output")


def test_written_as_parquet_with_its_record(tmp_path):
    ws = [f"{w}{k}" for k, w in enumerate(WORDS * 2)]
    a = pages(split(ws, [20] * 4), "a")
    b = pages(split(ws[:30] + ["odd"] + ws[31:], [20] * 4), "b")
    written = write(compare(a, b), tmp_path)
    assert {p.name for p in written} == {"comparison.json", "pages.parquet", "differences.parquet", "large.parquet"}
    rec = json.loads((tmp_path / "comparison.json").read_text())
    assert rec["schema"] == "linecaster.comparison-record/1" and rec["summary"]["substantive"] == 1
    t = pq.read_table(tmp_path / "differences.parquet")
    assert t.num_rows == 1 and b"linecaster" in t.schema.metadata
    assert pq.read_table(tmp_path / "large.parquet").num_rows == 0


def test_the_command_compares_page_records_with_an_html_edition(tmp_path, capsys):
    """``linecaster transcriptions compare``: page records against an HTML edition read with its conventions."""
    from linecaster.cli import main
    from linecaster.data.page import PAGE_SCHEMA

    ws = [f"{w}{k}" for k, w in enumerate(WORDS * 3)]
    chunks = split(ws, [12] * 10)
    truth = tmp_path / "truth"
    truth.mkdir()
    with open(truth / "pages.jsonl", "w") as fh:
        for p in reversed(pages(chunks, "a")):                    # the order of the file is not the pages'
            fh.write(json.dumps({"schema": PAGE_SCHEMA, "id": p.page_id, "text": "", "page": p.record()}) + "\n")
    body = "".join(f'<p><span class="pagenum">[Pg {k + 1}]</span>{" ".join(c)}</p>' for k, c in enumerate(chunks))
    edition = tmp_path / "book.html"
    edition.write_text(f"<html><body><h1>Front</h1>{body}</body></html>")
    out = tmp_path / "out"
    main(["transcriptions", "compare", str(truth), str(edition), str(out), "--b-conventions",
          "distributed-proofreaders"])
    assert "same edition" in capsys.readouterr().out
    rec = json.loads((out / "comparison.json").read_text())
    assert rec["b"]["sources"][0]["conventions"] == "gutenberg>distributed-proofreaders"
    assert rec["b"]["sources"][0]["conventions_sha256"] == catalog().conventions("distributed-proofreaders").sha256
    assert rec["summary"]["breaks"] == 10 and rec["summary"]["breaks_land"] == 1.0
    with pytest.raises(SystemExit):
        main(["transcriptions", "compare", str(truth), str(edition), str(out)])     # an edition needs conventions
