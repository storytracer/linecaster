# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = [
#     # the scorer under test; its rapidfuzz extra computes the cells' edit distances
#     "linecaster[rapidfuzz]",
#     # what the reference implementation imports (its requirements.txt pins nothing): apted at the release before
#     # 1.1.0, the one the reference was written against
#     "apted==1.0.3",
#     "distance",
#     "lxml",
#     "tqdm",
#     "pytest>=8",
# ]
#
# [tool.uv.sources]
# linecaster = { path = "..", editable = true }
# ///
"""linecaster's table score (``linecaster.evaluation.teds``, the scorer ``Teds``) against the reference implementation
of TEDS (Zhong, ShafieiBavani and Jimeno Yepes, 2020): ``src/metric.py`` of the paper's repository at a pinned commit.

The reference is never copied into the repository: the test downloads that one file into the cache
(``$XDG_CACHE_HOME/linecaster/references/pubtabnet/<commit>/metric.py``), checks its SHA-256 and imports it from there.
It is skipped without the network, and in the core environment, which lacks the reference's dependencies; with them:
``uv run tests/test_teds_reference.py``.

The two scores are equal when the reference is given each table as ``<html><body><table><tr><td rowspan colspan>``:
the rows directly in ``table`` (no ``thead``, no ``tbody``), every cell a ``td`` holding the text linecaster compares,
the grid filled as linecaster fills it (an empty ``td`` for every position no cell covers), linecaster's unit
``codepoint`` (``equal_form``). Every way in which they differ has a test below that pins both numbers.
"""
import hashlib
import importlib.util
import os
import random
import sys
import types
import urllib.error
import urllib.request
from fractions import Fraction
from html import escape
from pathlib import Path

import pytest

for _module in ("apted", "distance", "lxml", "tqdm", "rapidfuzz"):
    pytest.importorskip(_module)

from linecaster.data.transcription import Cell, Table  # noqa: E402
from linecaster.evaluation.api import TablePair  # noqa: E402
from linecaster.evaluation.scorers import Teds  # noqa: E402

pytestmark = pytest.mark.network

