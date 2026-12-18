"""Estimates from a draw record (``linecaster.data.sampling``): a rate measured on a sample's pages, read as a
statement about a stated population, with an interval from resampling the draw's clusters.

A rate is a ratio of sums: each page gives a numerator and a denominator (errors and characters for an error
rate). An estimate names its **target** and its **weights**:

* target ``population``: every page of the population, estimated from one sample set whose frame is the whole
  population (``via``; by default the first such set);
* target ``stratum:<name>``: the population's pages of one stratum, from the last set whose strata hold it (or
  ``via``); the stratum's pages that earlier sets took count once each, as they are known, and the set's pages
  stand for the rest of its frame;
* target ``set:<name>``: one set's frame (its strata's pages that no earlier set took).

Weights ``design`` weigh each page by its weighting cell: the cell's pages in the frame over its measured
pages in the set (a page of a cluster held at its limit stands for that cluster's pages, any other page for the
rest of the frame); the number then speaks for the target's pages. Weights ``none`` pool the pages as
drawn; the number describes the sample's make-up, not the population's. Every estimate carries a
sentence (``speaks_for``) that says which pages the number is about.

Weights are taken again over the pages measured, cell by cell: a page without a value leaves its cell's other pages
to stand for it.

The interval is a percentile bootstrap of the estimate, conditional on what earlier sets took: within each cell of
the set the estimate comes from, its clusters are drawn with replacement (a cell of a single cluster, a cluster held
at its limit, draws its pages instead), or with ``resample="pages"`` its pages. Clusters speak for titles beyond the
ones the population holds and give wider intervals; pages follow the draw, which takes pages, not titles; a cell that is a census (every page of its frame in the set) and the pages of
earlier sets are not drawn, as they hold no sampling error. Each cell's draws depend only on the seed, the set and
the cell, so every system measured on the same record gets the same resamples.
"""
from __future__ import annotations

import hashlib
from collections.abc import Mapping
from dataclasses import asdict, dataclass

import numpy as np
from linecaster.data.sample import DEFAULT_SEED

WEIGHTS = ("design", "none")
RESAMPLE = ("clusters", "pages")


@dataclass(frozen=True)
class Estimate:
    """One estimate: the rate (``value``) and its interval (``lo``, ``hi``), the pages and clusters measured, the
    target, weights and the set it comes from, and the sentence that says what it speaks for."""

    target: str
    weights: str
    via: str
    value: float | None
    lo: float | None
    hi: float | None
    pages: int
    clusters: int
    missing: int
    speaks_for: str
    resamples: int
    level: float

    def to_dict(self) -> dict:
        return asdict(self)


def _sets(manifest: dict) -> list[dict]:
    return manifest["sets"]


def _covers(spec: dict, stratum: str | None) -> bool:
    return spec["from"] == "all" or (stratum is not None and stratum in spec["from"])


def plan(manifest: dict, target: str, via: str | None = None) -> tuple[str, str | None, str]:
    """The kind of ``target`` (``population``, ``stratum``, ``set``), its name, and the set its estimate comes
    from; a ``ValueError`` where the set's frame cannot speak for the target."""
    sets = _sets(manifest)
    names = [s["name"] for s in sets]
    kind, _, name = target.partition(":")
    if kind == "population" and not name:
        cands = [s["name"] for s in sets if s["from"] == "all"]
        chosen = via or (cands[0] if cands else None)
        if chosen not in cands:
            raise ValueError(f"population: a set drawn from all strata speaks for it ({', '.join(cands) or 'none'})")
        return kind, None, chosen
    if kind == "stratum":
        strata = [s["name"] for s in manifest["strata"]]
        if name not in strata:
            raise ValueError(f"stratum {name!r}: the draw's strata are {strata}")
        cands = [s["name"] for s in sets if _covers(s, name)]
        chosen = via or (cands[-1] if cands else None)
        if chosen not in cands:
            raise ValueError(f"stratum {name}: a set whose strata hold it speaks for it ({', '.join(cands) or 'none'})")
        return kind, name, chosen
    if kind == "set":
        if name not in names:
            raise ValueError(f"set {name!r}: the draw's sets are {names}")
        if via not in (None, name):
            raise ValueError(f"set {name}: comes from itself, not from {via}")
        return kind, name, name
    raise ValueError(f"a target is population, stratum:<name> or set:<name>, not {target!r}")


