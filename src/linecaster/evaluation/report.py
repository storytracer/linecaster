"""A report of scored runs on a drawn sample: each page's measures, joined with a draw record
(``linecaster.data.sampling``), read as design-weighted rates with intervals (``linecaster.evaluation.estimates``),
under named weightings, for variants of the pages, and as paired differences between systems on the same pages.

**Page measures** (``page_measures``, the table ``linecaster.page-measures/2``): one row per system and page, and per
rate its numerator and denominator on that page. The rates of a scoring are its measures' as the evidence record
pools them (``linecaster.evaluation.run.summarize``, ``linecaster.evaluation.aggregate.column``): ``<rate>_<text>_
<lane>`` of a measure of texts, elements or tables, ``<rate>`` of the others (a measure's main rate is named by the
measure, the others ``<measure>_<rate>``), each the sum of the rate's numerator values over the page's rows of that
measure (and text and lane) over the sum of its denominator values (a denominator of 1 counts the rows). The
scoring's ``texts`` export (``OUT/prepared/texts/texts.parquet``: the truth's ``full`` and ``body`` texts and the
output) adds the **furniture-neutral** comparison of each lane asked for: every rate of each measure of texts whose
scorer runs in linecaster's process, by that scorer, as ``<rate>_neutral_<lane>`` (``cer_neutral_alnum``), and the
summary ``furniture_written_<lane>`` (``neutral``).

**Furniture-neutral** (what is compared, not another measure): the truth's ``body`` text (its page furniture left
out, by the rendering policy's layers: ``linecaster.evaluation.render``) against the output with the page's
furniture set aside: from the top and from the bottom, at most ``FURNITURE_LINES`` lines at each end are set aside
while at least ``FURNITURE_SHARE`` of a line's words (in the lane) are words of the truth's furniture lines on that
page (its ``full`` lines that are not ``body`` lines, each furniture word used once), blank lines passed over. A
system that writes the page's running head, page number or signature mark then loses nothing for it, and one that
leaves them out loses nothing either. The two strings are scored by the measure's own scorer, as the scoring scores
a text. ``furniture_written``: the share of the truth's furniture words found anywhere in the output (a summary of
the page, which no scorer computes).

**Rates** (``report``): for every system, measure, target, weighting and variant, the estimate of
``linecaster.evaluation.estimates``: a ratio of weighted sums over the pages, with its percentile bootstrap
interval from resampling the clusters within each weighting cell, the same resamples for every system. A
**weighting** is ``none`` (the pages pooled as drawn), ``design`` (the record's design weights) or the weighting cells
of another draw of the same population (``reweight``: post-stratification, with that draw's cell sizes in the
frame or in its set). A **variant** is a domain: the pages where its conditions hold (a column of the record, of a
page table, or of a system's own flags); a page outside it adds nothing but keeps its place in its cell, so the rate
speaks for the target's pages in the domain. **Excluded** pages have no value at all: their cell's other pages
stand for them. A rate is **too few** (no value) where fewer than ``min_pages`` pages with a denominator, or
``min_clusters`` clusters, are measured.

**Paired differences** (``pairs``): two systems' rates on the same pages in the same resamples; the difference's
percentile interval, a two-sided bootstrap p-value, ``min(1, 2 min((k<= + 1) / (B + 1), (k>= + 1) / (B + 1)))``, and
Holm's adjustment within a family (the pairs among the systems compared, or each against a reference). A pair
**separates** where its interval leaves out 0; it is **beyond the noise** where its interval leaves out the
interval ``[-noise, noise]`` given (the ground truth's own error rate, measured elsewhere), and **beyond the noise
after Holm** where the normal test that it lies beyond that margin (the difference less the margin over the
bootstrap standard error) passes after Holm's adjustment in the family. ``p_value="normal"`` takes the pairs'
p-values from the bootstrap standard error instead of counting resamples (whose resolution, 1 / B, is too coarse
for Holm over many pairs). ``fpc``: a simple random sample's sampling fraction; every resampled value's distance from
the estimate is shrunk by sqrt(1 - fpc) (the finite-population correction).

Import-light: numpy and pyarrow."""
from __future__ import annotations

import itertools
import json
import math
import operator
import re
from collections import Counter
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from fractions import Fraction
from pathlib import Path
from typing import Any

import numpy as np

from linecaster.data.sample import DEFAULT_SEED
from linecaster.evaluation.aggregate import PER_TEXT
from linecaster.evaluation.estimates import ClusterMean, Estimator, interval, standard_targets

#: the page measures' table format (Parquet metadata key ``linecaster.page-measures``)
MEASURES_SCHEMA = "linecaster.page-measures/2"
#: the report's manifest format (``report.yaml``)
REPORT_SCHEMA = "linecaster.report/1"
#: the furniture-neutral comparison: lines set aside at each end at most, and the share of a line's words that
#: must be furniture words
FURNITURE_LINES = 4
FURNITURE_SHARE = 2 / 3
NUM, DEN = ".numerator", ".denominator"
#: a measure named ``<measure>@page`` is the mean of the pages' rates (each page with a denominator once), not the
#: pooled rate
PAGE_MEAN = "@page"


# --- page measures ------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Measure:
    """A rate measured per page (a column of the page measures): its name, its scorer (``None``: a summary no scorer
    computes), the values summed for numerator and denominator (``1``: the rows counted), whether lower or higher is
    better, the rows it reads (``text``, ``lane``; the text ``neutral``: the furniture-neutral comparison), the
    measure it is a rate of, the scorer's rate and the scorer's hash."""

    name: str
    scorer: str | None
    numerator: tuple[str, ...]
    denominator: tuple[str, ...] | int
    better: str
    text: str | None = None
    lane: str | None = None
    measure: str | None = None
    rate: str | None = None
    sha256: str | None = None


def scorer_measures(measures: Mapping[str, str], present: set[tuple[str, Any, Any]],
                    hashes: Mapping[str, str | None] | None = None) -> list[Measure]:
    """The rates of ``measures`` (measure -> scorer id) as the evidence record names them, for the (measure, text,
    lane) combinations ``present`` in the score rows; ``hashes``: the scorers' hashes they were scored with (default:
    this release's)."""
    from linecaster.catalog.registry import catalog
    from linecaster.evaluation.aggregate import column, stem

    out = []
    for measure, sid in measures.items():
        content = catalog().scorer(sid).content
        sha = (hashes or {}).get(sid) or catalog().scorer(sid).sha256
        for rate, r in content["rates"].items():
            den = 1 if r["denominator"] == 1 else tuple(r["denominator"])
            name = stem(measure, sid, rate)
            how = dict(numerator=tuple(r["numerator"]), denominator=den, better=r.get("better", "lower"),
                       measure=measure, rate=rate, sha256=sha)
            if content["slot"] in PER_TEXT:
                for _, t, ln in sorted((x for x in present if x[0] == measure and x[1] is not None),
                                       key=lambda x: (str(x[1]), str(x[2]))):
                    out.append(Measure(column(name, content["slot"], t, ln), sid, text=t, lane=ln, **how))
            elif any(x[0] == measure for x in present):
                out.append(Measure(name, sid, **how))
    return out


