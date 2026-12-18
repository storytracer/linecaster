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
from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass

import numpy as np
from linecaster.data.sample import DEFAULT_SEED

WEIGHTS = ("design", "none", "strata")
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


class Estimator:
    """The fixed part of an estimate: the record's pages of ``target`` grouped by weighting cell and resampling group
    (cluster or page), with each cell's resamples drawn once. ``resampled`` then gives, for any measured values, the
    estimate and its ``resamples`` resampled values, in the same resamples for every system measured on the record:
    what a difference between two systems on the same pages needs (``linecaster.evaluation.report``).
    ``estimate`` is its value and interval.

    Weights ``strata`` (target ``population`` or ``stratum:<name>``) sum the target's strata, each estimated by
    itself: a stratum the draw took whole (a census) counts every page once; any other from the last set whose strata
    hold it, as ``stratum:<name>`` with design weights, except where every other stratum of that set is a census:
    then the stratum's pages are post-stratified by the set's weighting cells, each page standing for the stratum's
    pages in its cell's frame (the cell's frame less the census strata's pages of its clusters) over the stratum's
    measured pages in the cell. Only the sampled strata are resampled."""

    def __init__(self, rows: list[dict], manifest: dict, target: str = "population", weights: str = "design",
                 via: str | None = None, seed: int = DEFAULT_SEED, resamples: int = 2000, page: str = "page_id",
                 resample: str = "clusters", _post: bool = False):
        if resample not in RESAMPLE:
            raise ValueError(f"resample is one of {RESAMPLE}, not {resample!r}")
        if weights not in WEIGHTS:
            raise ValueError(f"weights are one of {WEIGHTS}, not {weights!r}")
        self.target, self.weights, self.resamples = target, weights, resamples
        self.subs: list[Estimator] = []
        self.fixed: list[tuple[str, str]] = []
        self.parts: list = []
        self.draws: list = []
        if weights == "strata":
            self._strata(rows, manifest, target, seed, resamples, page, resample)
            return
        kind, name, via = plan(manifest, target, via)
        self.via = via
        self.speaks_for = speaks_for(manifest, kind, name, via, weights)
        order = [s["name"] for s in _sets(manifest)]
        before = set(order[:order.index(via)])

        def in_domain(r: dict) -> bool:
            return kind == "population" or kind == "set" or r["stratum"] == name

        cells: dict[str, list[dict]] = {}
        for r in rows:
            if r["set"] in before and kind != "set":
                if in_domain(r):
                    self.fixed.append((r[page], r["cluster"]))
            elif r["set"] == via and (not _post or in_domain(r)):
                cells.setdefault(r["cell"], []).append(r)
        frames = _post_frames(rows, manifest, via, name) if _post else {}
        for cell in sorted(cells):
            rs = cells[cell]
            frame, sampled = frames.get(cell, rs[0]["cell_frame"]), rs[0]["cell_sampled"]
            many = resample == "clusters" and len({r["cluster"] for r in rs}) > 1
            keys = sorted({r["cluster"] if many else r[page] for r in rs})
            at = {k: i for i, k in enumerate(keys)}
            members = [(r[page], r["cluster"], at[r["cluster"] if many else r[page]], in_domain(r)) for r in rs]
            census = frame == sampled and not _post or _post and frame == len(rs)
            self.parts.append((cell, frame, census, keys, members))
            if census or not keys or not resamples:
                self.draws.append(None)
            else:
                rng = np.random.default_rng(_cell_seed(seed, via, cell))
                self.draws.append(_counts(rng.integers(0, len(keys), size=(resamples, len(keys))), len(keys)))

    def _strata(self, rows, manifest, target, seed, resamples, page, resample) -> None:
        kind, _, name = target.partition(":")
        if kind not in ("population", "stratum") or (kind == "population") == bool(name):
            raise ValueError(f"weights strata: a target population or stratum:<name>, not {target!r}")
        strata = manifest["strata"]
        names = [s["name"] for s in strata] if kind == "population" else [name]
        unknown = set(names) - {s["name"] for s in strata}
        if unknown:
            raise ValueError(f"stratum {sorted(unknown)[0]!r}: the draw's strata are {[s['name'] for s in strata]}")
        census = {s["name"] for s in strata if s["sampled"] == s["pages"]}
        sets = _sets(manifest)
        vias, said = [], []
        for sname in names:
            if sname in census:
                self.fixed += [(r[page], r["cluster"]) for r in rows if r["stratum"] == sname]
                said.append(f"{sname} (a census, each page once)")
                continue
            holders = [s for s in sets if _covers(s, sname)]
            if not holders:
                raise ValueError(f"stratum {sname}: no set holds it")
            spec = holders[-1]
            others = [x["name"] for x in strata if x["name"] != sname and _covers(spec, x["name"])]
            post = all(o in census for o in others)
            sub = Estimator(rows, manifest, f"stratum:{sname}", "design", spec["name"], seed, resamples, page,
                            resample, _post=post)
            self.subs.append(sub)
            vias.append(spec["name"])
            said.append(f"{sname} (from set {spec['name']}, "
                        + ("post-stratified by its weighting cells: a page stands for the stratum's pages in its "
                           "cell's frame over its measured pages there)" if post else "design weights)"))
        self.via = ", ".join(dict.fromkeys(vias)) or "censuses"
        pop = manifest["population"]
        whom = (f"the population's {pop['pages']:,} pages" if kind == "population"
                else f"the {next(s['pages'] for s in strata if s['name'] == name):,} pages of stratum {name}")
        self.speaks_for = f"{whom}, each stratum by itself and summed: " + "; ".join(said)

    def members(self) -> dict[str, str]:
        """The target's pages in the record (page id -> cluster)."""
        out = {pid: cluster for pid, cluster in self.fixed}
        for _, _, _, _, members in self.parts:
            out.update({pid: cluster for pid, cluster, _, inside in members if inside})
        for sub in self.subs:
            out.update(sub.members())
        return out

    def _totals(self, values: Mapping[str, tuple[float, float]], domain: Callable[[str], bool] | None):
        """(y, x, ys, xs, counts): the weighted numerator and denominator and their resampled values."""
        weighted = self.weights != "none"
        fy = fx = 0.0
        pages = missing = 0
        clusters: set[str] = set()
        for pid, cluster in self.fixed:
            v = values.get(pid)
            if v is None:
                missing += 1
                continue
            if domain is None or domain(pid):
                fy += v[0]
                fx += v[1]
                pages += 1
                clusters.add(cluster)
        sums = []
        for (cell, frame, census, keys, members), _ in zip(self.parts, self.draws):
            s = np.zeros((len(keys), 3))
            for pid, cluster, g, inside in members:
                v = values.get(pid)
                if v is None:
                    if inside:
                        missing += 1
                    continue
                s[g, 2] += 1
                if inside and (domain is None or domain(pid)):
                    s[g, 0] += v[0]
                    s[g, 1] += v[1]
                    pages += 1
                    clusters.add(cluster)
            sums.append(s)

        def total(cells: list[np.ndarray]) -> tuple:
            """Each cell's (…, 3) sums of numerator, denominator and measured pages, weighted and added up."""
            y, x = fy, fx
            for (_, frame, *_rest), a in zip(self.parts, cells):
                m = a[..., 2]
                w = np.where(m > 0, frame / np.where(m > 0, m, 1), 0.0) if weighted else 1.0
                y = y + w * a[..., 0]
                x = x + w * a[..., 1]
            return y, x

        y, x = total([s.sum(axis=0) for s in sums])
        n = self.resamples
        if n:                       # a resample's sums: how often it drew each group, times the group's sums
            ys, xs = total([np.broadcast_to(s.sum(axis=0), (n, 3)) if c is None else _times(c, s)
                            for s, c in zip(sums, self.draws)])
            ys, xs = np.broadcast_to(ys, (n,)).copy(), np.broadcast_to(xs, (n,)).copy()
        else:
            ys = xs = np.zeros(0)
        for sub in self.subs:
            sy, sx, sys_, sxs, c = sub._totals(values, domain)
            y, x = y + sy, x + sx
            if n:
                ys, xs = ys + sys_, xs + sxs
            pages += c["pages"]
            missing += c["missing"]
            clusters |= c["cluster_set"]
        return float(y), float(x), ys, xs, {"pages": pages, "clusters": len(clusters), "missing": missing,
                                            "cluster_set": clusters}

    def resampled(self, values: Mapping[str, tuple[float, float]], domain: Callable[[str], bool] | None = None
                  ) -> tuple[float | None, np.ndarray, dict]:
        """The estimate from ``values`` (page id -> numerator, denominator), its resampled values (``nan`` where a
        resample has no denominator) and the counts (``pages``, ``clusters``, ``missing``). ``domain``: the pages
        the rate is about (a page id -> whether it is in); a measured page outside it adds nothing but keeps its
        place among its cell's measured pages, so the rate speaks for the target's pages in the domain."""
        y, x, ys, xs, counts = self._totals(values, domain)
        counts = {k: v for k, v in counts.items() if k != "cluster_set"}
        value = float(y / x) if x else None
        stats = np.full(self.resamples, np.nan)
        if self.resamples and value is not None:
            with np.errstate(divide="ignore", invalid="ignore"):
                stats = np.where(xs != 0, ys / np.where(xs != 0, xs, 1), np.nan)
        return value, stats, counts


