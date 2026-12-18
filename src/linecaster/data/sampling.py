"""Sampling designs and their draws: which pages of a large collection a sample holds, declared as data and drawn
by a fixed rule, with the weights that let a result speak for the collection.

A **sampling design** (``linecaster.sampling-design/1``, a YAML file) declares every decision of a sample, each with
its ``why``: the population (a table with one row per page, its filters and exclusions), the order (a hash of each
page's id and the seed), the strata (ordered rules over the table's columns, the first that holds names a page's
stratum), the sample sets (drawn one after another, each from its frame: the pages of its strata that no earlier
set took), their sizes from a total, a limit per cluster (the pages of one title, say), what a set does when its
frame runs out, a tag per stratum and halves by it, and an earlier draw the new one contains.

A **draw** (``draw``) applies a design to a population table. It is deterministic and does not depend on the
table's row order: a page's place comes from ``sha256`` of its id and the seed alone. It writes a **draw record**
(``write_draw``): ``draw.parquet``, one row per page of the sample (its set, stratum, cluster, its weighting cell,
the cell's pages in the frame and in the set, its weight and inclusion probability, its tag and half), and
``draw.yaml``, the manifest (``linecaster.draw/1``: the design's hash, the population's hash, the seed, the
linecaster that drew it, the counts of every set, what ran out and what was carried). The same design and inputs
give the same bytes.

The rules of a draw, in order:

1. **Population**: the table's rows whose columns meet ``population.where``, less the pages any exclusion names.
2. **Strata**: a page's stratum is the first strata rule whose conditions all hold (``linecaster.data.sample``'s
   condition language: ``true``, ``false``, ``{min, max}``), else ``strata.otherwise``.
3. **Order**: pages are ranked by the hexadecimal ``sha256`` of ``order.key`` (``{seed}``, ``{page}``, ``{item}``
   and ``{cluster}`` filled in), lowest first; ties by the page id.
4. **Sizes** from the total T: a set's ``size`` is a whole number, ``{share: s}`` (``floor(s * T)``) or ``equal``
   (the pages the other sets leave, shared equally among the ``equal`` sets, each ``floor``); the pages rounding
   leaves go to ``allocation.remainder``.
5. **Sets**, in their order. A set's **frame** is the population's pages of its strata (``from``) that no earlier
   set took. Pages the earlier draw had in this set (``nest``) come first, if still in the frame; then the frame's
   pages in order, a page skipped while its cluster has the set's limit (``per_cluster``), until the set is full.
   The limit is a number or ``{share: s}`` of the set's size (``floor``, at least 1); ``raise_to_fill`` raises it
   to the lowest limit that fills the set. A frame that cannot fill the set follows ``when_short``: ``take-all``
   (every page the limit allows; the shortfall is reported), ``error``, or ``{give_to: set}`` (that set grows by
   the shortfall and the draw is repeated until the total holds or the set runs out itself).
6. **Weights**: within a set, each cluster that reached the limit is a weighting cell of its own and every other
   page is in the cell ``rest`` (a set without a limit: one cell ``all``; a set that took its whole frame: one cell
   ``all``, a census). A page's weight is its cell's pages in the frame over the cell's pages in the set, and its
   inclusion probability the inverse. Given where the draw stopped, the pages of a cell are a random sample of the
   cell's pages in the frame.
7. **Tags and halves**: a page of a stratum with a ``tag`` carries the value of the tag's column; a set with
   ``halves`` is ranked by it, ties in the order of rule 3, its first ``floor(n / 2)`` pages ``less``, the rest
   ``more``.

Nesting (``nest``) keeps a sample stable: a draw with a larger total, or with pages excluded after the fact, takes
the earlier draw's pages first, each into its own set, so the earlier sample is contained and every page that is
still there stays in its set, unless an earlier set's frame reaches it first (a core grown over a targeted page);
an excluded page's place goes to the next page of its set's frame in order. The manifest says how many pages were
carried, moved, excluded and which of them a fresh draw would not have taken (``out_of_order``).

Import-light: pydantic and the standard library; pyarrow and the catalog's YAML when files are read or written.
"""
from __future__ import annotations

import hashlib
import json
import string
from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from fractions import Fraction
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from linecaster.data.sample import DEFAULT_SEED, Stratum, _strata
from linecaster.errors import SamplingError

SCHEMA = "linecaster.sampling-design/1"
DRAW_SCHEMA = "linecaster.draw/1"
#: the files of a draw record
RECORD_FILE, MANIFEST_FILE, DESIGN_FILE = "draw.parquet", "draw.yaml", "design.yaml"
#: the fields an order key may name
KEY_FIELDS = ("seed", "page", "item", "cluster")
#: the weighting cells of pages not in a cluster at its limit, and of a set without cells
REST, ALL = "rest", "all"


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)


