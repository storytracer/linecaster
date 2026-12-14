"""Tree-edit-distance similarity of tables (``linecaster.evaluation.teds``): Zhang–Shasha's distance, TEDS and TEDS-S
from a table's cells."""
from __future__ import annotations

import pytest

pytest.importorskip("rapidfuzz")

from linecaster.data.transcription import Cell, Table  # noqa: E402
from linecaster.evaluation.teds import Node, distance, teds, tree  # noqa: E402


def _table(rows: list[list[str]], spans: dict | None = None) -> Table:
    cells = []
    for i, row in enumerate(rows):
        col = 0
        for text in row:
            r, c = (spans or {}).get((i, col), (1, 1))
            cells.append(Cell(start_row=i, end_row=i + r, start_col=col, end_col=col + c, text=text))
            col += c
    return Table(annotator=0, target="", num_rows=len(rows), num_cols=max(c.end_col for c in cells), cells=cells)


def test_zhang_shasha_gives_the_classic_example_s_distance():
    # f(d(a c(b)) e) against f(c(d(a b)) e): two edits (Zhang and Shasha, 1989)
    def node(tag, *children):
        return Node(tag, children=list(children))

    a = node("f", node("d", node("a"), node("c", node("b"))), node("e"))
    b = node("f", node("c", node("d", node("a"), node("b"))), node("e"))
    assert distance(a, b, lambda x, y: 0.0 if x.tag == y.tag else 1.0) == 2


def test_the_tree_is_one_row_per_starting_row_and_one_cell_per_cell():
    t = tree(_table([["a", "b"], ["c"]], spans={(1, 0): (1, 2)}))
    assert [len(r.children) for r in t.children] == [2, 1] and t.children[1].children[0].span == (1, 2)


def test_teds_is_one_for_equal_tables_and_less_for_other_cells_or_structure():
    truth = _table([["Name", "Year"], ["Ship", "1850"], ["Port", "1851"]])
    assert teds(truth, truth) == 1.0
    misread = _table([["Name", "Year"], ["Shop", "1850"], ["Port", "1851"]])
    assert 0.9 < teds(truth, misread) < 1.0 and teds(truth, misread, structure_only=True) == 1.0
    dropped = _table([["Name", "Year"], ["Ship", "1850"]])
    assert teds(truth, dropped) == pytest.approx(1 - 3 / 9)         # a row and its two cells of the nine nodes
                                                                    # below the table, as the reference counts
    merged = _table([["Name", "Year"], ["Ship 1850"], ["Port", "1851"]], spans={(1, 0): (1, 2)})
    assert teds(truth, merged, structure_only=True) < 1.0


def test_cell_contents_are_compared_as_the_caller_writes_them():
    truth, output = _table([["SHIP"]]), _table([["ship"]])
    assert teds(truth, output) < 1.0 and teds(truth, output, text=str.casefold) == 1.0


def test_the_distance_agrees_with_apted():
    apted = pytest.importorskip("apted")
    from apted.helpers import Tree

    def bracket(n: Node) -> str:
        return "{" + n.tag + "".join(bracket(c) for c in n.children) + "}"

    def node(tag, *children):
        return Node(tag, children=list(children))

    a = node("a", node("b", node("c"), node("d")), node("e"), node("f", node("g")))
    b = node("a", node("c"), node("b", node("d", node("e"))), node("g"))
    want = apted.APTED(Tree.from_text(bracket(a)), Tree.from_text(bracket(b))).compute_edit_distance()
    assert distance(a, b, lambda x, y: 0.0 if x.tag == y.tag else 1.0) == want


def _reference_teds(truth: Table, output: Table, text=lambda s: s, unit: str = "grapheme",
                    structure_only: bool = False) -> float:
    """TEDS computed the plain way: each pair of cells cut into its units and compared when the tree edit distance
    asks for it."""
    from rapidfuzz.distance import Levenshtein
    from uniseg.graphemecluster import grapheme_clusters

    def units(s):
        return list(s) if unit == "codepoint" else list(grapheme_clusters(s))

    def size(n):
        return 1 + sum(size(c) for c in n.children)

    a, b = tree(truth, text), tree(output, text)

    def rename(x, y):
        if x.tag != y.tag or x.span != y.span:
            return 1.0
        if structure_only or x.tag != "td":
            return 0.0
        ux, uy = units(x.content), units(y.content)
        m = max(len(ux), len(uy))
        return Levenshtein.distance(ux, uy) / m if m else 0.0

    n = max(size(a), size(b)) - 1                          # the nodes below the table
    return 1.0 - distance(a, b, rename) / n if n else 1.0


def test_the_score_is_the_same_with_the_cells_costs_computed_at_once():
    import random

    r = random.Random(11)
    alphabets = ["abcdefghij 0123456789.,", "äöüßéèñ ſæœ 12", "αβγδε λόγος 12", "日本語のテキスト表", "а̂е̂и̂ о́у́ бѣ 12",
                 "क्षि कि मा 12", "a\r\nb c‍ d"]

    def cell(alphabet):
        return "".join(r.choice(alphabet) for _ in range(r.randint(0, 14)))

    def table(alphabet, rows, cols):
        grid, spans = [], {}
        for i in range(rows):
            row, col = [], 0
            while col < cols:
                width = 2 if col + 1 < cols and r.random() < 0.15 else 1
                if width == 2:
                    spans[i, col] = (1, 2)
                row.append(cell(alphabet))
                col += width
            grid.append(row)
        return _table(grid, spans)

    def misread(t: Table, alphabet):
        cells = [c.model_copy(update={"text": "".join(ch if r.random() > 0.2 else r.choice(alphabet) for ch in c.text)})
                 for c in t.cells if r.random() > 0.1]
        return t.model_copy(update={"cells": cells or t.cells[:1]})

    checked = 0
    for alphabet in alphabets:
        for rows, cols in ((1, 1), (2, 3), (4, 4), (7, 5)):
            truth = table(alphabet, rows, cols)
            for output in (truth, misread(truth, alphabet), table(alphabet, rows + 1, cols), table(alphabet, 1, 1)):
                for unit in ("grapheme", "codepoint"):
                    for text in (lambda s: s, str.casefold):
                        assert teds(truth, output, text, unit) == _reference_teds(truth, output, text, unit)
                    assert teds(truth, output, structure_only=True) == _reference_teds(truth, output,
                                                                                       structure_only=True)
                    checked += 1
    assert checked == 7 * 4 * 4 * 2
    empty = Table(annotator=0, target="", num_rows=0, num_cols=0, cells=[])
    assert teds(empty, empty) == _reference_teds(empty, empty) and teds(truth, empty) == _reference_teds(truth, empty)


def test_ascii_text_is_cut_into_the_same_units_as_any_text():
    from uniseg.graphemecluster import grapheme_clusters

    from linecaster.evaluation.counts import units

    for text in ("", "plain text, 123", "a\r\nb", "a\rb\n", "tab\tand\x00nul\x7f", "é", "áb", "e\r\ń"):
        assert units(text) == list(grapheme_clusters(text)), repr(text)
    assert units("a\r\nb", "codepoint") == ["a", "\r", "\n", "b"]
