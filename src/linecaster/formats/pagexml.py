"""PAGE-XML (writes the 2019-07-15 schema; reads 2009 to 2019 namespaces) on lxml.

Mapping (see ``docs/reference/serialization.md``):

* region -> ``TextRegion`` with ``@type`` from its region label (``ImageRegion``, ``ChartRegion``,
  ``TableRegion``, ``MathsRegion`` for picture, chart, table and formula regions without lines);
  the producer's label in ``@custom`` as ``structure {type:<raw_label>;}`` (the Transkribus
  convention); the detection score as ``Coords/@conf``; reading order as
  ``ReadingOrder/OrderedGroup/RegionRefIndexed``;
* line -> ``TextLine`` (``Coords`` = polygon, or the box when there is none; ``Baseline``;
  ``TextEquiv`` with ``@conf``; alternatives as further ``TextEquiv`` with ``@index``);
* word -> ``Word`` (``Coords`` = box, ``TextEquiv``);
* language, script and direction -> ``primaryLanguage`` (a word's ``language``; PAGE's English names, ``_languages``),
  ``primaryScript`` (``"Latn - Latin"``) and ``readingDirection`` with ``textLineOrder`` (``DIRECTIONS``) on ``Page``,
  ``TextRegion``, ``TextLine`` and ``Word`` (a line's and a word's direction as ``readingDirection`` alone), each
  where it differs from the enclosing level's; ``secondaryLanguage`` and ``secondaryScript`` are read as extension
  fields;
* a region's table -> ``TableRegion`` (``@rows``, ``@columns``) holding a ``TextRegion`` per cell with its
  ``Roles/TableCellRole`` (row, column, spans, header), its box as ``Coords`` (the table's where it has none) and the
  region's lines that lie in it, else its text as ``TextEquiv``; the region's other lines are not written, as a
  document or a score leaves them out;
* a region's formula -> its region without lines (``MathsRegion`` for a formula region): PAGE has no place for
  its LaTeX, and its lines are not written, as a document or a score leaves them out;
* lines without a region go into a synthetic ``TextRegion`` the reader drops again;
* each model and rule annotator -> ``Metadata/MetadataItem[@type="processingStep"]`` (``name`` the step,
  ``value`` the preset or model, ``Labels`` of the ``linecaster`` model for the rest), read back as
  annotators (foreign files: OCR-D's processing steps with their parameters; without any, the file is the one
  annotator).

Regions the rendering policy puts nowhere (removed, suppressed, duplicate) are not written.

PAGE coordinates are non-negative integers: geometry is rounded half up (boxes by their corners)
and clamped at 0. What PAGE has no place for goes into ``UserDefined/UserAttribute[@name=
"linecaster"]``, only when a reader would infer something else.
"""
from __future__ import annotations

import re
from typing import Any

from lxml import etree

from linecaster.data.policy import DEFAULT_POLICY, RenderingPolicy
from linecaster.data.transcription import Annotator, Cell, Source, Table, Transcription
from linecaster.formats import _languages as L, _provenance as P, _xml as X

NS = "http://schema.primaresearch.org/PAGE/gts/pagecontent/2019-07-15"
XSI = "http://www.w3.org/2001/XMLSchema-instance"
SCHEMA_LOCATION = f"{NS} {NS}/pagecontent.xsd"
DEFAULT_CREATED = "1970-01-01T00:00:00"
_STRUCTURE = re.compile(r"structure\s*\{([^}]*)\}")


def _e(parent, tag: str, **attrs) -> etree._Element:
    el = etree.SubElement(parent, f"{{{NS}}}{tag}")
    for k, v in attrs.items():
        if v is not None:
            el.set(k, str(v))
    return el


def _escape_custom(v: str) -> str:
    # the custom attribute's syntax reserves ; { } and \ ; escape them as \uXXXX (Transkribus style)
    return "".join(f"\\u{ord(c):04x}" if c in ";{}\\" else c for c in v)


def _unescape_custom(v: str) -> str:
    return re.sub(r"\\u([0-9a-fA-F]{4})", lambda m: chr(int(m.group(1), 16)), v)


def structure_type(custom: str | None) -> str | None:
    if not custom:
        return None
    m = _STRUCTURE.search(custom)
    if not m:
        return None
    for part in m.group(1).split(";"):
        if ":" in part:
            k, v = part.split(":", 1)
            if k.strip() == "type":
                return _unescape_custom(v.strip())
    return None


