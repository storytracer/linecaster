"""hOCR 1.2 (XHTML) on lxml.

Mapping (see ``docs/reference/serialization.md``):

* region -> a ``div`` of class ``ocr_carea`` (``ocr_header``, ``ocr_footer``, ``ocr_photo``,
  ``ocr_table``, ``ocr_math`` for page headers, page footers, pictures/charts, tables and formulas),
  holding one ``p.ocr_par``; ``bbox`` and, when it is not the box, ``poly``;
* a region's table -> a ``table`` in its ``div``, in place of the ``p.ocr_par``: a ``tr`` per row, a ``td`` per
  cell (``th`` for a column header; ``rowspan``, ``colspan``, its ``bbox``), holding the region's lines that lie in
  it, else its text; the region's other lines are not written, as a document or a score leaves them out;
* a region's formula -> MathML in its ``div``, in place of the ``p.ocr_par`` and the region's lines (hOCR's
  ``ocr_math`` holds MathML): a ``math`` element (``display="block"`` unless the raw label says ``inline``) whose
  ``alttext`` and TeX ``annotation`` are the LaTeX, around its presentation by ``latex2mathml`` (an empty ``mrow``
  where that fails);
* line -> ``span.ocr_line`` (``bbox``, ``poly``, ``baseline``, ``x_wconf``); lines without a region
  sit directly in the ``ocr_page``;
* word -> ``span.ocrx_word`` (``bbox``, ``x_wconf``), separated by spaces;
* reading order is document order;
* ``ocr-system`` is linecaster with its release, ``ocr-capabilities`` what the file contains, each model and rule
  annotator a ``meta`` named ``linecaster-step-<n>`` (the step record as JSON), read back as annotators;
* the page's ``language`` classification -> ``lang`` (and ``ocr-langs`` for an ISO 639-1 code); a region's, line's or
  word's -> ``lang`` on its element where it differs from the enclosing level's;
* direction -> ``dir`` (``ltr``, ``rtl``) and, for a vertical one, ``style="writing-mode: vertical-rl"`` (or
  ``vertical-lr``) on the ``ocr_page`` and on a region's, line's or word's element where it differs from the
  enclosing level's; script goes into the extension.

Regions the rendering policy puts nowhere (removed, suppressed, duplicate) are not written.

hOCR coordinates are integers (rounded half up, boxes by their corners) and ``x_wconf`` is an
integer percentage, so confidences round-trip to 0.01. hOCR's ``baseline`` is a straight line
(slope and offset from the box's bottom-left corner); a baseline it cannot express exactly is also
written as the custom property ``x_bline x1 y1 x2 y2 ...``. Everything else hOCR has no place for
goes into a ``data-linecaster`` JSON attribute, only when a reader would infer something else.
"""
from __future__ import annotations

import re
from typing import Any

from lxml import etree

from linecaster.data.policy import DEFAULT_POLICY, RenderingPolicy
from linecaster.data.transcription import Annotator, Formula, Source, Table, Transcription
from linecaster.formats import _languages as L, _provenance as P, _xml as X

XHTML = "http://www.w3.org/1999/xhtml"
MATHML = "http://www.w3.org/1998/Math/MathML"
TEX = "application/x-tex"
DOCTYPE = ('<!DOCTYPE html PUBLIC "-//W3C//DTD XHTML 1.0 Transitional//EN" '
           '"http://www.w3.org/TR/xhtml1/DTD/xhtml1-transitional.dtd">')
EXT_ATTR = "data-linecaster"

LABEL_TO_CLASS = {
    "page_header": "ocr_header",
    "page_footer": "ocr_footer",
    "picture": "ocr_photo",
    "chart": "ocr_photo",
    "table": "ocr_table",
    "formula": "ocr_math",
}
CLASS_TO_LABEL = {
    "ocr_carea": "text",
    "ocr_header": "page_header",
    "ocr_footer": "page_footer",
    "ocr_pageno": "page_footer",
    "ocr_photo": "picture",
    "ocr_image": "picture",
    "ocr_linedrawing": "picture",
    "ocr_separator": "picture",
    "ocr_table": "table",
    "ocr_math": "formula",
    "ocr_chem": "formula",
    "ocr_float": "text",
    "ocr_textfloat": "text",
    "ocr_textimage": "picture",
    "ocr_column": "text",
}
REGION_CLASSES = set(CLASS_TO_LABEL)
LINE_CLASSES = {"ocr_line", "ocr_textfloat", "ocr_caption", "ocr_header", "ocr_footer", "ocr_pageno"}
#: ``meta`` name prefix of linecaster's step records (``linecaster-step-0``, ``-1``, ...)
STEP_META = "linecaster-step-"
#: the order of ``ocr-capabilities`` (element classes as they nest, then properties)
CAPABILITY_ORDER = ("ocr_page", "ocr_carea", "ocr_header", "ocr_footer", "ocr_photo", "ocr_table", "ocr_math",
                    "ocr_par", "ocr_line", "ocrx_word", "ocrp_lang", "ocrp_dir", "ocrp_poly", "ocrp_wconf")