def _why(value: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("every decision of a design says why: give a non-empty why")
    return value


def _fraction(value) -> Fraction:
    if isinstance(value, bool):
        raise ValueError(f"a share is a number from 0 to 1, not {value!r}")
    try:
        f = Fraction(str(value))
    except (ValueError, ZeroDivisionError):
        raise ValueError(f"a share is a number or a fraction such as 1/2, not {value!r}") from None
    if not 0 < f <= 1:
        raise ValueError(f"a share is above 0 and at most 1, not {value!r}")
    return f


def _conditions(name: str, where: Mapping) -> Stratum:
    """``where`` checked by the strata rules' condition language (``linecaster.data.sample``)."""
    return _strata([{"name": name, "where": dict(where), "take": "all"}])[0]


class Share(_Model):
    """A share: ``floor(share * the whole)``; written as a number or a fraction (``1/2``)."""

    share: str = Field(description="a number above 0 and at most 1, or a fraction such as 1/2")

    @field_validator("share", mode="before")
    @classmethod
    def _canonical(cls, v):
        return str(_fraction(v))

    def of(self, whole: int) -> int:
        return int(Fraction(self.share) * whole)


class Exclusion(_Model):
    """Pages that leave the population: listed (``pages``) or in a file (``file``, relative to the design: Parquet
    or CSV with the population's page column, rows meeting ``where``; or text, one page id per line)."""

    file: str | None = None
    pages: list[str] | None = None
    where: dict[str, Any] = Field(default_factory=dict, description="conditions on the file's columns")
    why: str

    _why = field_validator("why")(classmethod(lambda cls, v: _why(v)))

    @model_validator(mode="after")
    def _one(self):
        if (self.file is None) == (self.pages is None):
            raise ValueError("an exclusion names a file or lists pages, one of the two")
        if self.where and self.file is None:
            raise ValueError("where applies to a file's rows")
        _conditions("exclusion", self.where)
        return self


class Population(_Model):
    """The population table's columns and filters."""

    page: str = Field("page_id", description="the column with the page id (unique)")
    item: str | None = Field(None, description="the column with the item id, carried into the record")
    cluster: str = Field(description="the column whose value groups pages for limits and resampling (a title)")
    where: dict[str, Any] = Field(default_factory=dict, description="conditions a page meets to be in the population")
    exclude: list[Exclusion] = Field(default_factory=list)
    keep: list[str] = Field(default_factory=list, description="more columns carried into the record")
    why: str

    _why = field_validator("why")(classmethod(lambda cls, v: _why(v)))

    @model_validator(mode="after")
    def _check(self):
        _conditions("population", self.where)
        return self


class Order(_Model):
    """The order every set takes pages in."""

    key: str = Field("{seed}\t{page}", description="the text hashed per page; fields: seed, page, item, cluster")
    hash: Literal["sha256"] = "sha256"
    why: str

    _why = field_validator("why")(classmethod(lambda cls, v: _why(v)))

    @field_validator("key")
    @classmethod
    def _fields(cls, v: str) -> str:
        names = [f for _, f, _, _ in string.Formatter().parse(v) if f is not None]
        bad = [f for f in names if f not in KEY_FIELDS]
        if bad or "page" not in names:
            raise ValueError(f"an order key names the page and only {', '.join(KEY_FIELDS)}: {v!r}")
        return v


class Tag(_Model):
    """How much of its stratum's feature a page has: a column, and what it counts."""

    column: str
    counts: str


class StratumRule(_Model):
    name: str
    where: dict[str, Any]
    tag: Tag | None = None
    why: str

    _why = field_validator("why")(classmethod(lambda cls, v: _why(v)))

    @model_validator(mode="after")
    def _check(self):
        _conditions(self.name, self.where)
        return self


class Strata(_Model):
    rules: list[StratumRule]
    otherwise: str = Field("none", description="the stratum of a page no rule holds for")
    why: str

    _why = field_validator("why")(classmethod(lambda cls, v: _why(v)))

    @model_validator(mode="after")
    def _names(self):
        names = [r.name for r in self.rules] + [self.otherwise]
        if len(set(names)) != len(names):
            raise ValueError(f"strata: a name twice in {names}")
        return self

    def names(self) -> list[str]:
        return [r.name for r in self.rules] + [self.otherwise]


class PerCluster(_Model):
    """At most ``limit`` pages of one cluster in the set."""

    limit: int | Share = Field(description="a number of pages, or a share of the set's size (floor, at least 1)")
    raise_to_fill: bool = Field(False, description="raise the limit to the lowest that fills the set")
    why: str

    _why = field_validator("why")(classmethod(lambda cls, v: _why(v)))

    @field_validator("limit")
    @classmethod
    def _positive(cls, v):
        if isinstance(v, int) and v < 1:
            raise ValueError(f"a limit is at least 1, not {v}")
        return v

    def of(self, size: int) -> int:
        return self.limit if isinstance(self.limit, int) else max(self.limit.of(size), 1)


class GiveTo(_Model):
    give_to: str


class SampleSet(_Model):
    """One sample set: drawn from its frame, the pages of its strata no earlier set took."""

    name: str
    from_: list[str] | Literal["all"] = Field("all", alias="from", description="its strata, or all")
    size: int | Literal["equal"] | Share
    per_cluster: PerCluster | None = None
    when_short: Literal["take-all", "error"] | GiveTo = Field(
        "error", description="when the frame cannot fill the set: take-all (report the shortfall), error, or "
                             "{give_to: set}")
    halves: bool = Field(False, description="split the set in halves by its stratum's tag")
    why: str

    _why = field_validator("why")(classmethod(lambda cls, v: _why(v)))

    @field_validator("size")
    @classmethod
    def _size(cls, v):
        if isinstance(v, int) and v < 0:
            raise ValueError(f"a size is at least 0, not {v}")
        return v


class Allocation(_Model):
    total: int | None = Field(None, ge=0, description="the total, unless the draw is given one")
    remainder: str | None = Field(None, description="the set that takes the pages rounding leaves")
    why: str

    _why = field_validator("why")(classmethod(lambda cls, v: _why(v)))


class Nest(_Model):
    """An earlier draw this one contains."""

    record: str = Field(description="the earlier draw record (its folder, or a Parquet file with the page column "
                                    "and set), relative to the design")
    sets: dict[str, str] = Field(default_factory=dict, description="an earlier set's name -> this design's, where "
                                                                   "they differ")
    why: str

    _why = field_validator("why")(classmethod(lambda cls, v: _why(v)))


class Design(_Model):
    """A sampling design (``linecaster.sampling-design/1``)."""

    schema_: Literal["linecaster.sampling-design/1"] = Field(SCHEMA, alias="schema")
    id: str
    description: str = ""
    seed: int = DEFAULT_SEED
    population: Population
    order: Order
    strata: Strata
    allocation: Allocation
    sets: list[SampleSet]
    nest: Nest | None = None

    @model_validator(mode="after")
    def _refs(self):
        names = [s.name for s in self.sets]
        if not names:
            raise ValueError("a design draws at least one set")
        if len(set(names)) != len(names):
            raise ValueError(f"sets: a name twice in {names}")
        strata = self.strata.names()
        rules = {r.name: r for r in self.strata.rules}
        for s in self.sets:
            if s.from_ != "all":
                bad = [x for x in s.from_ if x not in strata]
                if bad or not s.from_:
                    raise ValueError(f"set {s.name}: from names strata of the design ({', '.join(strata)}), not {bad}")
            if isinstance(s.when_short, GiveTo) and (s.when_short.give_to not in names or s.when_short.give_to == s.name):
                raise ValueError(f"set {s.name}: give_to names another set, not {s.when_short.give_to!r}")
            if s.halves and (s.from_ == "all" or len(s.from_) != 1 or rules.get(s.from_[0]) is None
                             or rules[s.from_[0]].tag is None):
                raise ValueError(f"set {s.name}: halves need one stratum with a tag")
        if self.allocation.remainder is not None and self.allocation.remainder not in names:
            raise ValueError(f"allocation: remainder names a set, not {self.allocation.remainder!r}")
        if self.nest is not None:
            bad = [v for v in self.nest.sets.values() if v not in names]
            if bad:
                raise ValueError(f"nest: sets maps to sets of the design, not {bad}")
        return self

    def functional(self) -> dict:
        """The design's content without its prose (``description``, every ``why``): what the draw depends on."""
        def strip(x):
            if isinstance(x, dict):
                return {k: strip(v) for k, v in x.items() if k not in ("why", "description")}
            if isinstance(x, list):
                return [strip(v) for v in x]
            return x
        return strip(self.model_dump(by_alias=True, mode="json"))

    def sha256(self) -> str:
        """``sha256:<hex>`` of ``functional()`` as canonical JSON: a change of prose keeps it, a change of rule
        does not."""
        text = json.dumps(self.functional(), sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        return "sha256:" + hashlib.sha256(text.encode()).hexdigest()

    def columns(self) -> list[str]:
        """The population columns the design reads."""
        p = self.population
        cols = [p.page, p.cluster, *([p.item] if p.item else []), *p.where]
        for r in self.strata.rules:
            cols += [*r.where, *([r.tag.column] if r.tag else [])]
        cols += p.keep
        return list(dict.fromkeys(cols))

    def sizes(self, total: int | None) -> dict[str, int]:
        """Each set's size for the total ``total`` (rule 4 of the module docstring)."""
        needs_total = any(not isinstance(s.size, int) for s in self.sets) or self.allocation.remainder is not None
        if total is None:
            total = self.allocation.total
        if total is None and needs_total:
            raise SamplingError(f"design {self.id}: its sizes follow from a total; give one")
        out: dict[str, int] = {}
        for s in self.sets:
            if isinstance(s.size, int):
                out[s.name] = s.size
            elif isinstance(s.size, Share):
                out[s.name] = s.size.of(total)
        equal = [s.name for s in self.sets if s.size == "equal"]
        if equal:
            left = total - sum(out.values())
            if left < 0:
                raise SamplingError(f"design {self.id}: the sets take {sum(out.values())} of a total of {total}")
            for name in equal:
                out[name] = left // len(equal)
        if total is not None:
            spare = total - sum(out.values())
            if spare < 0:
                raise SamplingError(f"design {self.id}: the sets take {sum(out.values())} of a total of {total}")
            if self.allocation.remainder is not None:
                out[self.allocation.remainder] += spare
        return {s.name: out[s.name] for s in self.sets}


def read_design(path: str | Path) -> Design:
    """A design from its YAML file."""
    from linecaster.catalog import yamlio

    data = yamlio.read(path)
    if not isinstance(data, dict) or data.get("schema") != SCHEMA:
        raise SamplingError(f"{path}: not a {SCHEMA} file (schema: {data.get('schema') if isinstance(data, dict) else None!r})")
    try:
        return Design.model_validate(data)
    except ValueError as e:
        raise SamplingError(f"{path}: {e}") from None


# ---------------------------------------------------------------------------------------- the draw's manifest
class _Loose(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ExcludedCount(_Loose):
    source: str = Field(description="the exclusion's file, or pages (listed in the design)")
    listed: int = Field(description="the page ids it names")
    in_population: int = Field(description="of them, pages of the population before any exclusion")
    out: int = Field(description="pages it took out that no earlier exclusion had")
    sha256: str | None = Field(None, description="the file's sha256")


class TableFile(_Loose):
    file: str
    sha256: str


class PopulationCounts(_Loose):
    rows: int = Field(description="the table's rows")
    columns: list[str] = Field(description="the columns the design reads")
    sha256: str = Field(description="of those columns, one JSON array per page in page id order")
    not_where: int = Field(description="rows that do not meet population.where")
    excluded: list[ExcludedCount]
    pages: int = Field(description="the population's pages")
    clusters: int
    table: TableFile | None = None


class StratumCount(_Loose):
    name: str
    pages: int
    clusters: int
    sampled: int


class CellCount(_Loose):
    cell: str
    frame: int
    sampled: int


class SetCount(_Loose):
    name: str
    from_: list[str] | Literal["all"] = Field(alias="from")
    size: int = Field(description="the size the design gives it (give_to included)")
    drawn: int
    frame: int
    short: int = Field(description="pages the set lacks")
    census: bool = Field(description="the set holds its whole frame")
    limit: int | None = Field(description="the cluster limit used")
    limit_raised: bool
    clusters: int
    clusters_at_limit: int
    largest_cluster: int
    carried: int = Field(description="pages carried from the earlier draw")
    unrepresented: int = Field(description="frame pages of cells without a page in the set")
    cells: list[CellCount]

    model_config = ConfigDict(extra="forbid", populate_by_name=True)


class Given(_Loose):
    to: str
    pages: int


class NestCounts(_Loose):
    record: str
    sha256: str | None
    pages: int = Field(description="the earlier draw's pages")
    carried: int
    excluded: int = Field(description="its pages no longer in the population")
    ineligible: int = Field(description="its pages whose stratum is no longer one of their set's")
    moved: int = Field(description="carried pages an earlier set took")
    missing: int = Field(description="carried pages not in the draw (always 0)")
    out_of_order: int = Field(description="pages of the draw a fresh draw would not have taken")
    displaced: int = Field(description="pages a fresh draw would have taken instead")


class RecordFile(_Loose):
    file: str
    pages: int
    clusters: int
    sha256: str = Field(description="of the lines set<TAB>page id in the record's order")


class DesignRef(_Loose):
    id: str
    sha256: str
    file: str


class DrawManifest(_Loose):
    """A draw's manifest (``linecaster.draw/1``): ``draw.yaml``, and the record's Parquet metadata."""

    schema_: Literal["linecaster.draw/1"] = Field(DRAW_SCHEMA, alias="schema")
    linecaster: str = Field(description="the version that drew")
    design: DesignRef
    seed: int
    total: int | None
    population: PopulationCounts
    strata: list[StratumCount]
    sets: list[SetCount]
    given: list[Given]
    nest: NestCounts | None
    record: RecordFile

    model_config = ConfigDict(extra="forbid", populate_by_name=True)


# -------------------------------------------------------------------------------------------------- the draw
@dataclass
class _Page:
    id: str
    cluster: str
    item: str | None
    stratum: str
    key: str
    row: dict


@dataclass
class SetResult:
    """What a set took and why: its pages in order and the counts the manifest reports."""

    name: str
    size: int
    frame: int
    pages: list[_Page] = field(default_factory=list)
    limit: int | None = None
    limit_raised: bool = False
    census: bool = False
    short: int = 0
    carried: int = 0
    cells: dict[str, tuple[int, int]] = field(default_factory=dict)   # cell -> (in frame, in set)
    cell_of: dict[str, str] = field(default_factory=dict)             # page id -> cell


@dataclass
class DrawResult:
    """A draw: the design, the total, every set's result and the manifest's sections."""

    design: Design
    total: int | None
    sets: list[SetResult]
    population: dict
    strata: list[dict]
    nest: dict | None = None
    given: list[dict] = field(default_factory=list)

    def rows(self) -> list[dict]:
        """The record's rows (``draw.parquet``), in the sets' order, each set's pages in the draw's order."""
        d = self.design
        rules = {r.name: r for r in d.strata.rules}
        halves = {s.name for s in d.sets if s.halves}
        out = []
        for res in self.sets:
            half = {}
            if res.name in halves:
                ranked = sorted(res.pages, key=lambda p: (_tag(p, rules) is None, _tag(p, rules) or 0.0, p.key, p.id))
                cut = len(ranked) // 2
                half = {p.id: ("less" if i < cut else "more") for i, p in enumerate(ranked)}
            for pos, p in enumerate(res.pages, 1):
                cell = res.cell_of[p.id]
                in_frame, in_set = res.cells[cell]
                rule = rules.get(p.stratum)
                row = {d.population.page: p.id}
                if d.population.item:
                    row[d.population.item] = p.item
                row |= {"cluster": p.cluster, "set": res.name, "position": pos, "stratum": p.stratum,
                        "order_key": p.key, "carried": p.id in self._carried, "cell": cell, "cell_frame": in_frame,
                        "cell_sampled": in_set, "weight": in_frame / in_set, "probability": in_set / in_frame,
                        "tag": _tag(p, rules), "tag_counts": rule.tag.counts if rule and rule.tag else None,
                        "half": half.get(p.id)}
                for k in d.population.keep:
                    row[k] = p.row.get(k)
                out.append(row)
        return out

    _carried: frozenset = frozenset()

    def manifest(self) -> dict:
        """``draw.yaml`` (``linecaster.draw/1``)."""
        from linecaster import __version__

        d = self.design
        rows = self.rows()
        listing = hashlib.sha256("".join(f"{r['set']}\t{r[d.population.page]}\n" for r in rows).encode()).hexdigest()
        sets = []
        for res, spec in zip(self.sets, d.sets):
            clusters = Counter(p.cluster for p in res.pages)
            at_limit = [c for c in res.cells if c not in (REST, ALL)]
            sets.append({
                "name": res.name, "from": spec.from_ if spec.from_ == "all" else list(spec.from_), "size": res.size,
                "drawn": len(res.pages), "frame": res.frame, "short": res.short, "census": res.census,
                "limit": res.limit, "limit_raised": res.limit_raised, "clusters": len(clusters),
                "clusters_at_limit": len(at_limit), "largest_cluster": max(clusters.values(), default=0),
                "carried": res.carried,
                "unrepresented": sum(f for c, (f, n) in res.cells.items() if n == 0),
                "cells": [{"cell": c, "frame": f, "sampled": n} for c, (f, n) in sorted(
                    res.cells.items(), key=lambda kv: (kv[0] in (REST, ALL), kv[0]))],
            })
        out = {"schema": DRAW_SCHEMA, "linecaster": __version__,
                "design": {"id": d.id, "sha256": d.sha256(), "file": DESIGN_FILE},
                "seed": d.seed, "total": self.total, "population": self.population, "strata": self.strata,
                "sets": sets, "given": self.given, "nest": self.nest,
                "record": {"file": RECORD_FILE, "pages": len(rows),
                           "clusters": len({r["cluster"] for r in rows}),
                           "sha256": f"sha256:{listing}"}}
        DrawManifest.model_validate(out)               # the writer writes its format
        return out


def _tag(p: _Page, rules: dict) -> float | None:
    rule = rules.get(p.stratum)
    if rule is None or rule.tag is None:
        return None
    v = p.row.get(rule.tag.column)
    return None if v is None else float(v)


def order_key(design: Design, page: str, item: str | None, cluster: str) -> str:
    """The hexadecimal ``sha256`` of the design's order key for one page (rule 3)."""
    text = design.order.key.format(seed=design.seed, page=page, item="" if item is None else item, cluster=cluster)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def population_sha256(rows: list[dict], columns: list[str], page: str) -> str:
    """``sha256:<hex>`` of the columns a design reads, one JSON array per page in page id order: the same pages
    and values give the same hash, whatever the table's other columns and its row order."""
    digest = hashlib.sha256()
    for r in sorted(rows, key=lambda r: r[page]):
        digest.update(json.dumps([r.get(c) for c in columns], ensure_ascii=False, separators=(",", ":")).encode())
        digest.update(b"\n")
    return f"sha256:{digest.hexdigest()}"


def _limit_that_fills(counts: Iterable[int], size: int, start: int) -> int:
    counts = list(counts)
    k = start
    while sum(min(x, k) for x in counts) < size:
        k += 1
    return k


def _select(design: Design, pages: list[_Page], sizes: dict[str, int],
            earlier: Mapping[str, str] | None) -> tuple[list[SetResult], dict]:
    """Rule 5 and 6 over ``pages`` (the population in order); ``earlier``: page id -> its set in the earlier draw
    (already mapped to this design's names)."""
    taken: set[str] = set()
    results = []
    moved = 0
    for spec in design.sets:
        size = sizes[spec.name]
        strata = None if spec.from_ == "all" else set(spec.from_)
        frame = [p for p in pages if p.id not in taken and (strata is None or p.stratum in strata)]
        res = SetResult(spec.name, size, len(frame))
        first = [p for p in frame if earlier and earlier.get(p.id) == spec.name]
        if len(first) > size:
            raise SamplingError(f"set {spec.name}: the earlier draw holds {len(first)} of its pages, more than its "
                                f"size {size}; a nested draw is at least as large in every set")
        k = None
        if spec.per_cluster is not None:
            k = spec.per_cluster.of(size)
            counts = Counter(p.cluster for p in frame)
            if spec.per_cluster.raise_to_fill:          # the lowest that fills, or as far as it goes
                raised = (_limit_that_fills(counts.values(), size, k) if len(frame) >= size
                          else max(k, max(counts.values(), default=0)))
                res.limit_raised = raised != k
                k = raised
        res.limit = k
        chosen = {p.id for p in first}
        per = Counter(p.cluster for p in first)
        res.carried = len(first)
        for p in frame:
            if len(chosen) >= size:
                break
            if p.id in chosen or (k is not None and per[p.cluster] >= k):
                continue
            chosen.add(p.id)
            per[p.cluster] += 1
        res.pages = [p for p in frame if p.id in chosen]
        if len(res.pages) < size:
            res.short = size - len(res.pages)
            if spec.when_short == "error":
                raise SamplingError(f"set {spec.name}: its frame gives {len(res.pages)} pages, not {size} "
                                    f"(when_short: error)")
        res.census = len(res.pages) == len(frame)
        if res.census or k is None:
            res.cells = {ALL: (len(frame), len(res.pages))}
            res.cell_of = {p.id: ALL for p in res.pages}
        else:
            at = {c for c, n in per.items() if n >= k}
            in_frame = Counter(p.cluster if p.cluster in at else REST for p in frame)
            in_set = Counter(p.cluster if p.cluster in at else REST for p in res.pages)
            res.cells = {c: (in_frame[c], in_set[c]) for c in in_frame}
            res.cell_of = {p.id: (p.cluster if p.cluster in at else REST) for p in res.pages}
        if earlier:
            moved += sum(1 for p in res.pages if earlier.get(p.id) not in (None, spec.name))
        taken |= chosen
        results.append(res)
    return results, {"moved": moved}


def _rows(table) -> list[dict]:
    if hasattr(table, "to_pylist"):
        return table.to_pylist()
    return [dict(r) for r in table]


def draw(design: Design, table, total: int | None = None, exclusions: list[set[str]] | None = None,
         earlier: Mapping[str, str] | None = None, sources: Mapping[str, Any] | None = None) -> DrawResult:
    """Draw ``design`` from the population ``table`` (a ``pyarrow.Table`` or rows as mappings) for ``total``
    (else the design's). ``exclusions``: the page ids each of the design's exclusions names, in its order
    (``resolve`` reads them); ``earlier``: the earlier draw's page id -> set, for a design that nests;
    ``sources``: what the manifest says about the files (``resolve``)."""
    p = design.population
    rows = _rows(table)
    cols = design.columns()
    if rows:
        missing = [c for c in cols if c not in rows[0]]
        if missing:
            raise SamplingError(f"the population has no column {', '.join(missing)} (the design reads {cols})")
    ids = [r[p.page] for r in rows]
    if any(not isinstance(i, str) or not i for i in ids):
        raise SamplingError(f"every page id ({p.page}) is a non-empty string")
    if len(set(ids)) != len(ids):
        dup = next(i for i, n in Counter(ids).items() if n > 1)
        raise SamplingError(f"page {dup} is in the population table twice")
    exclusions = exclusions or [set() for _ in p.exclude]
    if len(exclusions) != len(p.exclude):
        raise SamplingError(f"the design declares {len(p.exclude)} exclusions; {len(exclusions)} were given")
    where = _conditions("population", p.where)
    kept = [r for r in rows if where.holds(r)]
    excluded_info, gone = [], set()
    present = {r[p.page] for r in kept}
    for spec, listed in zip(p.exclude, exclusions):
        hit = (set(listed) & present) - gone
        excluded_info.append({"source": spec.file or "pages", "listed": len(set(listed)),
                              "in_population": len(set(listed) & present), "out": len(hit)})
        gone |= hit
    kept = [r for r in kept if r[p.page] not in gone]
    rules = [(r.name, _conditions(r.name, r.where)) for r in design.strata.rules]
    pages = []
    for r in kept:
        cluster = r[p.cluster]
        if cluster is None:
            raise SamplingError(f"page {r[p.page]}: no cluster ({p.cluster})")
        cluster = str(cluster)
        item = None if p.item is None or r[p.item] is None else str(r[p.item])
        stratum = next((n for n, rule in rules if rule.holds(r)), design.strata.otherwise)
        pages.append(_Page(r[p.page], cluster, item, stratum, order_key(design, r[p.page], item, cluster),
                           {k: r[k] for k in cols}))
    pages.sort(key=lambda x: (x.key, x.id))
    sizes = design.sizes(total)
    mapped = None
    if earlier is not None:
        if design.nest is None:
            raise SamplingError("an earlier draw is given, but the design does not nest")
        names = {s.name for s in design.sets}
        mapped = {pid: design.nest.sets.get(s, s) for pid, s in earlier.items()}
        bad = sorted({s for s in mapped.values() if s not in names})
        if bad:
            raise SamplingError(f"nest: the earlier draw's sets {bad} are not sets of this design; map them "
                                "(nest.sets)")
    elif design.nest is not None:
        raise SamplingError("the design nests on an earlier draw; give it (resolve reads it)")
    given: list[dict] = []
    results, info = _select(design, pages, sizes, mapped)
    gives = [(s, s.when_short.give_to) for s in design.sets if isinstance(s.when_short, GiveTo)]
    for _ in range(1000):                     # rule 5's give_to: grow the receiving set until the total holds
        by = {r.name: r for r in results}
        grow = Counter()
        for to in dict.fromkeys(t for _, t in gives):
            group = [s.name for s, t in gives if t == to] + [to]
            planned = sum(design.sizes(total)[n] for n in group)
            got = sum(len(by[n].pages) for n in group)
            if planned > got and by[to].short == 0:
                grow[to] = planned - got
        if not grow:
            break
        for to, n in grow.items():
            sizes[to] += n
            given.append({"to": to, "pages": n})
        results, info = _select(design, pages, sizes, mapped)
    else:
        raise SamplingError("give_to did not settle in 1,000 rounds")
    strata = []
    by_stratum = Counter(x.stratum for x in pages)
    in_sample = Counter(x.stratum for r in results for x in r.pages)
    clusters = {}
    for x in pages:
        clusters.setdefault(x.stratum, set()).add(x.cluster)
    for name in design.strata.names():
        strata.append({"name": name, "pages": by_stratum[name], "clusters": len(clusters.get(name, ())),
                       "sampled": in_sample[name]})
    population = {"rows": len(rows), "columns": cols, "sha256": population_sha256(rows, cols, p.page),
                  "not_where": len(rows) - len(present), "excluded": excluded_info, "pages": len(pages),
                  "clusters": len({x.cluster for x in pages})}
    if sources:
        population["table"] = sources.get("table")
        for info_, src in zip(excluded_info, sources.get("exclude", [])):
            info_.update(src)
    out = DrawResult(design, total if total is not None else design.allocation.total, results, population, strata,
                     given=given)
    if mapped is not None:
        chosen = {x.id: r.name for r in results for x in r.pages}
        fresh_results, _ = _select(design, pages, sizes, None)
        fresh = {x.id for r in fresh_results for x in r.pages}
        alive = {x.id for x in pages}
        strata_of = {x.id: x.stratum for x in pages}
        eligible = {s.name: (None if s.from_ == "all" else set(s.from_)) for s in design.sets}
        carried = {pid for pid, s in mapped.items() if pid in alive
                   and (eligible[s] is None or strata_of[pid] in eligible[s])}
        out._carried = frozenset(carried)
        out.nest = {"record": (sources or {}).get("nest", {}).get("record", design.nest.record),
                    "sha256": (sources or {}).get("nest", {}).get("sha256"),
                    "pages": len(mapped), "carried": len(carried),
                    "excluded": sum(1 for pid in mapped if pid not in alive),
                    "ineligible": sum(1 for pid in mapped if pid in alive and pid not in carried),
                    "moved": info["moved"],
                    "missing": sum(1 for pid in carried if pid not in chosen),
                    "out_of_order": sum(1 for pid in chosen if pid not in fresh),
                    "displaced": sum(1 for pid in fresh if pid not in chosen)}
    return out


# -------------------------------------------------------------------------------------------------- files
def _sha256_file(path: Path) -> str:
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def _read_table(path: Path, columns: list[str] | None = None):
    import pyarrow.parquet as pq

    if path.suffix == ".csv":
        import pyarrow.csv as pc

        t = pc.read_csv(path)
        return t.select(columns) if columns else t
    if path.suffix == ".parquet":
        return pq.read_table(path, columns=columns)
    raise SamplingError(f"{path}: read as Parquet (.parquet) or CSV (.csv)")


def exclusion_ids(design: Design, spec: Exclusion, base: Path) -> tuple[set[str], dict]:
    """The page ids an exclusion names, and what the manifest says about its source."""
    if spec.pages is not None:
        return set(spec.pages), {}
    path = (base / spec.file)
    if not path.exists():
        raise SamplingError(f"exclusion {spec.file}: no such file (relative to the design)")
    info = {"sha256": _sha256_file(path)}
    if path.suffix == ".txt":
        return {x.strip() for x in path.read_text(encoding="utf-8").splitlines() if x.strip()}, info
    page = design.population.page
    rows = _rows(_read_table(path, list(dict.fromkeys([page, *spec.where]))))
    cond = _conditions("exclusion", spec.where)
    return {r[page] for r in rows if cond.holds(r)}, info


def read_record_sets(path: Path, page: str) -> dict[str, str]:
    """An earlier draw's page id -> set: from a record folder (``draw.parquet``) or any Parquet file with the
    page column and ``set``."""
    file = path / RECORD_FILE if path.is_dir() else path
    rows = _rows(_read_table(file, [page, "set"]))
    return {r[page]: r["set"] for r in rows}


def resolve(design: Design, base: str | Path) -> tuple[list[set[str]], dict[str, str] | None, dict]:
    """The files a design names, read relative to ``base`` (the design's folder): each exclusion's page ids, the
    earlier draw's sets (or None), and what the manifest says about them."""
    base = Path(base)
    exclusions, infos = [], []
    for spec in design.population.exclude:
        ids, info = exclusion_ids(design, spec, base)
        exclusions.append(ids)
        infos.append(info)
    sources: dict[str, Any] = {"exclude": infos}
    earlier = None
    if design.nest is not None:
        path = base / design.nest.record
        if not path.exists():
            raise SamplingError(f"nest: no earlier draw at {design.nest.record} (relative to the design)")
        earlier = read_record_sets(path, design.population.page)
        file = path / RECORD_FILE if path.is_dir() else path
        sources["nest"] = {"record": design.nest.record, "sha256": _sha256_file(file)}
    return exclusions, earlier, sources


#: the record's columns after the page (and item) column, with their Arrow types (``record_schema``)
RECORD_COLUMNS = (("cluster", "string"), ("set", "string"), ("position", "int64"), ("stratum", "string"),
                  ("order_key", "string"), ("carried", "bool_"), ("cell", "string"), ("cell_frame", "int64"),
                  ("cell_sampled", "int64"), ("weight", "float64"), ("probability", "float64"), ("tag", "float64"),
                  ("tag_counts", "string"), ("half", "string"))


def record_table(result: DrawResult):
    """The record as a ``pyarrow.Table``, the manifest in its metadata (``linecaster.draw``)."""
    import pyarrow as pa

    d = result.design
    rows = result.rows()
    fields = [pa.field(d.population.page, pa.string())]
    if d.population.item:
        fields.append(pa.field(d.population.item, pa.string()))
    fields += [pa.field(n, getattr(pa, t)()) for n, t in RECORD_COLUMNS]
    names = [f.name for f in fields]
    columns = {n: [r[n] for r in rows] for n in names}
    keep = {k: [r[k] for r in rows] for k in d.population.keep}
    table = pa.table(columns, schema=pa.schema(fields))
    for k, values in keep.items():
        table = table.append_column(k, pa.array(values))
    meta = {b"linecaster.draw": json.dumps(result.manifest(), sort_keys=True, ensure_ascii=False).encode()}
    return table.replace_schema_metadata(meta)


def write_draw(out: str | Path, result: DrawResult, design_text: str | None = None) -> Path:
    """Write the draw record into the folder ``out``: ``draw.parquet``, ``draw.yaml`` and ``design.yaml`` (the
    design's file as it was read, else its content). The same draw gives the same bytes (with the same pyarrow)."""
    import pyarrow.parquet as pq

    from linecaster.catalog import yamlio

    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    pq.write_table(record_table(result), out / RECORD_FILE, compression="zstd")
    (out / MANIFEST_FILE).write_text(yamlio.dump(result.manifest()), encoding="utf-8")
    if design_text is None:
        design_text = yamlio.dump(result.design.model_dump(by_alias=True, mode="json", exclude_none=True))
    (out / DESIGN_FILE).write_text(design_text, encoding="utf-8")
    return out


def draw_files(design_path: str | Path, population: str | Path, out: str | Path, total: int | None = None,
               seed: int | None = None) -> DrawResult:
    """Read a design and its population table, draw, and write the record into ``out`` (``linecaster sample
    draw``). ``seed``, if given, replaces the design's seed (``--seed``); the manifest records the seed used."""
    design_path = Path(design_path)
    design = read_design(design_path)
    if seed is not None:
        design = design.model_copy(update={"seed": seed})
    exclusions, earlier, sources = resolve(design, design_path.parent)
    population = Path(population)
    table = _read_table(population, design.columns())
    sources["table"] = {"file": population.name, "sha256": _sha256_file(population)}
    result = draw(design, table, total, exclusions, earlier, sources)
    write_draw(out, result, design_path.read_text(encoding="utf-8"))
    return result


def read_draw(path: str | Path) -> tuple[list[dict], dict]:
    """A draw record's rows and manifest, from its folder (or its ``draw.parquet``)."""
    import pyarrow.parquet as pq

    path = Path(path)
    file = path / RECORD_FILE if path.is_dir() else path
    table = pq.read_table(file)
    meta = (table.schema.metadata or {}).get(b"linecaster.draw")
    if meta is None:
        raise SamplingError(f"{file}: not a draw record (no linecaster.draw metadata)")
    manifest = json.loads(meta)
    if manifest.get("schema") != DRAW_SCHEMA:
        raise SamplingError(f"{file}: unknown draw record format {manifest.get('schema')!r}; this linecaster reads "
                            f"{DRAW_SCHEMA}")
    try:
        DrawManifest.model_validate(manifest)
    except ValueError as e:
        raise SamplingError(f"{file}: {e}") from None
    return table.to_pylist(), manifest
