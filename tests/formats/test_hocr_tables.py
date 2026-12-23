"""hOCR tables: a ``table`` with rows and cells in an ``ocr_table``, the lines inside the cells."""
import pytest

from linecaster.evaluation.elements import elements
from linecaster.formats import from_hocr, to_hocr


def _line(n: int, y: int, x0: int, x1: int, *words: str) -> str:
    step = (x1 - x0) // max(len(words), 1)
    spans = "\n".join(
        f'<span class="ocrx_word" id="word_{n}_{k}" title="bbox {x0 + k * step} {y} {x0 + (k + 1) * step} {y + 40}; '
        f'x_wconf 90">{w}</span>' for k, w in enumerate(words))
    return (f'<p class="ocr_par" id="par_{n}" title="bbox {x0} {y} {x1} {y + 40}">'
            f'<span class="ocr_line" id="line_{n}" title="bbox {x0} {y} {x1} {y + 40}">\n{spans}\n</span></p>')


#: three rows of a contents list, as a converter of a recognizer's XML writes them: each word's span ends in a space
#: but the line's last, one cell holds two lines, one is empty and the last row is a cell short
ROWS = f"""<tr><td>{_line(1, 200, 100, 140, "I")}</td><td>{_line(2, 200, 200, 700, "The ", "Old ", "Mill")}</td>
<td>{_line(3, 150, 900, 1000, "PAGE")}{_line(4, 200, 940, 1000, "1")}</td></tr>
<tr><td>{_line(5, 260, 100, 140, "II")}</td><td></td><td>{_line(6, 260, 940, 1000, "17")}</td></tr>
<tr><td>{_line(7, 320, 100, 140, "III")}</td><td>{_line(8, 320, 200, 700, "A ", "Letter ", "Arrives")}</td></tr>"""

HEAD = ('<html><head><meta name="ocr-system" content="a converter" /></head><body>'
        '<div class="ocr_page" id="page_1" title="bbox 0 0 1200 1600">'
        f'<div class="ocr_carea" id="block_1" title="bbox 400 60 800 110">{_line(0, 60, 400, 800, "CONTENTS")}</div>')
#: the ``table`` element is the ``ocr_table`` itself, or lies in a ``div`` that is
AS_TABLE = (f'{HEAD}<table class="ocr_table" id="table_1" title="bbox 100 150 1000 360">{ROWS}</table>'
            '</div></body></html>')
IN_A_DIV = (f'{HEAD}<div class="ocr_table" id="table_1" title="bbox 100 150 1000 360"><table>{ROWS}</table></div>'
            '</div></body></html>')


@pytest.mark.parametrize("data", [AS_TABLE, IN_A_DIV], ids=["table", "div"])
def test_a_table_in_an_ocr_table_is_read_with_its_rows_and_cells(data):
    t = from_hocr(data)
    assert [(r.id, t.label(r.id)) for r in t.regions] == [("block_1", "text"), ("table_1", "table")]
    table = t.table("table_1")
    assert table is not None and (table.num_rows, table.num_cols) == (3, 3)
    assert [(c.start_row, c.start_col, c.text) for c in table.cells] == [
        (0, 0, "I"), (0, 1, "The Old Mill"), (0, 2, "PAGE 1"),
        (1, 0, "II"), (1, 1, ""), (1, 2, "17"),
        (2, 0, "III"), (2, 1, "A Letter Arrives")]
    assert all(c.row_span == 1 and c.col_span == 1 for c in table.cells)
    # a cell's box is that of its lines; an empty cell has none
    assert [c.box for c in table.cells][1:3] == [[200.0, 200.0, 500.0, 40.0], [900.0, 150.0, 100.0, 90.0]]
    assert table.cells[4].box is None
    # the lines stay the region's lines, with their words
    assert [ln.id for ln in t.lines if ln.region == "table_1"] == [f"line_{n}" for n in range(1, 9)]
    assert t.annotators[table.annotator].name == "a converter"


def test_such_a_table_is_a_table_element_for_a_score():
    found = elements(from_hocr(AS_TABLE))
    assert [e.kind for e in found] == ["text", "table"]
    assert found[1].table.num_rows == 3


