"""An HTML edition with page breaks -> linecaster pages: ``read_edition`` reads a whole book's HTML (an edition made
from a printed book that keeps where each printed page began, as page numbers in its markup) into one page record per
page of the print.

The HTML is read as ``linecaster.formats.html.HtmlConverter`` reads any HTML, by HTML's semantics and the source's
conventions (a catalog entry, ``linecaster.conventions``): its furniture, notes, sidenotes, editors' notes, pictures
and tables become what the conventions decide. Which elements are page breaks is a convention too: the decision
``page_break`` (``linecaster.conventions.decisions.PageBreak``) on the elements that mark them, with the page's label
from the element's text or an attribute. Nothing in this module knows a source's markup.

The text is cut where each page break stands: a line that a page break divides becomes two lines, one on each page,
and a region whose lines lie on several pages is on each of them, with the lines it has there. The pages are in the
edition's order; the text before the first page break, where the edition has any, is a page of its own without a
label (the front matter whose pages carry no number). A page holds its regions with their classifications (roles,
headings, statuses, languages), its lines and readings, the links between its regions, descriptions, and the tables,
formulas, edits and formatting of the lines it holds whole; a line divided by a page break keeps its text, not the
annotations of spans of it. Every page records the source's annotators, the conventions with their hash among them.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field

from linecaster.conventions.apply import Coverage
from linecaster.data.page import Page
from linecaster.data.refs import parse
from linecaster.data.transcription import Annotator, Line, Reading, Source, Transcription
from linecaster.formats.html import PAGE_BREAK, HtmlConverter

#: a page break's marks in a line's text, with its label
_BREAK = re.compile(f"{PAGE_BREAK[0]}([^{PAGE_BREAK[1]}]*){PAGE_BREAK[1]}")
_MARKS = re.compile(f"[{PAGE_BREAK[0]}{PAGE_BREAK[1]}]")


@dataclass
class Edition:
    """An edition read into pages: ``pages`` in order (each a ``Page`` whose ``metadata["page_label"]`` is its
    label; ``None`` for the text before the first page break), ``breaks`` the page breaks found, ``coverage`` the
    conventions' coverage of the HTML (``linecaster.conventions.apply.Coverage``), ``sha256`` the HTML's hash."""

    pages: list[Page]
    breaks: int
    coverage: Coverage = field(default_factory=Coverage)
    sha256: str | None = None

    @property
    def labels(self) -> list[str | None]:
        return [p.metadata.get("page_label") for p in self.pages]


def read_edition(data: bytes | str, conventions=None, *, item_id: str = "edition", transcription: str = "edition",
                 ground_truth: bool = False, uri: str | None = None) -> Edition:
    """Reads an HTML edition into one page per page of the print, cut at its page breaks.

    Args:
        data: the HTML (bytes: decoded by their charset, as a browser does; text: as it is).
        conventions: the source's conventions (a ``ResolvedConventions``, or a catalog entry's id); without
            them, no element is a page break and the edition is one page.
        item_id: the pages' item; a page's id is ``<item_id>-<n>`` (``n`` from 0, four digits at least).
        transcription: the name the pages' transcription takes.
        ground_truth: whether the edition is a ground truth (its people's annotator ``human``, else ``file``).
        uri: where the HTML comes from (the transcription's ``source.uri``).

    Example:
        edition = read_edition(Path("book.html").read_bytes(), "example-conventions")
        [p.metadata["page_label"] for p in edition.pages]
    """
    from lxml import html as lxml_html

    if isinstance(conventions, str):
        from linecaster.catalog.registry import catalog

        conventions = catalog().conventions(conventions)
    raw = data.encode("utf-8") if isinstance(data, str) else data
    parser = lxml_html.HTMLParser(encoding="utf-8") if isinstance(data, str) else None
    root = lxml_html.fromstring(raw, parser=parser)
    whole = Transcription(source=Source(kind="ground_truth" if ground_truth else "converted", format="html", uri=uri,
                                        sha256=hashlib.sha256(raw).hexdigest()))
    people = whole.add_annotator(Annotator(kind="human" if ground_truth else "file", step="transcription",
                                           name="html"))
    rules = whole.add_annotator(Annotator(kind="rule", step="import", name="edition", engine="edition.html.v1"))
    if conventions is not None:
        whole.annotators[rules].conventions = conventions.ref
        whole.annotators[rules].conventions_sha256 = conventions.sha256
    reading = HtmlConverter(conventions, page_breaks=True).read(root, whole, people, rules)
    whole.annotators[rules].measurements.update(reading.coverage.measurements())
    parts = split(whole)
    pages = [Page(page_id=f"{item_id}-{k:04d}", item_id=item_id, sequence=k, transcriptions={transcription: t},
                  metadata={"page_label": label}) for k, (label, t) in enumerate(parts)]
    return Edition(pages, len(parts) - 1, reading.coverage, whole.source.sha256)


def split(whole: Transcription) -> list[tuple[str | None, Transcription]]:
    """``whole`` (a transcription whose lines hold page breaks' marks, ``PAGE_BREAK``) cut into pages at them, as
    (label, transcription); the first page's label is ``None`` (the text before the first page break, empty when the
    edition begins with one)."""
    # each line's pieces: (page index, text); lines in the order they were written (the reading order, with the
    # removed regions where they stood)
    pages: list[tuple[str | None, list[tuple[Line, str, bool]]]] = [(None, [])]
    for ln in whole.lines:
        text = ln.reading.text if ln.reading is not None and ln.reading.text is not None else None
        if text is None or PAGE_BREAK[0] not in text:
            pages[-1][1].append((ln, text, True))
            continue
        pos = 0
        for m in _BREAK.finditer(text):
            before = text[pos:m.start()].strip()
            if before:
                pages[-1][1].append((ln, before, False))
            pages.append((m.group(1).strip() or None, []))
            pos = m.end()
        rest = text[pos:].strip()
        if rest:
            pages[-1][1].append((ln, rest, False))
    return [(label, _page(whole, pieces)) for label, pieces in pages]


def _page(whole: Transcription, pieces: list[tuple[Line, str | None, bool]]) -> Transcription:
    """The transcription of one page: its pieces of lines (line, text, whether the line is whole), their regions and
    what belongs to them."""
    t = Transcription(source=whole.source.model_copy(deep=True), annotators=[a.model_copy(deep=True)
                                                                              for a in whole.annotators])
    regions = {r.id: r for r in whole.regions}
    kept_regions: list[str] = []
    seen_lines: dict[str, int] = {}
    whole_lines: set[str] = set()
    line_ids: list[str] = []

    def keep_region(rid: str | None) -> None:
        while rid is not None and rid in regions and rid not in kept_regions:
            kept_regions.append(rid)
            rid = regions[rid].parent

    for ln, text, is_whole in pieces:
        keep_region(ln.region)
        n = seen_lines.get(ln.id, 0)
        seen_lines[ln.id] = n + 1
        lid = ln.id if is_whole else f"{ln.id}_p{n}"
        if is_whole:
            whole_lines.add(ln.id)
            t.lines.append(ln.model_copy(deep=True))
        else:
            copy = ln.model_copy(deep=True, update={"id": lid})
            copy.reading = Reading(annotator=ln.reading.annotator, text=_MARKS.sub("", text).strip())
            t.lines.append(copy)
        line_ids.append(lid)
    region_set = set(kept_regions)
    t.regions = [r.model_copy(deep=True) for r in whole.regions if r.id in region_set]

    def own(target: str) -> bool:
        ref = parse(target)
        if ref.id == "" or ref.page is not None:
            return ref.id == ""                     # the page's own: every page's
        if ref.span is not None or ref.word is not None:
            return ref.id in whole_lines
        return ref.id in region_set or ref.id in whole_lines

    t.classifications = [c.model_copy(deep=True) for c in whole.classifications if own(c.target)]
    t.descriptions = [d.model_copy(deep=True) for d in whole.descriptions if own(d.target)]
    t.edits = [e.model_copy(deep=True) for e in whole.edits if parse(e.target).id in whole_lines]
    t.formulas = [f.model_copy(deep=True) for f in whole.formulas if own(f.target)]
    t.links = [k.model_copy(deep=True) for k in whole.links if own(k.source) and own(k.target)]
    first_page_of_table = {r for r in region_set}
    for tb in whole.tables:
        if tb.target in first_page_of_table:
            copy = tb.model_copy(deep=True)
            for c in copy.cells:
                c.text = _MARKS.sub("", _BREAK.sub(" ", c.text or "")).strip() if c.text else c.text
            t.tables.append(copy)
    for ln in t.lines:
        if ln.id in whole_lines and ln.reading is not None and ln.reading.text and PAGE_BREAK[0] in ln.reading.text:
            ln.reading.text = _MARKS.sub("", ln.reading.text)
    o = whole.order("lines")
    ordered = set(o.lines) if o is not None else set()
    order_lines = [lid for lid in line_ids if lid.rsplit("_p", 1)[0] in ordered or lid in ordered]
    region_order = whole.order("regions")
    in_order = set(region_order.regions) if region_order is not None else set()
    rows, count = [], {}
    by_id = {ln.id: ln for ln in t.lines}
    for lid in order_lines:
        reg = by_id[lid].region
        rows.append(count.get(reg, 0))
        count[reg] = rows[-1] + 1
    t.add_order(o.annotator if o is not None else 0, [r for r in kept_regions if r in in_order], order_lines, rows)
    return t


__all__ = ["Edition", "read_edition", "split"]
