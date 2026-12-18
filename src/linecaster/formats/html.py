"""HTML -> transcription: ``HtmlConverter`` reads an HTML tree (lxml) into regions, lines, formatting, tables,
formulas and notes, by HTML's own semantics and, where given, a source's conventions (``linecaster.conventions``).

**HTML's semantics** (no conventions needed):

- blocks: ``p``, ``div``, ``center``, ``blockquote``, ``section``, ``article``, ``pre``, ``dd``, ``dt``,
  ``figure``; ``h1``-``h6`` are headings of that level; ``li`` a list item; ``hr`` ends a block; ``br`` ends a line;
  whitespace collapses as a browser collapses it;
- formatting: ``i``/``em``/``cite``/``var`` italic, ``b``/``strong`` bold, ``u``/``ins`` underline,
  ``s``/``strike``/``del`` strikethrough, ``sup``/``sub`` script;
- tables (``table``, ``tr``, ``td``/``th`` with ``rowspan``/``colspan``, ``caption``); pictures (``img`` with its
  ``src``, ``figure``, ``figcaption``); formulas (MathML ``math`` with ``alttext``, or the LaTeX written inside a
  ``math`` without MathML children, as OCR models write it; its LaTeX normalized by ``linecaster.normalization.formulas``; a TeX ``annotation`` that differs is the formula's ``source``);
- ARIA and DPUB-ARIA roles: ``heading`` (with ``aria-level``) a heading, ``doc-pageheader`` and
  ``doc-pagefooter`` the page's furniture (header, footer), ``doc-footnote`` a note, ``doc-noteref`` a note's mark
  (not text);
- CSS, from the page's ``<style>`` sheets and inline styles, cascaded as a browser cascades it: ``display: none`` is
  removed (``hidden``), ``visibility: hidden`` printed as nothing (a space, a block break for a block),
  ``text-transform`` sets the letters' case, and the strings a ``::before`` or ``::after`` rule's ``content``
  generates are text where they print (a dash after a run-in heading); a ``content`` that counts
  (``counter()``, a list's ``::marker``) or repeats one mark as a leader generates none; ``style``, ``script``,
  ``head`` and the like are removed (``metadata``);
- writing: ``lang`` (``xml:lang`` before it) the language of the text inside, ``dir`` (``rtl``, ``ltr``; ``auto``
  and a ``bdi`` without one leave it to the element's text, resolved as HTML resolves it: the direction of its first
  strong character outside descendants with a ``dir`` of their own, else the parent's; ``bdo``'s too) its direction, CSS's ``writing-mode`` (``vertical-rl``,
  ``vertical-lr``; not on inline elements) a vertical one. Each is recorded (``language``, ``direction``
  classifications, by whoever the text is by) on the narrowest thing it differs on: the page (``""``) for the root's
  (``html``, its ``body``), a region for a block's that differs from the page's, a span of a line for runs of a line
  that differ from it (consecutive runs with one value one span, without its spaces at either end). A ``lang`` that
  is no BCP 47 tag (``language_tag``) is skipped and counted (``HtmlReading.ill_formed_languages``).

**Conventions** decide what a source's own markup means (``linecaster.conventions.decisions``): a rule's decision on an
element replaces HTML's meaning of it. ``HtmlConverter.DECISIONS`` are the decisions it applies.

Every region and line is read by the people who wrote the source (``people``) unless the rule that made it says
``by: rule`` (then by the importer's annotator). What conventions removed with ``keep_text`` is a region with status
``removed`` and its reason, read but in no text.
"""
from __future__ import annotations

import re
from collections import Counter
from contextlib import contextmanager
from dataclasses import dataclass, field

from linecaster.data.transcription import (
    Annotator, Cell as TableCell, Description, Edit as EditAnnotation, Formatting, Formula, Link, Table, Transcription,
)
from linecaster.data.writing import language_tag
from linecaster.conventions.apply import Conventions, Coverage, embodied
from linecaster.conventions.decisions import (
    TextBlock, Break, Caption, Cell, Continues, Decision, Describe, Edit, Format, Invisible, Language, Note, PageBreak,
    Picture, Remove, RunsOn, Text, Unwrap,
)
from linecaster.conventions.matchers import TreeMatcher
from linecaster.conventions.resolve import ResolvedConventions
from linecaster.normalization.formulas import clean as clean_formula, layout_brace

BLOCK_TAGS = frozenset({"p", "div", "center", "blockquote", "section", "article", "pre", "dd", "dt", "figure",
                        "dl", "ul", "ol", "address", "main", "nav", "aside", "header", "footer", "body", "html"})
HEADINGS = {f"h{i}": i for i in range(1, 7)}
REMOVED_TAGS = frozenset({"style", "script", "head", "meta", "link", "title", "noscript", "template"})
FORMATS = {"i": "italic", "em": "italic", "cite": "italic", "var": "italic", "b": "bold", "strong": "bold",
           "u": "underline", "ins": "underline", "s": "strikethrough", "strike": "strikethrough",
           "del": "strikethrough", "sup": "super", "sub": "sub"}
#: characters that print nothing (zero-width spaces and joiners, soft hyphens, bidirectional marks)
SILENT = re.compile("[­​-‏⁠-⁤⁦-⁩﻿]")
PARTS = ("header", "body", "footer")
#: the marks around a page break's label in a line's text, when the converter reads page breaks
#: (``HtmlConverter(page_breaks=True)``; private use characters, which no source's text holds in their place)
PAGE_BREAK = ("\ue000", "\ue001")
#: CSS's ``writing-mode`` values (with SVG 1.1's, which CSS reads as these) -> the writing mode
WRITING_MODES = {"horizontal-tb": "horizontal-tb", "vertical-rl": "vertical-rl", "vertical-lr": "vertical-lr",
                 "lr": "horizontal-tb", "lr-tb": "horizontal-tb", "rl": "horizontal-tb", "rl-tb": "horizontal-tb",
                 "tb": "vertical-rl", "tb-rl": "vertical-rl"}