def page_label(element: str, type_attr: str | None, structure: str | None) -> str:
    """The region label a reader gives a PAGE region."""
    if element != "TextRegion":
        return X.PAGE_ELEMENT_TO_LABEL.get(element, "text")
    if structure and structure.strip().lower() in X.RAW_TO_LABEL:
        return X.RAW_TO_LABEL[structure.strip().lower()]
    return X.label_from_raw(type_attr)


def page_raw_label(element: str, type_attr: str | None, structure: str | None) -> str:
    if structure:
        return structure
    if element == "TextRegion":
        return type_attr or ""
    return element


def _conf(v: float | None) -> str | None:
    return None if v is None else repr(float(v))


#: (``readingDirection``, ``textLineOrder``) of a page or region -> its direction
BLOCK_DIRECTIONS = {("left-to-right", "top-to-bottom"): "horizontal-lr",
                    ("right-to-left", "top-to-bottom"): "horizontal-rl",
                    ("top-to-bottom", "right-to-left"): "vertical-rl",
                    ("top-to-bottom", "left-to-right"): "vertical-lr"}
_BLOCK_ATTRS = {v: k for k, v in BLOCK_DIRECTIONS.items()}
#: a line's or word's direction -> its ``readingDirection``
_LINE_ATTRS = {"horizontal-lr": "left-to-right", "horizontal-rl": "right-to-left", "vertical-rl": "top-to-bottom",
               "vertical-lr": "top-to-bottom"}


def block_direction(reading: str | None, line_order: str | None) -> str | None:
    """The direction of a page or region with this ``readingDirection`` and ``textLineOrder`` (``BLOCK_DIRECTIONS``;
    a horizontal reading direction without a line order: lines top to bottom); ``None`` for any other combination."""
    if line_order is None and reading in ("left-to-right", "right-to-left"):
        line_order = "top-to-bottom"
    return BLOCK_DIRECTIONS.get((reading, line_order))


def line_direction(reading: str | None, enclosing: str | None) -> str | None:
    """The direction of a line or word with this ``readingDirection``: left-to-right horizontal-lr, right-to-left
    horizontal-rl, top-to-bottom the enclosing level's direction where that is vertical; ``None`` otherwise."""
    if reading == "top-to-bottom":
        return enclosing if enclosing in ("vertical-rl", "vertical-lr") else None
    return {"left-to-right": "horizontal-lr", "right-to-left": "horizontal-rl"}.get(reading or "")


