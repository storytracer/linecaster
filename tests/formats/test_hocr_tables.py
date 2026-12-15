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


def test_a_table_read_is_written_again_as_a_region_with_its_lines():
    again = from_hocr(to_hocr(from_hocr(AS_TABLE)))
    assert [ln.reading.text for ln in again.lines][:3] == ["CONTENTS", "I", "The Old Mill"]