def _counts(draws: np.ndarray, k: int) -> np.ndarray:
    """Resampled indices (resamples × k) as counts: how often each resample drew each of the k groups."""
    b = draws.shape[0]
    flat = (draws + (np.arange(b)[:, None] * k)).ravel()
    return np.bincount(flat, minlength=b * k).reshape(b, k).astype(np.float32)


def _times(counts: np.ndarray, sums: np.ndarray, block: int = 2048) -> np.ndarray:
    """counts (resamples × k) times sums (k × 3), in blocks of resamples, in float64."""
    out = np.empty((counts.shape[0], sums.shape[1]))
    for i in range(0, counts.shape[0], block):
        out[i:i + block] = counts[i:i + block].astype(np.float64) @ sums
    return out


def _post_frames(rows: list[dict], manifest: dict, via: str, stratum: str) -> dict[str, int]:
    """Per weighting cell of set ``via``: its frame's pages of ``stratum``, its frame less the pages of the set's
    other strata, which are censuses (every page of them is in ``rows``), each in the cell of its cluster."""
    from linecaster.data.sampling import ALL, REST

    spec = next(s for s in _sets(manifest) if s["name"] == via)
    cells = {c["cell"]: c["frame"] for c in spec["cells"]}
    rest = REST if REST in cells else ALL
    out = dict(cells)
    for r in rows:
        if r["stratum"] != stratum and _covers(spec, r["stratum"]):
            cell = r["cluster"] if r["cluster"] in cells and r["cluster"] not in (REST, ALL) else rest
            out[cell] -= 1
    return out