class _Writer:
    def __init__(self, t: Transcription, extensions: bool, policy: RenderingPolicy = DEFAULT_POLICY):
        self.t = t
        self.regions, self.lines = X.file_layout(t, policy)
        self.tables, _, self.lines = X.structures(t, self.regions, self.lines)
        self.used = {r.id for r in self.regions} | {ln.id for ln in self.lines} | {
            w.id for ln in self.lines for w in ln.words}
        self.page_writing = X.page_writing(t)
        self.qz = X.Quantizer(0, clamp=True)
        self.extensions = extensions

    def writing(self, el, values: dict[str, str | None], ext: dict[str, Any], enclosing: str | None = None,
                block: bool = False, language: str = "primaryLanguage") -> None:
        """Writes a language, script and direction as PAGE's attributes (a page's or region's direction as
        ``readingDirection`` and ``textLineOrder``, a line's or word's, with the ``enclosing`` level's direction, as
        ``readingDirection``), and into ``ext`` what a reader would read otherwise (a language PAGE has no name for,
        a variant: ``de-1901``)."""
        tag, script, direction = values["language"], values["script"], values["direction"]
        if tag:
            name = L.page_language(tag)
            if name:
                el.set(language, name)
            if L.from_page_language(name) != tag:
                ext["language"] = tag
        if script:
            value = L.page_script(script)
            if value:
                el.set("primaryScript", value)
            else:
                ext["script"] = script
        if direction:
            if block:
                el.set("readingDirection", _BLOCK_ATTRS[direction][0])
                el.set("textLineOrder", _BLOCK_ATTRS[direction][1])
            else:
                el.set("readingDirection", _LINE_ATTRS[direction])
                if line_direction(_LINE_ATTRS[direction], enclosing) != direction:
                    ext["direction"] = direction

    def new_id(self, base: str) -> str:
        i, cand = 0, base
        while cand in self.used:
            i += 1
            cand = f"{base}_{i}"
        self.used.add(cand)
        return cand

    def ext(self, el, data: dict[str, Any]) -> None:
        if data and self.extensions:
            ud = _e(el, "UserDefined")
            _e(ud, "UserAttribute", name=X.EXT_KEY, type="xsd:string", value=X.ext_dumps(data))

    def coords(self, parent, points, conf=None):
        pts = self.qz.points(points)
        if len(pts) == 1:
            pts = pts * 2
        return _e(parent, "Coords", points=X.fmt_points(pts, 0), conf=_conf(conf)), pts

    def text_equivs(self, parent, text: str | None, conf: float | None, alternatives: list[str]):
        if text is None:
            return
        te = _e(parent, "TextEquiv", index="1" if alternatives else None, conf=_conf(conf))
        _e(te, "Unicode").text = text
        for i, alt in enumerate(alternatives, start=2):
            te = _e(parent, "TextEquiv", index=str(i))
            _e(te, "Unicode").text = alt

    def region(self, page, r: X.FileRegion, lines: list[X.FileLine], predicted_ro, pos) -> None:
        element = "TextRegion"
        if r.id in self.tables:
            element = "TableRegion"
        elif not lines and r.label in X.LABEL_TO_PAGE_ELEMENT:
            element = X.LABEL_TO_PAGE_ELEMENT[r.label]
        type_attr = X.LABEL_TO_PAGE_TEXT.get(r.label, "paragraph") if element == "TextRegion" else None
        el = _e(page, element, id=r.id)
        if r.raw_label:
            el.set("custom", f"structure {{type:{_escape_custom(r.raw_label)};}}")
        if type_attr:
            el.set("type", type_attr)
        _, pts = self.coords(el, r.polygon, r.score)
        ext: dict[str, Any] = {}
        structure = r.raw_label or None
        if page_label(element, type_attr, structure) != r.label:
            ext["label"] = r.label
        if page_raw_label(element, type_attr, structure) != r.raw_label:
            ext["raw_label"] = r.raw_label
        want = self.qz.box(r.bbox)
        if not X.same_box(X.bounds(pts), want):
            ext["bbox"] = want
        if r.heading_level is not None:
            ext["heading_level"] = r.heading_level
        if r.reading_order != predicted_ro:
            ext["reading_order"] = r.reading_order
        if element == "TextRegion":
            self.writing(el, X.writing(r), ext, block=True)
        else:                           # other regions have no language, script or direction
            ext.update({k: v for k, v in X.writing(r).items() if v})
        self.ext(el, ext)
        if r.id in self.tables:
            self.table(el, r, self.tables[r.id], pos)
            return
        for ln in lines:
            self.line(el, ln, pos, r.direction or self.page_writing["direction"])

    def table(self, el, r: X.FileRegion, ft: X.FileTable, pos) -> None:
        """The cells of a region's table, each a ``TextRegion`` with its ``TableCellRole``, in grid order."""
        el.set("rows", str(ft.table.num_rows))
        el.set("columns", str(ft.table.num_cols))
        direction = r.direction or self.page_writing["direction"]
        for cell, lines in ft.cells:
            c_el = _e(el, "TextRegion", id=self.new_id(f"{r.id}_{cell.ref}"))
            ext: dict[str, Any] = {}
            if cell.box is not None:
                self.coords(c_el, X.rect(self.qz.box(cell.box)))
            else:                       # PAGE needs coordinates: the table's, and the extension says it has none
                self.coords(c_el, r.polygon)
                ext["box"] = None
            if lines and cell.text != " ".join(ln.text for ln in lines if ln.text):
                ext["text"] = cell.text
            for key in ("row_header", "row_section"):
                if getattr(cell, key):
                    ext[key] = True
            if cell.formulas:
                ext["formulas"] = cell.formulas
            self.ext(c_el, ext)
            role = _e(_e(c_el, "Roles"), "TableCellRole", rowIndex=str(cell.start_row),
                      columnIndex=str(cell.start_col))
            if cell.row_span > 1:
                role.set("rowSpan", str(cell.row_span))
            if cell.col_span > 1:
                role.set("colSpan", str(cell.col_span))
            if cell.column_header:
                role.set("header", "true")
            for ln in lines:
                self.line(c_el, ln, pos, direction)
            if not lines:
                self.text_equivs(c_el, cell.text, None, [])

    def synthetic(self, page, block_id: str, lines: list[X.FileLine], pos) -> None:
        el = _e(page, "TextRegion", id=block_id)
        self.coords(el, X.rect(X.unit_bbox(lines)))
        self.ext(el, {"synthetic": True})
        for ln in lines:
            self.line(el, ln, pos, self.page_writing["direction"])

    def line(self, region_el, ln: X.FileLine, pos, enclosing: str | None) -> None:
        el = _e(region_el, "TextLine", id=ln.id)
        ext = X.line_order_ext(ln, pos)
        self.writing(el, X.writing(ln), ext, enclosing)
        want = self.qz.box(ln.bbox)
        if ln.polygon:
            _, pts = self.coords(el, ln.polygon, ln.score)
            if not X.same_box(X.bounds(pts), want):
                ext["bbox"] = want
        else:
            self.coords(el, X.rect(want), ln.score)
            ext["polygon"] = None
        if ln.baseline:
            bl = self.qz.points(ln.baseline)
            if len(bl) >= 2:
                _e(el, "Baseline", points=X.fmt_points(bl, 0))
            else:
                ext["baseline"] = bl
        hyphen = []
        direction = ln.direction or enclosing
        for w in ln.words:
            self.word(el, w, ln, direction)
            if w.hyphen:
                hyphen.append(w.id)
        if hyphen:
            ext["hyphen"] = hyphen
        self.text_equivs(el, ln.text, ln.confidence, ln.alternatives)     # an unread line has none of them
        self.ext(el, ext)

    def word(self, line_el, w: X.FileWord, ln: X.FileLine, enclosing: str | None) -> None:
        el = _e(line_el, "Word", id=w.id)
        ext: dict[str, Any] = {}
        self.writing(el, X.writing(w), ext, enclosing, language="language")
        if w.bbox is not None:
            self.coords(el, X.rect(self.qz.box(w.bbox)))
        else:
            self.coords(el, X.rect(self.qz.box(ln.bbox)))
            ext["bbox"] = None
        self.text_equivs(el, w.text, w.confidence, w.alternatives)
        self.ext(el, ext)

    def processing_step(self, md, m: Annotator) -> None:
        """``MetadataItem type="processingStep"`` (as OCR-D records its processors): ``name`` = the step,
        ``value`` = the preset or the model; ``Labels`` of the ``linecaster`` model with the model
        (``externalId="model"``: name, engine, revision, preset, preset hash, backend, software) and the settings
        (``externalId="settings"``: one label per setting, values as ``encode_value`` writes them)."""
        when = P.processed_at(m)
        item = _e(md, "MetadataItem", type="processingStep", name=m.step, value=P.label(m),
                  date=when if when and P.is_datetime(when) else None)
        labels = _e(item, "Labels", externalModel=P.SOFTWARE, externalId="model")
        rec = P.record(m)
        for k in P.RECORD_KEYS:
            if k not in ("step", "settings") and k in rec:
                _e(labels, "Label", type=k, value=rec[k])
        _e(labels, "Label", type="software", value=P.software())
        if m.settings:
            labels = _e(item, "Labels", externalModel=P.SOFTWARE, externalId="settings")
            for k, v in m.settings.items():
                _e(labels, "Label", type=str(k), value=P.encode_value(v))

    def write(self, width: int, height: int, uri: str | None, created: str) -> bytes:
        t = self.t
        units = X.units_in_order(self.regions, self.lines)
        X.in_table_order(units, self.tables)
        in_group = [u for u in units if u.synthetic or u.region.reading_order is not None]
        ranks = X.region_ranks(units) if in_group else {u.region.id: i for i, u in enumerate(units)}
        pos = X.line_positions(units)

        root = etree.Element(f"{{{NS}}}PcGts", nsmap={None: NS, "xsi": XSI})
        root.set(f"{{{XSI}}}schemaLocation", SCHEMA_LOCATION)
        md = _e(root, "Metadata")
        _e(md, "Creator").text = P.software()
        _e(md, "Created").text = created
        _e(md, "LastChange").text = created
        steps = P.written(t.annotators)
        if steps:
            _e(md, "Comments").text = "; ".join(P.summary(m) for m in steps)
        for m in steps:
            self.processing_step(md, m)
        page = _e(root, "Page", imageFilename=uri or "", imageWidth=str(width), imageHeight=str(height))
        page_ext: dict[str, Any] = {}
        self.writing(page, self.page_writing, page_ext, block=True)
        if in_group:
            ro = _e(page, "ReadingOrder")
            used = {r.id for r in self.regions} | {u.block_id for u in units}
            gid, k = "lc_reading_order", 0
            while gid in used:
                k += 1
                gid = f"lc_reading_order_{k}"
            grp = _e(ro, "OrderedGroup", id=gid)
            for i, u in enumerate(in_group):
                _e(grp, "RegionRefIndexed", index=str(i), regionRef=u.block_id)
        self.ext(page, page_ext)
        for u in units:
            if u.synthetic:
                self.synthetic(page, u.block_id, u.lines, pos)
            else:
                self.region(page, u.region, u.lines, ranks.get(u.region.id), pos)
        return etree.tostring(root, xml_declaration=True, encoding="UTF-8", pretty_print=True)


