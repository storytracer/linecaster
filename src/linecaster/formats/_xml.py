"""Shared helpers for the ALTO, PAGE-XML and hOCR serializers (lxml only, no engines).

Every writer follows the same rule: a value goes into the format's own vocabulary when the format
has a place for it; what the format cannot hold, or what a reader would infer differently, goes into
a small JSON *extension* attached to the element (ALTO: an ``OtherTag`` of ``TYPE="linecaster"``
referenced by ``TAGREFS``; PAGE: ``UserDefined/UserAttribute[@name="linecaster"]``; hOCR: a
``data-linecaster`` attribute). Writers compute what their reader would infer and only write the
extension when it differs, so a typical page carries few or none. Readers of foreign files never
see an extension and use the inferred values.

Writers write what ``file_layout`` makes of a transcription (``FileRegion``, ``FileLine``, ``FileWord``: what a page
file holds, its labels, text and order resolved); readers collect the same and ``transcription`` turns them into
annotations.

A language, script or direction (``WRITING``) is held where it differs from the level that encloses it in the file
(a word's line, a line's region or the page, a region's page), so a page-level language is written once; readers
fill the same from what each element says or inherits (``narrower``), and ``transcription`` records the values as
classifications of the narrowest target that carries them. Only recorded values are written, never inferred ones.
"""
from __future__ import annotations

import json
import math
import re
from typing import Any, Iterable, Sequence

from lxml import etree

from linecaster.data.policy import DEFAULT_POLICY, RenderingPolicy
from linecaster.data.refs import word as word_ref
from linecaster.data.transcription import (Annotator, Cell, Edit, Formula, Line, Reading, Region, Source, Table,
                                         Transcription, Word)
from linecaster.data.writing import CHECKS, language_tag

EXT_KEY = "linecaster"
#: the classification schemes of a writing system, as page files hold them
WRITING = ("language", "script", "direction")

# ---------------------------------------------------------------- numbers and geometry


def round_half_up(v: float) -> int:
    """Round to the nearest integer, halves away from minus infinity (deterministic, unlike ``round``)."""
    return int(math.floor(v + 0.5))


def fmt_num(v: float, precision: int | None = None) -> str:
    """Format a coordinate: integral values without a decimal point; ``precision=None`` keeps the
    shortest representation that reads back to the same float (exact), an int rounds to that many
    decimals (0 = integers, half up)."""
    v = float(v)
    if precision is not None:
        if precision <= 0:
            return str(round_half_up(v))
        v = round(v, precision)
    if v.is_integer():
        return str(int(v))
    return repr(v)


def parse_num(s: str | None) -> float | None:
    if s is None:
        return None
    s = s.strip()
    if not s:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def round_bbox(bbox: Sequence[float]) -> list[float]:
    """Round a ``[x, y, w, h]`` box by its corners, so the edges land on the same integers as the
    rounded edges of neighboring geometry."""
    x0, y0 = round_half_up(bbox[0]), round_half_up(bbox[1])
    x1, y1 = round_half_up(bbox[0] + bbox[2]), round_half_up(bbox[1] + bbox[3])
    return [float(x0), float(y0), float(x1 - x0), float(y1 - y0)]


def round_points(points: Sequence[Sequence[float]], clamp: bool = False) -> list[list[float]]:
    out = []
    for x, y in points:
        xi, yi = round_half_up(x), round_half_up(y)
        if clamp:
            xi, yi = max(xi, 0), max(yi, 0)
        out.append([float(xi), float(yi)])
    return out


def bounds(points: Sequence[Sequence[float]]) -> list[float]:
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    return [min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)]


def rect(bbox: Sequence[float]) -> list[list[float]]:
    x, y, w, h = (float(v) for v in bbox)
    return [[x, y], [x + w, y], [x + w, y + h], [x, y + h]]


def fmt_points(points: Sequence[Sequence[float]], precision: int | None = None, sep: str = ",") -> str:
    return " ".join(f"{fmt_num(x, precision)}{sep}{fmt_num(y, precision)}" for x, y in points)


def parse_points(s: str | None) -> list[list[float]] | None:
    """Parse ``"x1,y1 x2,y2"`` or ``"x1 y1 x2 y2"`` (both occur in ALTO and PAGE files)."""
    if not s or not s.strip():
        return None
    nums = re.split(r"[\s,]+", s.strip())
    try:
        vals = [float(n) for n in nums if n]
    except ValueError:
        return None
    if len(vals) < 2 or len(vals) % 2:
        return None
    return [[vals[i], vals[i + 1]] for i in range(0, len(vals), 2)]