#: inline elements: a writing mode set on one does not apply (its block's does)
INLINE_TAGS = frozenset(FORMATS) | {"span", "a", "bdi", "bdo", "abbr", "small", "big", "font", "q", "code", "kbd",
                                    "samp", "mark", "dfn", "time", "data", "tt", "label"}
#: what the walk carries of the text's writing: its language, HTML's directionality, CSS's writing mode
WRITING = ("language", "bidi", "mode")
XML_LANG = "{http://www.w3.org/XML/1998/namespace}lang"


@dataclass
class Run:
    text: str
    fmt: frozenset = frozenset()
    edit: tuple[str, str] | None = None      # (kind, other reading)
    language: str | None = None              # a BCP 47 tag
    source: str | None = None                # a formula's LaTeX as the source wrote it
    direction: str | None = None             # a writing direction (linecaster.data.writing.DIRECTIONS)


@dataclass
class TextBlock:
    """A block being read: its role, runs, and what is attached to it."""

    role: str = "paragraph"
    heading_level: int | None = None
    runs: list[Run] = field(default_factory=list)
    part: str = "body"
    by_rule: bool = False
    rows: list[list[tuple[str, int, int]]] | None = None       # a table: rows of (text, rowspan, colspan)
    file: str | None = None                                    # a picture's file
    status: tuple[str, str] | None = None                      # ("removed", reason) of a removed region kept
    group: int | None = None                                   # cells of one row of cells
    notes: list["TextBlock"] = field(default_factory=list)
    descriptions: list[tuple[str, str]] = field(default_factory=list)
    language: str | None = None                                # the block's language and direction (its element's)
    direction: str | None = None


@dataclass
class HtmlReading:
    """What an HTML tree was read into: the transcription, the coverage of the conventions, whether the page's last
    body block ends there (a ``break`` decision, or not a paragraph) or runs on (a ``runs_on`` decision about it), and
    whether its first continues the previous page's (a ``continues`` decision about it); ``ill_formed_languages``:
    the language values that are no BCP 47 tag, skipped, with how often each was met."""

    transcription: Transcription
    coverage: Coverage
    ends_paragraph: bool
    continues: bool = False
    runs_on: bool = False
    ill_formed_languages: Counter = field(default_factory=Counter)