VERTICAL = ("vertical-rl", "vertical-lr")
_WRITING_MODE = re.compile(r"(?:^|;)\s*writing-mode\s*:\s*([a-z-]+)", re.I)


def _conf_pct(c: float) -> int:
    return X.round_half_up(float(c) * 100)


def quantize_confidence(c: float | None) -> float | None:
    """The confidence a reader gets back from hOCR's integer ``x_wconf``."""
    return None if c is None else _conf_pct(c) / 100


def _bbox_prop(qbox) -> str:
    x, y, w, h = qbox
    return f"bbox {int(x)} {int(y)} {int(x + w)} {int(y + h)}"


def _pts_prop(name: str, pts) -> str:
    return name + " " + " ".join(f"{int(x)} {int(y)}" for x, y in pts)


def _std_baseline(qbox, pts) -> tuple[str, list[list[float]]] | None:
    """hOCR's ``baseline slope offset`` for a polyline, and the line a reader rebuilds from it."""
    (xa, ya), (xb, yb) = pts[0], pts[-1]
    if xb == xa:
        return None
    slope = round((yb - ya) / (xb - xa), 6)
    x0, bottom = qbox[0], qbox[1] + qbox[3]
    offset = round(ya - slope * (xa - x0) - bottom, 2)
    prop = f"baseline {X.fmt_num(slope)} {X.fmt_num(offset)}"
    return prop, _baseline_from_std(qbox, slope, offset)


def _baseline_from_std(qbox, slope: float, offset: float) -> list[list[float]]:
    x0, x1, bottom = qbox[0], qbox[0] + qbox[2], qbox[1] + qbox[3]
    return [[float(x0), float(X.round_half_up(bottom + offset))],
            [float(x1), float(X.round_half_up(bottom + offset + slope * (x1 - x0)))]]