def _cell_seed(seed: int, set_name: str, cell: str) -> list[int]:
    h = hashlib.sha256(f"{set_name}\t{cell}".encode()).digest()
    return [seed, int.from_bytes(h[:8], "big")]


def _percentile(stats: list[float], level: float) -> tuple[float | None, float | None]:
    """The interval's ends, as ``linecaster.evaluation.aggregate.rates`` takes them."""
    if not stats:
        return None, None
    stats = sorted(stats)
    lo = int((1 - level) / 2 * len(stats))
    hi = min(len(stats) - 1, int((1 + level) / 2 * len(stats)))
    return stats[lo], stats[hi]


def estimate(rows: list[dict], manifest: dict, values: Mapping[str, tuple[float, float]], target: str = "population",
             weights: str = "design", via: str | None = None, seed: int = DEFAULT_SEED, resamples: int = 2000,
             level: float = 0.95, page: str = "page_id", resample: str = "clusters") -> Estimate:
    """The rate over ``target`` from a draw record's ``rows`` and ``manifest`` (``linecaster.data.sampling.read_draw``)
    and each measured page's ``values`` (page id -> numerator, denominator), with its percentile bootstrap interval
    (module docstring). ``page``: the record's page column; ``resample``: ``clusters`` (within each cell, its
    clusters, the default) or ``pages`` (its pages, as the draw took them)."""
    if resample not in RESAMPLE:
        raise ValueError(f"resample is one of {RESAMPLE}, not {resample!r}")
    if weights not in WEIGHTS:
        raise ValueError(f"weights are one of {WEIGHTS}, not {weights!r}")
    kind, name, via = plan(manifest, target, via)
    order = [s["name"] for s in _sets(manifest)]
    before = set(order[:order.index(via)])

    def in_domain(r: dict) -> bool:
        return kind == "population" or kind == "set" or r["stratum"] == name

    fixed_y = fixed_x = 0.0
    fixed_n = missing = 0
    clusters: set[str] = set()
    cells: dict[str, list[dict]] = {}
    for r in rows:
        if r["set"] in before and kind != "set":
            if in_domain(r):
                v = values.get(r[page])
                if v is None:
                    missing += 1
                    continue
                fixed_y += v[0]
                fixed_x += v[1]
                fixed_n += 1
                clusters.add(r["cluster"])
        elif r["set"] == via:
            cells.setdefault(r["cell"], []).append(r)
    weighted = weights == "design"
    # per cell: its frame, whether it is drawn, and its groups' sums (domain numerator, denominator, measured pages)
    parts = []
    measured = 0
    for cell in sorted(cells):
        rs = cells[cell]
        frame, sampled = rs[0]["cell_frame"], rs[0]["cell_sampled"]
        groups: dict[str, list[float]] = {}
        many = resample == "clusters" and len({r["cluster"] for r in rs}) > 1
        for r in rs:
            g = groups.setdefault(r["cluster"] if many else r[page], [0.0, 0.0, 0])
            v = values.get(r[page])
            if v is None:
                if in_domain(r):
                    missing += 1
                continue
            g[2] += 1
            if in_domain(r):
                g[0] += v[0]
                g[1] += v[1]
                measured += 1
                clusters.add(r["cluster"])
        keys = sorted(groups)
        sums = np.array([groups[k] for k in keys], dtype=float).reshape(-1, 3)
        parts.append((cell, frame, frame == sampled, sums))

    def total(arrays: list[np.ndarray]) -> tuple[float, float]:
        y, x = fixed_y, fixed_x
        for (cell, frame, census, _), s in zip(parts, arrays):
            m = s[..., 2].sum(axis=-1)
            w = np.where(m > 0, frame / np.where(m > 0, m, 1), 0.0) if weighted else 1.0
            y = y + w * s[..., 0].sum(axis=-1)
            x = x + w * s[..., 1].sum(axis=-1)
        return y, x

    y, x = total([p[3] for p in parts])
    value = float(y / x) if x else None
    lo = hi = None
    if resamples and value is not None:
        arrays = []
        for cell, frame, census, sums in parts:
            if census or len(sums) == 0:
                arrays.append(np.broadcast_to(sums, (resamples, *sums.shape)))
                continue
            rng = np.random.default_rng(_cell_seed(seed, via, cell))
            idx = rng.integers(0, len(sums), size=(resamples, len(sums)))
            arrays.append(sums[idx])
        ys, xs = total(arrays)
        ys, xs = np.broadcast_to(ys, (resamples,)), np.broadcast_to(xs, (resamples,))
        stats = [float(a / b) for a, b in zip(ys, xs) if b]
        lo, hi = _percentile(stats, level)
    return Estimate(target, weights, via, value, lo, hi, fixed_n + measured, len(clusters), missing,
                    speaks_for(manifest, kind, name, via, weights), resamples, level)


