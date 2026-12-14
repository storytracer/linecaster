"""The scorer API: what a scorer is given and what it returns. linecaster decides what is compared (the rendering
policy, the output strategy, the lane, the matching of elements); a scorer decides the number.

A scorer fills one **slot** (``SLOTS``), and is given that slot's comparison:

==========  ==================  =====================================================================================
slot        comparison          holds
==========  ==================  =====================================================================================
text        ``TextPair``        the reference and the output of one page, text and lane, as two strings
element     ``ElementGroup``    a matched group: the reference's segments and the output joined
table       ``TablePair``       a ground-truth table and the output table paired with it (``None``: none), and the
                                function that writes a cell's text as the lane compares it
formula     ``FormulaPair``     two cleaned LaTeX strings
order       ``Order``           the output's positions of the matched ground-truth elements, in the ground truth's
                                order
page        ``PageExport``      a folder with the ground truth and the run of every page, in a suite's own format
==========  ==================  =====================================================================================

``Scorer.score`` returns the comparison's **values**, a mapping of names to numbers (and flags) that goes into a
score record as it is; a scorer of the element slot returns one mapping per segment (for a group without segments,
one for the output alone), a scorer of the page slot one per page (``page_id`` among its values). The scorer's
catalog entry says how its values become rates (``linecaster.catalog.schema.ScorerDoc.rates``).

A scorer whose catalog entry requires toolchains (``ScorerDoc.requires``: programs the machine may lack, installed
by ``linecaster toolchains install``) is given them by whoever runs it: before ``score`` is called, its attribute
``toolchains`` is set to the installed ones (id -> ``Toolchain``), and the process's ``PATH`` has their ``bin``
folders first. A run stops before anything is scored where one of them is not installed and complete. A scorer
takes its programs from there and from nowhere else, so that it computes the same on every machine.

Scorer packages import this module and ``linecaster.data`` only. Import-light: the standard library and
``linecaster.data``.
"""
from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any, ClassVar, Protocol, runtime_checkable

from linecaster.data.transcription import Table

#: what a scorer compares
SLOTS = ("text", "element", "table", "formula", "order", "page")
#: the group of entry points a scorer package registers its scorers in (name -> module:Class)
ENTRY_POINTS = "linecaster.scorers"

Values = dict[str, Any]


def _as_written(s: str) -> str:
    return s


@dataclass(frozen=True)
class TextPair:
    reference: str
    output: str


@dataclass(frozen=True)
class ElementGroup:
    segments: tuple[str, ...]
    output: str


@dataclass(frozen=True)
class TablePair:
    truth: Table
    output: Table | None
    text: Callable[[str], str] = field(default=_as_written, compare=False)


@dataclass(frozen=True)
class FormulaPair:
    reference: str
    output: str


@dataclass(frozen=True)
class Order:
    positions: tuple[float, ...]


@dataclass(frozen=True)
class PageExport:
    """The pages of a run exported for a suite: ``folder`` holds what the suite reads (the export's own layout),
    ``pages`` the page ids in it, ``work`` a folder the scorer may write to."""

    folder: str
    pages: tuple[str, ...]
    work: str


@dataclass(frozen=True)
class Toolchain:
    """An installed toolchain as a scorer is given it: the catalog entry's ``id`` and hash (``sha256``), its
    ``folder``, its folders of programs (``bin``, first on the path first) and its ``manifest`` (what was installed,
    with the versions that resolved; ``linecaster.catalog.toolchains.install``)."""

    id: str
    sha256: str
    folder: str
    bin: tuple[str, ...]
    manifest: dict = field(default_factory=dict, compare=False)


@runtime_checkable
class Scorer(Protocol):
    """A scorer: built from its entry's settings (keyword arguments), it scores one comparison of its slot. Where
    its entry requires toolchains, its attribute ``toolchains`` (id -> ``Toolchain``) is set before ``score``."""

    slot: ClassVar[str]

    def score(self, comparison: Any) -> Values | Sequence[Values]: ...


def load(spec: str):
    """The class ``module:Class`` names."""
    from importlib import import_module

    module, _, name = spec.partition(":")
    return getattr(import_module(module), name)


__all__ = ["ENTRY_POINTS", "SLOTS", "ElementGroup", "FormulaPair", "Order", "PageExport", "Scorer", "TablePair",
           "TextPair", "Toolchain", "Values", "load"]