class _Cascade:
    """The page's CSS as a browser cascades it, for the properties that decide what is read: ``display`` (``none``:
    not there), ``visibility`` (``hidden``: there but printed as nothing; inherited), ``text-transform`` (the letters'
    case; inherited) and ``writing-mode`` (horizontal or vertical; inherited, by the walk), and the text a
    ``::before`` or ``::after`` rule generates (``content``: its strings; ``generated``). The page's style sheets'
    rules (outside @-blocks; of the pseudo-elements only those two, and only their ``content``) and inline styles,
    by importance, then origin (an inline style above the sheets), specificity and order."""

    PROPERTY = re.compile(r"(text-transform|display|visibility|writing-mode)\s*:\s*([a-z-]+)\s*(!\s*important)?",
                          re.I)
    #: a ``content`` declaration, its value up to the declaration's end (strings may hold a semicolon)
    CONTENT = re.compile(r"(?<![\w-])content\s*:\s*((?:\"(?:[^\"\\]|\\.)*\"|'(?:[^'\\]|\\.)*'|[^;\"'])*)", re.I | re.S)
    _STRING = re.compile(r"\"((?:[^\"\\]|\\.)*)\"|'((?:[^'\\]|\\.)*)'", re.S)
    _ESCAPE = re.compile(r"\\(?:([0-9a-fA-F]{1,6})[ \t\n]?|\n|(.))", re.S)
    #: marks a leader repeats (a row of dots between an entry and its page)
    _LEADER = frozenset(".·…_-‒–—")

    def __init__(self, root):
        from cssselect import HTMLTranslator, SelectorError, parse

        best: dict[str, dict] = {"text-transform": {}, "display": {}, "visibility": {}, "writing-mode": {},
                                 "before": {}, "after": {}}
        order = 0

        def generate(el, where: str, decls: str, spec):
            nonlocal order
            for m in self.CONTENT.finditer(decls):
                value = m.group(1)
                important = bool(re.search(r"!\s*important\s*$", value, re.I))
                order += 1
                key = (important, 0, spec, order)
                if el not in best[where] or best[where][el][0] < key:
                    best[where][el] = (key, self._content(value))

        def declare(el, decls: str, origin: int, spec):
            nonlocal order
            for m in self.PROPERTY.finditer(decls):
                prop, value, important = m.group(1).lower(), m.group(2).lower(), bool(m.group(3))
                order += 1
                key = (important, origin, spec, order)
                if el not in best[prop] or best[prop][el][0] < key:
                    best[prop][el] = (key, value)

        tr = HTMLTranslator()
        for st in root.iter("style"):
            for selectors, decls in self._rules(st.text or ""):
                generates = self.CONTENT.search(decls) is not None
                if not self.PROPERTY.search(decls) and not generates:
                    continue
                for sel in selectors.split(","):
                    try:
                        parsed = parse(sel.strip())
                    except SelectorError:
                        continue
                    if len(parsed) != 1:
                        continue
                    pseudo = parsed[0].pseudo_element
                    if pseudo is None:
                        for el in root.xpath(tr.selector_to_xpath(parsed[0])):
                            declare(el, decls, 0, parsed[0].specificity())
                    elif pseudo in ("before", "after") and generates:
                        spec = parsed[0].specificity()
                        parsed[0].pseudo_element = None
                        for el in root.xpath(tr.selector_to_xpath(parsed[0])):
                            generate(el, pseudo, decls, spec)
        for el in root.iter():
            style = el.get("style") if isinstance(el.tag, str) else None
            if style and self.PROPERTY.search(style):
                declare(el, style, 1, (0, 0, 0))
        self.declared = {prop: {el: v for el, (_, v) in found.items()} for prop, found in best.items()}

    def value(self, el, inherited: str | None) -> str | None:
        """The element's text-transform, given its parent's."""
        return self.declared["text-transform"].get(el, inherited)

    def hidden(self, el) -> bool:
        """``display: none``."""
        return self.declared["display"].get(el) == "none"

    def visibility(self, el, inherited: str | None) -> str | None:
        """The element's visibility, given its parent's."""
        return self.declared["visibility"].get(el, inherited)

    def generated(self, el, where: str) -> str | None:
        """The text CSS generates ``before`` or ``after`` the element's content, None where it generates none."""
        return self.declared[where].get(el)

    @classmethod
    def _content(cls, value: str) -> str | None:
        """A ``content`` value's text: its strings, one after another, their escapes decoded; None for a value that
        is no plain string (``none``, ``normal``, a counter, an attribute, an image) and for a leader (one mark
        repeated, spaces between or not: layout, as the dots between a contents entry and its page)."""
        value = re.sub(r"!\s*important\s*$", "", value.strip(), flags=re.I).strip()
        strings = cls._STRING.findall(value)
        if not strings or cls._STRING.sub("", value).strip():
            return None
        decode = lambda m: chr(int(m.group(1), 16)) if m.group(1) else (m.group(2) or "")
        text = "".join(cls._ESCAPE.sub(decode, a or b) for a, b in strings)
        marks = [ch for ch in text if not ch.isspace() and ch != "\u2060"]
        if len(marks) >= 4 and len(set(marks)) == 1 and marks[0] in cls._LEADER:
            return None
        return text or None

    def writing_mode(self, el) -> str | None:
        """The writing mode declared for the element itself (``WRITING_MODES``), None where none is."""
        return WRITING_MODES.get(self.declared["writing-mode"].get(el))

    @staticmethod
    def _rules(css: str):
        css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
        i, n = 0, len(css)
        while i < n:
            j = css.find("{", i)
            if j < 0:
                return
            head = css[i:j].strip()
            depth, k = 1, j + 1
            while k < n and depth:
                depth += {"{": 1, "}": -1}.get(css[k], 0)
                k += 1
            if not head.startswith("@"):
                yield head, css[j + 1:k - 1]
            i = k

    @staticmethod
    def apply(text: str, value: str | None, prev: str) -> str:
        if not text or value in (None, "none"):
            return text
        if value == "uppercase":
            return text.upper()
        if value == "lowercase":
            return text.lower()
        out = []
        for ch in text:
            out.append(ch.upper() if ch.isalpha() and not (prev.isalnum() or prev in "'’") else ch)
            prev = ch
        return "".join(out)


class HtmlConverter:
    """Reads an HTML tree into a transcription, by HTML's semantics and a source's resolved conventions."""

    DECISIONS = frozenset({"remove", "invisible", "unwrap", "text_block", "cell", "picture", "text", "caption", "note", "edit",
                           "language", "format", "break", "continues", "runs_on", "describe", "page_break"})

    def __init__(self, conventions: ResolvedConventions | None = None, page_breaks: bool = False):
        """``page_breaks``: a ``page_break`` decision writes its label between the marks ``PAGE_BREAK`` where it
        stands, for an edition's reader to cut the text into pages (``linecaster.formats.edition``); without it,
        a page break prints nothing."""
        if conventions is not None:
            unknown = sorted({r.decision for r in conventions.rules} - self.DECISIONS)
            if unknown:
                raise ValueError(f"conventions {conventions.ref} use decisions the HTML importer does not apply: "
                                 f"{unknown}")
        self.conventions = Conventions(conventions, TreeMatcher()) if conventions is not None else None
        self.resolved = conventions
        self.page_breaks = page_breaks

    # ------------------------------------------------------------------------------------------------ reading
    def read(self, root, transcription: Transcription, people: int, rules: int) -> HtmlReading:
        """Reads ``root`` into ``transcription`` (its source and annotators already set): ``people`` and ``rules``
        are the annotators' indices. The source's normalizations are the conventions' (``Source.normalized``), less
        those of characters the page's own text does not embody (``linecaster.conventions.apply.embodied``; counted
        in the importer's measurement ``not_normalized``)."""
        if self.resolved is not None and self.resolved.transcription and not transcription.source.normalized:
            transcription.source.normalized = list(self.resolved.transcription)
        decided, coverage = self.conventions.decide(root) if self.conventions else ({}, Coverage())
        walk = _Walk(decided, _Cascade(root))
        walk.page_breaks = self.page_breaks
        page = walk.page(root)
        walk.ctx = page
        walk.element(root, frozenset(), None, "body", page)
        walk.flush()
        ends = walk.ends_paragraph()
        body = [k for k, b in enumerate(walk.blocks) if b.part == "body" and b.status is None]
        continues = bool(body) and body[0] in walk.continued
        runs_on = bool(body) and body[-1] in walk.running
        _build(transcription, walk.blocks, walk.notes, people, rules, _writing(page))
        if self.resolved is not None and self.resolved.transcription \
                and transcription.source.normalized == list(self.resolved.transcription):
            # what the source declares for every page, checked on this one: the page's record claims only what
            # its text embodies
            text = "\n".join(ln.reading.text for ln in transcription.lines if ln.reading and ln.reading.text)
            transcription.source.normalized, broken = embodied(self.resolved.transcription, text)
            if broken:
                transcription.annotators[rules].measurements["not_normalized"] = broken
        return HtmlReading(transcription, coverage, ends and not runs_on, continues, runs_on,
                           walk.ill_formed)