def test_cells_that_span_are_placed_on_the_grid():
    data = AS_TABLE.replace("<td></td>", '<td colspan="2"></td>', 1).replace(
        f'<td>{_line(6, 260, 940, 1000, "17")}</td>', "")
    cells = from_hocr(data).table("table_1").cells
    assert (cells[4].start_col, cells[4].end_col) == (1, 3)


def test_an_ocr_table_without_a_table_element_stays_a_region_with_lines():
    data = IN_A_DIV.replace("<table>", "").replace("</table>", "")
    for tag in ("<tr>", "</tr>", "<td>", "</td>"):
        data = data.replace(tag, "")
    t = from_hocr(data)
    assert t.tables == [] and len([ln for ln in t.lines if ln.region == "table_1"]) == 8


def _cells(table):
    return [(c.start_row, c.end_row, c.start_col, c.end_col, c.text, c.column_header) for c in table.cells]


def test_a_table_read_is_written_again_with_its_lines_in_their_cells():
    t = from_hocr(AS_TABLE)
    data = to_hocr(t)
    again = from_hocr(data)
    assert _cells(again.table("table_1")) == _cells(t.table("table_1"))
    assert [c.box for c in again.table("table_1").cells] == [c.box for c in t.table("table_1").cells]
    assert [(ln.id, ln.region, ln.reading.text) for ln in again.lines] == [
        (ln.id, ln.region, ln.reading.text) for ln in t.lines]
    assert again.line_ranks() == t.line_ranks()
    # the cells hold the lines; nothing of the table is written twice
    assert data.count(b"The Old Mill") == 0 and data.count(b">Mill<") == 1
    assert b'class="ocr_par" id="table_1_par"' not in data


def _with_table(t, cells, num_rows, num_cols):
    from linecaster.data.transcription import Table

    t.tables.append(Table(annotator=0, target="table_1", num_rows=num_rows, num_cols=num_cols, cells=cells))
    return t


def test_cells_without_boxes_hold_their_text_and_the_regions_lines_are_left_out():
    from linecaster.data.transcription import Cell

    t = from_hocr(IN_A_DIV.replace("<table>", "").replace("</table>", "").replace("<tr>", "").replace(
        "</tr>", "").replace("<td>", "").replace("</td>", ""))
    assert t.tables == []
    cells = [Cell(start_row=0, end_row=1, start_col=0, end_col=1, text="Chapter", column_header=True),
             Cell(start_row=0, end_row=1, start_col=1, end_col=3, text="Title", column_header=True),
             Cell(start_row=1, end_row=3, start_col=0, end_col=1, text="I", row_header=True),
             Cell(start_row=1, end_row=2, start_col=2, end_col=3, text="1"),
             Cell(start_row=2, end_row=3, start_col=1, end_col=2, text="$x^2$ squared", formulas=[[0, 5]])]
    data = to_hocr(_with_table(t, cells, 3, 3))
    again = from_hocr(data)
    assert _cells(again.table("table_1")) == _cells(t.table("table_1"))
    got = {(c.start_row, c.start_col): c for c in again.table("table_1").cells}
    assert got[(1, 0)].row_header and got[(2, 1)].formulas == [[0, 5]]
    assert b"<th" in data and b'colspan="2"' in data and b'rowspan="2"' in data
    # (1, 1) is no cell's: an empty filler keeps "1" in its column, and is not read as a cell
    assert len(again.table("table_1").cells) == 5
    assert [ln.id for ln in again.lines] == ["line_0"]         # the table region's lines are left out
    assert [ln.id for ln in again.lines] == [ln.id for ln in t.lines if ln.region != "table_1"]


def test_a_line_outside_every_cell_leaves_all_cells_with_their_text():
    from linecaster.data.transcription import Cell

    t = from_hocr(AS_TABLE)
    tb = t.table("table_1")
    t.tables.remove(tb)
    first = tb.cells[0].model_copy(update={"box": [100.0, 200.0, 40.0, 40.0]})
    others = [c.model_copy(update={"box": None}) for c in tb.cells[1:]]
    data = to_hocr(_with_table(t, [first, *others], 3, 3))
    again = from_hocr(data)
    assert [c.text for c in again.table("table_1").cells] == [c.text for c in tb.cells]
    assert [ln.id for ln in again.lines] == ["line_0"]