def to_page(t: Transcription, *, image_width: int | None = None, image_height: int | None = None,
            image_uri: str | None = None, created: str = DEFAULT_CREATED, extensions: bool = True,
           policy: RenderingPolicy = DEFAULT_POLICY) -> bytes:
    """Serializes a transcription as PAGE-XML 2019-07-15.

    Regions become ``TextRegion``s (``ImageRegion``, ``ChartRegion``, ``TableRegion``, ``MathsRegion`` for
    picture, chart, table and formula regions without lines; a region's table a ``TableRegion`` of cells, each a
    ``TextRegion`` with its ``TableCellRole`` and the lines that lie in it; a region with a formula without its
    lines), lines ``TextLine``s with their words, the reading
    order an ``OrderedGroup``, the model and rule annotators ``MetadataItem``s (the mapping:
    ``docs/reference/serialization.md``); regions the rendering policy (``policy``) puts nowhere are left out with
    their lines. With ``extensions`` what PAGE cannot hold goes into a ``UserDefined``
    extension, so ``from_page`` reads it back.

    Args:
        t: the transcription.
        image_width, image_height: the page image's size in pixels; default ``t.source``'s. Without either, a
            ``ValueError``.
        image_uri: the ``Page``'s ``imageFilename``; default ``t.source.uri``.
        created: fills ``Metadata/Created`` and ``LastChange``; the default is a fixed timestamp so the output is
            byte-reproducible (pass the run's UTC time if wanted).
        policy: the rendering policy: regions it puts nowhere are left out.
        extensions: ``False`` leaves out the ``UserDefined`` extension (the file then only round-trips what PAGE
            itself holds).

    Example:
        from linecaster.formats import to_page

        xml = to_page(page.transcription("ocr_new"), image_width=page.image.width,
                      image_height=page.image.height, created="2026-11-06T00:00:00Z")
    """
    width = image_width if image_width is not None else t.source.image_width
    height = image_height if image_height is not None else t.source.image_height
    if width is None or height is None:
        raise ValueError("to_page needs the image size (image_width/image_height or t.source)")
    uri = image_uri if image_uri is not None else t.source.uri
    return _Writer(t, extensions, policy).write(int(width), int(height), uri, created)