#: elements whose text an ``auto`` directionality does not look at (HTML's rule), besides those with a ``dir``
_NOT_AUTO = frozenset({"bdi", "script", "style", "textarea"})


def _direction(bidi: str | None, mode: str | None) -> str | None:
    """A writing direction (``DIRECTIONS``) from HTML's directionality (``ltr``, ``rtl``; None: not stated) and
    CSS's writing mode: a vertical mode whatever the directionality, else the directionality's."""
    if mode in ("vertical-rl", "vertical-lr"):
        return mode
    return {"rtl": "horizontal-rl", "ltr": "horizontal-lr"}.get(bidi)


def _auto(el) -> str | None:
    """The directionality HTML gives an element with ``dir="auto"`` (or a ``bdi`` without ``dir``): its text's first
    strong character (``linecaster.text.scripts.first_strong_direction``), descendants that have a ``dir`` or are
    ``bdi``, scripts and the like skipped; ``None`` without one (the element takes its parent's)."""
    from linecaster.text.scripts import first_strong_direction

    def walk(e) -> str | None:
        found = first_strong_direction(e.text or "")
        for c in e:
            if found:
                return found
            tag = c.tag.lower() if isinstance(c.tag, str) else ""
            if tag and c.get("dir") is None and tag not in _NOT_AUTO:
                found = walk(c)
            found = found or first_strong_direction(c.tail or "")
        return found

    return walk(el)


def _writing(attrs: dict) -> dict:
    """The language and the direction the walk's ``attrs`` give."""
    return {"language": attrs.get("language"), "direction": _direction(attrs.get("bidi"), attrs.get("mode"))}