def furniture_lines(full: str, body: str) -> list[str]:
    """The lines of the truth's ``full`` text that are not lines of its ``body`` (each body line matched once), blank
    lines left out: the page's furniture as the truth writes it."""
    left = Counter(body.splitlines())
    out = []
    for line in full.splitlines():
        if left[line] > 0:
            left[line] -= 1
        elif line.strip():
            out.append(line)
    return out


def _share(share: Any) -> Fraction:
    """A share given as a fraction (``"2/3"``), a number or a ``Fraction``, exact."""
    return Fraction(share).limit_denominator(1000) if not isinstance(share, str) else Fraction(share)


def set_aside(output: str, furniture: Counter, lane: str = "alnum", lines_max: int = FURNITURE_LINES,
              share: Any = FURNITURE_SHARE) -> str:
    """``output`` without the furniture lines at its ends (module docstring): from the top, then from the bottom, at
    most ``lines_max`` lines each (default ``FURNITURE_LINES``), while a line is blank or at least ``share`` of its
    words (in ``lane``; default ``FURNITURE_SHARE``) are words of ``furniture`` not yet used."""
    from linecaster.evaluation.lanes import normalize

    lines = output.splitlines()
    pool = Counter(furniture)
    frac = _share(share)

    def is_furniture(line: str) -> bool:
        w = normalize(line, lane).split()
        if not w:
            return False
        hit = Counter(w) & pool
        if sum(hit.values()) * frac.denominator >= frac.numerator * len(w):
            pool.subtract(hit)
            return True
        return False

    top = 0
    while top < min(lines_max, len(lines)) and (not lines[top].strip() or is_furniture(lines[top])):
        top += 1
    end = len(lines)
    while end > top and len(lines) - end < lines_max and (not lines[end - 1].strip()
                                                                 or is_furniture(lines[end - 1])):
        end -= 1
    return "\n".join(lines[top:end])


def neutral(full: str, body: str, output: str, lane: str = "alnum", lines_max: int = FURNITURE_LINES,
            share: Any = FURNITURE_SHARE, scorers: Iterable[tuple[str, Any]] = ()) -> dict[str, Any]:
    """One page's furniture-neutral comparison in ``lane``: the truth's body against the output with its furniture
    set aside, scored by each of ``scorers`` (pairs of a measure and a scorer of the text slot): ``values`` (measure
    -> the scorer's values); ``errors`` and ``n`` (the edit counts' numerator and denominator,
    ``linecaster.evaluation.counts``); ``furniture`` (the truth's furniture words) and ``written`` (those found
    anywhere in the output)."""
    from linecaster.evaluation.api import TextPair
    from linecaster.evaluation.counts import edit_counts
    from linecaster.evaluation.lanes import normalize

    full, body, output = full or "", body or "", output or ""
    furn = Counter(w for line in furniture_lines(full, body) for w in normalize(line, lane).split())
    pair = TextPair(normalize(body, lane), normalize(set_aside(output, furn, lane, lines_max, share), lane))
    c = edit_counts(pair.reference, pair.output)
    written = furn & Counter(normalize(output, lane).split())
    return {"errors": c.errors, "n": c.n, "furniture": sum(furn.values()), "written": sum(written.values()),
            "values": {m: scorer.score(pair) for m, scorer in scorers}}


def _read(path: Path) -> list[dict]:
    import pyarrow.parquet as pq

    return pq.read_table(path).to_pylist() if path.exists() else []


def _measures_of(ev: dict) -> list[dict]:
    """The measures an evidence record names (``name``, ``id``, ``sha256``), from its scoring alone: an evidence/4's,
    an older record's scorers by the ids and measures of this release (``SCORERS_0_18``), none where it has no
    scoring."""
    from linecaster.evaluation.benchmark import SCORERS_0_18

    scoring = (ev or {}).get("scoring") or {}
    if "measures" in scoring:
        return list(scoring["measures"])
    return [{"name": SCORERS_0_18[s["id"]][1], "id": SCORERS_0_18[s["id"]][0], "sha256": s.get("sha256")}
            for s in scoring.get("scorers") or () if isinstance(s, dict) and s.get("id") in SCORERS_0_18]


def page_measures(folder: str | Path, system: str | None = None, lanes: Iterable[str] = ("alnum",),
                  furniture: tuple[int, Any] = (FURNITURE_LINES, FURNITURE_SHARE)) -> dict:
    """A scored folder's page measures (module docstring): ``{"columns": {name: list}, "measures": [Measure],
    "inputs": {...}}``, one row per page of the scoring, with ``page_id``, ``item_id``, ``system`` (default: the
    folder's name) and per measure ``<name>.numerator`` and ``<name>.denominator``. A page without a scorer's rows
    has 0 and 0 for its measures (nothing measured). ``inputs``: each file read with its sha256, the benchmark, the
    scorers and the linecaster that scored. ``furniture``: the furniture-neutral comparison's lines at each end and
    share of furniture words (module docstring)."""
    import yaml

    from linecaster.catalog.registry import sha256_file

    folder = Path(folder)
    system = system or folder.name
    evidence = folder / "evidence.yaml"
    if not (folder / "scores.parquet").exists():
        raise FileNotFoundError(f"{folder}: no scores.parquet (a folder written by linecaster score)")
    ev = yaml.safe_load(evidence.read_text(encoding="utf-8")) if evidence.exists() else {}
    import warnings

    from linecaster.evaluation.run import upgrade_scores

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")                  # an older folder: read as this release's formats
        rows = upgrade_scores(_read(folder / "scores.parquet") + _read(folder / "elements.parquet"))
    named = _measures_of(ev)
    bound = {m["name"]: m["id"] for m in named} or {r["measure"]: r["scorer"] for r in rows}
    hashes = {m["id"]: m.get("sha256") for m in named} or {r["scorer"]: r.get("scorer_sha256") for r in rows}
    other = sorted({(r["measure"], r["scorer"]) for r in rows
                    if r.get("scorer") is not None and bound.get(r["measure"], r["scorer"]) != r["scorer"]})
    if other:
        raise ValueError(f"{folder}: score records of {', '.join(f'{m} by {s}' for m, s in other)}, which its evidence "
                         f"binds to {', '.join(sorted({bound[m] for m, _ in other}))}: score the folder again")
    present = {(r["measure"], r.get("text"), r.get("lane")) for r in rows}
    measures = scorer_measures(bound, present, hashes)
    pages: dict[str, str | None] = {}
    for r in rows:
        if r.get("level") != "element" or r["page_id"] not in pages:
            pages.setdefault(r["page_id"], r.get("item_id"))
    ids = sorted(pages)
    at = {p: i for i, p in enumerate(ids)}
    cols: dict[str, Any] = {"system": [system] * len(ids), "page_id": ids, "item_id": [pages[p] for p in ids]}
    by: dict[tuple, list[dict]] = {}
    for r in rows:
        by.setdefault((r["measure"], r.get("text"), r.get("lane")), []).append(r)
    for m in measures:
        num, den = np.zeros(len(ids)), np.zeros(len(ids))
        sel = (by.get((m.measure, m.text, m.lane), []) if m.text is not None
               else [r for k, v in by.items() if k[0] == m.measure for r in v])
        for r in sel:
            i = at[r["page_id"]]
            num[i] += sum(r.get(f) or 0 for f in m.numerator)
            den[i] += 1 if m.denominator == 1 else sum(r.get(f) or 0 for f in m.denominator)
        cols[m.name + NUM], cols[m.name + DEN] = num.tolist(), den.tolist()
    files = [folder / f for f in ("scores.parquet", "elements.parquet", "evidence.yaml")]
    texts = folder / "prepared" / "texts" / "texts.parquet"
    if texts.exists():
        files.append(texts)
        by_page = {r["page_id"]: r for r in _read(texts)}
        from linecaster.catalog.registry import catalog
        from linecaster.evaluation.aggregate import stem
        from linecaster.evaluation.scorers import native

        # computed here, now, by this release's scorer (whatever scored the folder): named by its current hash
        texts_of = [(m, sid) for m, sid in bound.items() if catalog().scorer(sid).content["slot"] == "text"
                    and "package" not in catalog().scorer(sid).content["implementation"]]
        scorers = [(m, native(sid)) for m, sid in texts_of]
        for lane in lanes:
            vals = [neutral(by_page[p]["full"], by_page[p]["body"], by_page[p]["output"], lane, *furniture,
                            scorers=scorers) if p in by_page else None for p in ids]
            for m, sid in texts_of:
                for rate, r in catalog().scorer(sid).content["rates"].items():
                    name = f"{stem(m, sid, rate)}_neutral_{lane}"
                    den = 1 if r["denominator"] == 1 else tuple(r["denominator"])

                    def summed(v, fields):
                        return 1.0 if fields == 1 else float(sum(v["values"][m].get(f) or 0 for f in fields))

                    cols[name + NUM] = [summed(v, r["numerator"]) if v else 0.0 for v in vals]
                    cols[name + DEN] = [summed(v, den) if v else 0.0 for v in vals]
                    measures.append(Measure(name, sid, tuple(r["numerator"]), den, r.get("better", "lower"),
                                            "neutral", lane, m, rate, catalog().scorer(sid).sha256))
            fw = f"furniture_written_{lane}"
            cols[fw + NUM] = [float(v["written"]) if v else 0.0 for v in vals]
            cols[fw + DEN] = [float(v["furniture"]) if v else 0.0 for v in vals]
            measures.append(Measure(fw, None, ("written",), ("furniture",), "higher", "furniture", lane))
    scored_by = sorted({r.get("linecaster") for r in rows if r.get("linecaster")})
    inputs = {"system": system, "folder": str(folder),
              "files": {f.relative_to(folder).as_posix(): sha256_file(f) for f in files if f.exists()},
              "benchmark": ev.get("benchmark"), "scored_by": scored_by,
              "measures": {m["name"]: {"id": m["id"], "sha256": m.get("sha256")} for m in named},
              "run": (ev.get("run") or {}).get("uri"), "pages": len(ids),
              "furniture": {"lines": int(furniture[0]), "share": str(_share(furniture[1]))}}
    return {"columns": cols, "measures": measures, "inputs": inputs}