# ================================================================ reading


def _ext(el) -> dict[str, Any]:
    ud = X.child(el, "UserDefined")
    if ud is None:
        return {}
    out: dict[str, Any] = {}
    for ua in X.children(ud, "UserAttribute"):
        if ua.get("name") == X.EXT_KEY:
            out.update(X.ext_loads(ua.get("value")))
    return out


def _points(el) -> list[list[float]] | None:
    c = X.child(el, "Coords")
    if c is None:
        return None
    if c.get("points") is not None:
        return X.parse_points(c.get("points"))
    pts = [[X.parse_num(p.get("x")) or 0.0, X.parse_num(p.get("y")) or 0.0] for p in X.children(c, "Point")]
    return pts or None


def _baseline(el) -> list[list[float]] | None:
    b = X.child(el, "Baseline")
    if b is None:
        return None
    if b.get("points") is not None:
        return X.parse_points(b.get("points"))
    pts = [[X.parse_num(p.get("x")) or 0.0, X.parse_num(p.get("y")) or 0.0] for p in X.children(b, "Point")]
    return pts or None


def _text_equivs(el) -> tuple[str | None, float | None, list[str]]:
    tes = X.children(el, "TextEquiv")
    if not tes:
        return None, None, []

    def key(te):
        v = X.parse_num(te.get("index"))
        return v if v is not None else 0.0

    tes = sorted(tes, key=key)

    def text(te):
        u = X.child(te, "Unicode")
        if u is not None:
            return u.text or ""
        p = X.child(te, "PlainText")
        return (p.text or "") if p is not None else ""

    return text(tes[0]), X.parse_num(tes[0].get("conf")), [text(te) for te in tes[1:]]


