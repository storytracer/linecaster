"""PAGE-XML tables: a ``TableRegion`` of cells, each a ``TextRegion`` with its ``TableCellRole`` and its lines."""
from pathlib import Path

import pytest
from lxml import etree

from linecaster.data.transcription import Cell, Formula, Table
from linecaster.formats import from_hocr, from_page, to_page

SCHEMA = Path(__file__).parents[1] / "schemas" / "pagecontent-2019-07-15.xsd"


@pytest.fixture(scope="module")
def schema():
    return etree.XMLSchema(etree.parse(str(SCHEMA)))


def _line(n: int, y: int, x0: int, x1: int, text: str) -> str:
    return (f'<span class="ocr_line" id="line_{n}" title="bbox {x0} {y} {x1} {y + 40}">'
            f'<span class="ocrx_word" id="word_{n}" title="bbox {x0} {y} {x1} {y + 40}; x_wconf 90">{text}</span>'
            '</span>')


#: a page with a heading, a table of two rows (one cell holds two lines, one is empty) and a formula
HOCR = ('<html><head><meta name="ocr-system" content="a converter" /></head><body>'
        '<div class="ocr_page" id="page_1" title="bbox 0 0 1200 1600">'
        f'<div class="ocr_carea" id="block_1" title="bbox 400 60 800 100">{_line(0, 60, 400, 800, "CONTENTS")}</div>'
        '<div class="ocr_table" id="table_1" title="bbox 100 150 1000 300"><table>'
        f'<tr><th>{_line(1, 150, 100, 140, "No.")}</th><th>{_line(2, 150, 200, 700, "Title")}</th></tr>'
        f'<tr><td>{_line(3, 200, 100, 140, "I")}</td><td>{_line(4, 200, 200, 700, "The")}'
        f'{_line(5, 250, 200, 700, "Mill")}</td><td></td></tr>'
        '</table></div>'
        f'<div class="ocr_math" id="formula_1" title="bbox 100 400 900 440">{_line(6, 400, 100, 900, "x2")}</div>'
        '</div></body></html>')


def _cells(table):
    return [(c.start_row, c.end_row, c.start_col, c.end_col, c.text, c.column_header, c.box) for c in table.cells]


def test_a_table_is_a_table_region_of_cells_with_their_lines(schema):
    t = from_hocr(HOCR)
    data = to_page(t)
    assert schema.validate(etree.fromstring(data)), schema.error_log
    root = etree.fromstring(data)
    ns = {"p": root.nsmap[None]}
    table = root.find(".//p:TableRegion", ns)
    assert (table.get("id"), table.get("rows"), table.get("columns")) == ("table_1", "2", "3")
    roles = [(r.get("rowIndex"), r.get("columnIndex"), r.get("header"))
             for r in table.iterfind(".//p:TableCellRole", ns)]
    assert roles == [("0", "0", "true"), ("0", "1", "true"), ("1", "0", None), ("1", "1", None), ("1", "2", None)]
    again = from_page(data)
    assert [r.id for r in again.regions] == ["block_1", "table_1", "formula_1"]        # the cells are no regions
    assert _cells(again.table("table_1")) == _cells(t.table("table_1"))
    assert [(ln.id, ln.region, ln.reading.text) for ln in again.lines] == [
        (ln.id, ln.region, ln.reading.text) for ln in t.lines]
    assert again.line_ranks() == t.line_ranks()


def test_cells_without_boxes_hold_their_text_and_the_regions_lines_are_left_out(schema):
    t = from_hocr(HOCR)
    tb = t.table("table_1")
    t.tables[t.tables.index(tb)] = tb.model_copy(update={"cells": [
        Cell(start_row=0, end_row=1, start_col=0, end_col=2, text="Contents", column_header=True),
        Cell(start_row=1, end_row=2, start_col=0, end_col=1, text="I", row_header=True),
        Cell(start_row=1, end_row=2, start_col=1, end_col=2, text="$x$ and y", formulas=[[0, 3]])],
        "num_rows": 2, "num_cols": 2})
    data = to_page(t)
    assert schema.validate(etree.fromstring(data)), schema.error_log
    assert b'colSpan="2"' in data and b"<Unicode>Contents</Unicode>" in data
    again = from_page(data)
    cells = again.table("table_1").cells
    assert [(c.start_row, c.end_col, c.text, c.box) for c in cells] == [
        (0, 2, "Contents", None), (1, 1, "I", None), (1, 2, "$x$ and y", None)]
    assert cells[1].row_header and cells[2].formulas == [[0, 3]]
    assert [ln.id for ln in again.lines] == ["line_0", "line_6"]


def test_a_formula_region_is_written_without_its_lines(schema):
    t = from_hocr(HOCR)
    t.formulas.append(Formula(annotator=0, target="formula_1", latex="x^2"))
    data = to_page(t)
    assert schema.validate(etree.fromstring(data)), schema.error_log
    root = etree.fromstring(data)
    maths = root.find(".//{*}MathsRegion")
    assert maths is not None and maths.get("id") == "formula_1" and maths.find("{*}TextLine") is None
    assert "line_6" not in [ln.id for ln in from_page(data).lines]
    # without a formula the region keeps its lines
    assert "line_6" in [ln.id for ln in from_page(to_page(from_hocr(HOCR))).lines]


#: a table as other PAGE software writes it: no extension, cells with a header role and lines
FOREIGN = """<?xml version="1.0" encoding="UTF-8"?>
<PcGts xmlns="http://schema.primaresearch.org/PAGE/gts/pagecontent/2019-07-15">
  <Metadata><Creator>a converter</Creator><Created>2026-01-01T00:00:00</Created>
    <LastChange>2026-01-01T00:00:00</LastChange></Metadata>
  <Page imageFilename="p.png" imageWidth="1000" imageHeight="1000">
    <TableRegion id="t1" rows="1" columns="2">
      <Coords points="100,100 900,100 900,200 100,200"/>
      <TextRegion id="t1_c0">
        <Coords points="100,100 400,100 400,200 100,200"/>
        <Roles><TableCellRole rowIndex="0" columnIndex="0" header="true"/></Roles>
        <TextLine id="l1"><Coords points="110,110 390,110 390,150 110,150"/>
          <TextEquiv><Unicode>Name</Unicode></TextEquiv></TextLine>
      </TextRegion>
      <TextRegion id="t1_c1">
        <Coords points="400,100 900,100 900,200 400,200"/>
        <Roles><TableCellRole rowIndex="0" columnIndex="1"/></Roles>
        <TextEquiv><Unicode>Value</Unicode></TextEquiv>
      </TextRegion>
    </TableRegion>
  </Page>
</PcGts>"""


def test_a_foreign_table_region_is_read_with_its_cells():
    t = from_page(FOREIGN)
    assert [r.id for r in t.regions] == ["t1"] and t.label("t1") == "table"
    assert [(c.start_col, c.text, c.column_header, c.box) for c in t.table("t1").cells] == [
        (0, "Name", True, [100.0, 100.0, 300.0, 100.0]), (1, "Value", False, [400.0, 100.0, 500.0, 100.0])]
    assert [(ln.id, ln.region) for ln in t.lines] == [("l1", "t1")]
    assert isinstance(t.table("t1"), Table)