def write_measures(parts: list[dict], path: str | Path) -> Path:
    """The page measures of several scored folders (``page_measures``) as one table, ``linecaster.page-measures/2``:
    a row per system and page; a rate a folder lacks is empty (null) on its rows. Folders whose rates of one name
    were computed by different scorers (or one scorer with different hashes) are refused: one column holds one
    measure."""
    import pyarrow as pa
    import pyarrow.parquet as pq

    from linecaster import __version__

    names: dict[str, Measure] = {}
    for p in parts:
        for m in p["measures"]:
            had = names.setdefault(m.name, m)
            if (had.scorer, had.sha256, had.rate) != (m.scorer, m.sha256, m.rate):
                raise ValueError(f"{m.name}: computed by {had.scorer} ({had.sha256}) in one folder and by {m.scorer} "
                                 f"({m.sha256}) in another; one column holds one measure")
    cols: dict[str, list] = {"system": [], "page_id": [], "item_id": []}
    for name in names:
        cols[name + NUM], cols[name + DEN] = [], []
    for p in parts:
        n = len(p["columns"]["page_id"])
        for k in cols:
            cols[k] += p["columns"].get(k, [None] * n)
    meta = {"schema": MEASURES_SCHEMA, "linecaster": __version__,
            "measures": [{"name": m.name, "measure": m.measure, "scorer": m.scorer, "rate": m.rate,
                          "sha256": m.sha256, "numerator": list(m.numerator),
                          "denominator": m.denominator if m.denominator == 1 else list(m.denominator),
                          "better": m.better, "text": m.text, "lane": m.lane} for m in names.values()],
            "furniture": {**(parts[0]["inputs"].get("furniture") if parts else None
                             or {"lines": FURNITURE_LINES, "share": str(_share(FURNITURE_SHARE))}),
                          "lanes": {m.lane: _lane_sha256(m.lane) for m in names.values() if m.text == "neutral"}},
            "inputs": [p["inputs"] for p in parts]}
    types = {"system": pa.string(), "page_id": pa.string(), "item_id": pa.string()}
    table = pa.table({k: pa.array(v, types.get(k, pa.float64())) for k, v in cols.items()})
    table = table.replace_schema_metadata({b"linecaster.page-measures": json.dumps(meta, ensure_ascii=False)})
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(table, path, compression="zstd")
    return path


def _lane_sha256(lane: str) -> str:
    """The comparison strategy's hash of ``lane`` in this linecaster: the furniture-neutral comparison is computed
    here, not by the scoring, so its lane is this release's."""
    from linecaster.evaluation.lanes import resolve

    return resolve(lane).sha256


def read_measures(path: str | Path) -> tuple[list[dict], dict]:
    """A page measures table's rows and its metadata, as ``page-measures/2``: a table of ``/1`` (linecaster 0.18)
    with each rate's scorer by this release's id and its measure (``linecaster.evaluation.benchmark.SCORERS_0_18``),
    the furniture written a summary (no scorer); an unknown format is a ``ValueError``."""
    import pyarrow.parquet as pq

    table = pq.read_table(path)
    meta = (table.schema.metadata or {}).get(b"linecaster.page-measures")
    if meta is None:
        raise ValueError(f"{path}: not a page measures table (no linecaster.page-measures metadata)")
    meta = json.loads(meta)
    if meta.get("schema") == "linecaster.page-measures/1":
        meta = upgrade_measures_1(meta)
    if meta.get("schema") != MEASURES_SCHEMA:
        raise ValueError(f"{path}: unknown page measures format {meta.get('schema')!r}; this linecaster reads "
                         f"page-measures/1 and /2")
    return table.to_pylist(), meta


def upgrade_measures_1(meta: dict) -> dict:
    """A ``page-measures/1`` table's metadata as ``/2``: each rate's scorer (0.18's id) by this release's, with its
    measure (``SCORERS_0_18``) and the hash the folder's inputs recorded; ``furniture-written`` a summary."""
    from linecaster.evaluation.benchmark import SCORERS_0_18

    hashes: dict[str, str | None] = {}
    for inp in meta.get("inputs") or ():
        hashes.update(inp.get("scorers") or {})
    out = []
    for m in meta.get("measures") or ():
        old = m.get("scorer")
        if old == "furniture-written":
            out.append({**m, "scorer": None, "measure": None, "rate": None, "sha256": None})
            continue
        if old not in SCORERS_0_18:
            raise ValueError(f"page-measures/1: {m.get('name')} names {old!r}, no scorer of linecaster 0.18")
        new, measure = SCORERS_0_18[old]
        out.append({**m, "scorer": new, "measure": measure, "rate": None, "sha256": hashes.get(old)})
    return {**meta, "schema": MEASURES_SCHEMA, "measures": out, "upgraded_from": "linecaster.page-measures/1"}