class ClusterMean:
    """The mean over clusters of each cluster's rate (its pages' numerators over their denominators), each cluster
    of the target that has a denominator counting once: a rate that weighs titles alike, not pages. Its interval
    draws the target's clusters with replacement (the same draws for every system). Same use as ``Estimator``."""

    def __init__(self, rows: list[dict], manifest: dict, target: str = "population", seed: int = DEFAULT_SEED,
                 resamples: int = 2000, page: str = "page_id"):
        base = Estimator(rows, manifest, target, "design", None, seed, 0, page) if not target.startswith(
            "stratum:") else Estimator(rows, manifest, target, "strata", None, seed, 0, page)
        self.target, self.weights, self.resamples, self.via = target, "clusters", resamples, base.via
        self._members = base.members()
        self.keys = sorted(set(self._members.values()))
        self.at = {k: i for i, k in enumerate(self.keys)}
        rng = np.random.default_rng(_cell_seed(seed, "clusters", target))
        self.draws = rng.integers(0, len(self.keys), size=(resamples, len(self.keys))) if resamples else None
        self.speaks_for = (f"the mean over the {len(self.keys):,} clusters of the target ({base.speaks_for.split(';')[0]}) "
                           "of each cluster's rate over its measured pages, every cluster once")

    def members(self) -> dict[str, str]:
        return dict(self._members)

    def resampled(self, values: Mapping[str, tuple[float, float]], domain: Callable[[str], bool] | None = None
                  ) -> tuple[float | None, np.ndarray, dict]:
        s = np.zeros((len(self.keys), 2))
        pages = missing = 0
        for pid, cluster in self._members.items():
            v = values.get(pid)
            if v is None:
                missing += 1
                continue
            if domain is None or domain(pid):
                s[self.at[cluster]] += v
                pages += 1
        with np.errstate(divide="ignore", invalid="ignore"):
            r = np.where(s[:, 1] > 0, s[:, 0] / np.where(s[:, 1] > 0, s[:, 1], 1), np.nan)
        n = int(np.isfinite(r).sum())
        value = float(np.nanmean(r)) if n else None
        stats = np.full(self.resamples, np.nan)
        if self.draws is not None and n:
            b = r[self.draws]
            ok = np.isfinite(b)
            with np.errstate(divide="ignore", invalid="ignore"):
                stats = np.where(ok.any(axis=1), np.nansum(np.where(ok, b, 0), axis=1) / ok.sum(axis=1), np.nan)
        return value, stats, {"pages": pages, "clusters": n, "missing": missing}