class _Walk:
    """One walk over the tree: blocks in reading order, notes, and the state of the block being read; ``ctx`` the
    writing (``WRITING``) of the block-level element being read, which a block takes when it begins."""

    def __init__(self, decided: dict, case: _Cascade, ctx: dict | None = None):
        self.decided = decided
        self.case = case
        self.ctx: dict = ctx or {}
        self.ill_formed: Counter = Counter()   # language values that are no BCP 47 tag
        self.blocks: list[TextBlock] = []
        self.notes: list[TextBlock] = []
        self.cur: TextBlock | None = None
        self.before: list[str] = []           # text CSS generates before content that has not begun yet
        self.inherit: dict = {}               # the role of the element being read as a block (as_block), for the
        #                                       blocks begun inside it
        self.prev = " "                       # the last character read, for capitalize
        self.groups = 0
        self.last_break = False                # a break decision was the last thing in the body
        self.continued: set[int] = set()       # blocks inside a continues decision's element (their indices)
        self.running: set[int] = set()         # blocks inside a runs_on decision's element
        self.removed: Counter = Counter()
        self.page_breaks = False               # write a page break's label (PAGE_BREAK), else nothing

    # -- blocks
    def flush(self):
        if self.cur is not None:
            if "".join(r.text for r in self.cur.runs).strip():
                self.blocks.append(self.cur)
            elif self.page_breaks and self.blocks:       # an edition: its notes follow the block before, on its page
                self.blocks[-1].notes += self.cur.notes
            else:                                        # an empty block: its notes stay, after the blocks
                self.notes += self.cur.notes
        self.cur = None
        self.prev = " "

    def block(self, part: str, **fields) -> TextBlock:
        if self.cur is None:
            # a block begun inside an element that is a heading, a caption or a list item (its paragraph, where the
            # source wraps the text in one) is that: the element's role is its content's. Not in the page's header
            # or footer, whose text is furniture whatever element holds it
            inherited = self.inherit if part == "body" else {}
            self.cur = TextBlock(part=part, **_writing(self.ctx), **{**inherited, **fields})
        return self.cur

    @contextmanager
    def within(self, attrs: dict):
        """Reading a block-level element whose writing ``attrs`` gives: the blocks begun inside take it."""
        saved, self.ctx = self.ctx, attrs
        try:
            yield
        finally:
            self.ctx = saved

    def emit(self, text: str, fmt: frozenset, part: str, case: str | None, **attrs):
        if not text:
            return
        if self.before and text.strip():          # generated text waiting for the content it stands before
            if self.cur is None or not any(r.text.strip() for r in self.cur.runs):
                text = text.lstrip()               # at a block's start: the content's first text, no space before it
            text, self.before = "".join(self.before) + text, []
        text = self.case.apply(text, case, self.prev)
        self.prev = text[-1]
        self.block(part).runs.append(Run(text, fmt, edit=attrs.get("edit"), language=attrs.get("language"),
                                         source=attrs.get("source"), direction=_writing(attrs)["direction"]))
        if part == "body" and text.strip():
            self.last_break = False

    def ends_paragraph(self) -> bool:
        body = [b for b in self.blocks if b.part == "body" and b.status is None]
        return self.last_break or not body or body[-1].role != "paragraph"

    # -- writing
    def language(self, value: str | None, attrs: dict, count: bool = True) -> dict:
        """``attrs`` with ``value`` as the language where it is a BCP 47 tag (``language_tag``); an ill-formed one is
        skipped (counted with ``count``), an empty one is none."""
        if value is None or not value.strip():
            return attrs
        tag = language_tag(value)
        if tag is None:
            if count:
                self.ill_formed[value] += 1
            return attrs
        return attrs if tag == attrs.get("language") else {**attrs, "language": tag}

    def scope(self, el, attrs: dict, count: bool = True) -> dict:
        """``attrs`` with what ``el`` says of its text's writing: its language (``xml:lang``, else ``lang``), its
        directionality (``dir``: ``rtl``, ``ltr``; ``auto``, and a ``bdi`` without one, leave it to the text) and,
        unless it is inline (``INLINE_TAGS``), its CSS writing mode."""
        tag = el.tag.lower()
        attrs = self.language(next((v for v in (el.get(XML_LANG), el.get("xml:lang"), el.get("lang"))
                                    if v is not None), None), attrs, count)
        d = (el.get("dir") or "").strip().lower()
        if d in ("ltr", "rtl"):
            bidi = d
        elif d == "auto" or (tag == "bdi" and not d):          # by the element's text, as HTML resolves it
            bidi = _auto(el)
            if bidi is None or bidi == (attrs.get("bidi") or "ltr"):
                bidi = attrs.get("bidi")                       # as inherited: nothing new to record
        else:
            bidi = attrs.get("bidi")
        if bidi != attrs.get("bidi"):
            attrs = {**attrs, "bidi": bidi}
        mode = self.case.writing_mode(el) if tag not in INLINE_TAGS else None
        if mode is not None and mode != attrs.get("mode"):
            attrs = {**attrs, "mode": mode}
        return attrs

    def page(self, root) -> dict:
        """The page's writing: the root's (``html``) and its ``body``'s (``scope``), where the walk begins."""
        tag = root.tag.lower() if isinstance(root.tag, str) else ""
        if tag not in ("html", "body"):
            return {}
        attrs = self.scope(root, {}, count=False)
        body = next((c for c in root if isinstance(c.tag, str) and c.tag.lower() == "body"), None)
        return self.scope(body, attrs, count=False) if tag == "html" and body is not None else attrs

    # -- the walk
    def element(self, el, fmt: frozenset, case: str | None, part: str, attrs: dict | None = None):
        if not isinstance(el.tag, str):                       # comments, processing instructions
            return
        tag = el.tag.lower()
        case = self.case.value(el, case)
        attrs = self.scope(el, attrs or {})
        rule = self.decided.get(el)
        if rule is not None:
            if self.decision(el, rule[0], rule[1], fmt, case, part, attrs):
                return
        role = (el.get("role") or "").lower()
        if tag in REMOVED_TAGS or self.case.hidden(el):
            self.removed["metadata" if tag in REMOVED_TAGS else "hidden"] += 1
            return
        if self.case.visibility(el, None) in ("hidden", "collapse"):
            self.invisible(tag, fmt, part, case)
            return
        if role in ("doc-pageheader", "doc-pagefooter"):
            self.flush()
            with self.within(attrs):
                self.children(el, fmt, case, "header" if role == "doc-pageheader" else "footer", attrs)
                self.flush()
            return
        if role == "doc-footnote":
            self.note(el, Note(), fmt, case, part, attrs)
            return
        if role == "doc-noteref":
            return
        if role == "heading":
            level = el.get("aria-level")
            self.as_block(el, TextBlock(role="heading", heading_level=int(level) if level and level.isdigit()
                                    and int(level) > 0 else 2), fmt, case, part, attrs)
            return
        if tag == "br":
            self.emit("\n", fmt, part, None, **attrs)
            self.prev = " "
            return
        if tag == "hr":
            self.flush()
            return
        if tag == "table":
            self.table(el, case, part, attrs)
            return
        if tag == "img":
            self.picture(el, Picture(), part)
            return
        if tag == "math":
            self.formula(el, fmt, part, attrs)
            return
        if tag == "figcaption" or tag == "caption":
            self.as_block(el, TextBlock(role="caption"), fmt, case, part, attrs)
            return
        if tag in HEADINGS:
            self.as_block(el, TextBlock(role="heading", heading_level=HEADINGS[tag]), fmt, case, part, attrs)
            return
        if tag == "li":
            self.as_block(el, TextBlock(role="list_item"), fmt, case, part, attrs)
            return
        if tag in BLOCK_TAGS:
            self.flush()
            with self.within(attrs):
                self.children(el, fmt, case, part, attrs)
                self.flush()
            return
        f = fmt | {FORMATS[tag]} if tag in FORMATS else fmt
        self.children(el, f, case, part, attrs)

    def children(self, el, fmt, case, part, attrs):
        # what CSS prints before the element's content and after it stands in the line of the content's first and
        # last text: where the content is in blocks of its own (a paragraph inside a list item), with their text
        before, after = self.case.generated(el, "before"), self.case.generated(el, "after")
        if before:
            self.before.append(before)
        start = len(self.blocks)
        if el.text:
            self.text(el.text, fmt, part, case, attrs)
        for c in el:
            self.element(c, fmt, case, part, attrs)
            if c.tail:
                self.text(c.tail, fmt, part, case, attrs)
        if before and self.before and self.before[-1] is before:      # no text took it: it prints by itself
            self.before.pop()
            self.emit(before, fmt, part, case, **attrs)
        if after:
            if self.cur is None and len(self.blocks) > start and self.blocks[-1].runs \
                    and self.blocks[-1].rows is None and self.blocks[-1].file is None:
                self.blocks[-1].runs.append(Run(self.case.apply(after, case, self.prev), fmt))
            else:
                self.emit(after, fmt, part, case, **attrs)

    def text(self, value: str, fmt, part, case, attrs):
        self.emit(re.sub(r"\s+", " ", value), fmt, part, case, **attrs)

    def invisible(self, tag: str, fmt, part, case):
        if tag in BLOCK_TAGS or tag in HEADINGS or tag in ("li", "table"):
            self.flush()
        else:
            self.emit(" ", fmt, part, case)

    def as_block(self, el, d: TextBlock, fmt, case, part, attrs, by_rule: bool = False):
        self.flush()
        role = {"role": d.role, "heading_level": d.heading_level, "by_rule": by_rule}
        saved, self.inherit = self.inherit, role
        try:
            with self.within(attrs):
                self.block(part, **role)
                self.children(el, fmt, case, part, attrs)
                self.flush()
        finally:
            self.inherit = saved

    # -- decisions
    def decision(self, el, rule_id: str, d: Decision, fmt, case, part, attrs) -> bool:
        """Applies ``d`` to ``el``; ``False``: read the element as HTML after all (a decision that only adds)."""
        tag = el.tag.lower()
        match d:
            case Remove(reason=reason, keep_text=keep):
                self.removed[reason] += 1
                text = " ".join("".join(el.itertext()).split()) if keep else ""
                if text:
                    self.blocks.append(TextBlock(role="other", runs=[Run(text)], part=part,
                                                 status=("removed", reason), **_writing(attrs)))
            case Invisible():
                self.invisible(tag, fmt, part, case)
            case Unwrap():
                self.children(el, fmt, case, part, attrs)
            case TextBlock():
                self.as_block(el, d, fmt, case, part, attrs, by_rule=False)
            case Cell(role=role):                     # the cells under one parent: one row of cells
                self.flush()
                if role is None:                      # furniture where it stands: the header's, the footer's, the
                    role = ("footer" if part == "footer" else  # body's top; in the body below text or a picture
                            "paragraph" if part == "body" and self._body_printed() else "header")   # (a caption)
                self.blocks.append(TextBlock(role=role,
                                             runs=self.content(el, fmt, case, part, attrs), part=part,
                                             group=id(el.getparent()), **_writing(attrs)))
            case Picture():
                self.picture(el, d, part)
            case Text(attr=attr):
                value = el.get(attr) or next((e.get(attr) for e in el.iterdescendants() if isinstance(e.tag, str)
                                              and e.get(attr)), None)
                if not value or not value.strip():
                    return False
                self.emit(" ".join(value.split()), fmt, part, case, **attrs)
            case Caption():
                self.as_block(el, TextBlock(role="caption"), fmt, case, part, attrs)
            case Note():
                self.note(el, d, fmt, case, part, attrs)
            case Edit(kind=kind, attr=attr, extract=extract):
                other = el.get(attr)
                if other and extract:
                    m = re.search(extract, other)
                    other = m.group(1) if m else None
                self.children(el, fmt, case, part, {**attrs, "edit": (kind, other)} if other else attrs)
            case Language(attr=attr):
                self.children(el, fmt, case, part, self.language(el.get(attr), attrs))
            case Format():
                f = {k for k in ("bold", "italic", "underline", "strikethrough") if getattr(d, k)}
                if d.script != "baseline":
                    f.add(d.script)
                self.children(el, fmt | f, case, part, attrs)
            case Break(run_on=run_on):                  # in the body or the footer after it: the page's end
                self.flush()
                if part in ("body", "footer"):
                    self.last_break = not run_on
            case Continues() | RunsOn():                # read as it is; the blocks it holds are noted
                self.flush()
                start = len(self.blocks)
                self.children(el, fmt, case, part, attrs)
                self.flush()
                (self.continued if isinstance(d, Continues) else self.running).update(range(start, len(self.blocks)))
            case Describe(kind=kind, attr=attr):         # from an attribute: the element's own text is printed
                text = el.get(attr) if attr else " ".join("".join(el.itertext()).split())
                if text:
                    self.block(part).descriptions.append((kind, text))
                if attr:
                    self.children(el, fmt, case, part, attrs)
            case PageBreak(attr=attr, extract=extract):
                label = el.get(attr) if attr else "".join(el.itertext())
                label = " ".join((label or "").split())
                if extract:
                    m = re.search(extract, label)
                    if m is None:
                        return False
                    label = (m.group(1) or "").strip()
                if not label:                            # no label: read as HTML (an element inside may be one)
                    return False
                if self.page_breaks:                     # its own run, outside the text's case and spacing
                    self.block(part).runs.append(Run(f" {PAGE_BREAK[0]}{label}{PAGE_BREAK[1]} "))
            case _:
                return False
        return True

    def content(self, el, fmt, case, part, attrs: dict) -> list[Run]:
        """An element's content read whole, as runs: its blocks one after another, a line break between them; the
        notes inside it go to the page's notes, its pictures to the blocks. Its writing is ``attrs``' (``WRITING``)."""
        writing = {k: v for k, v in attrs.items() if k in WRITING}
        sub = _Walk(self.decided, self.case, writing)
        sub.ill_formed = self.ill_formed
        sub.page_breaks = self.page_breaks
        sub.children(el, fmt, self.case.value(el, case), part, writing)
        sub.flush()
        runs: list[Run] = []
        for b in sub.blocks:
            if b.file is not None:
                self.blocks.append(b)
                continue
            if runs and (b.runs or b.rows):
                runs.append(Run("\n"))
            runs += b.runs if b.rows is None else [Run(_block_text(b))]
            self.notes += b.notes
        self.notes += sub.notes
        return runs

    def note(self, el, d: Note, fmt, case, part, attrs: dict):
        role = "footnote_continued" if d.continued and d.role == "footnote" else d.role
        runs = self.content(el, fmt, case, part, attrs)
        if "".join(r.text for r in runs).strip():
            self.block(part).notes.append(TextBlock(role=role, runs=runs, part=part, **_writing(attrs)))

    def _body_printed(self) -> bool:
        """Whether the body has printed something yet, furniture aside: a picture, or a block with text."""
        return any(b.part == "body" and b.role not in ("header", "footer")
                   and (b.role == "picture" or any(r.text.strip() for r in b.runs)) for b in self.blocks)

    def picture(self, el, d: Picture, part):
        src = el.get(d.attr) or next((e.get(d.attr) for e in el.iterdescendants() if isinstance(e.tag, str)
                                      and e.get(d.attr)), None)
        self.flush()
        self.blocks.append(TextBlock(role="picture", part=part, file=src))

    def formula(self, el, fmt, part, attrs):
        alt = el.get("alttext")
        if alt is None and not any(isinstance(c.tag, str) for c in el):
            alt = "".join(el.itertext())     # LaTeX written inside the element, as OCR models write it; no MathML
        tex = clean_formula(alt or "")
        if not tex:
            return
        source = next((a.text for a in el.iter("{*}annotation", "annotation")
                       if a.get("encoding") == "application/x-tex" and a.text), None)
        source = source if source is not None and source.strip() != tex else None
        brace = layout_brace(tex)
        if brace:
            self.emit(brace, fmt, part, None, **attrs)
            return
        block = (el.get("display") or "").lower() == "block"
        if block:
            self.flush()
        self.emit(f"${tex}$", fmt | {"formula"}, part, None, **attrs, source=source)
        if block:
            self.flush()

    def table(self, el, case, part, attrs: dict):
        self.flush()
        rows: list[list[tuple[str, int, int, list[list[int]]]]] = []
        caption = None
        for x in el.iter():
            if not isinstance(x.tag, str):
                continue
            t = x.tag.lower()
            if t == "caption" and x.getparent() is el:
                caption = x
            if t == "tr" and _owner(x) is el:
                cells, row = [], self.scope(x, attrs)
                for c in x:
                    if isinstance(c.tag, str) and c.tag.lower() in ("td", "th"):
                        text, formulas = _cell_text(self.content(c, frozenset(), case, part, self.scope(c, row)))
                        cells.append((text, _span(c.get("rowspan")), _span(c.get("colspan")), formulas))
                rows.append(cells)
        if caption is not None:
            self.as_block(caption, TextBlock(role="caption"), frozenset(), case, part, self.scope(caption, attrs))
        if any(rows):
            self.blocks.append(TextBlock(role="table", part=part, rows=[r for r in rows if r], **_writing(attrs)))