# --- conditions, variants and weightings --------------------------------------------------------------------------

_OPS = {"==": operator.eq, "!=": operator.ne, ">=": operator.ge, "<=": operator.le, ">": operator.gt, "<": operator.lt}


@dataclass(frozen=True)
class Condition:
    """A condition on one column of a page: ``column`` (true), ``!column`` (false or missing), or ``column OP value``
    with ``==``, ``!=`` (text, compared without outer whitespace, or number) and ``>=``, ``<=``, ``>``, ``<``
    (numbers). A missing value meets only ``!column`` and ``!=``."""

    column: str
    op: str | None = None
    value: Any = None
    negate: bool = False

    @classmethod
    def parse(cls, text: str) -> "Condition":
        text = text.strip()
        m = re.fullmatch(r"([^=!<>]+?)\s*(==|!=|>=|<=|>|<)\s*(.*)", text)
        if m:
            col, op, raw = m.group(1).strip(), m.group(2), m.group(3)
            try:
                value: Any = float(raw)
            except ValueError:
                if op not in ("==", "!="):
                    raise ValueError(f"condition {text!r}: {op} compares numbers, not {raw!r}") from None
                value = raw
            return cls(col, op, value)
        if text.startswith("!"):
            return cls(text[1:].strip(), negate=True)
        if not text:
            raise ValueError("an empty condition")
        return cls(text)

    def holds(self, page: Mapping[str, Any]) -> bool:
        if self.column not in page:
            raise ValueError(f"condition on {self.column!r}: the pages have no such column "
                             f"(they have {', '.join(sorted(page)) or 'none'})")
        v = page[self.column]
        if self.op is None:
            return (not v) if self.negate else bool(v)
        if v is None:
            return self.op == "!="
        if isinstance(self.value, float) and not isinstance(v, bool):
            try:
                v = float(v)
            except (TypeError, ValueError):
                return self.op == "!="
        elif isinstance(self.value, str):              # text compared without its outer whitespace
            v = str(v).strip()
        return bool(_OPS[self.op](v, self.value))

    def __str__(self) -> str:
        if self.op is None:
            return ("!" if self.negate else "") + self.column
        value = int(self.value) if isinstance(self.value, float) and self.value.is_integer() else self.value
        return f"{self.column} {self.op} {value}"


@dataclass(frozen=True)
class Variant:
    """A named domain: the pages where every condition holds (no conditions: every page)."""

    name: str
    conditions: tuple[Condition, ...] = ()

    @classmethod
    def parse(cls, text: str) -> "Variant":
        """``NAME: COND[; COND...]``, or ``COND`` alone (named after itself)."""
        name, sep, rest = text.partition(":")
        if not sep:
            name, rest = text.strip(), text
        return cls(name.strip(), tuple(Condition.parse(c) for c in rest.split(";") if c.strip()))

    def holds(self, page: Mapping[str, Any]) -> bool:
        return all(c.holds(page) for c in self.conditions)

    def describe(self) -> str:
        return " and ".join(str(c) for c in self.conditions) or "every page"


ALL_PAGES = Variant("all pages")


def split(rows: list[dict], column: str, values: Iterable[Any] | None = None) -> list[Variant]:
    """One variant per value of ``column`` among ``rows`` (or ``values``), named ``column: value``."""
    vals = values if values is not None else sorted({r.get(column) for r in rows if r.get(column) is not None},
                                                    key=str)
    return [Variant(f"{column}: {v}", (Condition(column, "==", v if isinstance(v, str) else float(v)),))
            for v in vals]


@dataclass(frozen=True)
class Weighting:
    """A named weighting: ``none`` (pooled as drawn), ``design`` (the record's own design weights), ``strata`` (each
    stratum by itself, summed: ``linecaster.evaluation.estimates.Estimator``), ``clusters`` (the mean over clusters
    of each cluster's rate: ``ClusterMean``), ``cells`` (the weighting cells of another draw record, ``record``,
    with each cell's pages in its frame, ``sizes`` ``frame``, or in its set, ``sampled``: ``reweight``) or ``post``
    (post-stratified by cluster to known page counts, a table ``record`` with columns ``cell`` and ``pages``:
    ``poststratify``)."""

    name: str
    kind: str = "design"
    record: str | None = None
    sizes: str = "frame"

    @classmethod
    def parse(cls, text: str) -> "Weighting":
        """``NAME=none``, ``NAME=design``, ``NAME=strata``, ``NAME=clusters``, ``NAME=cells:RECORD``,
        ``NAME=cells-sampled:RECORD``, ``NAME=post:TABLE`` or ``NAME=post-expected:TABLE``."""
        name, sep, spec = text.partition("=")
        if not sep:
            name, spec = text, text
        kind, _, record = spec.partition(":")
        if kind in ("none", "design", "strata", "clusters") and not record:
            return cls(name.strip(), kind)
        if kind in ("cells", "cells-sampled") and record:
            return cls(name.strip(), "cells", record, "sampled" if kind == "cells-sampled" else "frame")
        if kind in ("post", "post-expected") and record:
            return cls(name.strip(), "post", record, "expected" if kind == "post-expected" else "frame")
        raise ValueError(f"weighting {text!r}: NAME=none, NAME=design, NAME=strata, NAME=clusters, NAME=cells:RECORD, "
                         "NAME=cells-sampled:RECORD, NAME=post:TABLE or NAME=post-expected:TABLE")

    def describe(self) -> str:
        if self.kind == "none":
            return "the pages pooled as drawn, without weights"
        if self.kind == "design":
            return "the draw record's design weights"
        if self.kind == "strata":
            return ("each stratum by itself, summed: a census stratum's pages once each, a sampled stratum by its "
                    "weighting cells")
        if self.kind == "clusters":
            return "the mean over clusters of each cluster's rate, every cluster once (title-balanced)"
        if self.kind == "post":
            return (f"post-stratified by cluster to the page counts of {self.record} (clusters with fewer than "
                    + (f"{POST_EXPECTED} expected" if self.sizes == "expected" else f"{POST_MIN}")
                    + " sampled pages pooled in one cell)")
        return (f"post-stratified to the weighting cells of {self.record}, each cell by its pages "
                + ("in that draw's set" if self.sizes == "sampled" else "in that draw's frame"))