def same_points(a, b) -> bool:
    if a is None or b is None:
        return a is b
    return len(a) == len(b) and all(float(p[0]) == float(q[0]) and float(p[1]) == float(q[1])
                                    for p, q in zip(a, b))


def same_box(a, b) -> bool:
    if a is None or b is None:
        return a is b
    return len(a) == len(b) and all(float(p) == float(q) for p, q in zip(a, b))


# ---------------------------------------------------------------- extension payloads


def ext_dumps(d: dict[str, Any]) -> str:
    return json.dumps(d, ensure_ascii=False, separators=(",", ":"), sort_keys=True)


def ext_loads(s: str | None) -> dict[str, Any]:
    if not s:
        return {}
    try:
        d = json.loads(s)
    except ValueError:
        return {}
    return d if isinstance(d, dict) else {}


# ---------------------------------------------------------------- XML


def parse_xml(data: bytes | str | etree._Element) -> tuple[etree._Element, str | None]:
    """Parse XML bytes or text safely (no network, no entity expansion) and strip namespaces, so
    readers handle every schema version, with or without namespace, with the same code. Returns the
    root and the root's original namespace (None without one)."""
    if isinstance(data, etree._Element):
        root = data
    else:
        if isinstance(data, str):
            data = data.encode("utf-8")
        parser = etree.XMLParser(resolve_entities=False, no_network=True, huge_tree=True,
                                 remove_comments=True, remove_pis=True)
        root = etree.fromstring(data, parser)
    ns = etree.QName(root).namespace
    strip_namespaces(root)
    return root, ns


def strip_namespaces(root: etree._Element) -> None:
    for el in root.iter():
        if not isinstance(el.tag, str):
            continue
        el.tag = etree.QName(el).localname
        for k in list(el.attrib):
            if k.startswith("{"):
                local = etree.QName(k).localname
                v = el.attrib.pop(k)
                if local not in el.attrib:
                    el.set(local, v)
    etree.cleanup_namespaces(root)


def ncname(s: str) -> str:
    """Make ``s`` usable as an XML ID (an NCName): invalid characters become ``_``, a leading
    non-letter gets a ``_`` prefix."""
    s = re.sub(r"[^A-Za-z0-9_.\-]", "_", s)
    if not s or not (s[0].isalpha() or s[0] == "_"):
        s = "_" + s
    return s


class Quantizer:
    """Coordinate precision of a writer and what its reader will get back.

    ``precision=None`` writes floats exactly (shortest repr), ``0`` writes integers (half up), ``k``
    rounds to ``k`` decimals. Boxes are rounded by their corners."""

    def __init__(self, precision: int | None, clamp: bool = False):
        self.precision = precision
        self.clamp = clamp

    def q(self, v: float) -> float:
        p = self.precision
        if p is None:
            return float(v)
        v = float(round_half_up(v)) if p <= 0 else round(float(v), p)
        if self.clamp and v < 0:
            v = 0.0
        return v

    def box(self, b: Sequence[float]) -> list[float]:
        """The box as written and read back: ``[x, y, w, h]``."""
        if self.precision is None:
            return [float(v) for v in b]
        x0, y0 = self.q(b[0]), self.q(b[1])
        x1, y1 = self.q(b[0] + b[2]), self.q(b[1] + b[3])
        w, h = x1 - x0, y1 - y0
        if self.precision > 0:
            w, h = round(w, self.precision), round(h, self.precision)
        return [x0, y0, w, h]

    def points(self, pts: Sequence[Sequence[float]] | None) -> list[list[float]] | None:
        if pts is None:
            return None
        return [[self.q(x), self.q(y)] for x, y in pts]

    def num(self, v: float) -> str:
        return fmt_num(v, None if self.precision is None else self.precision)

    def fmt_points(self, pts: Sequence[Sequence[float]], sep: str = ",") -> str:
        return " ".join(f"{self.num(x)}{sep}{self.num(y)}" for x, y in self.points(pts))


def children(el: etree._Element, *names: str) -> list[etree._Element]:
    return [c for c in el if isinstance(c.tag, str) and c.tag in names]


def child(el: etree._Element, name: str) -> etree._Element | None:
    for c in el:
        if isinstance(c.tag, str) and c.tag == name:
            return c
    return None


# ---------------------------------------------------------------- labels