def _writing(el, get=None, language: str = "primaryLanguage", block: bool = False,
             enclosing: tuple[str | None, str | None] | str | None = None) -> tuple[dict[str, Any], dict[str, Any]]:
    """What an element says of its language, script and direction (its attributes through ``get``, default its own),
    and the extension fields for what has no value of ours: a language name or script value PAGE's tables lack
    (``page__language``, ``page__script``: ``other``), the secondary language and script
    (``page__secondary_language``, ``page__secondary_script``), a reading direction and line order that make no
    direction (``page__reading_direction``, ``page__text_line_order``). A page's or region's (``block``) direction is
    ``block_direction`` of its ``readingDirection`` and ``textLineOrder``, either missing one taken from
    ``enclosing`` (the page's pair); a line's or word's ``line_direction`` of its ``readingDirection`` within
    ``enclosing`` (the direction that holds there). linecaster's extension overrides them all."""
    get = get or el.get
    own: dict[str, str | None] = {}
    fields: dict[str, Any] = {}
    name, script = get(language), get("primaryScript")
    if name:
        own["language"] = L.from_page_language(name)
        if own["language"] is None:
            fields["page__language"] = name
    if script:
        own["script"] = L.from_page_script(script)
        if own["script"] is None:
            fields["page__script"] = script
    for attr, field in (("secondaryLanguage", "page__secondary_language"),
                        ("secondaryScript", "page__secondary_script")):
        if get(attr):
            fields[field] = get(attr)
    reading, order = get("readingDirection"), get("textLineOrder") if block else None
    if block and (reading or order):
        outer = enclosing or (None, None)
        own["direction"] = block_direction(reading or outer[0], order or outer[1])
    elif reading:
        own["direction"] = line_direction(reading, enclosing)
    if (reading or order) and not own.get("direction"):
        fields.update({k: v for k, v in (("page__reading_direction", reading), ("page__text_line_order", order)) if v})
    ext = _ext(el)
    own.update({k: ext[k] for k in X.WRITING if k in ext})
    return own, fields


def _coords_conf(el) -> float | None:
    c = X.child(el, "Coords")
    return X.parse_num(c.get("conf")) if c is not None else None


def _ro_refs(ro) -> list[str]:
    refs: list[str] = []

    def walk(group):
        kids = [c for c in group if isinstance(c.tag, str)]
        if group.tag.startswith("OrderedGroup"):
            kids.sort(key=lambda c: X.parse_num(c.get("index")) or 0.0)
        for c in kids:
            if c.tag in ("RegionRefIndexed", "RegionRef"):
                refs.append(c.get("regionRef"))
            elif "Group" in c.tag:
                if c.get("regionRef"):
                    refs.append(c.get("regionRef"))
                walk(c)

    for g in ro:
        if isinstance(g.tag, str) and "Group" in g.tag:
            if g.get("regionRef"):
                refs.append(g.get("regionRef"))
            walk(g)
    return refs


def _metadata_steps(md) -> list[Annotator]:
    """``MetadataItem type="processingStep"`` -> ``Annotator``: linecaster's from their ``Labels``; foreign
    ones (OCR-D) with ``name`` as the step, ``value`` as the model, ``Label``s of other ``Labels`` (OCR-D's
    ``parameters``) as settings."""
    steps = []
    for item in X.children(md, "MetadataItem"):
        if item.get("type") != "processingStep":
            continue
        rec: dict[str, Any] = {"step": item.get("name"), "name": item.get("value")}
        settings: dict[str, Any] = {}
        for labels in X.children(item, "Labels"):
            ours = labels.get("externalModel") == P.SOFTWARE
            for lb in X.children(labels, "Label"):
                k, v = lb.get("type"), lb.get("value")
                if k is None or v is None:
                    continue
                if ours and labels.get("externalId") == "model":
                    if k in P.RECORD_KEYS:
                        rec[k] = v
                elif ours and labels.get("externalId") == "settings":
                    settings[k] = P.decode_value(v)
                else:
                    settings[k] = v
        if settings:
            rec["settings"] = settings
        m = P.from_record(rec)
        if item.get("date"):
            m.measurements["datetime"] = item.get("date")
        steps.append(m)
    return steps