def reweight(rows: list[dict], manifest: dict, other_rows: list[dict], other_manifest: dict, set_name: str,
             sizes: str = "frame") -> tuple[list[dict], dict]:
    """The record ``rows``, ``manifest`` with set ``set_name``'s pages put in the weighting cells of the same set of
    another draw (``other_rows``, ``other_manifest``) of the same population: a page whose cluster is a cell there
    (a cluster held at its limit) goes to that cell, every other page to the remaining cell (``rest``, else
    ``all``); each cell's size is its pages in that draw's frame (``sizes="frame"``: the estimate speaks for the
    population again) or in its set (``"sampled"``: for the make-up of that draw's set). The pages' own set keeps
    its pages; their weights are then taken over them per cell (post-stratification)."""
    from linecaster.data.sampling import ALL, REST

    if sizes not in ("frame", "sampled"):
        raise ValueError(f"sizes is frame or sampled, not {sizes!r}")
    spec = next((s for s in other_manifest["sets"] if s["name"] == set_name), None)
    if spec is None:
        raise ValueError(f"set {set_name!r} is not in the other draw (its sets: "
                         f"{', '.join(s['name'] for s in other_manifest['sets'])})")
    if other_manifest["population"].get("table", {}).get("sha256") != manifest["population"].get("table", {}).get(
            "sha256") and other_manifest["population"]["sha256"] != manifest["population"]["sha256"]:
        raise ValueError("the other draw is of another population table")
    cells = {c["cell"]: c for c in spec["cells"]}
    remaining = REST if REST in cells else ALL if ALL in cells else None
    size = {c: (v["frame"] if sizes == "frame" else v["sampled"]) for c, v in cells.items()}
    out = []
    for r in rows:
        if r["set"] != set_name:
            out.append(r)
            continue
        cell = r["cluster"] if r["cluster"] in cells and r["cluster"] not in (REST, ALL) else remaining
        if cell is None:
            raise ValueError(f"cluster {r['cluster']!r} has no cell in the other draw's set {set_name}")
        out.append({**r, "cell": cell, "cell_frame": size[cell], "cell_sampled": -1})
    m = json.loads(json.dumps(manifest))
    return out, m


#: a cluster with fewer sampled pages than this is pooled with the others like it in one cell (``poststratify``,
#: by sampled pages)
POST_MIN = 5
#: a cluster with fewer expected sampled pages than this (n times its share of the known pages) is pooled
#: (``poststratify``, by expected pages: the default, fixed by the counts before any page is read)
POST_EXPECTED = 10
#: the cell of the pooled clusters
OTHER = "other clusters"


def poststratify(rows: list[dict], set_name: str, counts: Mapping[str, int], min_pages: int = POST_MIN,
                 min_expected: float | None = None) -> list[dict]:
    """The record ``rows`` with set ``set_name``'s pages post-stratified by cluster to known page counts (``counts``:
    cluster -> its pages in the population): each cluster with at least ``min_pages`` pages in the set (or, with
    ``min_expected``, at least that many expected: the set's size times the cluster's share of ``counts``, and at
    least one sampled) is a cell of its known size; every other cluster of ``counts`` (fewer pages sampled, or none) goes to one cell, ``OTHER``,
    whose size is their pages together. Weights are then taken over each cell's measured pages. A sampled page whose
    cluster ``counts`` lacks is a ``ValueError``."""
    inset = [r for r in rows if r["set"] == set_name]
    n = Counter(r["cluster"] for r in inset)
    missing = sorted(set(n) - set(counts))
    if missing:
        raise ValueError(f"post-stratification: no page count for cluster {missing[0]!r} ({len(missing)} such)")
    if min_expected is None:
        own = {c for c, k in n.items() if k >= min_pages}
    else:
        total, size = sum(counts.values()), len(inset)
        own = {c for c, k in n.items() if k >= 1 and size * counts[c] / total >= min_expected}
    other = sum(v for c, v in counts.items() if c not in own)
    out = []
    for r in rows:
        if r["set"] != set_name:
            out.append(r)
            continue
        cell = r["cluster"] if r["cluster"] in own else OTHER
        out.append({**r, "cell": cell, "cell_frame": counts[cell] if cell in own else other, "cell_sampled": -1})
    return out


def page_list_record(pages: list[dict], frame: int | None = None, name: str = "page list",
                     sha256: str | None = None, page: str = "page_id", census: bool = False
                     ) -> tuple[list[dict], dict]:
    """A draw record for a list of pages read as a simple random sample (``pages``: dicts with ``page``, and
    ``cluster`` or ``item_id``; other columns are kept for variants): one set ``sample`` and one weighting cell, every
    page of weight ``frame`` / n (``frame``: the pages the list was drawn from; unknown when not given, which changes
    no rate). Its design weights are the plain pooled rate, and its resamples draw from the list. ``census``: the list
    is every page of its frame, so nothing is resampled (no sampling error)."""
    from linecaster.data.sampling import ALL

    n = len(pages)
    if not n:
        raise ValueError("an empty page list")
    if len({p[page] for p in pages}) != n:
        raise ValueError("a page is listed twice")
    if census and frame not in (None, n):
        raise ValueError(f"a census of {n:,} pages is its own frame, not {frame:,}")
    if frame is not None and frame < n:
        raise ValueError(f"a frame of {frame:,} pages cannot hold {n:,}")
    known = frame is not None or census
    frame = n if census or frame is None else frame
    sampled = n if known else -1                    # an unknown frame is never taken for a census
    rows = [{**p, "cluster": p.get("cluster") or p.get("item_id") or p[page], "set": "sample", "stratum": ALL,
             "cell": ALL, "cell_frame": frame, "cell_sampled": sampled, "weight": frame / n, "probability": n / frame,
             "position": i + 1} for i, p in enumerate(pages)]
    clusters = len({r["cluster"] for r in rows})
    manifest = {"schema": "linecaster.draw/1", "design": {"id": name, "sha256": sha256},
                "seed": None, "total": n,
                "population": {"pages": frame if known else None, "clusters": None, "sha256": sha256,
                               "excluded": []},
                "strata": [{"name": ALL, "pages": frame, "clusters": clusters, "sampled": n}],
                "sets": [{"name": "sample", "from": "all", "size": n, "drawn": n, "frame": frame, "short": 0,
                          "census": census, "limit": None, "clusters": clusters, "clusters_at_limit": 0,
                          "cells": [{"cell": ALL, "frame": frame, "sampled": n}]}]}
    return rows, manifest


# --- the report ---------------------------------------------------------------------------------------------------

@dataclass
class Plan:
    """What a report computes: the measures, targets, weightings, variants, which pairs, and the rules."""

    measures: list[str]
    targets: list[str] = field(default_factory=list)
    weightings: list[Weighting] = field(default_factory=lambda: [Weighting("as drawn", "none"),
                                                                Weighting("design", "design")])
    variants: list[Variant] = field(default_factory=list)
    pair_measures: list[str] = field(default_factory=list)
    pair_targets: list[str] = field(default_factory=list)
    pair_weightings: list[str] = field(default_factory=list)
    pair_variants: list[str] = field(default_factory=list)
    pair_systems: list[str] | None = None
    reference: str | None = None
    noise: float | None = None
    seed: int = DEFAULT_SEED
    resamples: int = 2000
    level: float = 0.95
    min_pages: int = 30
    min_clusters: int = 5
    resample: str = "clusters"
    #: the pairs' p-values: ``bootstrap`` (the share of resampled differences past 0) or ``normal`` (the difference
    #: over its bootstrap standard error, two-sided)
    p_value: str = "bootstrap"
    #: the sampling fraction n / N of a simple random sample whose finite-population correction is applied: every
    #: resampled value's distance from the estimate shrunk by sqrt(1 - fpc) (0: none)
    fpc: float = 0.0