class _Writer:
    def __init__(self, t: Transcription, extensions: bool, policy: RenderingPolicy = DEFAULT_POLICY):
        self.t = t
        self.qz = X.Quantizer(0)
        self.extensions = extensions
        self.regions, self.lines = X.file_layout(t, policy)
        self.tables, self.formulas, self.lines = X.structures(t, self.regions, self.lines)
        self.used = {r.id for r in self.regions} | {ln.id for ln in self.lines} | {
            w.id for ln in self.lines for w in ln.words}
        self.capabilities: set[str] = {"ocr_page"}   # what the file contains (``ocr-capabilities``)

    def new_id(self, base: str) -> str:
        i, cand = 0, base
        while cand in self.used:
            i += 1
            cand = f"{base}_{i}"
        self.used.add(cand)
        return cand

    def el(self, parent, tag: str, cls: str, el_id: str | None, props: list[str]) -> etree._Element:
        e = etree.SubElement(parent, f"{{{XHTML}}}{tag}")
        e.set("class", cls)
        self.capabilities.add(cls)
        if el_id is not None:
            e.set("id", el_id)
        if props:
            e.set("title", "; ".join(props))
            for prop, cap in (("poly ", "ocrp_poly"), ("x_wconf ", "ocrp_wconf")):
                if any(p.startswith(prop) for p in props):
                    self.capabilities.add(cap)
        e.text = ""
        return e

    def ext(self, e, data: dict[str, Any]) -> None:
        if data and self.extensions:
            e.set(EXT_ATTR, X.ext_dumps(data))

    def writing(self, e, values: dict[str, str | None], ext: dict[str, Any], enclosing: str | None) -> None:
        """Writes a language as ``lang`` (and ``xml:lang``), a direction as ``dir`` or a vertical ``writing-mode``
        (``horizontal-tb`` again within a vertical ``enclosing`` direction), a script into ``ext``."""
        tag, script, direction = values["language"], values["script"], values["direction"]
        if tag:
            e.set("lang", tag)
            e.set("{http://www.w3.org/XML/1998/namespace}lang", tag)
            self.capabilities.add("ocrp_lang")
        if direction in VERTICAL:
            e.set("style", f"writing-mode: {direction}")
        elif direction:
            if enclosing in VERTICAL:
                e.set("style", "writing-mode: horizontal-tb")
            e.set("dir", "rtl" if direction == "horizontal-rl" else "ltr")
            self.capabilities.add("ocrp_dir")
        if script:
            ext["script"] = script

    def region(self, page, r: X.FileRegion, lines: list[X.FileLine], predicted_ro: int,
               enclosing: str | None) -> etree._Element:
        cls = LABEL_TO_CLASS.get(r.label, "ocr_carea")
        qbox = self.qz.box(r.bbox)
        props = [_bbox_prop(qbox)]
        qpoly = self.qz.points(r.polygon)
        if not X.same_points(qpoly, X.rect(qbox)):
            props.append(_pts_prop("poly", qpoly))
        div = self.el(page, "div", cls, r.id, props)
        ext: dict[str, Any] = {}
        if CLASS_TO_LABEL[cls] != r.label:
            ext["label"] = r.label
        if r.raw_label != cls:
            ext["raw_label"] = r.raw_label
        if r.score is not None:
            ext["score"] = r.score
        formula = self.formulas.get(r.id)
        if formula is not None and formula.source is not None:
            ext["formula_source"] = formula.source
        if r.heading_level is not None:
            ext["heading_level"] = r.heading_level
        if r.reading_order != predicted_ro:
            ext["reading_order"] = r.reading_order
        self.writing(div, X.writing(r), ext, enclosing)
        self.ext(div, ext)
        if r.id in self.tables:
            return div
        if formula is not None:
            self.math(div, formula.latex, "inline" not in r.raw_label.lower())
            return div
        par = self.el(div, "p", "ocr_par", self.new_id(f"{r.id}_par"), [_bbox_prop(qbox)])
        return par

    @staticmethod
    def math(div, latex: str, block: bool) -> None:
        """A formula as MathML: ``alttext`` and a TeX ``annotation`` hold the LaTeX exactly, the presentation is
        ``latex2mathml``'s (which mends LaTeX it cannot read as it is, such as an unclosed brace), an empty ``mrow``
        where it fails."""
        m = etree.SubElement(div, f"{{{MATHML}}}math", nsmap={None: MATHML})
        if block:
            m.set("display", "block")
        m.set("alttext", latex)
        sem = etree.SubElement(m, f"{{{MATHML}}}semantics")
        sem.append(_presentation(latex))
        etree.SubElement(sem, f"{{{MATHML}}}annotation", encoding=TEX).text = latex

    def table(self, div, ft: X.FileTable, pos, direction: str | None) -> None:
        """The region's table: a ``tr`` per row, a ``td`` (``th``) per cell with its lines, else its text. A position
        no cell covers before a cell of its row gets an empty ``td`` marked as filler, so the cells after it keep
        their columns."""
        table = etree.SubElement(div, f"{{{XHTML}}}table")
        rows: dict[int, list[tuple]] = {}
        for cell, lines in ft.cells:
            rows.setdefault(cell.start_row, []).append((cell, lines))
        taken: set[tuple[int, int]] = set()
        for r in range(ft.table.num_rows):
            tr = etree.SubElement(table, f"{{{XHTML}}}tr")
            c = 0
            for cell, lines in rows.get(r, []):
                while (r, c) in taken:
                    c += 1
                while c < cell.start_col:
                    if (r, c) not in taken:
                        filler = etree.SubElement(tr, f"{{{XHTML}}}td")
                        self.ext(filler, {"filler": True})
                    c += 1
                self.cell(tr, cell, lines, pos, direction)
                taken.update((r + i, c + j) for i in range(cell.row_span) for j in range(cell.col_span))
                c += cell.col_span

    def cell(self, tr, cell, lines: list[X.FileLine], pos, direction: str | None) -> None:
        td = etree.SubElement(tr, f"{{{XHTML}}}{'th' if cell.column_header else 'td'}")
        if cell.row_span > 1:
            td.set("rowspan", str(cell.row_span))
        if cell.col_span > 1:
            td.set("colspan", str(cell.col_span))
        if cell.box is not None:
            td.set("title", _bbox_prop(self.qz.box(cell.box)))
        ext: dict[str, Any] = {}
        if lines:
            for ln in lines:
                self.line(td, ln, pos, direction)
            if cell.text != " ".join(ln.text for ln in lines if ln.text):
                ext["text"] = cell.text
        else:
            td.text = cell.text
        for key in ("row_header", "row_section"):
            if getattr(cell, key):
                ext[key] = True
        if cell.formulas:
            ext["formulas"] = cell.formulas
        self.ext(td, ext)

    def line(self, parent, ln: X.FileLine, pos, enclosing: str | None) -> None:
        qbox = self.qz.box(ln.bbox)
        props = [_bbox_prop(qbox)]
        ext = X.line_order_ext(ln, pos)
        if ln.baseline:
            qbl = self.qz.points(ln.baseline)
            std = _std_baseline(qbox, qbl) if len(qbl) >= 2 else None
            if std is not None:
                props.append(std[0])
            if std is None or not X.same_points(std[1], qbl):
                props.append(_pts_prop("x_bline", qbl))
        if ln.polygon:
            props.append(_pts_prop("poly", self.qz.points(ln.polygon)))
        if ln.confidence is not None:
            props.append(f"x_wconf {_conf_pct(ln.confidence)}")
        span = self.el(parent, "span", "ocr_line", ln.id, props)
        self.writing(span, X.writing(ln), ext, enclosing)
        direction = ln.direction or enclosing
        if ln.score is not None:
            ext["score"] = ln.score
        if ln.words:
            prev = None
            for w in ln.words:
                if prev is not None:
                    prev.tail = " "
                wprops = []
                if w.bbox is not None:
                    wprops.append(_bbox_prop(self.qz.box(w.bbox)))
                if w.confidence is not None:
                    wprops.append(f"x_wconf {_conf_pct(w.confidence)}")
                ws = self.el(span, "span", "ocrx_word", w.id, wprops)
                ws.text = w.text
                wext: dict[str, Any] = {}
                self.writing(ws, X.writing(w), wext, direction)
                if w.hyphen:
                    wext["hyphen"] = True
                if w.alternatives:
                    wext["alternatives"] = w.alternatives
                self.ext(ws, wext)
                prev = ws
            if ln.text != X.joined_words(ln):
                ext["text"] = ln.text
        else:
            span.text = ln.text or ""
            if ln.text is None:
                ext["text"] = None
        if ln.alternatives:
            ext["alternatives"] = ln.alternatives
        self.ext(span, ext)

    def write(self, width: int, height: int, uri: str | None, language: str | None) -> bytes:
        t = self.t
        units = X.units_in_order(self.regions, self.lines)
        X.in_table_order(units, self.tables)
        pos = X.line_positions(units)
        real = [u.region for u in units if not u.synthetic]
        ranks = {r.id: i for i, r in enumerate(real)}

        html = etree.Element(f"{{{XHTML}}}html", nsmap={None: XHTML})
        if language:
            html.set("lang", language)
            html.set("{http://www.w3.org/XML/1998/namespace}lang", language)
        head = etree.SubElement(html, f"{{{XHTML}}}head")
        etree.SubElement(head, f"{{{XHTML}}}title").text = ""

        def meta(name: str, content: str) -> etree._Element:
            m = etree.SubElement(head, f"{{{XHTML}}}meta")
            m.set("name", name)
            m.set("content", content)
            return m

        meta("ocr-system", P.software())
        capabilities = meta("ocr-capabilities", "")     # filled in once the page is written
        meta("ocr-number-of-pages", "1")
        if language and re.fullmatch(r"[a-z]{2}", language):     # hOCR names ISO 639-1 codes
            meta("ocr-langs", language)
        for i, m in enumerate(P.written(t.annotators)):
            meta(f"{STEP_META}{i}", P.dumps(P.record(m)))
        if language:
            self.capabilities.add("ocrp_lang")
        body = etree.SubElement(html, f"{{{XHTML}}}body")
        props = []
        if uri:
            props.append(f'image "{uri}"')
        props += [f"bbox 0 0 {width} {height}", "ppageno 0"]
        page = self.el(body, "div", "ocr_page", self.new_id("page_1"), props)
        held = X.page_writing(t)
        ext: dict[str, Any] = {}
        self.writing(page, {**held, "language": None}, ext, None)      # the language is the html's
        self.ext(page, ext)
        for u in units:
            if u.synthetic:
                parent, direction = page, held["direction"]
            else:
                parent = self.region(page, u.region, u.lines, ranks[u.region.id], held["direction"])
                direction = u.region.direction or held["direction"]
                if u.region.id in self.tables:
                    self.table(parent, self.tables[u.region.id], pos, direction)
                    continue
            for ln in u.lines:
                self.line(parent, ln, pos, direction)
        capabilities.set("content", " ".join(c for c in CAPABILITY_ORDER if c in self.capabilities))
        return etree.tostring(html, xml_declaration=True, encoding="UTF-8", doctype=DOCTYPE,
                              pretty_print=True)