def _owner(tr):
    """The table a row belongs to (its nearest table ancestor)."""
    for a in tr.iterancestors():
        if isinstance(a.tag, str) and a.tag.lower() == "table":
            return a
    return None


def _span(v: str | None) -> int:
    try:
        return max(1, int(v)) if v else 1
    except ValueError:
        return 1


def _cell_text(runs: list[Run]) -> tuple[str, list[list[int]]]:
    """A cell's text (its lines joined by ``\\n``) and its formulas' spans in it."""
    lines, formulas, at = [], [], 0
    for text, spans in _lines(runs):
        formulas += [[at + a, at + e] for a, e, r in spans if e > a and "formula" in r.fmt]
        lines.append(text)
        at += len(text) + 1
    return "\n".join(lines), formulas


def _block_text(b: TextBlock) -> str:
    """A block's text; a table's: its cells' texts in order."""
    if b.rows is not None:
        return " ".join(row_cell[0] for row in b.rows for row_cell in row if row_cell[0])
    return "\n".join(t for t, _ in _lines(b.runs))


def _lines(runs: list[Run]) -> list[tuple[str, list[tuple[int, int, Run]]]]:
    """A block's runs as lines: (text, whitespace collapsed as rendered, [(start, end, run)] per run in it)."""
    lines, cur = [], []
    for r in runs:
        for k, part in enumerate(r.text.split("\n")):
            if k:
                lines.append(cur)
                cur = []
            if part:
                cur.append(Run(part, r.fmt, r.edit, r.language, r.source, r.direction))
    lines.append(cur)
    out = []
    for runs_ in lines:
        text, spans = "", []
        for r in runs_:
            t = re.sub(r"\s+", " ", SILENT.sub("", r.text))
            if (not text or text.endswith(" ")) and t.startswith(" "):
                t = t[1:]
            spans.append((len(text), len(text) + len(t), r))
            text += t
        if text.endswith(" "):
            text = text[:-1]
            spans = [(a, min(b, len(text)), r) for a, b, r in spans]
        if text:
            out.append((text, spans))
    return out