def _p_value(d: np.ndarray) -> float:
    d = d[np.isfinite(d)]
    if not len(d):
        return 1.0
    b = len(d)
    return float(min(1.0, 2 * min((np.sum(d <= 0) + 1) / (b + 1), (np.sum(d >= 0) + 1) / (b + 1))))


def _p_normal(d: float, se: float, margin: float = 0.0) -> float:
    """Two-sided normal p-value that a difference ``d`` with standard error ``se`` lies beyond ``[-margin, margin]``:
    ``min(1, 2 Φ(-(|d| - margin) / se))``; 1 where ``|d| <= margin``."""
    if se is None or not se > 0 or abs(d) <= margin:
        return 1.0 if abs(d) <= margin or se is None or not se == se else 0.0
    return float(min(1.0, math.erfc((abs(d) - margin) / se / math.sqrt(2))))


def _shrink(value: float | None, boot: np.ndarray, fpc: float) -> np.ndarray:
    """The resampled values with the finite-population correction: their distance from ``value`` times
    sqrt(1 - fpc)."""
    if not fpc or value is None or not len(boot):
        return boot
    return value + math.sqrt(1.0 - fpc) * (np.asarray(boot, dtype=float) - value)


def holm(p: list[float]) -> list[float]:
    """Holm's step-down adjustment of ``p`` (the family's p-values), in their order."""
    order = sorted(range(len(p)), key=lambda i: p[i])
    adj = [0.0] * len(p)
    run = 0.0
    for k, i in enumerate(order):
        run = max(run, (len(p) - k) * p[i])
        adj[i] = min(1.0, run)
    return adj


def report(measure_rows: list[dict], record: tuple[list[dict], dict], plan: Plan,
           records: Mapping[str, tuple[list[dict], dict]] | None = None,
           pages: Mapping[str, Mapping[str, Any]] | None = None,
           flags: Mapping[tuple[str, str], Mapping[str, Any]] | None = None,
           exclude: Iterable[str] = (), page: str = "page_id") -> dict[str, list[dict]]:
    """The rates and paired differences of ``plan`` (module docstring) from page measures (``read_measures``' rows)
    and a draw ``record`` (``read_draw``). ``records``: the other draws a ``cells`` weighting names (by its
    ``record``); ``pages``: more columns per page id for variants; ``flags``: columns per (system, page id), the
    system's own (checks of its output); ``exclude``: page ids without a value in every rate. Returns ``rates``
    and ``pairs`` (lists of dicts)."""
    rows, manifest = record
    exclude = set(exclude)
    systems = sorted({r["system"] for r in measure_rows})
    values: dict[tuple[str, str], dict[str, tuple[float, float]]] = {}
    for r in measure_rows:
        if r[page] in exclude:
            continue
        for m in plan.measures:
            base_m, per_page = (m[:-len(PAGE_MEAN)], True) if m.endswith(PAGE_MEAN) else (m, False)
            n, d = r.get(base_m + NUM), r.get(base_m + DEN)
            if n is None or d is None or per_page and not d:
                continue
            values.setdefault((r["system"], m), {})[r[page]] = (float(n) / float(d), 1.0) if per_page else (
                float(n), float(d))
    base = {r[page]: {**r, **(pages or {}).get(r[page], {})} for r in rows}
    targets = plan.targets or [t for t, w in standard_targets(manifest) if w == "design"]
    variants = [ALL_PAGES, *plan.variants]
    estimators: dict[tuple[str, str], Estimator] = {}
    descriptions: dict[tuple[str, str], str] = {}
    for w in plan.weightings:
        for t in targets:
            if w.kind == "cells":
                other = (records or {}).get(w.record)
                if other is None:
                    raise ValueError(f"weighting {w.name}: the record {w.record} was not given")
                via = Estimator(rows, manifest, t, "design", None, plan.seed, 0, page, plan.resample).via
                rws, man = reweight(rows, manifest, *other, via, w.sizes)
                est = Estimator(rws, man, t, "design", via, plan.seed, plan.resamples, page, plan.resample)
                descriptions[(w.name, t)] = (f"{est.speaks_for}; {w.describe()}" if w.sizes == "frame"
                                             else f"the pages of set {via} weighted to {w.describe()}")
            elif w.kind == "post":
                counts = (records or {}).get(w.record)
                if counts is None:
                    raise ValueError(f"weighting {w.name}: the page counts {w.record} were not given")
                via = Estimator(rows, manifest, t, "design", None, plan.seed, 0, page, plan.resample).via
                rws = poststratify(rows, via, counts, min_expected=POST_EXPECTED if w.sizes == "expected" else None)
                est = Estimator(rws, manifest, t, "design", via, plan.seed, plan.resamples, page, plan.resample)
                descriptions[(w.name, t)] = f"{est.speaks_for}; {w.describe()}"
            elif w.kind == "clusters":
                est = ClusterMean(rows, manifest, t, plan.seed, plan.resamples, page)
                descriptions[(w.name, t)] = est.speaks_for
            else:
                est = Estimator(rows, manifest, t, w.kind, None, plan.seed, plan.resamples, page, plan.resample)
                descriptions[(w.name, t)] = est.speaks_for
            estimators[(w.name, t)] = est

    def domain_of(variant: Variant, systems_: tuple[str, ...]) -> Callable[[str], bool] | None:
        if not variant.conditions:
            return None
        cache: dict[str, bool] = {}

        def inside(pid: str) -> bool:
            if pid not in cache:
                p = base.get(pid, {})
                cache[pid] = all(variant.holds({**p, **(flags or {}).get((s, pid), {})}) for s in systems_)
            return cache[pid]
        return inside

    members: dict[int, dict[str, str]] = {}

    def counted(sys_values: dict, est, dom) -> tuple[int, int]:
        """Pages with a denominator in the target and domain, and their clusters."""
        inside = members.setdefault(id(est), est.members())
        got = [pid for pid in inside if pid in sys_values and sys_values[pid][1] > 0 and (dom is None or dom(pid))]
        return len(got), len({inside[p] for p in got})

    rates: list[dict] = []
    stats: dict[tuple, tuple[float | None, np.ndarray]] = {}
    for (wname, t), est in estimators.items():
        for v in variants:
            for m in plan.measures:
                for s in systems:
                    sv = values.get((s, m), {})
                    if not sv:
                        continue
                    dom = domain_of(v, (s,))
                    value, boot, counts = est.resampled(sv, dom)
                    boot = _shrink(value, boot, plan.fpc)
                    npages, nclusters = counted(sv, est, dom)
                    few = npages < plan.min_pages or nclusters < plan.min_clusters or value is None
                    lo, hi = (None, None) if few else interval(boot, plan.level)
                    stats[(s, m, wname, t, v.name)] = (None if few else value, boot)
                    rates.append({"system": s, "measure": m, "target": t, "weighting": wname, "variant": v.name,
                                  "value": None if few else value, "lo": lo, "hi": hi, "pages": npages,
                                  "clusters": nclusters, "missing": counts["missing"], "too_few": few,
                                  "speaks_for": descriptions[(wname, t)], "domain": v.describe()})
    pairs = _pairs(plan, systems, values, estimators, variants, stats, domain_of, counted)
    return {"rates": rates, "pairs": pairs, "groups": groups(rates, pairs)}