def _presentation(latex: str) -> etree._Element:
    """The presentation MathML of ``latex`` (one element: ``latex2mathml``'s, its children in an ``mrow`` when it
    gives several), an empty ``mrow`` where the conversion fails."""
    try:
        from latex2mathml.converter import convert

        parts = [c for c in etree.fromstring(convert(latex)) if isinstance(c.tag, str)]
    except Exception:  # noqa: BLE001 - LaTeX an OCR model wrote may be anything; the annotation keeps it
        parts = []
    if len(parts) == 1:
        return parts[0]
    row = etree.Element(f"{{{MATHML}}}mrow")
    row.extend(parts)
    return row


def to_hocr(t: Transcription, *, image_width: int | None = None, image_height: int | None = None,
            image_uri: str | None = None, extensions: bool = True,
           policy: RenderingPolicy = DEFAULT_POLICY) -> bytes:
    """Serializes a transcription as hOCR 1.2 (XHTML, UTF-8).

    Regions become ``ocr_carea`` (or their label's class), lines ``ocr_line`` with their words as ``ocrx_word``
    (boxes, ``x_wconf``, baselines), the model and rule annotators ``linecaster-step-<n>`` metas; regions the
    rendering policy (``policy``) puts nowhere are left out with their lines. A region's table is a ``table`` of
    rows and cells holding the lines that lie in each cell, in place of the region's lines; a region's formula is
    MathML holding its LaTeX (``alttext`` and a TeX ``annotation``) and its presentation (``latex2mathml``), in
    place of the region's lines. With
    ``extensions`` what hOCR cannot hold goes into a linecaster data attribute, so ``from_hocr`` reads it back.

    Args:
        t: the transcription.
        image_width, image_height: the page image's size in pixels; default ``t.source``'s. Without either, a
            ``ValueError``.
        image_uri: the image named in the page's ``title``; default ``t.source.uri``.
        policy: the rendering policy: regions it puts nowhere are left out.
        extensions: ``False`` leaves out the linecaster data attributes (the file then only round-trips what hOCR
            itself holds).

    Example:
        from linecaster.formats import to_hocr

        html = to_hocr(page.transcription("ocr_new"), image_width=page.image.width,
                       image_height=page.image.height, image_uri="0001.webp")
    """
    width = image_width if image_width is not None else t.source.image_width
    height = image_height if image_height is not None else t.source.image_height
    if width is None or height is None:
        raise ValueError("to_hocr needs the image size (image_width/image_height or t.source)")
    uri = image_uri if image_uri is not None else t.source.uri
    return _Writer(t, extensions, policy).write(int(width), int(height), uri, t.classification("", "language"))