#: region label -> PAGE TextRegion/@type (text-bearing regions)
LABEL_TO_PAGE_TEXT = {
    "text": "paragraph",
    "paragraph": "paragraph",
    "title": "heading",
    "section_header": "heading",
    "page_header": "header",
    "page_footer": "footer",
    "caption": "caption",
    "footnote": "footnote",
    "list_item": "paragraph",
    "document_index": "TOC-entry",
    "handwritten_text": "paragraph",
    "reference": "paragraph",
    "code": "other",
    "formula": "other",
    "table": "other",
    "picture": "other",
    "chart": "other",
}

#: region label -> PAGE region element for regions without lines
LABEL_TO_PAGE_ELEMENT = {
    "picture": "ImageRegion",
    "chart": "ChartRegion",
    "table": "TableRegion",
    "formula": "MathsRegion",
}

#: PAGE region element (other than TextRegion) -> region label
PAGE_ELEMENT_TO_LABEL = {
    "ImageRegion": "picture",
    "LineDrawingRegion": "picture",
    "GraphicRegion": "picture",
    "ChartRegion": "chart",
    "MapRegion": "picture",
    "TableRegion": "table",
    "MathsRegion": "formula",
    "ChemRegion": "formula",
    "MusicRegion": "picture",
    "AdvertRegion": "picture",
    "SeparatorRegion": "picture",
    "NoiseRegion": "picture",
    "UnknownRegion": "text",
    "CustomRegion": "text",
}

#: Region labels as other tools name them (PAGE text types, Transkribus/eScriptorium structure
#: types, ALTO tags, PP-DocLayout names), lower-cased -> region label. Unknown names map to "text".
RAW_TO_LABEL = {
    # PAGE TextRegion/@type
    "paragraph": "text",
    "heading": "section_header",
    "caption": "caption",
    "header": "page_header",
    "footer": "page_footer",
    "page-number": "page_footer",
    "drop-capital": "text",
    "credit": "text",
    "floating": "text",
    "signature-mark": "page_footer",
    "catch-word": "page_footer",
    "marginalia": "text",
    "footnote": "footnote",
    "footnote-continued": "footnote",
    "endnote": "footnote",
    "toc-entry": "document_index",
    "list-label": "list_item",
    "other": "text",
    # the region labels themselves
    "text": "text",
    "title": "title",
    "section_header": "section_header",
    "page_header": "page_header",
    "page_footer": "page_footer",
    "list_item": "list_item",
    "picture": "picture",
    "table": "table",
    "formula": "formula",
    "chart": "chart",
    "code": "code",
    "document_index": "document_index",
    "handwritten_text": "handwritten_text",
    "reference": "reference",
    # eScriptorium / SegmOnto-style names
    "main": "text",
    "maintext": "text",
    "maintextzone": "text",
    "marginaltextzone": "text",
    "numberingzone": "page_header",
    "runningtitlezone": "page_header",
    "titlepagezone": "title",
    "quirezone": "page_footer",
    "graphiczone": "picture",
    "tablezone": "table",
    "musiczone": "picture",
    "dropcapitalzone": "text",
    # PP-DocLayout names
    "doc_title": "title",
    "paragraph_title": "section_header",
    "number": "page_footer",
    "header_image": "picture",
    "footer_image": "picture",
    "image": "picture",
    "figure": "picture",
    "figure_title": "caption",
    "table_title": "caption",
    "chart_title": "caption",
    "display_formula": "formula",
    "inline_formula": "formula",
    "formula_number": "text",
    "abstract": "text",
    "content": "document_index",
    "aside_text": "text",
    "vertical_text": "text",
    "algorithm": "code",
    "seal": "picture",
    "vision_footnote": "footnote",
}


def label_from_raw(raw: str | None, default: str = "text") -> str:
    if not raw:
        return default
    key = raw.strip().lower()
    return RAW_TO_LABEL.get(key, RAW_TO_LABEL.get(key.replace(" ", "-"), default))


# ---------------------------------------------------------------- what a page file holds


class FileWord:
    """A word as a page file holds it: its id (``<line>_w<n>`` unless the reading gave another), text, box,
    confidence, alternatives, hyphen flag and, for half of a word divided across lines (ALTO's ``SUBS_CONTENT``),
    the whole word (``subs``: the line's ``joined`` edit of the word); its language, script and direction where they
    differ from its line's, and the format's extension fields (``fields``, ``<format>__<name>``)."""

    __slots__ = ("id", "text", "bbox", "confidence", "alternatives", "hyphen", "subs", "language", "script",
                 "direction", "fields")

    def __init__(self, id: str, text: str, bbox=None, confidence: float | None = None,
                 alternatives: list[str] | None = None, hyphen: bool = False, subs: str | None = None,
                 language: str | None = None, script: str | None = None, direction: str | None = None,
                 fields: dict[str, Any] | None = None):
        self.id, self.text, self.bbox, self.confidence = id, text, bbox, confidence
        self.alternatives, self.hyphen, self.subs = list(alternatives or []), hyphen, subs
        self.language, self.script, self.direction, self.fields = language, script, direction, dict(fields or {})


