"""A table a model writes in OTSL (Optimized Table-Structure Language: ``<otsl><fcel>text<ecel><nl>…</otsl>``), read
into a ``Table``. OTSL writes the grid row by row, one token per grid cell, ``<nl>`` ending a row:

* ``<fcel>`` a cell with the text that follows it (up to the next token), ``<ecel>`` an empty cell;
* ``<ched>``, ``<rhed>`` and ``<srow>`` a cell that heads a column, heads a row or is a section row, with its text;
* ``<lcel>`` the grid cell belongs to the cell on its left, ``<ucel>`` to the one above, ``<xcel>`` to both (a cell
  spanning rows and columns): a cell's column span is itself and the ``<lcel>`` after it in its row, its row span
  itself and the ``<ucel>`` below it in its column.

Each cell's text is its text with whitespace runs as one space. ``<otsl>`` and ``</otsl>`` are optional; text before
the first token is ignored. ``Table.html`` is None (the model wrote no HTML)."""
from __future__ import annotations

import re

from linecaster.data.transcription import Cell, Table

#: the tokens that start a grid cell, and ``nl`` that ends a row
CELLS = ("fcel", "ecel", "lcel", "ucel", "xcel", "ched", "rhed", "srow")
_TOKEN = re.compile(r"<(/?otsl|nl|" + "|".join(CELLS) + r")>")
#: what makes a text an OTSL table: a cell token and a row end
_IS_OTSL = re.compile(r"<(?:fcel|ecel|ched|rhed|srow)>.*?<nl>", re.S)
_OPENERS = ("fcel", "ecel", "ched", "rhed", "srow")


def is_otsl(text: str) -> bool:
    """Whether ``text`` holds an OTSL table (a cell token and a row end)."""
    return bool(_IS_OTSL.search(text or ""))


def grid(text: str) -> list[list[tuple[str, str]]]:
    """The rows of the OTSL table in ``text``, each a list of (token, text) per grid cell."""
    rows: list[list[tuple[str, str]]] = [[]]
    parts = _TOKEN.split(text)
    # parts: text, token, text, token, ... (the split keeps the captured token names)
    for k in range(1, len(parts), 2):
        token, after = parts[k], parts[k + 1] if k + 1 < len(parts) else ""
        if token == "nl":
            rows.append([])
        elif token in CELLS:
            rows[-1].append((token, " ".join(after.split())))
        elif token == "/otsl":
            break
    return [r for r in rows if r]


def table_from_otsl(text: str, annotator: int, target: str, output: int | None = None) -> Table | None:
    """The OTSL table in ``text`` as a ``Table`` of region ``target`` by ``annotator`` (from raw output ``output``);
    None when it holds no cell that starts one."""
    rows = grid(text)
    cells: list[Cell] = []
    width = 0
    for r, row in enumerate(rows):
        width = max(width, len(row))
        for c, (token, content) in enumerate(row):
            if token not in _OPENERS:
                continue
            cs = 1
            while c + cs < len(row) and row[c + cs][0] == "lcel":
                cs += 1
            rs = 1
            while r + rs < len(rows) and c < len(rows[r + rs]) and rows[r + rs][c][0] == "ucel":
                rs += 1
            cells.append(Cell(start_row=r, end_row=r + rs, start_col=c, end_col=c + cs,
                              text=content if token != "ecel" else "", column_header=token == "ched",
                              row_header=token == "rhed", row_section=token == "srow"))
    if not cells:
        return None
    return Table(annotator=annotator, target=target, output=output, num_rows=len(rows), num_cols=width, cells=cells)


__all__ = ["CELLS", "grid", "is_otsl", "table_from_otsl"]
