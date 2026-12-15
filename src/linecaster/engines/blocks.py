"""Blocks a page model answers with, as regions: what an engine does with an answer that is a list of blocks, each
with a label, a box and its content, once it has parsed the model's own markup into ``Block`` objects.

``add_blocks`` turns them into one region per block, in the order given, with its lines:

* the model's label is the region's ``label``, verbatim; ``role`` its content role (``linecaster.data.policy.ROLES``;
  a label the engine does not know is ``other`` and is counted, ``unknown``); a heading's level the number of ``#``
  its first line starts with (taken off the text) unless the block gives one;
* a block's content lines are the region's lines, each read as it is. A model gives boxes for blocks, not lines: a
  line's box is the block's split into equal rows and says so (``<prefix>__estimated``);
* a ``table`` (HTML, read by ``linecaster.formats.html_table``, or a ``Table``) is the region's table, a ``formula``
  its ``Formula``; a ``description`` (what a model wrote about a picture or read off a chart) a ``Description`` of
  the region, which then has no lines: no text derived from the page contains it;
* a block without a box is lines without a region (text outside the model's blocks).

The counts are the transcription's ``<prefix>__grounding`` (``blocks``, ``unknown``, ``malformed``, ``generated``,
``unplaced``, ``missing``, ``truncated``, ``coordinates``), which a page recognizer adds to its stats. With ``scale``
the boxes are in the model's units on a page of ``scale`` x ``scale`` until ``place`` puts them on the page image.

``picture_placeholders`` is for a model that answers with the page's Markdown and marks only its pictures: the
placeholders become picture regions, the text stays lines without regions. ``html_lines`` reads a block a model
wrote as HTML into its lines of text.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from linecaster.data.transcription import Description, Formatting, Formula, Table, Transcription

_HEADING = re.compile(r"^(#{1,6})\s+")
_ID = re.compile(r"[^a-z0-9_]+")


@dataclass
class Block:
    """One block of a model's answer.

    Attributes:
        label: the model's label, verbatim.
        role: its content role; ``None`` for a label the engine does not know.
        box: ``[x1, y1, x2, y2]``; ``None`` for text outside the model's blocks.
        lines: its content lines.
        level: a heading's level, where the model gives one.
        table: the block's table: HTML, or a ``Table`` (its target and annotator are set here).
        formula: the block's LaTeX.
        description: ``(kind, text, format)`` of what the model wrote about the block; the block then has no lines.
        formatting: per content line, how its characters are set.
        fields: extension fields of the region.
    """

    label: str
    role: str | None
    box: list[float] | None
    lines: list[str] = field(default_factory=list)
    level: int | None = None
    table: Table | str | None = None
    formula: str | None = None
    description: tuple[str, str, str] | None = None
    formatting: list[list[Formatting]] | None = None
    fields: dict[str, Any] = field(default_factory=dict)


def trim(texts: list[str]) -> list[str]:
    """Content lines without the empty lines around them (the separators between blocks)."""
    lo, hi = 0, len(texts)
    while lo < hi and not texts[lo].strip():
        lo += 1
    while hi > lo and not texts[hi - 1].strip():
        hi -= 1
    return texts[lo:hi]


def add_blocks(t: Transcription, annotator: int, output: int, blocks: list[Block], prefix: str,
               scale: int | None = None, malformed: list[str] | None = None) -> Transcription:
    """``t`` with ``blocks`` as regions and lines (module docstring), by ``annotator`` and from raw output ``output``;
    ``malformed``: the markup the engine could not read, listed in the counts."""
    from linecaster.formats.html_table import table_from_html

    a, o = annotator, output
    finish = t.outputs[o].finish_reason
    regions: list[str] = []
    lines: list[str] = []
    rows: list[int] = []
    unknown: list[str] = []
    generated = unplaced = 0

    def add_lines(texts, region_id, stem, box=None, formatting=None):
        for k, text in enumerate(texts):
            geometry: dict[str, Any] = {}
            if box is not None:                                # the block's box split into equal rows
                x1, y1, x2, y2 = box
                h = (y2 - y1) / len(texts)
                top = y1 + k * h
                geometry = {"box": [x1, top, x2 - x1, h],
                            "polygon": [[x1, top], [x2, top], [x2, top + h], [x1, top + h]],
                            f"{prefix}__estimated": True}
            line = t.add_line(a, f"{stem}_l{k}", region=region_id, output=o, **geometry)
            extra = {"formatting": formatting[k]} if formatting and k < len(formatting) and formatting[k] else {}
            t.read(a, line, text, output=o, **extra)
            lines.append(line.id)
            rows.append(k)

    placed = [b for b in blocks if b.box is not None]
    for i, b in enumerate(blocks):
        content, formatting = b.lines, b.formatting
        if formatting is None:
            content = trim(content)
        if b.box is None:
            unplaced += len(content)
            add_lines(content, None, f"unplaced_{i}", formatting=formatting)
            continue
        if b.role is None:
            unknown.append(b.label)
        role = b.role or "other"
        rid = f"{_ID.sub('_', b.label.lower()).strip('_') or 'block'}_{i}"
        x1, y1, x2, y2 = b.box
        fields = dict(b.fields)
        if finish == "length" and b is placed[-1]:
            fields[f"{prefix}__truncated"] = True
        level = b.level
        if role in ("heading", "title") and content and (h := _HEADING.match(content[0])):
            level = level or len(h.group(1))
            content = [content[0][h.end():], *content[1:]]
        if b.description is not None:
            generated += 1
            content = []
        t.add_region(a, rid, [x1, y1, x2 - x1, y2 - y1], [[x1, y1], [x2, y1], [x2, y2], [x1, y2]], label=b.label,
                     role=role, heading_level=level, output=o, **fields)
        regions.append(rid)
        if b.description is not None:
            kind, text, fmt = b.description
            if text.strip():
                t.descriptions.append(Description(annotator=a, output=o, target=rid, kind=kind, text=text,
                                                  format=fmt))
        if b.formula:
            t.formulas.append(Formula(annotator=a, output=o, target=rid, latex=b.formula))
        table = b.table
        if isinstance(table, str):
            table = table_from_html(table, a, rid, o)
        elif table is not None:
            table = table.model_copy(update={"annotator": a, "output": o, "target": rid})
        if table is not None and b.description is None:
            t.tables.append(table)
        add_lines(content, rid, rid, b.box if content else None, formatting)
    t.add_order(a, regions, lines, rows)
    if scale:
        t.source.image_width = t.source.image_height = scale
    setattr(t, f"{prefix}__grounding", {
        "blocks": len(placed), "unknown": unknown, "malformed": list(malformed or []), "generated": generated,
        "unplaced": unplaced, "missing": not placed, "truncated": finish == "length" and bool(placed),
        "coordinates": f"0-{scale}" if scale else "page"})
    return t


def picture_placeholders(t: Transcription, annotator: int, output: int, pattern: re.Pattern, prefix: str,
                         scale: int | None, labels: dict[str, str] | None = None,
                         text: str | None = None, box_of=None) -> Transcription:
    """``t`` with one line per text line of its raw output ``output`` (``l<i>``, no geometry, as
    ``linecaster.engines.chat.text_lines`` numbers them) without the picture placeholders ``pattern`` finds: each
    becomes a region without lines (``picture_<n>``; its role from ``labels`` by the pattern's group ``label``, else
    ``picture``), its box the pattern's groups ``x1``, ``y1``, ``x2``, ``y2`` on a page of ``scale`` x ``scale``
    until ``place`` (``None``: on the page image). A line that held only a placeholder is left out, with one of the
    empty lines around it. ``text``: the text to read in the output's place (the output with other markup taken
    out, line for line). ``box_of``: for a placeholder that does not write its box, a function from the match to
    ``[x1, y1, x2, y2]`` or None (a region without a box)."""
    a, o = annotator, output
    regions: list[str] = []
    ids: list[str] = []
    malformed: list[str] = []
    dropped_before = False
    last_blank = True
    for i, text in enumerate((t.outputs[o].content if text is None else text).split("\n")):
        found = list(pattern.finditer(text))
        for m in found:
            box = box_of(m) if box_of is not None else [float(m.group(k)) for k in ("x1", "y1", "x2", "y2")]
            label = (m.groupdict().get("label") or "image")
            if box is not None and not (all(0 <= v <= (scale or v) for v in box) and box[0] <= box[2]
                                        and box[1] <= box[3]):
                malformed.append(m.group(0))
                continue
            rid = f"picture_{len(regions)}"
            geometry = {}
            if box is not None:
                x1, y1, x2, y2 = (float(v) for v in box)
                geometry = {"box": [x1, y1, x2 - x1, y2 - y1], "polygon": [[x1, y1], [x2, y1], [x2, y2], [x1, y2]]}
            t.add_region(a, rid, label=label, role=(labels or {}).get(label, "picture"), output=o, **geometry)
            regions.append(rid)
        if found:
            text = re.sub(r"[ \t]{2,}", " ", pattern.sub("", text))
            if not text.strip():
                dropped_before = True
                continue
        blank = not text.strip()
        if blank and dropped_before and last_blank:            # the empty line after a placeholder that had one before
            dropped_before = False
            continue
        dropped_before = False
        last_blank = blank
        line = t.add_line(a, f"l{i}", output=o)
        t.read(a, line, text, output=o)
        ids.append(line.id)
    t.add_order(a, regions, ids)
    if regions and scale:
        t.source.image_width = t.source.image_height = scale
    setattr(t, f"{prefix}__grounding", {
        "blocks": len(regions), "unknown": [], "malformed": malformed, "generated": 0, "unplaced": 0,
        "missing": False, "truncated": False, "coordinates": f"0-{scale}" if regions and scale else "page"})
    return t


def place(t: Transcription, prefix: str, width: int, height: int) -> Transcription:
    """Scales the regions' and lines' boxes from the model's units to a ``width`` x ``height`` page image, once (the
    coordinates are noted in ``<prefix>__grounding["coordinates"]``); a transcription without such boxes, or one
    placed already, stays."""
    g = getattr(t, f"{prefix}__grounding", None)
    m = re.fullmatch(r"0-(\d+)", (g or {}).get("coordinates") or "")
    if not m or not width or not height:
        return t
    scale = int(m.group(1))
    sx, sy = width / scale, height / scale
    for zone in (*t.regions, *(ln for ln in t.lines if ln.box is not None)):
        zone.polygon = [[x * sx, y * sy] for x, y in zone.polygon]
        x, y, w, h = zone.box
        zone.box = [x * sx, y * sy, w * sx, h * sy]
    g["coordinates"] = "page"
    t.source.image_width, t.source.image_height = int(width), int(height)
    return t


#: HTML's inline elements that say how text is set -> the ``Formatting`` field they set
_INLINE = {"i": ("italic", True), "em": ("italic", True), "b": ("bold", True), "strong": ("bold", True),
           "u": ("underline", True), "s": ("strikethrough", True), "del": ("strikethrough", True),
           "strike": ("strikethrough", True), "sup": ("script", "super"), "sub": ("script", "sub")}
#: elements that begin and end a line of their own
_BLOCKS = {"p", "div", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "blockquote", "pre", "caption", "dt", "dd",
           "table", "ul", "ol", "thead", "tbody", "tfoot"}
_SPACES = re.compile(r"\s+")


def html_lines(html: str) -> tuple[list[str], list[list[Formatting]], int | None]:
    """A block of HTML as lines of text: a paragraph, heading, list item or table row is a line, ``<br>`` begins a new
    one; character references are decoded and runs of whitespace are one space; a table row's cells are separated by
    a space; ``<math>`` (LaTeX inside, as OCR models write it) becomes ``$…$``, ``$$…$$`` with ``display="block"``.
    Returns the lines, for each how its characters are set (``i``, ``em``, ``b``, ``strong``, ``u``, ``s``, ``del``,
    ``sup``, ``sub``), and the level of the first heading (``h1`` to ``h6``), if any. Text that does not parse as
    HTML is returned as its lines."""
    from lxml import html as H

    try:
        root = H.fragment_fromstring(html, create_parent="div")
    except Exception:  # noqa: BLE001 - lxml refuses an empty or broken fragment
        return [x for x in html.split("\n") if x.strip()], [], None
    lines: list[str] = []
    formats: list[list[Formatting]] = []
    runs: list[tuple[str, tuple]] = []
    level: list[int] = []

    def flush() -> None:
        text, spans = "", []
        for piece, fmt in runs:
            piece = _SPACES.sub(" ", piece)
            if not text or text.endswith(" "):
                piece = piece.lstrip(" ")
            if not piece:
                continue
            if fmt:
                if spans and spans[-1][1] == fmt and spans[-1][0][1] == len(text):
                    spans[-1][0][1] = len(text) + len(piece)
                else:
                    spans.append(([len(text), len(text) + len(piece)], fmt))
            text += piece
        runs.clear()
        stripped = text.rstrip(" ")
        if not stripped:
            return
        lines.append(stripped)
        formats.append([Formatting(charspan=[a, min(b, len(stripped))], **dict(fmt))
                        for (a, b), fmt in spans if a < len(stripped)])

    def walk(el, fmt: tuple) -> None:
        tag = el.tag if isinstance(el.tag, str) else ""
        if tag in ("script", "style", "hr"):
            return
        if tag == "br":
            flush()
            return
        if tag == "math":
            latex = "".join(el.itertext()).strip()
            mark = "$$" if (el.get("display") or "").lower() == "block" else "$"
            runs.append((f"{mark}{latex}{mark}", ()))
            return
        if tag in _BLOCKS:
            flush()
        if len(tag) == 2 and tag[0] == "h" and tag[1].isdigit() and not level:
            level.append(int(tag[1]))
        if tag in _INLINE:
            fmt = tuple(sorted({**dict(fmt), _INLINE[tag][0]: _INLINE[tag][1]}.items()))
        if el.text:
            runs.append((el.text, fmt))
        for child in el:
            walk(child, fmt)
            if child.tag in ("td", "th"):
                runs.append((" ", ()))
            if child.tail:
                runs.append((child.tail, fmt))
        if tag in _BLOCKS:
            flush()

    walk(root, ())
    flush()
    return lines, formats, (level[0] if level else None)