class FileRegion:
    """A region as a page file holds it: its region label (``label``, from its content role) and its producer's
    own (``raw_label``), polygon and box, detection confidence (``score``), heading level and rank in the reading
    order (``None``: not in it); its language, script and direction where they differ from the page's, and the
    format's extension fields (``fields``, ``<format>__<name>``)."""

    __slots__ = ("id", "label", "raw_label", "polygon", "bbox", "score", "heading_level", "reading_order",
                 "language", "script", "direction", "fields")

    def __init__(self, id: str, label: str, raw_label: str, polygon, bbox, score: float | None = None,
                 heading_level: int | None = None, reading_order: int | None = None, language: str | None = None,
                 script: str | None = None, direction: str | None = None, fields: dict[str, Any] | None = None):
        self.id, self.label, self.raw_label, self.polygon, self.bbox = id, label, raw_label, polygon, bbox
        self.score, self.heading_level, self.reading_order = score, heading_level, reading_order
        self.language, self.script, self.direction, self.fields = language, script, direction, dict(fields or {})


class FileLine:
    """A line as a page file holds it: its region, rank on the page and row in its region, geometry, detection
    confidence (``score``), and its reading (``text`` ``None``: not read; then no confidence, alternatives or
    words); its language, script and direction where they differ from its region's (the page's for a line without
    one), and the format's extension fields (``fields``, ``<format>__<name>``)."""

    __slots__ = ("id", "region_id", "reading_order", "row", "bbox", "polygon", "baseline", "score", "text",
                 "confidence", "alternatives", "words", "language", "script", "direction", "fields")

    def __init__(self, id: str, region_id: str | None, reading_order: int, row: int, bbox, polygon=None,
                 baseline=None, score: float | None = None, text: str | None = None, confidence: float | None = None,
                 alternatives: list[str] | None = None, words: list[FileWord] | None = None,
                 language: str | None = None, script: str | None = None, direction: str | None = None,
                 fields: dict[str, Any] | None = None):
        self.id, self.region_id, self.reading_order, self.row = id, region_id, reading_order, row
        self.bbox, self.polygon, self.baseline, self.score = bbox, polygon, baseline, score
        self.text, self.confidence = text, confidence
        self.alternatives, self.words = list(alternatives or []), list(words or [])
        self.language, self.script, self.direction, self.fields = language, script, direction, dict(fields or {})


def writing(item) -> dict[str, str | None]:
    """The language, script and direction a ``FileRegion``, ``FileLine`` or ``FileWord`` holds."""
    return {k: getattr(item, k) for k in WRITING}


def narrower(item, own: dict[str, str | None], enclosing: dict[str, str | None]) -> dict[str, str | None]:
    """Sets ``item``'s language, script and direction to those of ``own`` (what its element says or inherits from
    elements the reader does not keep) that differ from ``enclosing`` (the level that encloses it); returns what holds
    for it: ``own``'s values, else ``enclosing``'s."""
    holds = {k: own.get(k) or enclosing.get(k) for k in WRITING}
    for k in WRITING:
        setattr(item, k, holds[k] if holds[k] != enclosing.get(k) else None)
    return holds


def page_writing(t: Transcription) -> dict[str, str | None]:
    """The language, script and direction recorded for the page (``Transcription.written`` of ``""``)."""
    return {k: t.written("", k) for k in WRITING}


def file_label(t: Transcription, region_id: str) -> str:
    """The region label a page file gives a region: its content role's (``Transcription.label``), and
    ``handwritten_text`` for running text classified as handwritten (the one label that carries a production)."""
    label = t.label(region_id)
    handwritten = t.classification(region_id, "production") == "handwritten"
    if label == "text" and t.role(region_id) == "paragraph" and handwritten:
        return "handwritten_text"
    return label


def heading_level(t: Transcription, region_id: str) -> int | None:
    """A region's heading level as the renderings take it: its ``heading_level`` classification, unless its role
    was classified anew by a later annotator (a heading typography classified as running text again keeps no
    level)."""
    level = t.heading_level(region_id)
    if level is None:
        return None
    roles = t.classifications_of(region_id, "role")
    levels = t.classifications_of(region_id, "heading_level")
    if roles and max(c.annotator for c in roles) > max(c.annotator for c in levels):
        return None
    return level