def _differing(text: str, spans: list[tuple[int, int, Run]], scheme: str, enclosing: str | None):
    """The spans of a line's text whose runs' ``scheme`` (``language``, ``direction``) is not ``enclosing`` (the
    line's): consecutive runs of one value one span, without its spaces at either end; (start, end, value)."""
    merged: list[list] = []
    for a, e, r in spans:
        if e <= a:
            continue
        v = getattr(r, scheme)
        if merged and merged[-1][2] == v and merged[-1][1] == a:
            merged[-1][1] = e
        else:
            merged.append([a, e, v])
    out = []
    for a, e, v in merged:
        if v is None or v == enclosing:
            continue
        while a < e and text[a].isspace():
            a += 1
        while e > a and text[e - 1].isspace():
            e -= 1
        if e > a:
            out.append((a, e, v))
    return out


def _build(t: Transcription, blocks: list[TextBlock], notes: list[TextBlock], people: int, rules: int,
           page: dict) -> None:
    """The blocks as regions and lines of ``t``: header first, then the body's blocks with their notes after them,
    then the footer; reading order by part. ``page``: the page's language and direction, recorded on it; a block's
    recorded on its region where they differ, a run's on its span where they differ from its block's."""
    order: list[str] = []
    line_order: list[str] = []
    counter: Counter = Counter()
    for scheme in ("language", "direction"):
        if page[scheme] is not None:
            t.classify(people, "", scheme, page[scheme])

    def new_id(role: str) -> str:
        counter[role] += 1
        return f"{role}_{counter[role] - 1}"

    def lines(rid: str, b: TextBlock, who: int):
        for j, (text, spans) in enumerate(_lines(b.runs)):
            lid = f"{rid}_l{j}"
            ln = t.add_line(who, lid, region=rid, text=text)
            fmts = []
            for a, e, r in spans:
                if e <= a:
                    continue
                if "formula" in r.fmt:
                    t.formulas.append(Formula(annotator=who, target=f"{lid}[{a}:{e}]", latex=text[a + 1:e - 1],
                                              source=r.source))
                    continue
                f = {k: True for k in ("italic", "bold", "underline", "strikethrough") if k in r.fmt}
                for s in ("super", "sub"):
                    if s in r.fmt:
                        f["script"] = s
                if f:
                    fmts.append(Formatting(charspan=[a, e], **f))
                if r.edit is not None:
                    t.edits.append(EditAnnotation(annotator=who, target=f"{lid}[{a}:{e}]", kind=r.edit[0],
                                                  text=r.edit[1]))
            for scheme in ("language", "direction"):
                for a, e, v in _differing(text, spans, scheme, getattr(b, scheme) or page[scheme]):
                    t.classify(who, f"{lid}[{a}:{e}]", scheme, v)
            if fmts:
                ln.reading.formatting = fmts
            if b.status is None:
                line_order.append(lid)

    def region(b: TextBlock, parent: str | None = None) -> str:
        who = rules if b.by_rule else people
        role = b.role if b.part == "body" or b.role != "paragraph" else b.part     # furniture's text: header, footer
        rid = new_id(role if b.status is None else "removed")
        t.add_region(who, rid, label=role, role=role if b.status is None else "other",
                     heading_level=b.heading_level, parent=parent)
        if b.status is not None:
            t.classify(rules, rid, "status", b.status[0], reason=b.status[1])
        for scheme in ("language", "direction"):
            if getattr(b, scheme) is not None and getattr(b, scheme) != page[scheme]:
                t.classify(who, rid, scheme, getattr(b, scheme))
        if b.file is not None:
            setattr(t.region(rid), "html__src", b.file)
        for kind, text in b.descriptions:
            t.descriptions.append(Description(annotator=who, target=rid, kind=kind, text=text))
        if b.rows is not None:
            cells, grid = [], {}
            for i, row in enumerate(b.rows):
                j = 0
                for text, rs, cs, formulas in row:
                    while (i, j) in grid:
                        j += 1
                    for di in range(rs):
                        for dj in range(cs):
                            grid[(i + di, j + dj)] = True
                    cells.append(TableCell(start_row=i, end_row=i + rs, start_col=j, end_col=j + cs, text=text,
                                           formulas=formulas))
                    j += cs
            t.tables.append(Table(annotator=who, target=rid, num_rows=max((c.end_row for c in cells), default=0),
                                  num_cols=max((c.end_col for c in cells), default=0), cells=cells))
            b = TextBlock(role=b.role, runs=[Run(" ".join(c.text.replace("\n", " ") for c in cells if c.text))],
                          part=b.part, language=b.language, direction=b.direction)
        if b.status is None:
            order.append(rid)
        lines(rid, b, who)
        return rid

    def part(name: str):
        bs = [b for b in blocks if b.part == name]
        k = 0
        while k < len(bs):
            b = bs[k]
            if b.group is not None:                     # a row of cells: one region, a region per cell
                group = [x for x in bs[k:] if x.group == b.group]
                k += len(group)
                rid = new_id(b.role)
                t.add_region(people, rid, label=b.role, role=b.role)
                order.append(rid)
                for c in group:
                    if c.runs:
                        region(c, parent=rid)
                continue
            rid = region(b)
            for n in b.notes:
                nid = region(n)
                t.links.append(Link(annotator=people, kind="note_of", source=nid, target=rid))
            k += 1

    part("header")
    part("body")
    for n in notes:
        region(n)
    part("footer")
    region_of = {ln.id: ln.region for ln in t.lines}
    rows, seen = [], {}                         # each line its own row: a line of the source is a line break
    for lid in line_order:
        reg = region_of.get(lid)
        rows.append(seen.get(reg, 0))
        seen[reg] = rows[-1] + 1
    t.add_order(people, order, line_order, rows)