def speaks_for(manifest: dict, kind: str, name: str | None, via: str, weights: str) -> str:
    """The sentence that says which pages an estimate is about."""
    sets = {s["name"]: s for s in _sets(manifest)}
    pop = manifest["population"]
    spec = sets[via]
    gone = sum(x["out"] for x in pop.get("excluded", []))
    population = f"the population's {pop['pages']:,} pages" + (f" ({gone:,} pages excluded)" if gone else "")
    limit = (f", at most {spec['limit']:,} pages of one cluster" if spec.get("limit") is not None
             and spec.get("clusters_at_limit") else "")
    order = [s["name"] for s in _sets(manifest)]
    earlier = [n for n in order[:order.index(via)] if kind != "stratum" or _covers(sets[n], name)]
    if weights == "none":
        what = (f"the pages of stratum {name} in set{'s' if earlier else ''} {', '.join(earlier + [via])} as drawn"
                if kind == "stratum" else f"the {spec['drawn']:,} pages of set {via} as drawn{limit}")
        return f"{what}, pooled without weights: the sample's make-up, not the population's"
    if spec.get("census"):
        how = f"set {via} holds every page of its frame (a census), each counted once"
    else:
        how = (f"estimated from set {via} with design weights (a page stands for its weighting cell's pages in the "
               "frame over its measured pages in the set)")
    if kind == "population":
        return f"{population}; {how}"
    if kind == "stratum":
        n = next(s["pages"] for s in manifest["strata"] if s["name"] == name)
        known = (f"its pages in set{'s' if len(earlier) > 1 else ''} {', '.join(earlier)} counted once each, the "
                 "others: " if earlier else "")
        return f"the {n:,} pages of stratum {name} among {population}; {known}{how}"
    strata = "all strata" if spec["from"] == "all" else "stratum " + ", ".join(spec["from"])
    less = f", less the pages of {', '.join(earlier)}" if earlier else ""
    return f"the {spec['frame']:,} pages of set {via}'s frame ({strata} of {population}{less}); {how}"


def standard_targets(manifest: dict) -> list[tuple[str, str]]:
    """The estimates a draw reports by default: the population (with design weights and without), each stratum
    (design weights) and each set (with and without)."""
    out = []
    if any(s["from"] == "all" for s in _sets(manifest)):
        out += [("population", "design"), ("population", "none")]
    out += [(f"stratum:{s['name']}", "design") for s in manifest["strata"] if s["sampled"]]
    for s in _sets(manifest):
        out += [(f"set:{s['name']}", "design"), (f"set:{s['name']}", "none")]
    return out


def estimates(rows: list[dict], manifest: dict, values: Mapping[str, tuple[float, float]],
              targets: list[tuple[str, str]] | None = None, seed: int = DEFAULT_SEED, resamples: int = 2000,
              level: float = 0.95, page: str = "page_id", resample: str = "clusters") -> list[Estimate]:
    """``estimate`` for each (target, weights) of ``targets`` (default ``standard_targets``)."""
    return [estimate(rows, manifest, values, t, w, None, seed, resamples, level, page, resample)
            for t, w in (targets or standard_targets(manifest))]