def hidden_line(t: Transcription, line: Line, policy: RenderingPolicy = DEFAULT_POLICY) -> bool:
    """Whether ``policy`` puts a line itself nowhere (a ``status`` classification of the line: duplicate,
    removed, ...)."""
    return t.classification(line.id, "status") is not None and policy.layer_of(t, line.id) == "none"


def file_layout(t: Transcription, policy: RenderingPolicy = DEFAULT_POLICY) -> tuple[list[FileRegion], list[FileLine]]:
    """What the writers write of ``t``: its regions and lines as a page file holds them, in list order.

    Labels from the content roles (``file_label``), heading levels that still apply (``heading_level``), each line's
    literal text (its reading, ``Transcription.text_of``), each line's region its resolved one (``region_of``). Regions
    ``policy`` puts in layer ``none`` (removed, suppressed, duplicate, separators) are left out with their lines,
    and so are lines it puts there (a line assignment's duplicates); ranks are counted among what is written.
    Languages, scripts and directions as recorded (``Transcription.written``), each where it differs from the
    enclosing level's (``narrower``)."""
    hidden = {r.id for r in t.regions if policy.layer_of(t, r.id) == "none"}
    shown = [r for r in t.regions if r.id not in hidden]
    region_ranks = t.region_ranks()
    in_order = sorted((r for r in shown if r.id in region_ranks), key=lambda r: region_ranks[r.id])
    rank = {r.id: i for i, r in enumerate(in_order)}
    page = page_writing(t)
    recorded = {str(c.target) for c in t.classifications if c.scheme in WRITING and c.target != ""}
    held = {}                                   # region id -> what holds for it
    regions = []
    for r in shown:
        polygon = r.polygon or rect(r.box or [0.0, 0.0, 0.0, 0.0])
        fr = FileRegion(r.id, file_label(t, r.id), r.label, polygon, r.box or bounds(polygon), r.confidence,
                        heading_level(t, r.id), rank.get(r.id))
        held[r.id] = narrower(fr, _written(t, r.id), page) if recorded else page
        regions.append(fr)
    line_ranks, rows = t.line_ranks(), t.rows()
    lines = [ln for ln in t.lines if t.region_of(ln) not in hidden and not hidden_line(t, ln, policy)]
    line_rank = {ln.id: i for i, ln in enumerate(sorted(lines, key=lambda ln: line_ranks[ln.id]))}
    out = []
    for ln in lines:
        bbox = ln.box or (bounds(ln.polygon) if ln.polygon else [0.0, 0.0, 0.0, 0.0])
        reading = ln.reading
        subs = _joined_words(t, ln)
        words = [] if reading is None else [
            FileWord(ln.word_id(k), w.text, w.box, w.confidence, w.alternatives, w.hyphen, subs.get(k))
            for k, w in enumerate(reading.words)]
        fl = FileLine(ln.id, t.region_of(ln), line_rank[ln.id], rows.get(ln.id, 0), bbox, ln.polygon, ln.baseline,
                      ln.confidence, t.text_of(ln), reading.confidence if reading else None,
                      reading.alternatives if reading else [], words)
        if recorded:        # a line or word nothing names holds its region's or line's
            holds = narrower(fl, _written(t, ln.id) if ln.id in recorded else {}, held.get(fl.region_id, page))
            for k, w in enumerate(words):
                ref = word_ref(ln.id, k)
                narrower(w, _written(t, ref) if ref in recorded else {}, holds)
        out.append(fl)
    return regions, out


def _written(t: Transcription, target: str) -> dict[str, str | None]:
    return {k: t.written(target, k) for k in WRITING}


def annotator_of(annotators: list[Annotator], *steps: str) -> int:
    """The latest annotator of the first of ``steps`` that has one, else the first (as the page/2 upgrade
    attributes what a record held)."""
    for step in steps:
        for i in range(len(annotators) - 1, -1, -1):
            if annotators[i].step == step:
                return i
    return 0