def from_page(data: bytes | str, *, uri: str | None = None, ground_truth: bool = False) -> Transcription:
    """Reads PAGE-XML (the 2009 to 2019 namespaces, ``points`` attributes or ``Point`` children) into a transcription.

    The ``Page``'s size gives ``source.image_width``/``image_height`` (coordinates stay as written); linecaster's
    ``MetadataItem``s and ``UserDefined`` extension, where present, restore the steps and what PAGE cannot hold. A
    file without ``Page`` reads as an empty transcription.

    The steps the file names become the transcription's annotators; without any, the file is its one annotator
    (kind ``file``). Regions are classified by the region label they read as (``page_label``). Languages, scripts and
    directions become classifications of the page, a region, a line or a word, each where they differ from the
    enclosing level's (``_writing``).

    Args:
        data: the PAGE-XML file's content.
        uri: the transcription's ``source.uri``; default the ``Page``'s ``imageFilename``.
        ground_truth: the file is a ground truth: ``source.kind`` ``ground_truth``, and without named steps its
            annotator is people (kind ``human``).

    Example:
        from linecaster.formats import from_page

        with open("0001.page.xml", "rb") as f:
            t = from_page(f.read())
        print([t.label(r.id) for r in t.regions])
    """
    root, ns = X.parse_xml(data)
    page = X.child(root, "Page")
    md = X.child(root, "Metadata")
    annotators = _metadata_steps(md) if md is not None else []
    namespace = {"page__namespace": ns} if ns else {}
    if page is None:
        return X.transcription([], [], annotators, Source(kind="converted", format="page", uri=uri, **namespace),
                               ground_truth)
    ro_el = X.child(page, "ReadingOrder")
    ro_refs = _ro_refs(ro_el) if ro_el is not None else None
    own, page_fields = _writing(page, block=True)
    page_holds = {k: own.get(k) for k in X.WRITING}
    page_order = (page.get("readingDirection"), page.get("textLineOrder"))

    regions: list[X.FileRegion] = []
    lines: list[X.FileLine] = []
    real_ids: list[str] = []
    region_ro_ext: dict[str, Any] = {}
    line_no = 0
    gen = 0
    tables: dict[str, list[Cell]] = {}
    table_rows: dict[str, int] = {}
    region_holds: dict[str, dict[str, str | None]] = {}
    for el in page.iter():
        if not isinstance(el.tag, str) or not el.tag.endswith("Region"):
            continue
        cell = _cell(el)
        if cell is not None:
            tid = cell[0]
            parsed = []
            for tl in X.children(el, "TextLine"):
                row = table_rows.get(tid, 0)
                table_rows[tid] = row + 1
                parsed.append(_line(tl, row, line_no, tid, region_holds.get(tid, page_holds)))
                line_no += 1
            lines.extend(parsed)
            tables.setdefault(tid, []).append(_cell_of(el, cell[1], parsed))
            continue
        ext = _ext(el)
        rid = el.get("id")
        if not rid:
            gen += 1
            rid = f"region_{gen}"
        synthetic = bool(ext.get("synthetic"))
        polygon = _points(el)
        fr = X.FileRegion(rid, "", "", None, None)
        holds = page_holds
        if not synthetic:
            own, fr.fields = _writing(el, lambda attr, el=el: _inherited(el, page, attr), block=True,
                                      enclosing=page_order)
            holds = X.narrower(fr, own, page_holds)
            region_holds[rid] = holds
        text_lines = X.children(el, "TextLine") if el.tag == "TextRegion" else []
        parsed = []
        for row, tl in enumerate(text_lines):
            parsed.append(_line(tl, row, line_no, None if synthetic else rid, holds))
            line_no += 1
        lines.extend(parsed)
        if not polygon:     # a region without Coords: the box around its lines
            polygon = X.rect(X.unit_bbox(parsed) if parsed else [0.0, 0.0, 0.0, 0.0])
        if synthetic:
            continue
        type_attr = el.get("type")
        structure = structure_type(el.get("custom"))
        regions.append(X.FileRegion(
            rid, ext.get("label", page_label(el.tag, type_attr, structure)),
            ext.get("raw_label", page_raw_label(el.tag, type_attr, structure)), polygon,
            ext.get("bbox", X.bounds(polygon)), _coords_conf(el), ext.get("heading_level"),
            **X.writing(fr), fields=fr.fields))
        real_ids.append(rid)
        if "reading_order" in ext:
            region_ro_ext[rid] = ext["reading_order"]

    real = set(real_ids)
    seq = [r for r in dict.fromkeys(ro_refs) if r in real] if ro_refs is not None else real_ids
    rank = {rid: i for i, rid in enumerate(seq)}
    for r in regions:
        r.reading_order = region_ro_ext[r.id] if r.id in region_ro_ext else rank.get(r.id)

    w = X.parse_num(page.get("imageWidth"))
    h = X.parse_num(page.get("imageHeight"))
    source = Source(kind="converted", format="page", uri=uri or page.get("imageFilename") or None,
                    image_width=int(w) if w else None, image_height=int(h) if h else None, **namespace,
                    **page_fields)
    t = X.transcription(regions, lines, annotators, source, ground_truth, **page_holds)
    by = X.annotator_of(t.annotators, "tables", "recognition", "layout")
    for target, cells in tables.items():
        t.tables.append(Table(annotator=by, target=target, cells=cells, num_rows=max(c.end_row for c in cells),
                              num_cols=max(c.end_col for c in cells)))
    return t