# ================================================================ reading

_PROP = re.compile(r'\s*([A-Za-z_][\w]*)\s*((?:"[^"]*"|[^;"])*)')


def parse_title(title: str | None) -> dict[str, str]:
    """Split an hOCR ``title`` into properties (values may be quoted and contain ``;``)."""
    out: dict[str, str] = {}
    if not title:
        return out
    for m in _PROP.finditer(title):
        name, value = m.group(1), m.group(2).strip()
        out.setdefault(name, value)
    return out


def _nums(v: str | None) -> list[float]:
    if not v:
        return []
    try:
        return [float(n) for n in v.split()]
    except ValueError:
        return []


def _bbox(props) -> list[float] | None:
    n = _nums(props.get("bbox"))
    if len(n) != 4:
        return None
    return [n[0], n[1], n[2] - n[0], n[3] - n[1]]


def _pairs(v: str | None) -> list[list[float]] | None:
    n = _nums(v)
    if len(n) < 2 or len(n) % 2:
        return None
    return [[n[i], n[i + 1]] for i in range(0, len(n), 2)]


def _classes(el) -> set[str]:
    return set((el.get("class") or "").split())


def _parse(data: bytes | str):
    try:
        return X.parse_xml(data)
    except etree.XMLSyntaxError:
        import lxml.html
        # text was decoded already: parsed as the UTF-8 it is encoded in (bytes: by their charset, as a browser)
        parser = lxml.html.HTMLParser(encoding="utf-8") if isinstance(data, str) else None
        root = lxml.html.fromstring(data if isinstance(data, bytes) else data.encode("utf-8"), parser=parser)
        return X.parse_xml(root)