def transcription(regions: list[FileRegion], lines: list[FileLine], annotators: list[Annotator], source: Source,
                  ground_truth: bool = False, language: str | None = None, script: str | None = None,
                  direction: str | None = None) -> Transcription:
    """The transcription a reader made of a page file: its regions, with a ``role`` classification of their
    region label (``linecaster.data.policy.classify_label``) and a heading level, its lines with their readings,
    and one reading order (regions with a rank in it, lines by rank, with their rows); ``language``, ``script`` and
    ``direction`` the page's classifications of them, and the regions', lines' and words' theirs (by the reading
    annotator; a value that is none of its scheme's is left out). The items' ``fields`` become their extension
    fields.

    ``annotators`` are the steps the file names; without any, the file is the one annotator (kind ``file``, step
    ``transcription``, named after its format). ``ground_truth`` makes the source a ground truth and that annotator
    people (kind ``human``). What each annotator made follows the page/2 upgrade (``linecaster.data.upgrade``):
    regions by the layout step, roles, heading levels and the order by the step that set them last, lines by the
    line step, readings by recognition."""
    from linecaster.data.policy import classify_label

    if ground_truth:
        source.kind = "ground_truth"
    if not annotators:
        annotators = [Annotator(kind="human" if ground_truth else "file", step="transcription",
                                name=source.format or "unknown")]
    t = Transcription(source=source, annotators=annotators)
    layout = annotator_of(annotators, "layout", "recognition", "lines")
    role_by = annotator_of(annotators, "hierarchy", "layout", "recognition")
    lines_by = annotator_of(annotators, "lines", "recognition", "layout")
    reading_by = annotator_of(annotators, "recognition", "lines")
    order_by = annotator_of(annotators, "hierarchy", "assignment", "ordering", "lines", "layout", "recognition")
    for r in regions:
        t.regions.append(Region(annotator=layout, id=r.id, box=r.bbox, polygon=r.polygon, label=r.raw_label or "",
                                confidence=r.score, **r.fields))
        classify_label(t, role_by, r.id, r.label)
        if r.heading_level is not None:
            t.classify(role_by, r.id, "heading_level", r.heading_level)
    for ln in lines:
        reading = None
        if ln.text is not None:
            words = [Word(text=w.text, box=w.bbox, confidence=w.confidence, hyphen=w.hyphen,
                          alternatives=w.alternatives, id=None if w.id == f"{ln.id}_w{k}" else w.id, **w.fields)
                     for k, w in enumerate(ln.words)]
            reading = Reading(annotator=reading_by, text=ln.text, confidence=ln.confidence,
                              alternatives=ln.alternatives, words=words)
            for (a, e), w in zip(word_spans(ln.text, [w.text for w in ln.words]), ln.words):
                if w.subs and e > a:                     # a half of a word divided across lines: the whole word
                    t.edits.append(Edit(annotator=reading_by, target=f"{ln.id}[{a}:{e}]", kind="joined",
                                        text=w.subs))
        t.lines.append(Line(annotator=lines_by, id=ln.id, region=ln.region_id, box=ln.bbox, polygon=ln.polygon,
                            baseline=ln.baseline, confidence=ln.score, reading=reading, **ln.fields))
    if regions or lines:
        ridx = {r.id: i for i, r in enumerate(regions)}
        ordered = sorted((r for r in regions if r.reading_order is not None),
                         key=lambda r: (r.reading_order, ridx[r.id]))
        lidx = {ln.id: i for i, ln in enumerate(lines)}
        by_rank = sorted(lines, key=lambda ln: (ln.reading_order, lidx[ln.id]))
        t.add_order(order_by, [r.id for r in ordered], [ln.id for ln in by_rank], [ln.row for ln in by_rank])
    _classify_writing(t, reading_by, "", {"language": language_tag(language), "script": script,
                                          "direction": direction})
    for r in regions:
        _classify_writing(t, reading_by, r.id, writing(r))
    for ln in lines:
        _classify_writing(t, reading_by, ln.id, writing(ln))
        if ln.text is not None:
            for k, w in enumerate(ln.words):
                _classify_writing(t, reading_by, word_ref(ln.id, k), writing(w))
    return t


def _classify_writing(t: Transcription, annotator: int, target: str, values: dict[str, str | None]) -> None:
    for k in WRITING:
        if values.get(k) and CHECKS[k](values[k]):
            t.classify(annotator, target, k, values[k])


# ---------------------------------------------------------------- units and order


class Unit:
    """One top-level block a writer emits: a region with its lines, or a run of lines without a
    region (written as a synthetic block the reader drops again)."""

    __slots__ = ("region", "lines", "block_id")

    def __init__(self, region: FileRegion | None, lines: list[FileLine], block_id: str):
        self.region = region
        self.lines = lines
        self.block_id = block_id

    @property
    def synthetic(self) -> bool:
        return self.region is None


