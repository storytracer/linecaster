"""Adapter ``granite-docling``: Granite Docling V2's DocLang answer (presets ``granite-docling-v2-2b`` and
``granite-docling-v2-500m``; the model card, and the reference script uv-scripts/ocr
``granite-docling-v2-saturate.py`` at 6635315).

* message = the page image, then ``settings.prompt`` (``<doclang>``: the whole page);
* the image RGB-converted and ``thumbnail``-ed (LANCZOS; down only) so its longest side is at most
  ``settings.image.longest_side_px``, sent as PNG. The cap is the reference script's: the card renders pages at
  144 DPI, and a larger scan makes the processor cut many more tiles, on which the model drops text;
* ``skip_special_tokens`` false (in the preset's sampling): DocLang's tags and location values are special tokens,
  which vLLM's default strips;
* ``settings.fine_route`` (``granite-docling-v2-500m`` only): the tokens a tile gets, sent with every request as
  ``mm_processor_kwargs`` (true: 256, false: 64). The 500M model's makers choose it page by page with the model's
  density router, a pass of its vision encoder in the client, which this adapter does not run (the pipeline's
  process holds no model): the route is the preset's, the same for every page.

The model answers in DocLang, an XML markup: one element per block in reading order (``text``, ``heading``,
``list``, ``table`` in OTSL cells, ``formula`` in LaTeX, ``picture`` with its class, ``page_header``, ``footnote``,
...), each with its box as four ``location`` values on a 512 x 512 grid. The completion is the transcription's raw
output, verbatim. ``parse`` reads it with docling-core (``DocLangDocDeserializer``, the ``docling`` extra) and adds
what it holds (``structure``), all by the step's annotator and naming the output:

* **Regions**: one per block, in the document's order, with the DoclingDocument label as its ``label`` and its
  content role from it (a running head is page furniture, a section header a heading with its
  ``heading_level``). The model also names a block's layer, and where that is not the layer of the label's role
  the region says so (``granite_docling__layer``) and its role follows the layer: a block of another label in the
  furniture layer is a ``header`` when its box's centre lies in the upper half of the page (or it has no box),
  else a ``footer``; text in the background or invisible layer is ``noise``; a picture there stays a picture. Its
  box is the block's first one, on the 512 grid until ``place`` scales it to the page image.
* **Text**: a block's text lines are its lines, each read as it is; a list item with the marker the model
  wrote before it. Inline formulas stay in their line as ``$…$``, each also a ``Formula`` on its span, as a
  ground truth marks one; a display formula's line is its LaTeX, also a ``Formula`` of the region.
* **Tables** (and a contents list the model wrote as cells, ``document_index``): a ``Table`` of the region with
  its cells, spans and headers, and one line with the cells' text.
* **Pictures**: a region without lines; the class the model gave (``natural_image``, ``chart``, ...) a
  ``picture_class`` classification, a description it wrote (the card's ``detailed`` task) a ``Description``.
* **Faults, kept and counted** (the transcription's ``granite_docling__doclang``): a completion docling-core
  cannot read is tried again cut back to its last complete elements (``truncated``: an answer that stopped at
  ``max_tokens`` or in a loop ends inside an element); one that still cannot be read (``error``) keeps its text
  as lines without regions, nothing guessed.
"""
from __future__ import annotations

import re
from typing import Any, ClassVar

from linecaster.data.transcription import Description, Formula, Transcription
from linecaster.engines.chat import ChatAdapter, data_url, png_bytes

#: the side of DocLang's location grid: a box is four values in [0, GRID)
GRID = 512
#: how many closing tags from the end a completion that cannot be read is cut back to, one after the other
CUTS = 24
_CLOSING = re.compile(r"</[a-z_]+>")
EXTENSION = "granite_docling__doclang"


def png_thumbnail(image: bytes, longest: int) -> tuple[str, tuple[int, int]]:
    """RGB, ``thumbnail((longest, longest), LANCZOS)`` (down only; 0: no resize), base64 PNG; and the size."""
    from PIL import Image

    from linecaster.images.pixels import rgb_image

    img = rgb_image(image)
    if longest and max(img.size) > longest:
        img.thumbnail((longest, longest), Image.LANCZOS)
    return png_bytes(img), img.size


def read_doclang(raw: str):
    """``(document, cut)``: the DoclingDocument docling-core reads from a DocLang completion, and how many
    characters were cut off its end to make it readable (0: none). A completion that ends inside an element is cut
    back to a closing tag and closed, the last ``CUTS`` closing tags tried from the end; ``ValueError`` when none
    gives a document."""
    from linecaster.formats.docling import require_docling

    require_docling()
    from docling_core.transforms.deserializer.doclang import DocLangDocDeserializer

    text = raw.strip()
    try:
        return DocLangDocDeserializer().deserialize_str(text), 0
    except Exception as first:  # noqa: BLE001 - docling-core raises what its XML parser and its models raise
        error = first
    ends = [m.end() for m in _CLOSING.finditer(text) if m.group() != "</doclang>"]
    for end in reversed(ends[-CUTS:]):
        try:
            return DocLangDocDeserializer().deserialize_str(text[:end] + "</doclang>"), len(text) - end
        except Exception:  # noqa: BLE001, S112 - the next cut
            continue
    raise ValueError(f"not readable as DocLang: {type(error).__name__}: {error}") from error