def groups(rates: list[dict], pairs: list[dict]) -> list[dict]:
    """The systems no pair separates, for each measure, target, weighting and variant with pairs (family
    ``among``): every largest set of systems of which no two are separated after Holm (a pair without a value
    separates nothing) is a group, lettered a, b, … by its best member's rate, lowest first. A row per system: its
    rate and its groups' letters (``groups``, a system can be in several). The groups are what the results say,
    not the order of the rates within them."""
    by: dict[tuple, list[dict]] = {}
    for r in pairs:
        if r["family"] == "among":
            by.setdefault((r["measure"], r["target"], r["weighting"], r["variant"]), []).append(r)
    value = {(r["system"], r["measure"], r["target"], r["weighting"], r["variant"]): r["value"] for r in rates}
    out: list[dict] = []
    for key, rs in by.items():
        members = sorted({r["system_a"] for r in rs} | {r["system_b"] for r in rs},
                         key=lambda s: (value.get((s, *key)) is None, value.get((s, *key)) or 0.0, s))
        members = [s for s in members if value.get((s, *key)) is not None]
        if not members:
            continue
        apart = {frozenset((r["system_a"], r["system_b"])) for r in rs if r["separates_holm"]}
        near = {s: {t for t in members if t != s and frozenset((s, t)) not in apart} for s in members}
        cliques: list[set[str]] = []

        def grow(r: set[str], p: set[str], x: set[str]) -> None:     # Bron-Kerbosch with a pivot
            if not p and not x:
                cliques.append(r)
                return
            pivot = max(p | x, key=lambda u: len(near[u] & p))
            for u in sorted(p - near[pivot]):
                grow(r | {u}, p & near[u], x & near[u])
                p = p - {u}
                x = x | {u}

        grow(set(), set(members), set())
        rank = {s: i for i, s in enumerate(members)}
        cliques.sort(key=lambda c: (min(rank[s] for s in c), -len(c)))
        letters = {s: "" for s in members}
        for i, c in enumerate(cliques):
            for s in c:
                letters[s] += _letter(i)
        out += [{"system": s, "measure": key[0], "target": key[1], "weighting": key[2], "variant": key[3],
                 "value": value[(s, *key)], "groups": letters[s], "best_group": "a" in letters[s]
                 if len(cliques) <= 26 else letters[s].startswith("a")} for s in members]
    return out


def _letter(i: int) -> str:
    return chr(ord("a") + i) if i < 26 else f"[{i + 1}]"


def _pairs(plan, systems, values, estimators, variants, stats, domain_of, counted) -> list[dict]:
    out: list[dict] = []
    chosen = [s for s in (plan.pair_systems or systems) if s in systems and s != plan.reference]
    families = [("among", list(itertools.combinations(chosen, 2)))]
    if plan.reference in systems:
        families.append((f"against {plan.reference}", [(s, plan.reference) for s in chosen]))
    wanted_v = [v for v in variants if not plan.pair_variants or v.name in plan.pair_variants]
    for m in plan.pair_measures:
        for (wname, t), est in estimators.items():
            if plan.pair_weightings and wname not in plan.pair_weightings:
                continue
            if plan.pair_targets and t not in plan.pair_targets:
                continue
            for v in wanted_v:
                for family, members in families:
                    rows_ = []
                    for a, b in members:
                        va, vb = values.get((a, m), {}), values.get((b, m), {})
                        if not va or not vb:
                            continue
                        dom = domain_of(v, (a, b))
                        if dom is None:
                            ra, ba = stats[(a, m, wname, t, v.name)]
                            rb, bb = stats[(b, m, wname, t, v.name)]
                        else:
                            ra, ba, _ = est.resampled(va, dom)
                            rb, bb, _ = est.resampled(vb, dom)
                            ba, bb = _shrink(ra, ba, plan.fpc), _shrink(rb, bb, plan.fpc)
                        na, ca = counted(va, est, dom)
                        nb, cb = counted(vb, est, dom)
                        few = (min(na, nb) < plan.min_pages or min(ca, cb) < plan.min_clusters
                               or ra is None or rb is None)
                        d = ba - bb
                        lo, hi = (None, None) if few else interval(d, plan.level)
                        fin = d[np.isfinite(d)] if len(d) else d
                        se = float(np.std(fin, ddof=1)) if len(fin) > 1 else None
                        diff = None if few else ra - rb
                        p = None if few else (_p_normal(diff, se) if plan.p_value == "normal" else _p_value(d))
                        rows_.append({"system_a": a, "system_b": b, "measure": m, "target": t, "weighting": wname,
                                      "variant": v.name, "family": family, "rate_a": ra, "rate_b": rb,
                                      "difference": diff, "lo": lo, "hi": hi, "se": None if few else se,
                                      "p": p, "p_beyond_noise": (None if few or plan.noise is None
                                                                 else _p_normal(diff, se, plan.noise)),
                                      "pages": min(na, nb), "clusters": min(ca, cb), "too_few": few})
                    ok = [r for r in rows_ if r["p"] is not None]
                    for r, adj in zip(ok, holm([r["p"] for r in ok])):
                        r["p_holm"] = adj
                    if plan.noise is not None:
                        for r, adj in zip(ok, holm([r["p_beyond_noise"] for r in ok])):
                            r["p_beyond_noise_holm"] = adj
                    for r in rows_:
                        r.setdefault("p_holm", None)
                        r.setdefault("p_beyond_noise_holm", None)
                        r["beyond_noise_holm"] = (None if r["p_beyond_noise_holm"] is None
                                                  else bool(r["p_beyond_noise_holm"] < 1 - plan.level))
                        r["separates"] = None if r["lo"] is None else bool(r["lo"] > 0 or r["hi"] < 0)
                        r["separates_holm"] = None if r["p_holm"] is None else bool(r["p_holm"] < 1 - plan.level)
                        r["beyond_noise"] = (None if r["lo"] is None or plan.noise is None
                                             else bool(r["lo"] > plan.noise or r["hi"] < -plan.noise))
                    out += rows_
    return out


# --- writing ------------------------------------------------------------------------------------------------------

def _cell(r: dict | None) -> str:
    if r is None:
        return ""
    if r["value"] is None:
        return f"too few ({r['pages']:,})"
    if r["lo"] is None:                            # no resamples
        return f"{r['value']:.4f} ({r['pages']:,})"
    return f"{r['value']:.4f} [{r['lo']:.4f}, {r['hi']:.4f}] ({r['pages']:,})"