def from_hocr(data: bytes | str, *, uri: str | None = None, page: int = 0,
              ground_truth: bool = False) -> Transcription:
    """Reads hOCR (XHTML or tag-soup HTML: Tesseract, OCRopus, kraken, ...) into a transcription.

    The page's box gives ``source.image_width``/``image_height`` (coordinates stay as written); linecaster's
    ``linecaster-step-<n>`` metas and data attributes, where present, restore the steps and what hOCR cannot hold.
    A file without ``ocr_page`` reads as an empty transcription.

    A ``table`` with rows and cells in an ``ocr_table`` (the element itself, or the first inside it) is read as the
    region's table: its ``td`` and ``th`` cells on the grid, with their spans, each cell's text that of the lines
    inside it. The lines stay the region's lines. An ``ocr_math`` that holds MathML is read as the region's formula:
    its ``alttext``, else its TeX ``annotation``. A word in a file other software wrote is its span's text without
    the whitespace around it, and a span of whitespace only is no word.

    The steps the file names become the transcription's annotators (a foreign file: the software ``ocr-system``
    names, as a recognition step); without any, the file is its one annotator (kind ``file``). Regions are
    classified by the region label their class reads as. ``lang``, ``dir`` and ``writing-mode`` (``writing_at``)
    become ``language`` and ``direction`` classifications of the page, a region, a line or a word, each where they
    differ from the enclosing level's.

    Args:
        data: the hOCR file's content.
        uri: the transcription's ``source.uri``; default the image the page's ``title`` names.
        page: which ``ocr_page`` of a multi-page file to read, from 0.
        ground_truth: the file is a ground truth: ``source.kind`` ``ground_truth``, and without named steps its
            annotator is people (kind ``human``).

    Example:
        from linecaster.formats import from_hocr

        with open("0001.hocr", "rb") as f:
            t = from_hocr(f.read())
        print(t.source.image_width, len(t.lines))
    """
    root, _ = _parse(data)
    pages = [el for el in root.iter() if isinstance(el.tag, str) and "ocr_page" in _classes(el)]
    if not pages:
        return X.transcription([], [], [], Source(kind="converted", format="hocr", uri=uri), ground_truth)
    pg = pages[page]
    pprops = parse_title(pg.get("title"))
    page_holds = writing_at(pg)
    state = {"line": 0, "region": 0, "orphan_row": 0, "gen": 0, "page": page_holds, "holds": {}, "of": {},
             "tables": [], "formulas": [], "own": _system(root).startswith(P.SOFTWARE)}
    found = _Found()
    _walk(pg, found, state, None)
    pbox = _bbox(pprops)
    image = pprops.get("image", "").strip().strip('"') or None
    source = Source(kind="converted", format="hocr", uri=uri or image,
                    image_width=int(pbox[2]) if pbox else None, image_height=int(pbox[3]) if pbox else None)
    t = X.transcription(found.regions, found.lines, _steps(root), source, ground_truth, **page_holds)
    by = X.annotator_of(t.annotators, "tables", "recognition", "layout")
    for target, cells in state["tables"]:
        t.tables.append(Table(annotator=by, target=target, cells=cells, num_rows=max(c.end_row for c in cells),
                              num_cols=max(c.end_col for c in cells)))
    by = X.annotator_of(t.annotators, "formulas", "recognition", "layout")
    for target, latex, source in state["formulas"]:
        t.formulas.append(Formula(annotator=by, target=target, latex=latex, source=source))
    return t


