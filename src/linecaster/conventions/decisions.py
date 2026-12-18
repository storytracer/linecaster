"""Decisions: what a convention says a matched thing is, format-neutral and in the data model's vocabulary.

A rule names a decision and gives its fields (``params``); the decision is a small frozen model, so the fields are
checked when the conventions are resolved. Importers apply the decisions they understand (an importer's
``DECISIONS``) to their own nodes; the catalog refuses an entry that uses one its format's importer does not apply.
Engine packages may add decisions through the entry point group ``linecaster.decisions`` (``name = "module:Class"``);
a catalog entry may use only linecaster's and its packages'.
"""
from __future__ import annotations

import re
from functools import cache
from importlib import import_module
from importlib.metadata import entry_points
from typing import Any, ClassVar, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from linecaster.data.policy import ROLES
from linecaster.data.transcription import EDITS, REASONS


def _check_role(v: str) -> str:
    if v not in ROLES:
        raise ValueError(f"role {v!r}: one of {sorted(ROLES)}")
    return v


class Decision(BaseModel):
    """What a matched thing is. ``name`` is how rules refer to it."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    name: ClassVar[str]


class Remove(Decision):
    """Not text of the page, and why (``REASONS``); ``keep_text``: its text is recorded, as a region with status
    ``removed`` that no text takes, else only counted."""

    name: ClassVar[str] = "remove"
    reason: str
    keep_text: bool = False

    @field_validator("reason")
    @classmethod
    def _reason(cls, v: str) -> str:
        if v not in REASONS:
            raise ValueError(f"reason {v!r}: one of {sorted(REASONS)}")
        return v


class Invisible(Decision):
    """Printed as nothing, but taking its space: a space where it stands inline, a block break where it is a
    block."""

    name: ClassVar[str] = "invisible"


class Unwrap(Decision):
    """Known and without meaning of its own: its content is read as if it were not there."""

    name: ClassVar[str] = "unwrap"


class TextBlock(Decision):
    """A block of its own, of a content role (``linecaster.data.policy.ROLES``)."""

    name: ClassVar[str] = "text_block"
    role: str = "paragraph"
    heading_level: int | None = Field(None, ge=1)

    @field_validator("role")
    @classmethod
    def _role(cls, v: str) -> str:
        return _check_role(v)


class Cell(Decision):
    """A cell of a row of cells printed as one line (a running head: left, centre, right): the cells under one
    parent make one region of ``role``, each cell a region of its own inside it. Without a role: the furniture role
    of the part it stands in (``header`` in the page's header, ``footer`` in its footer, ``header`` at the top of the
    body), or, in the body below text or a picture, ``paragraph`` (a plate's caption set as a running head)."""

    name: ClassVar[str] = "cell"
    role: str | None = None

    @field_validator("role")
    @classmethod
    def _role(cls, v: str | None) -> str | None:
        return _check_role(v) if v is not None else v


class Picture(Decision):
    """A picture; its file is the value of ``attr`` (or of the first descendant that has it)."""

    name: ClassVar[str] = "picture"
    attr: str = "src"


class Text(Decision):
    """No text in the source, text on the page (an initial set as a picture, with the letter as its alternative
    text): read as the text ``attr`` holds, in the line where it stands; without that attribute it is what HTML
    says it is."""

    name: ClassVar[str] = "text"
    attr: str = "alt"


class Caption(Decision):
    """The caption of the picture or table it belongs to."""

    name: ClassVar[str] = "caption"


class Note(Decision):
    """A note: its text is a region of its own (``role``: a footnote, a sidenote's ``marginalia``, an ``endnote``;
    ``continued``: a footnote continued from an earlier page, ``footnote_continued``) linked to the region where it
    stands (``note_of``); where it stands, nothing is printed."""

    name: ClassVar[str] = "note"
    role: Literal["footnote", "marginalia", "endnote"] = "footnote"
    continued: bool = False


class Edit(Decision):
    """Printed as it is, with another reading of it in an attribute (``corrected``, ``expanded``, ...; ``joined``:
    the whole word a part divided across lines or pages belongs to); ``extract``: a regular expression whose first
    group is the reading within the attribute's value (no match: no edit)."""

    name: ClassVar[str] = "edit"
    kind: Literal["corrected", "expanded", "regularized", "joined"]
    attr: str = "title"
    extract: str | None = None

    @field_validator("kind")
    @classmethod
    def _kind(cls, v: str) -> str:
        if v not in EDITS:
            raise ValueError(f"edit {v!r}: one of {EDITS}")
        return v


class Language(Decision):
    """Text in the language its ``attr`` names (a BCP 47 tag)."""

    name: ClassVar[str] = "language"
    attr: str = "lang"


class Format(Decision):
    """Formatting the data model records (``linecaster.data.Formatting``)."""

    name: ClassVar[str] = "format"
    bold: bool = False
    italic: bool = False
    underline: bool = False
    strikethrough: bool = False
    script: Literal["baseline", "sub", "super"] = "baseline"


class Break(Decision):
    """The end of a block. At the end of a page: the last paragraph does not run on onto the next page, unless
    ``run_on``."""

    name: ClassVar[str] = "break"
    run_on: bool = False


class Continues(Decision):
    """At the page's start: the block it holds continues the previous page's last block (a stanza, a paragraph the
    source says goes on), though a block would otherwise begin anew. The page itself reads as it is; an item joins
    them (``starts_paragraph``)."""

    name: ClassVar[str] = "continues"


class RunsOn(Decision):
    """At the page's end: the block it holds runs on into the next page's first block, though a block would
    otherwise end there. The page itself reads as it is; an item joins them (``ends_paragraph``)."""

    name: ClassVar[str] = "runs_on"


class Describe(Decision):
    """Not printed: what someone wrote about the page (an image's description, an editor's note), recorded as a
    ``Description`` of the region it stands in; its text is the element's, or ``attr``'s value."""

    name: ClassVar[str] = "describe"
    kind: Literal["description", "data", "note"] = "description"
    attr: str | None = None


class PageBreak(Decision):
    """A page of the print begins here (a page number an edition keeps where the print's page began): the element
    is no text of the page. Its label is ``attr``'s value, else the element's text; ``extract``: a regular
    expression whose first group is the label (searched). Without a match or a label the element is no page
    break and is read as what HTML says it is (an element inside it may be one). Read as one page, the element prints nothing; an edition's reader
    (``linecaster.formats.edition``) begins a new page at it."""

    name: ClassVar[str] = "page_break"
    attr: str | None = None
    extract: str | None = None

    @field_validator("extract")
    @classmethod
    def _compiles(cls, v: str | None) -> str | None:
        if v is not None:
            if re.compile(v).groups < 1:
                raise ValueError(f"extract {v!r}: a regular expression with a group (the label)")
        return v


#: linecaster's own decisions, by name
DECISIONS: dict[str, type[Decision]] = {c.name: c for c in (Remove, Invisible, Unwrap, TextBlock, Cell, Picture, Text, Caption,
                                                             Note, Edit, Language, Format, Break, Continues, RunsOn,
                                                             Describe, PageBreak)}


@cache
def installed() -> dict[str, type[Decision]]:
    """linecaster's decisions and the installed packages' (entry point group ``linecaster.decisions``)."""
    found = dict(DECISIONS)
    for ep in entry_points(group="linecaster.decisions"):
        module, _, cls = ep.value.partition(":")
        found[ep.name] = getattr(import_module(module), cls)
    return found


def decision_class(name: str) -> type[Decision]:
    """The decision ``name``; an unknown one is a ``KeyError`` naming the known."""
    known = installed()
    if name not in known:
        raise KeyError(f"unknown decision {name!r}; known: {sorted(known)}")
    return known[name]


def make(name: str, params: dict[str, Any]) -> Decision:
    """The decision ``name`` with its fields ``params`` (validated)."""
    return decision_class(name).model_validate(params)