def markdown(result: dict[str, list[dict]], manifest: dict[str, Any], plan: Plan) -> str:
    """The report as Markdown: what it reads, then per measure a table of systems by target and weighting, one per
    variant, and the paired differences."""
    rates, pairs = result["rates"], result["pairs"]
    out = ["# Report", "", f"Written by linecaster {manifest['linecaster']} (`{REPORT_SCHEMA}`); every input with its "
           "hash in `report.yaml`.", "",
           f"- Draw: design `{manifest['draw']['design']}`, population `{manifest['draw']['population']}`, record "
           f"`{manifest['draw']['record']}`.",
           f"- Rates: ratio of weighted sums over the pages; {plan.level:.0%} percentile bootstrap intervals, "
           f"{plan.resamples:,} resamples of the {plan.resample} within each weighting cell, seed {plan.seed}, the same "
           f"for every system. Too few: under {plan.min_pages} pages or {plan.min_clusters} clusters measured.",
           "- Each cell: value [interval] (pages measured).", ""]
    if manifest.get("ground_truth"):
        out.insert(4, f"- Ground truth: `{manifest['ground_truth']}`.")
    for w in plan.weightings:
        out.append(f"- Weighting **{w.name}**: {w.describe()}.")
    out.append("")
    index = {(r["system"], r["measure"], r["target"], r["weighting"], r["variant"]): r for r in rates}
    systems = sorted({r["system"] for r in rates})
    targets = list(dict.fromkeys(r["target"] for r in rates))
    weights = [w.name for w in plan.weightings]
    variants = list(dict.fromkeys(r["variant"] for r in rates))
    for m in plan.measures:
        if not any(r["measure"] == m for r in rates):
            continue
        out += [f"## `{m}`", ""]
        for v in variants:
            cols = [(t, w) for t in targets for w in weights if (systems[0], m, t, w, v) in index
                    or any((s, m, t, w, v) in index for s in systems)]
            if not cols:
                continue
            dom = next(r["domain"] for r in rates if r["variant"] == v)
            out += [f"### {v} ({dom})", "", "| system | " + " | ".join(f"{t}, {w}" for t, w in cols) + " |",
                    "|---|" + "---:|" * len(cols)]
            first = (targets[0], weights[0])
            order = sorted(systems, key=lambda s: (index.get((s, m, *first, v)) or {}).get("value") or float("inf"))
            for s in order:
                out.append(f"| {s} | " + " | ".join(_cell(index.get((s, m, t, w, v))) for t, w in cols) + " |")
            out.append("")
        speaks = {(r["target"], r["weighting"]): r["speaks_for"] for r in rates if r["measure"] == m}
        out += ["What each column speaks for:", ""]
        out += [f"- {t}, {w}: {s}." for (t, w), s in speaks.items()]
        out.append("")
    if result.get("groups"):
        out += ["## Groups", "",
                "Systems no pair separates (Holm, among the systems): each letter a largest such group, a the one "
                "with the lowest rate. A system can be in several groups; within a group the order says nothing.", ""]
        by: dict[tuple, list[dict]] = {}
        for r in result["groups"]:
            by.setdefault((r["measure"], r["target"], r["weighting"], r["variant"]), []).append(r)
        for (m, t, w, v), rs in by.items():
            out += [f"### `{m}`, {t}, {w}, {v}", "", "| system | rate | groups |", "|---|---:|---|"]
            out += [f"| {r['system']} | {r['value']:.4f} | {r['groups']} |" for r in rs]
            out.append("")
    if pairs:
        out += ["## Paired differences", "",
                "Two systems' rates on the same pages in the same resamples: the difference (a − b), its interval, "
                f"the {'normal (difference over its bootstrap standard error)' if plan.p_value == 'normal' else 'bootstrap'}"
                " p-value and Holm's adjustment within the family. **separates**: the interval leaves "
                "out 0" + (f"; **beyond noise**: it leaves out [−{plan.noise}, {plan.noise}]; **(Holm)**: the normal "
                           "test that the difference lies beyond that margin, Holm-adjusted in the family"
                           if plan.noise else "")
                + (f". Intervals with the finite-population correction (sampling fraction {plan.fpc:.4f})"
                   if plan.fpc else "") + ".", ""]
        groups: dict[tuple, list[dict]] = {}
        for r in pairs:
            groups.setdefault((r["measure"], r["target"], r["weighting"], r["variant"], r["family"]), []).append(r)
        for (m, t, w, v, fam), rs in groups.items():
            ok = [r for r in rs if r["difference"] is not None]
            sep = sum(1 for r in ok if r["separates"])
            sep_h = sum(1 for r in ok if r["separates_holm"])
            noise = sum(1 for r in ok if r["beyond_noise"])
            noise_h = sum(1 for r in ok if r.get("beyond_noise_holm"))
            out += [f"### `{m}`, {t}, {w}, {v}: {fam}", "",
                    f"{len(rs)} pairs, {len(ok)} with values; {sep} separate, {sep_h} after Holm"
                    + (f", {noise} beyond the noise, {noise_h} beyond it after Holm" if plan.noise else "") + ".",
                    "", "| a | b | rate a | rate b | difference [interval] | p | p (Holm) |"
                    + (" beyond noise | beyond noise (Holm) |" if plan.noise else ""),
                    "|---|---|---:|---:|---:|---:|---:|" + ("---|---|" if plan.noise else "")]
            for r in sorted(ok, key=lambda r: (r["p"], r["system_a"], r["system_b"])):
                mark = "**" if r["separates"] else ""
                ends = "" if r["lo"] is None else f" [{r['lo']:+.4f}, {r['hi']:+.4f}]"
                out.append(f"| {r['system_a']} | {r['system_b']} | {r['rate_a']:.4f} | {r['rate_b']:.4f} | "
                           f"{mark}{r['difference']:+.4f}{ends}{mark} | {r['p']:.4f} | "
                           f"{r['p_holm']:.4f} |" + (f" {'yes' if r['beyond_noise'] else 'no'} | "
                                                     f"{'yes' if r['beyond_noise_holm'] else 'no'} |"
                                                     if plan.noise else ""))
            out.append("")
    return "\n".join(out) + "\n"


def write(result: dict[str, list[dict]], manifest: dict, plan: Plan, out: str | Path) -> Path:
    """``out/rates.parquet``, ``out/pairs.parquet`` and ``out/groups.parquet``, each also as ``.csv``, ``out/report.md`` and
    ``out/report.yaml`` (the manifest)."""
    import pyarrow as pa
    import pyarrow.csv as pc
    import pyarrow.parquet as pq
    import yaml

    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    meta = {b"linecaster.report": json.dumps({"schema": REPORT_SCHEMA, "linecaster": manifest["linecaster"]})}
    for name in ("rates", "pairs", "groups"):
        rs = result.get(name, [])
        table = pa.Table.from_pylist(rs) if rs else pa.table({"system": pa.array([], pa.string())})
        pq.write_table(table.replace_schema_metadata(meta), out / f"{name}.parquet", compression="zstd")
        pc.write_csv(table, out / f"{name}.csv")
    (out / "report.md").write_text(markdown(result, manifest, plan), encoding="utf-8")
    (out / "report.yaml").write_text(yaml.safe_dump(manifest, sort_keys=False, allow_unicode=True, width=120),
                                     encoding="utf-8")
    return out


__all__ = ["ALL_PAGES", "Condition", "OTHER", "POST_EXPECTED", "POST_MIN", "MEASURES_SCHEMA", "Measure", "Plan", "REPORT_SCHEMA", "Variant", "Weighting",
           "furniture_lines", "groups", "holm", "page_list_record", "poststratify", "markdown", "neutral", "page_measures", "read_measures", "report", "reweight",
           "scorer_measures", "set_aside", "split", "write", "write_measures"]