def writing_at(el) -> dict[str, str | None]:
    """The language, script and direction that hold at an element: ``lang`` (ISO 639-1 codes for three-letter ones),
    linecaster's ``script`` and the direction of ``dir`` and CSS's ``writing-mode`` in ``style`` (vertical-rl,
    vertical-lr; else ``rtl`` horizontal-rl, ``ltr`` or ``horizontal-tb`` horizontal-lr), each from the element or
    the nearest element it lies in that has one."""
    found: dict[str, str | None] = {}
    for e in (el, *el.iterancestors()):
        if not isinstance(e.tag, str):
            continue
        m = _WRITING_MODE.search(e.get("style") or "")
        for k, v in (("lang", e.get("lang")), ("dir", e.get("dir")), ("mode", m and m.group(1).lower()),
                     ("script", _ext(e).get("script") if e.get(EXT_ATTR) else None)):
            if v is not None and k not in found:
                found[k] = v
    mode, dir_ = found.get("mode"), (found.get("dir") or "").lower()
    if mode in VERTICAL:
        direction = mode
    else:
        direction = {"rtl": "horizontal-rl", "ltr": "horizontal-lr"}.get(dir_)
        if direction is None and mode == "horizontal-tb" and not dir_:
            direction = "horizontal-lr"
    return {"language": L.canonical(found.get("lang")), "script": found.get("script"), "direction": direction}


class _Found:
    """The regions and lines read so far, in document order."""

    def __init__(self):
        self.regions: list[X.FileRegion] = []
        self.lines: list[X.FileLine] = []


def _system(root) -> str:
    """The software ``ocr-system`` names (the first such ``meta``)."""
    return next(((m.get("content") or "").strip() for m in root.iter("meta") if m.get("name") == "ocr-system"), "")


def _steps(root) -> list[Annotator]:
    """linecaster's step records from the ``linecaster-step-<n>`` metas, in ``n`` order; for a foreign file,
    the software named by ``ocr-system`` as one ``recognition`` step."""
    metas = {}
    for m in root.iter("meta"):
        name, content = m.get("name") or "", m.get("content")
        if content is not None:
            metas.setdefault(name, content)
    steps = sorted(((int(k[len(STEP_META):]), v) for k, v in metas.items()
                    if k.startswith(STEP_META) and k[len(STEP_META):].isdigit()), key=lambda kv: kv[0])
    if steps:
        return [P.from_record(X.ext_loads(v)) for _, v in steps]
    system = (metas.get("ocr-system") or "").strip()
    if system and not system.startswith(P.SOFTWARE):
        return [Annotator(kind="model", step="recognition", name=system)]
    return []


def _has_line_descendant(el) -> bool:
    for d in el.iterdescendants():
        if isinstance(d.tag, str) and _classes(d) & LINE_CLASSES:
            return True
    return False


def _walk(el, t: _Found, state, region: X.FileRegion | None) -> None:
    for c in el:
        if not isinstance(c.tag, str):
            continue
        cls = _classes(c)
        # ocr_header/ocr_footer/ocr_textfloat are line classes inside a region (Tesseract) and
        # region classes at page level: a page-level one is a line only as a span without lines
        if cls & LINE_CLASSES and (region is not None or not (cls & REGION_CLASSES)
                                   or (c.tag == "span" and not _has_line_descendant(c))):
            _line(c, t, state, region)
        elif region is None and cls & REGION_CLASSES:
            r = _region(c, cls, t, state)
            state["region_row"] = 0
            _walk(c, t, state, r)
            state["orphan_row"] = 0
            _table(c, r, t, state)
            if "ocr_math" in cls:
                _formula(c, r, state)
        else:
            _walk(c, t, state, region)


def _table(el, region: X.FileRegion, t: _Found, state) -> None:
    """The table of a region whose element is a ``table`` or holds one (the first): its ``td`` and ``th`` on the
    grid, a cell's text that of the lines inside it (without lines: its text content), its box its own ``bbox``,
    else its lines'. linecaster's extension restores a cell's text where it differs from its lines', a row header
    or section, its formulas, and leaves out the empty cells it wrote only to keep columns (``filler``)."""
    from linecaster.data.transcription import Cell
    from linecaster.formats.html_table import placed

    table = el if el.tag == "table" else next(iter(el.iter("table")), None)
    if table is None:
        return
    lines = {ln.id: ln for ln in t.lines if ln.region_id == region.id}
    cells = []
    for td, r, c, rs, cs in placed(table):
        ext = _ext(td)
        if ext.get("filler"):
            continue
        inside = [lines[state["of"][d]] for d in td.iter() if d in state["of"] and state["of"][d] in lines]
        own = _bbox(parse_title(td.get("title")))
        if inside:
            text = " ".join(ln.text for ln in inside if ln.text)
            box = own or X.unit_bbox(inside)
        else:
            text, box = " ".join("".join(td.itertext()).split()), own
        cells.append(Cell(start_row=r, end_row=r + rs, start_col=c, end_col=c + cs, text=ext.get("text", text),
                          box=box, column_header=td.tag == "th", row_header=bool(ext.get("row_header")),
                          row_section=bool(ext.get("row_section")), formulas=ext.get("formulas", [])))
    if cells:
        state["tables"].append((region.id, cells))