def interval(stats, level: float = 0.95) -> tuple[float | None, float | None]:
    """The percentile interval of resampled values (``nan``, a resample without a denominator, left out)."""
    return _percentile([float(v) for v in stats if v == v], level)


def estimate(rows: list[dict], manifest: dict, values: Mapping[str, tuple[float, float]], target: str = "population",
             weights: str = "design", via: str | None = None, seed: int = DEFAULT_SEED, resamples: int = 2000,
             level: float = 0.95, page: str = "page_id", resample: str = "clusters",
             domain: Callable[[str], bool] | None = None) -> Estimate:
    """The rate over ``target`` from a draw record's ``rows`` and ``manifest`` (``linecaster.data.sampling.read_draw``)
    and each measured page's ``values`` (page id -> numerator, denominator), with its percentile bootstrap interval
    (module docstring). ``page``: the record's page column; ``resample``: ``clusters`` (within each cell, its
    clusters, the default) or ``pages`` (its pages, as the draw took them); ``domain``: only the pages it holds
    (``Estimator.resampled``)."""
    est = Estimator(rows, manifest, target, weights, via, seed, resamples, page, resample)
    value, stats, counts = est.resampled(values, domain)
    lo, hi = interval(stats, level) if resamples and value is not None else (None, None)
    return Estimate(target, weights, est.via, value, lo, hi, counts["pages"], counts["clusters"], counts["missing"],
                    est.speaks_for, resamples, level)


def speaks_for(manifest: dict, kind: str, name: str | None, via: str, weights: str) -> str:
    """The sentence that says which pages an estimate is about."""
    sets = {s["name"]: s for s in _sets(manifest)}
    pop = manifest["population"]
    spec = sets[via]
    gone = sum(x["out"] for x in pop.get("excluded", []))
    population = (f"the population's {pop['pages']:,} pages" if pop.get("pages") is not None
                  else "the pages the list was drawn from") + (f" ({gone:,} pages excluded)" if gone else "")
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