def _inline(doc, group) -> tuple[str, list[tuple[int, int, str]]]:
    """An inline group's text, its parts joined as the model wrote them, a formula as ``$…$``; and the formulas'
    spans in it (start, end, LaTeX)."""
    from docling_core.types.doc import FormulaItem

    text, spans = "", []
    for ref in group.children:
        child = ref.resolve(doc)
        part = getattr(child, "text", "") or ""
        if isinstance(child, FormulaItem):
            spans.append((len(text), len(text) + len(part) + 2, part))
            part = f"${part}$"
        text += part
    return text, spans


def structure(t: Transcription, doc, annotator: int = 0, output: int = 0) -> int:
    """Adds what the DoclingDocument ``doc`` (read from ``t``'s raw output ``output``) holds to ``t``, by
    ``annotator`` (module docstring), boxes on the 512 grid; returns the number of regions."""
    from docling_core.types.doc import (ContentLayer, CoordOrigin, FormulaItem, InlineGroup, ListItem, PictureItem,
                                        SectionHeaderItem, TableItem)

    from linecaster.data.policy import ROLES, role_of_label
    from linecaster.formats.docling import from_table_data

    a, o = annotator, output
    inline: dict[str, tuple[str, list]] = {}       # a block's ref -> the text and formulas of its inline group
    inside: set[str] = set()                       # the parts of inline groups: no blocks of their own
    loose: dict[str, tuple[str, list]] = {}        # an inline group that is no block's child: a block of its own
    for item, _ in doc.iterate_items(with_groups=True, included_content_layers=set(ContentLayer)):
        if isinstance(item, InlineGroup):
            inside.update(ref.cref for ref in item.children)
            parent = item.parent.resolve(doc) if item.parent is not None else None
            (inline if hasattr(parent, "prov") else loose)[parent.self_ref if hasattr(parent, "prov")
                                                           else item.self_ref] = _inline(doc, item)
    regions: list[str] = []
    lines: list[str] = []
    rows: list[int] = []

    def add_lines(rid: str, text: str, spans=()) -> None:
        start = 0
        for k, s in enumerate(text.split("\n") if text else []):
            line = t.add_line(a, f"{rid}_l{k}", region=rid, output=o)
            t.read(a, line, s, output=o)
            lines.append(line.id)
            rows.append(k)
            for lo, hi, latex in spans:                         # the formulas that lie in this line
                if start <= lo and hi <= start + len(s):
                    t.formulas.append(Formula(annotator=a, output=o, target=f"{line.id}[{lo - start}:{hi - start}]",
                                              latex=latex))
            start += len(s) + 1

    k = 0
    for item, _ in doc.iterate_items(with_groups=True, included_content_layers=set(ContentLayer)):
        if isinstance(item, InlineGroup):
            if item.self_ref not in loose:
                continue
            rid = f"text_{k}"
            t.add_region(a, rid, None, label="text", role="text", output=o)
            regions.append(rid)
            add_lines(rid, *loose[item.self_ref])
            k += 1
            continue
        if not hasattr(item, "prov") or item.self_ref in inside:      # a group, or a part of an inline group
            continue
        label = str(getattr(item.label, "value", item.label))
        rid = f"{label}_{k}"
        k += 1
        box = polygon = None
        if item.prov:
            b = item.prov[0].bbox
            if b.coord_origin != CoordOrigin.TOPLEFT:
                b = b.to_top_left_origin(GRID)
            box = [b.l, b.t, b.r - b.l, b.b - b.t]
            polygon = [[b.l, b.t], [b.r, b.t], [b.r, b.b], [b.l, b.b]]
        fields: dict[str, Any] = {}
        role, layer = label, str(item.content_layer.value)
        expected = ROLES.get(role_of_label(label)[0], ("", "", "body"))[2]
        if layer not in ("body", expected):                     # the model's layer is not the label's
            fields["granite_docling__layer"] = layer
            if item.content_layer == ContentLayer.FURNITURE:
                role = "header" if box is None or box[1] + box[3] / 2 < GRID / 2 else "footer"
            elif item.content_layer in (ContentLayer.BACKGROUND, ContentLayer.INVISIBLE) \
                    and not isinstance(item, PictureItem):
                role = "noise"
        t.add_region(a, rid, box, polygon, label=label, role=role, output=o,
                     heading_level=item.level if isinstance(item, SectionHeaderItem) else None, **fields)
        regions.append(rid)
        if isinstance(item, TableItem):
            t.tables.append(from_table_data(item.data, a, rid, page_height=GRID, output=o))
            add_lines(rid, " ".join(c.text for c in item.data.table_cells if c.text))
        elif isinstance(item, PictureItem):
            meta = getattr(item, "meta", None)
            predictions = getattr(getattr(meta, "classification", None), "predictions", None) or []
            if predictions:
                t.classify(a, rid, "picture_class", predictions[0].class_name)
            described = getattr(getattr(meta, "description", None), "text", None)
            if described:
                t.descriptions.append(Description(annotator=a, output=o, target=rid, text=described))
        elif isinstance(item, FormulaItem):
            latex = (item.text or "").strip()
            if latex:
                t.formulas.append(Formula(annotator=a, output=o, target=rid, latex=latex))
            add_lines(rid, latex)
        else:
            text, spans = inline.get(item.self_ref) or (getattr(item, "text", "") or "", [])
            marker = (getattr(item, "marker", "") or "").strip() if isinstance(item, ListItem) else ""
            if marker and text and not text.startswith(marker):
                spans = [(lo + len(marker) + 1, hi + len(marker) + 1, latex) for lo, hi, latex in spans]
                text = f"{marker} {text}"
            add_lines(rid, text, spans)
    t.add_order(a, regions, lines, rows)
    return len(regions)