def _formula(el, region: X.FileRegion, state) -> None:
    """The formula of an ``ocr_math`` region that holds MathML: the first ``math`` element's ``alttext``, else its TeX
    ``annotation``; linecaster's extension restores the LaTeX as its source wrote it."""
    m = next(iter(el.iter(f"{{{MATHML}}}math", "math")), None)
    if m is None:
        return
    latex = m.get("alttext") or next((a.text for a in m.iter(f"{{{MATHML}}}annotation", "annotation")
                                      if a.get("encoding") == TEX and a.text), None)
    if latex and latex.strip():
        state["formulas"].append((region.id, latex, _ext(el).get("formula_source")))


def _ext(el) -> dict[str, Any]:
    return X.ext_loads(el.get(EXT_ATTR))


def _region(el, cls: set[str], t: _Found, state) -> X.FileRegion:
    props = parse_title(el.get("title"))
    ext = _ext(el)
    primary = next((c for c in el.get("class", "").split() if c in REGION_CLASSES), "ocr_carea")
    rid = el.get("id")
    if not rid:
        state["gen"] += 1
        rid = f"block_{state['gen']}"
    poly = _pairs(props.get("poly"))
    bbox = _bbox(props) or (X.bounds(poly) if poly else [0.0, 0.0, 0.0, 0.0])
    r = X.FileRegion(rid, ext.get("label", CLASS_TO_LABEL.get(primary, "text")), ext.get("raw_label", primary),
                     poly or X.rect(bbox), bbox, ext.get("score"), ext.get("heading_level"),
                     ext.get("reading_order", state["region"]))
    state["holds"][rid] = X.narrower(r, writing_at(el), state["page"])
    state["region"] += 1
    t.regions.append(r)
    return r


def _line(el, t: _Found, state, region: X.FileRegion | None) -> None:
    props = parse_title(el.get("title"))
    ext = _ext(el)
    rank = state["line"]
    state["line"] += 1
    if region is None:
        row = state["orphan_row"]
        state["orphan_row"] += 1
    else:
        row = state.get("region_row", 0)
        state["region_row"] = row + 1
    lid = el.get("id") or f"line_{rank}"
    fl = X.FileLine(lid, None, 0, 0, None)
    holds = X.narrower(fl, writing_at(el), state["holds"][region.id] if region is not None else state["page"])
    words: list[X.FileWord] = []
    for we in (d for d in el.iter() if isinstance(d.tag, str) and "ocrx_word" in _classes(d)):
        word = "".join(we.itertext())
        if not state["own"]:           # other writers put whitespace in a word's span: the space that follows it
            word = word.strip()
            if not word:
                continue
        k = len(words)
        wp = parse_title(we.get("title"))
        wext = _ext(we)
        conf = wp.get("x_wconf")
        w = X.FileWord(we.get("id") or f"{lid}_w{k}", word, _bbox(wp),
                       float(conf) / 100 if conf and _nums(conf) else None, wext.get("alternatives", []),
                       bool(wext.get("hyphen")))
        X.narrower(w, writing_at(we), holds)
        words.append(w)
    poly = _pairs(props.get("poly"))
    bbox = _bbox(props) or (X.bounds(poly) if poly else [0.0, 0.0, 0.0, 0.0])
    baseline = _pairs(props.get("x_bline"))
    if baseline is None and props.get("baseline"):
        n = _nums(props["baseline"])
        if len(n) == 2:
            baseline = _baseline_from_std(bbox, n[0], n[1])
    if words:
        text = " ".join(w.text for w in words)
    else:
        text = "".join(el.itertext())
    if "text" in ext:
        text = ext["text"]
    conf = props.get("x_wconf")
    confidence = float(conf) / 100 if conf and _nums(conf) else None
    alternatives = ext.get("alternatives", [])
    if text is None:                # not read: no reading
        confidence, alternatives, words = None, [], []
    state["of"][el] = lid
    t.lines.append(X.FileLine(lid, region.id if region is not None else None, ext.get("reading_order", rank),
                              ext.get("row", row), bbox, poly, baseline, ext.get("score"), text, confidence,
                              alternatives, words, **X.writing(fl)))