def units_in_order(regions: list[FileRegion], lines: list[FileLine]) -> list[Unit]:
    """The order in which writers emit blocks.

    Regions are sorted by ``reading_order`` (regions without one after those with one, in list
    order); each region's lines by ``reading_order``. Lines without a (known) region are placed
    before the first region whose first line comes after them; consecutive ones share one synthetic
    block. Line ``reading_order`` round-trips exactly when this document order reproduces it
    (otherwise the writers record it in the extension).
    """
    region_ids = {r.id for r in regions}
    by_region: dict[str, list[FileLine]] = {}
    orphans: list[FileLine] = []
    for ln in lines:
        if ln.region_id is not None and ln.region_id in region_ids:
            by_region.setdefault(ln.region_id, []).append(ln)
        else:
            orphans.append(ln)
    idx = {id(r): i for i, r in enumerate(regions)}
    ordered = sorted(regions, key=lambda r: (r.reading_order is None, r.reading_order or 0, idx[id(r)]))
    seq: list[tuple[FileRegion | None, list[FileLine]]] = []
    for r in ordered:
        seq.append((r, sorted(by_region.get(r.id, []), key=lambda ln: ln.reading_order)))
    oidx = {id(ln): i for i, ln in enumerate(orphans)}
    orphans.sort(key=lambda ln: (ln.reading_order, oidx[id(ln)]))
    for ln in orphans:
        pos = len(seq)
        for i, (r, lns) in enumerate(seq):
            if r is not None and lns and lns[0].reading_order > ln.reading_order:
                pos = i
                break
        # join an adjacent synthetic run
        if pos > 0 and seq[pos - 1][0] is None and (pos == len(seq) or seq[pos][0] is not None):
            seq[pos - 1][1].append(ln)
        else:
            seq.insert(pos, (None, [ln]))
    used = {r.id for r in regions} | {ln.id for ln in lines} | {w.id for ln in lines for w in ln.words}
    units, k = [], 0
    for r, lns in seq:
        if r is not None:
            units.append(Unit(r, lns, r.id))
        else:
            while f"lc_block_{k}" in used:
                k += 1
            bid = f"lc_block_{k}"
            used.add(bid)
            units.append(Unit(None, lns, bid))
    return units


def unit_bbox(lines: Iterable[FileLine]) -> list[float]:
    x0 = y0 = math.inf
    x1 = y1 = -math.inf
    for ln in lines:
        x, y, w, h = ln.bbox
        x0, y0, x1, y1 = min(x0, x), min(y0, y), max(x1, x + w), max(y1, y + h)
    return [x0, y0, x1 - x0, y1 - y0]


def region_ranks(units: list[Unit]) -> dict[str, int]:
    """The reading order a reader infers for the real regions with an order: their rank among them."""
    ordered = [u.region for u in units if u.region is not None and u.region.reading_order is not None]
    return {r.id: i for i, r in enumerate(ordered)}


class FileTable:
    """A table as hOCR and PAGE-XML write it in place of its region's lines: the region's table (the latest with
    cells, as scores and documents read it) and each cell's lines, the cells in grid order (row, then column)."""

    __slots__ = ("table", "cells")

    def __init__(self, table: Table, cells: list[tuple[Cell, list[FileLine]]]):
        self.table, self.cells = table, cells


def _share_inside(inner: Sequence[float], outer: Sequence[float]) -> float:
    """The share of box ``inner`` that box ``outer`` holds (both ``[x, y, w, h]``); a box without area counts its
    centre."""
    x, y, w, h = inner
    ox, oy, ow, oh = outer
    if w <= 0 or h <= 0:
        cx, cy = x + w / 2, y + h / 2
        return 1.0 if ox <= cx <= ox + ow and oy <= cy <= oy + oh else 0.0
    iw = min(x + w, ox + ow) - max(x, ox)
    ih = min(y + h, oy + oh) - max(y, oy)
    return max(iw, 0.0) * max(ih, 0.0) / (w * h)