#: the commit that last changed the reference's ``src/metric.py``, and the file's SHA-256 there
COMMIT = "7b03ef8f54f747fa3accf7b9354520a41b30ab40"
SHA256 = "a9aedd313678b42e55b06c4b0a365d658ef495aaf3abb7fd6012a6e9f334f9f9"
URL = f"https://raw.githubusercontent.com/ibm-aur-nlp/PubTabNet/{COMMIT}/src/metric.py"
USER_AGENT = "HF-Research/1.0"
#: how far the two scores may be apart where they are equal. Both are ``1 - distance / nodes`` in double precision
#: with the same costs, but Zhang–Shasha and APTED add the costs in different orders: the largest difference found
#: over 2600 random pairs of tables was 2.2e-16 (one unit in the last place at 1.0). 1e-12 leaves room for longer
#: sums and is far below the smallest step of the score (one misread character in a large table: about 1e-6)
TOLERANCE = 1e-12


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture(scope="module")
def reference():
    """The reference's module, from the cache or downloaded into it, its hash checked either way."""
    cache = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
    path = cache / "linecaster" / "references" / "pubtabnet" / COMMIT / "metric.py"
    if not path.exists() or _sha256(path) != SHA256:
        request = urllib.request.Request(URL, headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                content = response.read()
        except (urllib.error.URLError, OSError) as e:
            pytest.skip(f"the reference implementation could not be downloaded ({URL}): {e}")
        found = hashlib.sha256(content).hexdigest()
        assert found == SHA256, f"{URL}: SHA-256 {found}, not the pinned {SHA256}"
        path.parent.mkdir(parents=True, exist_ok=True)
        partial = path.with_name(f"{path.name}.{os.getpid()}.part")
        partial.write_bytes(content)
        partial.replace(path)
    # the file imports ``parallel_process`` from its neighbor ``parallel.py``, which only ``batch_evaluate`` calls;
    # the test calls ``evaluate``, so a module without the function's code stands in while the file is imported
    stand_in = types.ModuleType("parallel")
    stand_in.parallel_process = None
    before = sys.modules.get("parallel")
    sys.modules["parallel"] = stand_in
    try:
        spec = importlib.util.spec_from_file_location("pubtabnet_metric", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    finally:
        if before is None:
            del sys.modules["parallel"]
        else:
            sys.modules["parallel"] = before
    return module


# ------------------------------------------------------------------ tables, their HTML and the two scores
def _table(rows: list[list[str]], spans: dict | None = None) -> Table:
    """A table from its rows' texts; ``spans``: (row, index in the row) -> (row span, column span). A cell takes
    the next column no cell above reaches into."""
    cells, taken = [], set()
    for i, row in enumerate(rows):
        col = 0
        for j, text in enumerate(row):
            while (i, col) in taken:
                col += 1
            r, c = (spans or {}).get((i, j), (1, 1))
            cells.append(Cell(start_row=i, end_row=i + r, start_col=col, end_col=col + c, text=text))
            taken |= {(y, x) for y in range(i, i + r) for x in range(col, col + c)}
            col += c
    return Table(annotator=0, target="", num_rows=len(rows), num_cols=max((c.end_col for c in cells), default=0),
                 cells=cells)


EMPTY = Table(annotator=0, target="", num_rows=0, num_cols=0)


def _rows(table: Table, raw: bool = False, filled: bool = True) -> list[str]:
    """The table's rows as ``<tr><td>…</td></tr>``, every cell a ``td`` with its spans and the text linecaster
    compares (whitespace collapsed; ``raw``: as it is). ``filled``: the grid filled as linecaster fills it before
    comparing, the rule computed here from the cells' spans: the grid reaches as far down and right as any cell
    does, and every position of it that no cell covers is an empty ``td``, in its row at its column. A row has a
    ``tr`` when a cell starts in it or a position of it is uncovered."""
    rows: dict[int, list[tuple[int, str]]] = {}
    covered: set[tuple[int, int]] = set()
    for c in table.cells:
        span = "".join(f' {k}span="{n}"' for k, n in (("row", c.row_span), ("col", c.col_span)) if n > 1)
        text = c.text if raw else " ".join(c.text.split())
        rows.setdefault(c.start_row, []).append((c.start_col, f"<td{span}>{escape(text, quote=False)}</td>"))
        covered |= {(y, x) for y in range(c.start_row, c.end_row) for x in range(c.start_col, c.end_col)}
    if filled and covered:
        for y in range(max(y for y, _ in covered) + 1):
            for x in range(max(x for _, x in covered) + 1):
                if (y, x) not in covered:
                    rows.setdefault(y, []).append((x, "<td></td>"))
    return ["<tr>" + "".join(cell for _, cell in sorted(cells, key=lambda cell: cell[0])) + "</tr>"
            for _, cells in sorted(rows.items())]


def _document(inside: str) -> str:
    """The document the reference reads its table from (it looks for ``body/table``)."""
    return f"<html><body><table>{inside}</table></body></html>"


def equal_form(table: Table, raw: bool = False) -> str:
    """The HTML under which the reference scores as linecaster does: the rows directly in ``table``, every cell a
    ``td`` (as OmniDocBench's normalization leaves a table), the grid filled (``_rows``). Both divide by the nodes
    below ``table``: its rows and cells. ``raw``: the cells' whitespace as it is."""
    return _document("".join(_rows(table, raw)))


def written_form(table: Table) -> str:
    """As ``equal_form``, the grid not filled: only the table's own cells."""
    return _document("".join(_rows(table, filled=False)))


def sections_form(table: Table, header_rows: int | None = None) -> str:
    """The rows in one ``tbody``, or with ``header_rows`` the first rows in ``thead`` and the others in ``tbody``."""
    rows = _rows(table)
    if header_rows is None:
        return _document(f"<tbody>{''.join(rows)}</tbody>")
    return _document(f"<thead>{''.join(rows[:header_rows])}</thead><tbody>{''.join(rows[header_rows:])}</tbody>")


def _reference(module, truth: str, output: str, structure_only: bool = False) -> float:
    return module.TEDS(structure_only=structure_only).evaluate(output, truth)


def _linecaster(truth: Table, output: Table | None, unit: str = "codepoint", structure_only: bool = False) -> float:
    values = Teds(unit=unit, structure_only=structure_only).score(TablePair(truth, output))
    assert list(values) == ["teds_s" if structure_only else "teds"]
    return next(iter(values.values()))


def _both(module, truth: Table, output: Table, truth_html: str, output_html: str, unit: str = "codepoint"
          ) -> tuple[Fraction, Fraction, Fraction, Fraction]:
    """(the reference's TEDS, linecaster's, the reference's TEDS-S, linecaster's), each as the fraction with a small
    denominator within ``TOLERANCE`` of it, so that the tests below can name the numbers exactly."""
    scores = (_reference(module, truth_html, output_html), _linecaster(truth, output, unit),
              _reference(module, truth_html, output_html, structure_only=True),
              _linecaster(truth, output, unit, structure_only=True))
    fractions = tuple(Fraction(s).limit_denominator(10_000) for s in scores)
    assert all(abs(float(f) - s) <= TOLERANCE for f, s in zip(fractions, scores)), scores
    return fractions


# ------------------------------------------------------------------ where the two are equal
SHIPS = _table([["Name", "Year"], ["Ship", "1850"], ["Port", "1851"]])
VOYAGES = _table([["Ship", "Voyages"], ["Out", "Back"], ["Anna", "3", "4"]], spans={(0, 0): (2, 1), (0, 1): (1, 2)})

#: name -> (ground truth, output); every text's code points are its grapheme clusters, so both units apply
EQUAL = {
    "the same table": (SHIPS, SHIPS),
    "Latin, misread cells": (SHIPS, _table([["Name", "Year"], ["Shop", "1850"], ["Port", "185l"]])),
    "Greek, misread cells": (_table([["Όνομα", "Έτος"], ["Πλοίο", "1850"]]),
                             _table([["Ονομα", "Έτος"], ["Πλοίον", "1850"]])),
    "Cyrillic, misread cells": (_table([["Название", "Год"], ["Корабль", "1850"]]),
                                _table([["Назвавие", "Год"], ["Кораблъ", "1350"]])),
    "Chinese, misread cells": (_table([["船名", "年份"], ["海龍號", "一八五〇"]]),
                               _table([["船名", "年分"], ["海龙號", "一八五"]])),
    "Japanese, misread cells": (_table([["なまえ", "ねん"], ["とうきょう", "カタカナ"]]),
                                _table([["なまえ", "わん"], ["とうきよう", "カタカナ"]])),
    "code points beyond the basic plane": (_table([["𠀀𠀁𠀂", "x"]]), _table([["𠀀𠀁", "x"]])),
    "a missing row": (SHIPS, _table([["Name", "Year"], ["Ship", "1850"]])),
    "an added row": (_table([["Name", "Year"], ["Ship", "1850"]]), SHIPS),
    "a missing cell": (SHIPS, _table([["Name", "Year"], ["Ship"], ["Port", "1851"]])),
    "a missing column": (SHIPS, _table([["Name"], ["Ship"], ["Port"]])),
    "empty cells": (_table([["a", ""], ["", "d"]]), _table([["a", "b"], ["", ""]])),
    "all cells empty": (_table([["", ""], ["", ""]]), _table([["", ""], ["", ""]])),
    "row and column spans, the same": (VOYAGES, VOYAGES),
    "row and column spans, a misread cell": (VOYAGES, _table(
        [["Ship", "Voyagcs"], ["Out", "Back"], ["Anna", "3", "4"]], spans={(0, 0): (2, 1), (0, 1): (1, 2)})),
    "row and column spans, not found": (VOYAGES, _table([["Ship", "Voyages", ""], ["", "Out", "Back"],
                                                         ["Anna", "3", "4"]])),
    "a column span read as a row span": (_table([["a"], ["b", "c"]], spans={(0, 0): (1, 2)}),
                                         _table([["a", "b"], ["c"]], spans={(0, 0): (2, 1)})),
    "characters HTML escapes": (_table([["a<b & c>", "x"]]), _table([["a<b> & c", "x"]])),
    "whitespace, written as linecaster compares it": (_table([["New  York", " 1850 "]]), _table([["New York", "1850"]])),
    "a table against an empty table": (SHIPS, EMPTY),
    "an empty table against a table": (EMPTY, SHIPS),
}


@pytest.mark.parametrize("name", sorted(EQUAL))
@pytest.mark.parametrize("structure_only", [False, True], ids=["teds", "teds_s"])
def test_linecaster_equals_the_reference_in_the_equal_form(reference, name, structure_only):
    truth, output = EQUAL[name]
    want = _reference(reference, equal_form(truth), equal_form(output), structure_only)
    for unit in ("codepoint", "grapheme"):
        assert _linecaster(truth, output, unit, structure_only) == pytest.approx(want, abs=TOLERANCE), unit


def test_the_fixtures_score_what_their_trees_say(reference):
    """Not only equal: the numbers themselves, for the cases whose edits are counted by hand."""
    def scores(name):
        truth, output = EQUAL[name]
        return _both(reference, truth, output, equal_form(truth), equal_form(output))

    assert scores("the same table") == (1, 1, 1, 1)
    # a row and its two cells, of nine nodes (three rows, six cells)
    assert scores("a missing row") == (Fraction(2, 3),) * 4
    # the grid is filled: the missing cell is an empty one, its four characters deleted (one node of nine), and
    # the structure is the same
    assert scores("a missing cell") == (Fraction(8, 9), Fraction(8, 9), 1, 1)
    # a missing column makes the grid narrower: three cells of nine nodes
    assert scores("a missing column") == (Fraction(2, 3),) * 4
    # one of four characters in each of two cells: 2 × 1/4 of nine nodes
    assert scores("Latin, misread cells") == (Fraction(17, 18), Fraction(17, 18), 1, 1)
    # all nine nodes deleted: the matching ``table`` nodes count for nothing
    assert scores("a table against an empty table") == (0, 0, 0, 0)
    assert scores("an empty table against a table") == (0, 0, 0, 0)


def test_a_table_without_an_output_table_scores_zero_in_both(reference):
    for structure_only in (False, True):
        assert _reference(reference, equal_form(SHIPS), "", structure_only) == 0.0
        assert _linecaster(SHIPS, None, structure_only=structure_only) == 0.0
    # the reference also scores 0 when it finds no ``body/table``: a table not wrapped in ``<html><body>``
    table = "<table>" + "".join(_rows(SHIPS)) + "</table>"
    assert _reference(reference, table, table) == 0.0


def test_random_tables_score_the_same_in_the_equal_form(reference):
    """Random tables with spans, empty cells and four scripts, against unrelated tables and against copies of
    themselves with misread and missing cells."""
    rng = random.Random(1850)
    alphabet = "abc dé αβγ жз 船年 か"

    def text() -> str:
        return "".join(rng.choice(alphabet) for _ in range(rng.randint(0, 5)))

    def table() -> Table:
        rows = [[text() for _ in range(rng.randint(1, 4))] for _ in range(rng.randint(0, 4))]
        return _table(rows, spans={(i, j): (rng.randint(1, 2), rng.randint(1, 3)) for i, row in enumerate(rows)
                                   for j in range(len(row)) if rng.random() < 0.2})

    def misread(table: Table) -> Table:
        copy = table.model_copy(deep=True)
        for c in copy.cells:
            if rng.random() < 0.3:
                c.text = c.text[:-1] + rng.choice(alphabet)
        if copy.cells and rng.random() < 0.3:
            copy.cells.pop(rng.randrange(len(copy.cells)))
        return copy

    for n in range(300):
        truth = table()
        output = misread(truth) if n % 2 else table()
        if not truth.cells and not output.cells:        # the reference has nothing to divide by (tested below)
            continue
        for structure_only in (False, True):
            want = _reference(reference, equal_form(truth), equal_form(output), structure_only)
            for unit in ("codepoint", "grapheme"):
                found = _linecaster(truth, output, unit, structure_only)
                assert found == pytest.approx(want, abs=TOLERANCE), (equal_form(truth), equal_form(output), unit)


# ------------------------------------------------------------------ where they differ, by design
def test_difference_the_unit_grapheme_clusters_against_code_points(reference):
    """The reference compares code points (the characters of the parsed text); linecaster's default unit is the
    grapheme cluster. Its unit ``codepoint`` equals the reference on text with combining marks; ``grapheme`` does not."""
    # "été", "não" with combining accents, read without them: 2 of 5 and 1 of 4 code points deleted, but 2 of 3 and
    # 1 of 3 clusters replaced
    truth, output = _table([["été", "não"]]), _table([["ete", "nao"]])
    forms = equal_form(truth), equal_form(output)
    assert _both(reference, truth, output, *forms, unit="codepoint")[:2] == (Fraction(47, 60), Fraction(47, 60))
    assert _both(reference, truth, output, *forms, unit="grapheme")[:2] == (Fraction(47, 60), Fraction(2, 3))
    # the same letter decomposed and precomposed ("Zoë"): neither normalizes, so one cluster differs for linecaster,
    # and one code point is replaced and one deleted for the reference
    truth, output = _table([["Zoë", "1850"]]), _table([["Zoë", "1850"]])
    forms = equal_form(truth), equal_form(output)
    assert _both(reference, truth, output, *forms, unit="codepoint")[:2] == (Fraction(5, 6), Fraction(5, 6))
    assert _both(reference, truth, output, *forms, unit="grapheme")[:2] == (Fraction(5, 6), Fraction(8, 9))
    # a Hangul syllable written as its three jamo, its final consonant not read
    truth, output = _table([["각"]]), _table([["가"]])
    forms = equal_form(truth), equal_form(output)
    assert _both(reference, truth, output, *forms, unit="codepoint")[:2] == (Fraction(5, 6), Fraction(5, 6))
    assert _both(reference, truth, output, *forms, unit="grapheme")[:2] == (Fraction(5, 6), Fraction(1, 2))
    # TEDS-S compares no text: equal
    assert _both(reference, truth, output, *forms, unit="grapheme")[2:] == (1, 1)


def test_difference_two_tables_without_cells(reference):
    """Two tables without a row have no node below ``table``: the reference divides by zero, linecaster scores the
    two equal tables 1."""
    for structure_only in (False, True):
        with pytest.raises(ZeroDivisionError):
            _reference(reference, equal_form(EMPTY), equal_form(EMPTY), structure_only)
        assert _linecaster(EMPTY, EMPTY, structure_only=structure_only) == 1.0
    # a table against a table without cells is 0 in both (``EQUAL``)
    assert _both(reference, SHIPS, EMPTY, equal_form(SHIPS), equal_form(EMPTY)) == (0, 0, 0, 0)


def test_difference_an_empty_cell_left_out(reference):
    """linecaster fills both grids before comparing: a table that writes its empty cells and one that leaves them
    out are the same table. The reference, given the HTML as it stands, counts the cell one side lacks."""
    written = _table([["Name", "Year"], ["Ship", ""], ["Port", "1851"]])
    left_out = written.model_copy(deep=True)
    left_out.cells = [c for c in left_out.cells if (c.start_row, c.start_col) != (1, 1)]
    assert "<tr><td>Ship</td><td></td></tr>" in written_form(written)
    assert "<tr><td>Ship</td></tr>" in written_form(left_out) and equal_form(left_out) == equal_form(written)
    # one cell of nine nodes to the reference, in TEDS-S too; left out in the output, then in the ground truth
    assert _both(reference, written, left_out, written_form(written), written_form(left_out)) == (
        Fraction(8, 9), 1, Fraction(8, 9), 1)
    assert _both(reference, left_out, written, written_form(left_out), written_form(written)) == (
        Fraction(8, 9), 1, Fraction(8, 9), 1)
    # the same for a first cell of a row, after which the row's other cells stand one column further left in HTML
    written = _table([["", "Year"], ["Ship", "1850"]])
    left_out = written.model_copy(deep=True)
    left_out.cells = left_out.cells[1:]
    assert "<tr><td>Year</td></tr>" in written_form(left_out)
    assert _both(reference, written, left_out, written_form(written), written_form(left_out)) == (
        Fraction(5, 6), 1, Fraction(5, 6), 1)
    assert _both(reference, left_out, written, written_form(left_out), written_form(written)) == (
        Fraction(5, 6), 1, Fraction(5, 6), 1)
    # a cell with text that the output lacks is an error in both: its text is deleted (one node of nine). The
    # structure is the same to linecaster, which sees an empty cell there, and a cell short to the reference
    missing = _table([["Name", "Year"], ["Ship"], ["Port", "1851"]])
    assert _both(reference, SHIPS, missing, written_form(SHIPS), written_form(missing)) == (
        Fraction(8, 9), Fraction(8, 9), Fraction(8, 9), 1)
    assert _both(reference, SHIPS, missing, equal_form(SHIPS), equal_form(missing)) == (
        Fraction(8, 9), Fraction(8, 9), 1, 1)
    # the grid reaches as far as the cells do: a last row of empty cells left out is a row short in both
    written = _table([["a", "b"], ["", ""]])
    left_out = _table([["a", "b"]])
    assert _both(reference, written, left_out, written_form(written), written_form(left_out)) == (Fraction(1, 2),) * 4


def test_difference_thead_and_tbody_are_nodes_of_the_reference(reference):
    """``thead`` and ``tbody`` are nodes of the reference's tree, and elements it divides by (the reference's own
    data writes the header rows in ``thead`` and the others in ``tbody``); linecaster's tree has rows only. On HTML
    with them the reference is higher where nodes are missing or misread, and a header row is tied to its ``thead``."""
    missing_row = _table([["Name", "Year"], ["Ship", "1850"]])
    misread = _table([["Name", "Year"], ["Shop", "1850"], ["Port", "1851"]])
    # one ``tbody``: three nodes of ten (the section, three rows, six cells) against three of nine
    assert _both(reference, SHIPS, missing_row, sections_form(SHIPS), sections_form(missing_row)) == (
        Fraction(7, 10), Fraction(2, 3), Fraction(7, 10), Fraction(2, 3))
    assert _both(reference, SHIPS, misread, sections_form(SHIPS), sections_form(misread)) == (
        Fraction(39, 40), Fraction(35, 36), 1, 1)
    # against a table without cells the two ``tbody`` match: a tenth to the reference, nothing to linecaster
    assert _both(reference, SHIPS, EMPTY, sections_form(SHIPS), sections_form(EMPTY)) == (
        Fraction(1, 10), 0, Fraction(1, 10), 0)
    # two tables without cells, each with its ``tbody``: one element to divide by, and no ZeroDivisionError
    assert _both(reference, EMPTY, EMPTY, sections_form(EMPTY), sections_form(EMPTY)) == (1, 1, 1, 1)
    # ``thead`` and ``tbody``: three nodes of eleven against three of nine
    assert _both(reference, SHIPS, missing_row, sections_form(SHIPS, 1), sections_form(missing_row, 1)) == (
        Fraction(8, 11), Fraction(2, 3), Fraction(8, 11), Fraction(2, 3))
    assert _both(reference, SHIPS, misread, sections_form(SHIPS, 1), sections_form(misread, 1)) == (
        Fraction(43, 44), Fraction(35, 36), 1, 1)
    # the same cells, the second row read as a header row too: the same table to linecaster
    assert _both(reference, SHIPS, SHIPS, sections_form(SHIPS, 1), sections_form(SHIPS, 2)) == (
        Fraction(7, 11), 1, Fraction(7, 11), 1)
    # sections on one side only: the unmatched ``tbody`` is one node of ten to the reference
    assert _both(reference, SHIPS, SHIPS, sections_form(SHIPS), equal_form(SHIPS)) == (
        Fraction(9, 10), 1, Fraction(9, 10), 1)
    # the same sections on both sides of equal tables: 1
    assert _both(reference, SHIPS, SHIPS, sections_form(SHIPS, 1), sections_form(SHIPS, 1)) == (1, 1, 1, 1)


def test_difference_a_th_is_no_cell_to_the_reference(reference):
    """Only ``td`` is a cell to the reference: a ``th`` is a node without content and without spans. linecaster's
    header cells are cells like the others (``Cell.column_header`` does not enter the score)."""
    def with_th(html: str) -> str:
        head, row, rest = html.partition("</tr>")
        return head.replace("<td", "<th").replace("</td>", "</th>") + row + rest

    def headed(table: Table) -> Table:
        copy = table.model_copy(deep=True)
        for c in copy.cells:
            c.column_header = c.start_row == 0
        return copy

    # a misread header cell ("Nome" for "Name") costs the reference nothing
    truth, output = headed(SHIPS), headed(_table([["Nome", "Year"], ["Ship", "1850"], ["Port", "1851"]]))
    assert _both(reference, truth, output, with_th(equal_form(truth)), with_th(equal_form(output))) == (
        1, Fraction(35, 36), 1, 1)
    # a header cell over two columns read as two cells: its span is lost on the reference, which only sees a ``th``
    # more (one node of nine); to linecaster the cell's span differs too (two nodes of nine)
    truth = headed(_table([["Voyages"], ["Out", "Back"], ["3", "4"]], spans={(0, 0): (1, 2)}))
    output = headed(_table([["Voyages", ""], ["Out", "Back"], ["3", "4"]]))
    assert _both(reference, truth, output, with_th(equal_form(truth)), with_th(equal_form(output))) == (
        Fraction(8, 9), Fraction(7, 9), Fraction(8, 9), Fraction(7, 9))
    assert _both(reference, truth, output, equal_form(truth), equal_form(output)) == (Fraction(7, 9),) * 4
    # the same table with its header cells as ``th`` on one side and ``td`` on the other: two nodes of nine differ
    # for the reference
    truth = headed(SHIPS)
    assert _both(reference, truth, SHIPS, with_th(equal_form(truth)), equal_form(SHIPS)) == (
        Fraction(7, 9), 1, Fraction(7, 9), 1)


def test_difference_tags_inside_cells_count_for_the_reference(reference):
    """An element inside a cell (bold, italic, superscript) is two tokens of the cell's content to the reference
    (``<b>``, ``</b>``) and one element more to divide by; a linecaster cell has its plain text."""
    marked = _document

    first, second = "<tr><td><b>Name</b></td><td>H<sub>2</sub>O</td></tr>", "<tr><td><i>Ship</i></td><td>x<sup>2</sup></td></tr>"
    truth = _table([["Name", "H2O"], ["Ship", "x2"]])
    # the same markup on both sides: 1
    assert _both(reference, truth, truth, marked(first + second), marked(first + second)) == (1, 1, 1, 1)
    # markup in the ground truth, the same text without it in the output: equal to linecaster; the reference counts
    # the tags as deleted tokens (2 of 6, 2 of 5, 2 of 6, 2 of 4) and divides by ten elements (six and four tags)
    assert _both(reference, truth, truth, marked(first + second), equal_form(truth)) == (Fraction(253, 300), 1, 1, 1)
    # one misread character ("Nome"), the same markup on both sides: 1/6 of ten against 1/4 of six
    output = _table([["Nome", "H2O"], ["Ship", "x2"]])
    assert _both(reference, truth, output, marked(first + second), marked(first.replace("Name", "Nome") + second)) == (
        Fraction(59, 60), Fraction(23, 24), 1, 1)
    assert _both(reference, truth, output, equal_form(truth), equal_form(output)) == (
        Fraction(23, 24), Fraction(23, 24), 1, 1)
    # a missing row: three nodes of ten against three of six, in TEDS-S too, which counts the tags it ignores
    output = _table([["Name", "H2O"]])
    assert _both(reference, truth, output, marked(first + second), marked(first)) == (
        Fraction(7, 10), Fraction(1, 2), Fraction(7, 10), Fraction(1, 2))
    assert _both(reference, truth, output, equal_form(truth), equal_form(output)) == (Fraction(1, 2),) * 4


def test_difference_whitespace_in_cells(reference):
    """linecaster compares a cell's text with its whitespace collapsed (runs to one space, none at the ends; an
    ideographic space is whitespace); to the reference every whitespace character is a token."""
    truth = _table([["New  York", " 1850 "], ["東京　都", "a\nb"]])
    output = _table([["New York", "1850"], ["東京 都", "a b"]])
    # 1/9, 2/6, 1/4 and 1/3 of six nodes against no difference
    assert _both(reference, truth, output, equal_form(truth, raw=True), equal_form(output, raw=True)) == (
        Fraction(179, 216), 1, 1, 1)
    assert _both(reference, truth, output, equal_form(truth), equal_form(output)) == (1, 1, 1, 1)


def test_difference_a_row_in_which_no_cell_starts(reference):
    """linecaster's tree has a row for every row a cell starts in. HTML that writes an empty ``tr`` for a row which
    cells from above span entirely gives the reference one node more."""
    cells = [Cell(start_row=0, end_row=2, start_col=0, end_col=1, text="A"),
             Cell(start_row=0, end_row=2, start_col=1, end_col=2, text="B"),
             Cell(start_row=2, end_row=3, start_col=0, end_col=1, text="C"),
             Cell(start_row=2, end_row=3, start_col=1, end_col=2, text="D")]
    truth = Table(annotator=0, target="", num_rows=3, num_cols=2, cells=cells)
    output = _table([["A", "B"], ["C", "D"]])
    with_empty_row = _document('<tr><td rowspan="2">A</td><td rowspan="2">B</td></tr><tr></tr>'
                               "<tr><td>C</td><td>D</td></tr>")
    # the two spans, and for the reference the empty row: three nodes of seven against two of six
    assert _both(reference, truth, output, with_empty_row, equal_form(output)) == (
        Fraction(4, 7), Fraction(2, 3), Fraction(4, 7), Fraction(2, 3))
    assert _both(reference, truth, output, equal_form(truth), equal_form(output)) == (Fraction(2, 3),) * 4


if __name__ == "__main__":
    raise SystemExit(pytest.main([*(sys.argv[1:] or [__file__]), "-q", "-p", "no:cacheprovider"]))