def read(t: Transcription, annotator: int = 0, output: int = 0) -> Transcription:
    """``t`` with what its raw output ``output`` (a DocLang completion) holds, by ``annotator``; what was found is
    counted in ``granite_docling__doclang`` (module docstring). A completion that cannot be read stays text."""
    from linecaster.engines.chat import text_lines

    raw = t.outputs[output].content
    stats: dict[str, Any] = {"blocks": 0, "missing": not raw.strip(), "truncated": False, "cut": 0, "error": None,
                             "coordinates": f"0-{GRID}"}
    try:
        doc, cut = read_doclang(raw)
    except ValueError as e:
        stats.update(error=str(e), missing=True, coordinates=None)
        setattr(t, EXTENSION, stats)
        return text_lines(t, annotator, output)
    stats.update(blocks=structure(t, doc, annotator, output), cut=cut, truncated=bool(cut))
    stats["missing"] = not stats["blocks"]
    t.source.image_width = t.source.image_height = GRID
    setattr(t, EXTENSION, stats)
    return t


def place(t: Transcription, width: int, height: int) -> Transcription:
    """Scales the regions' boxes from the 512 grid to a ``width`` x ``height`` page image, once (the coordinates are
    noted in ``granite_docling__doclang["coordinates"]``); a transcription without them, or one placed already,
    stays."""
    g = getattr(t, EXTENSION, None)
    if not g or g.get("coordinates") != f"0-{GRID}" or not width or not height:
        return t
    sx, sy = width / GRID, height / GRID
    for region in t.regions:
        if region.box is None:
            continue
        x, y, w, h = region.box
        region.box = [x * sx, y * sy, w * sx, h * sy]
        if region.polygon:
            region.polygon = [[px * sx, py * sy] for px, py in region.polygon]
    for table in t.tables:
        for cell in table.cells:
            if cell.box is not None:
                x, y, w, h = cell.box
                cell.box = [x * sx, y * sy, w * sx, h * sy]
    g["coordinates"] = "page"
    t.source.image_width, t.source.image_height = int(width), int(height)
    return t


class GraniteDoclingAdapter(ChatAdapter):
    adapter: ClassVar[str] = "granite-docling"

    @property
    def target_longest(self) -> int:
        return int(self.config["image"]["longest_side_px"])

    @property
    def fine_route(self) -> bool | None:
        """The 500M model's route for every page (``settings.fine_route``); ``None``: the request names none."""
        return self.config.get("fine_route")

    def request(self, image: bytes) -> dict:
        b64, _ = png_thumbnail(image, self.target_longest)
        body = {
            "model": self.served_name,
            "messages": [{"role": "user", "content": [data_url("image/png", b64),
                                                      {"type": "text", "text": self.prompt}]}],
            **self.sampling,
        }
        if self.fine_route is not None:
            body["mm_processor_kwargs"] = {"fine_route": bool(self.fine_route)}
        return body

    def parse(self, body: dict, backend: str | None = None) -> Transcription:
        """The structured transcription (``read``), boxes on the 512 grid until ``place``."""
        return read(self.begin(body, backend), 0, 0)

    def grounding(self, t: Transcription) -> dict | None:
        return getattr(t, EXTENSION, None)

    def place(self, t: Transcription, width: int, height: int) -> Transcription:
        return place(t, width, height)

    def settings(self) -> dict[str, Any]:
        route = {} if self.fine_route is None else {"fine_route": bool(self.fine_route)}
        return {**super().settings(), "prompt": self.prompt, "order": "image, then text",
                "image": {"format": "png", "longest_side_px": self.target_longest,
                          "resize": "thumbnail (down only), LANCZOS"}, **route}