def structures(t: Transcription, regions: list[FileRegion],
               lines: list[FileLine]) -> tuple[dict[str, FileTable], dict[str, Formula], list[FileLine]]:
    """The tables and formulas a writer writes in place of their regions' lines, as documents and scores read such a
    region, and the lines it still writes.

    A region with a table (one with cells) keeps its lines when each overlaps a cell's box, each in the cell that
    holds most of it, in reading order, and none otherwise (its cells then hold their text); a region with a formula
    (LaTeX that is not empty) keeps none. The lines that remain are ranked again among themselves (page rank, row in
    their region), so a reader infers their order as before."""
    shown = {r.id for r in regions}
    tables: dict[str, Table] = {tb.target: tb for tb in t.tables if tb.cells and tb.target in shown}
    formulas = {f.target: f for f in t.formulas if f.target in shown and f.target not in tables and f.latex.strip()}
    out: dict[str, FileTable] = {}
    for rid, tb in tables.items():
        cells = sorted(tb.cells, key=lambda c: (c.start_row, c.start_col))
        held: dict[int, list[FileLine]] = {i: [] for i in range(len(cells))}
        for ln in lines:
            if ln.region_id != rid:
                continue
            shares = [(_share_inside(ln.bbox, c.box), i) for i, c in enumerate(cells) if c.box is not None]
            best = max(shares, default=(0.0, -1))
            if best[0] <= 0:                     # a line outside every cell: the cells hold their text, not lines
                held = {i: [] for i in range(len(cells))}
                break
            held[best[1]].append(ln)
        out[rid] = FileTable(tb, [(c, sorted(held[i], key=lambda ln: ln.reading_order)) for i, c in enumerate(cells)])
    kept_in_tables = {id(ln) for ft in out.values() for _, lns in ft.cells for ln in lns}
    kept = [ln for ln in lines if ln.region_id not in formulas
            and (ln.region_id not in out or id(ln) in kept_in_tables)]
    if len(kept) < len(lines):
        for rank, ln in enumerate(sorted(kept, key=lambda ln: ln.reading_order)):
            ln.reading_order = rank
        by_region: dict[str | None, list[FileLine]] = {}
        for ln in kept:
            by_region.setdefault(ln.region_id, []).append(ln)
        for lns in by_region.values():
            for row, ln in enumerate(sorted(lns, key=lambda ln: ln.row)):
                ln.row = row
    return out, formulas, kept


def in_table_order(units: list[Unit], tables: dict[str, FileTable]) -> None:
    """Puts the lines of each table region in the order the file holds them: cell by cell, in grid order."""
    for u in units:
        if u.region is not None and u.region.id in tables:
            u.lines = [ln for _, lns in tables[u.region.id].cells for ln in lns]


def line_positions(units: list[Unit]) -> dict[str, tuple[int, int]]:
    """``line id -> (page rank, row in its block)`` as a reader infers them from document order."""
    out, n = {}, 0
    for u in units:
        for row, ln in enumerate(u.lines):
            out[ln.id] = (n, row)
            n += 1
    return out


def line_order_ext(ln: FileLine, pos: dict[str, tuple[int, int]]) -> dict[str, Any]:
    rank, row = pos[ln.id]
    ext: dict[str, Any] = {}
    if ln.reading_order != rank:
        ext["reading_order"] = ln.reading_order
    if ln.row != row:
        ext["row"] = ln.row
    return ext


def word_spans(text: str, words: list[str]) -> list[tuple[int, int]]:
    """Each word's characters in the line's ``text``, found in order ((0, 0) for one that is not there)."""
    out, at = [], 0
    for w in words:
        k = text.find(w, at) if w else -1
        if k < 0:
            out.append((0, 0))
            continue
        out.append((k, k + len(w)))
        at = k + len(w)
    return out


def _joined_words(t: Transcription, ln) -> dict[int, str]:
    """Word index -> the whole word, for the words of ``ln`` a ``joined`` edit covers exactly (a half of a word
    divided across lines, as ALTO writes it: ``SUBS_CONTENT``)."""
    if ln.reading is None or not ln.reading.words:
        return {}
    spans = {}
    for e in t.edits:
        target = str(e.target)
        if e.kind == "joined" and target.startswith(f"{ln.id}[") and target.endswith("]"):
            a, _, b = target[len(ln.id) + 1:-1].partition(":")
            if a.isdigit() and b.isdigit():
                spans[(int(a), int(b))] = e.text
    if not spans:
        return {}
    found = word_spans(t.text_of(ln) or "", [w.text for w in ln.reading.words])
    return {k: spans[s] for k, s in enumerate(found) if s in spans}


def joined_words(ln: FileLine) -> str:
    return " ".join(w.text for w in ln.words)


def mean_confidence(items: Iterable[tuple[str, float | None]]) -> float | None:
    """Length-weighted mean of (text, confidence) pairs; None when no item has a confidence."""
    num = den = 0.0
    for text, c in items:
        if c is None:
            continue
        n = max(len(text), 1)
        num += c * n
        den += n
    return num / den if den else None