def _cell(el) -> tuple[str, Any] | None:
    """For a ``TextRegion`` with a ``TableCellRole`` in a ``TableRegion`` with an id: the table's id and the role."""
    parent = el.getparent()
    if not el.tag.endswith("TextRegion") or parent is None or not str(parent.tag).endswith("TableRegion"):
        return None
    roles = X.child(el, "Roles")
    role = X.child(roles, "TableCellRole") if roles is not None else None
    if role is None or not parent.get("id"):
        return None
    return parent.get("id"), role


def _cell_of(el, role, lines: list[X.FileLine]) -> Cell:
    """A cell: its place and spans from its ``TableCellRole``, its text that of its lines (without lines: its
    ``TextEquiv``), its box its ``Coords``; linecaster's extension restores a cell's text where it differs from its
    lines', a cell without a box, a row header or section and its formulas."""
    ext = _ext(el)

    def num(attr: str, default: int) -> int:
        try:
            return max(int(role.get(attr)), 0 if default == 0 else 1)
        except (TypeError, ValueError):
            return default

    r, c, rs, cs = num("rowIndex", 0), num("columnIndex", 0), num("rowSpan", 1), num("colSpan", 1)
    text = " ".join(ln.text for ln in lines if ln.text) if lines else (_text_equivs(el)[0] or "")
    pts = _points(el)
    box = ext["box"] if "box" in ext else (X.bounds(pts) if pts else (X.unit_bbox(lines) if lines else None))
    return Cell(start_row=r, end_row=r + rs, start_col=c, end_col=c + cs, text=ext.get("text", text), box=box,
                column_header=(role.get("header") or "").lower() in ("true", "1"),
                row_header=bool(ext.get("row_header")), row_section=bool(ext.get("row_section")),
                formulas=ext.get("formulas", []))


def _inherited(el, page, attr: str) -> str | None:
    """``attr`` of a region ``el`` or of the nearest region it lies in (up to ``page``): PAGE nests regions,
    linecaster's are flat."""
    while el is not None and el is not page:
        if el.get(attr):
            return el.get(attr)
        el = el.getparent()
    return None


def _line(tl, row: int, rank: int, region_id: str | None, enclosing: dict[str, str | None]) -> X.FileLine:
    ext = _ext(tl)
    lid = tl.get("id") or f"line_{rank}"
    polygon = _points(tl)
    own, fields = _writing(tl, enclosing=enclosing["direction"])
    fl = X.FileLine(lid, region_id, 0, 0, None, fields=fields)
    holds = X.narrower(fl, own, enclosing)
    words = []
    for k, we in enumerate(X.children(tl, "Word")):
        wext = _ext(we)
        wpts = _points(we)
        text, conf, alts = _text_equivs(we)
        if text is None:     # PAGE allows text on glyphs only
            text = "".join((_text_equivs(g)[0] or "") for g in X.children(we, "Glyph"))
        own, fields = _writing(we, language="language", enclosing=holds["direction"])
        w = X.FileWord(we.get("id") or f"{lid}_w{k}", text,
                       wext["bbox"] if "bbox" in wext else (X.bounds(wpts) if wpts else None), conf, alts,
                       fields=fields)
        X.narrower(w, own, holds)
        words.append(w)
    for wid in ext.get("hyphen", []):
        for w in words:
            if w.id == wid:
                w.hyphen = True
    text, conf, alts = _text_equivs(tl)
    if "text" in ext:
        text = ext["text"]
    elif text is None and words:
        text = " ".join(w.text for w in words)
    if "bbox" in ext:
        bbox = ext["bbox"]
    elif polygon:
        bbox = X.bounds(polygon)
    else:
        bbox = [0.0, 0.0, 0.0, 0.0]
    confidence, alternatives = ext.get("confidence", conf), ext.get("alternatives", alts)
    if text is None:                # not read: no reading
        confidence, alternatives, words = None, [], []
    return X.FileLine(lid, region_id, ext.get("reading_order", rank), ext.get("row", row), bbox,
                      ext["polygon"] if "polygon" in ext else polygon,
                      ext["baseline"] if "baseline" in ext else _baseline(tl), _coords_conf(tl), text, confidence,
                      alternatives, words, **X.writing(fl), fields=fl.fields)
