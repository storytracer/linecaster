"""Rates over all judged items of a task, from the judge's verdicts on every item and people's verdicts on a review
sample drawn with known inclusion probabilities (``linecaster.judgments.sample``).

For a value ``v`` of the scheme, the rate is the share of the items people would give ``v``. Per item ``i``: ``Y_i``
is the share of its people's verdicts that are ``v`` (one person: 0 or 1), ``f_i`` the judge's score (1 where its
verdict is ``v``, else 0; or, with ``score="probability"``, its probability of ``v``). Three estimates:

* **judge only**: the mean of ``f`` over all items; no interval, since nothing says how wrong the judge is
  (uncorrected, reported only beside the others);
* **people only**: the design-weighted mean of ``Y``, stratum by stratum (each reviewed item weighs its weighting
  cell's items over its reviewed items; a cell without a reviewed item is stood for by its stratum's other cells);
* **corrected** (prediction-powered inference, PPI++ per stratum: Angelopoulos, Duchi and Zrnic 2023; stratified:
  Fisch et al. 2024): per stratum ``h`` with items ``U_h`` and reviewed items ``L_h``,
  ``T_h = lambda_h * sum_U f + sum_L w_i (Y_i - lambda_h f_i)``, the rate ``sum_h T_h / N``. ``lambda_h`` is the
  plug-in ``Cov(Y, f) / ((1 + n_h / N_h) Var(f))`` on the stratum's reviewed items, held to [0, 1]; where ``f`` is
  the same on all of a stratum's items (strata by verdict) the stratum's term is its people-only total, whatever
  ``lambda``. The correction never assumes the judge is right: its errors on the reviewed items are what it adds back.

Intervals: a percentile bootstrap that draws the reviewed items' clusters with replacement within each stratum and
recomputes ``lambda`` (``ci``; clusters: the titles, since items of one title are not independent), and the normal
interval of the design-based variance of a stratified sample of items (``ci_normal``: within strata, items as drawn,
with the finite-population correction). Also reported: the reviewed items, clusters, items people could not decide
(``cannot_tell``, an outcome counted like any value), sampled items not yet reviewed, the correlation of ``Y`` and
``f`` on the reviewed items and the effective number of reviewed items (the people-only variance over the corrected
one, times the reviewed items).

**Accuracy** of an annotator (the judge, or another, ``also``): the share of all items where people give the
annotator's value, estimated from people only with the same weights (an annotator's agreement with people over all
items, not over the sample's make-up).
"""
from __future__ import annotations

import math
from collections import defaultdict

import numpy as np

from linecaster.data.sample import DEFAULT_SEED
from linecaster.judgments.records import CANNOT_TELL, JudgmentItem, Verdict, by_annotator


def _load(sample: str):
    import pyarrow.parquet as pq
    from pathlib import Path

    from linecaster.data.sampling import read_draw

    rows, manifest = read_draw(sample)
    pop = pq.read_table(Path(sample) / "population.parquet").to_pylist()
    return rows, manifest, pop


def _cells(rows: list[dict], manifest: dict, pop: list[dict]) -> tuple[dict[str, str], dict[str, str], dict]:
    """Every population item's stratum and weighting cell, and per (stratum, cell) its items in the frame."""
    sets = {s["name"]: s for s in manifest["sets"]}
    stratum_of_row = {r["item_id"]: r["stratum"] for r in rows}
    cluster_cells = {s: {c["cell"] for c in spec["cells"] if c["cell"] not in ("rest", "all")}
                     for s, spec in sets.items()}
    fallback = {s: next((c["cell"] for c in spec["cells"] if c["cell"] in ("rest", "all")), "rest")
                for s, spec in sets.items()}
    rules = manifest["strata"]
    names = [s["name"] for s in rules]
    stratum, cell = {}, {}
    for p in pop:
        h = stratum_of_row.get(p["item_id"])
        if h is None:
            h = next((n for n in names if p.get(n)), None)
            if h is None:
                continue
        stratum[p["item_id"]] = h
        cell[p["item_id"]] = p["cluster"] if p["cluster"] in cluster_cells.get(h, ()) else fallback.get(h, "rest")
    frames: dict = defaultdict(int)
    for i, h in stratum.items():
        frames[(h, cell[i])] += 1
    return stratum, cell, frames


def _stratum_total(f_all: np.ndarray, y: np.ndarray, f: np.ndarray, w: np.ndarray, n_h: int, N_h: int,
                   lam: float | None) -> tuple[float, float]:
    """The stratum's corrected total and the lambda it used (``lam``: fixed, else the plug-in held to [0, 1])."""
    if lam is None:
        if len(y) > 1 and np.var(f) > 0:
            ww = w / w.sum()
            my, mf = (ww * y).sum(), (ww * f).sum()
            cov = (ww * (y - my) * (f - mf)).sum()
            var = (ww * (f - mf) ** 2).sum()
            lam = float(np.clip(cov / ((1 + n_h / N_h) * var), 0.0, 1.0)) if var > 0 else 0.0
        else:
            lam = 0.0
    return lam * f_all.sum() + (w * (y - lam * f)).sum(), lam


def _estimate(groups: dict, lam_fixed: float | None) -> tuple[float, dict]:
    """The rate from per-stratum data; ``groups``: stratum -> (f over all its items, reviewed y, f, weights, n, N)."""
    total, N, lams = 0.0, 0, {}
    for h, (f_all, y, f, w, n_h, N_h) in groups.items():
        N += N_h
        if n_h == 0:
            total += f_all.sum() if lam_fixed is None else 0.0
            lams[h] = None
            continue
        t, lam = _stratum_total(f_all, y, f, w, n_h, N_h, lam_fixed)
        total += t
        lams[h] = lam
    return total / N if N else float("nan"), lams


def _weights(reviewed: list[str], stratum_items: list[str], cell: dict, frames: dict, h: str) -> np.ndarray:
    counts = defaultdict(int)
    for i in reviewed:
        counts[cell[i]] += 1
    covered = sum(frames[(h, c)] for c in counts)
    N_h = len(stratum_items)
    scale = N_h / covered if covered else 0.0
    return np.array([frames[(h, cell[i])] / counts[cell[i]] * scale for i in reviewed], dtype=float)


def estimate_rates(items: list[JudgmentItem], verdicts: list[Verdict], task: str, judge: str, humans: list[str],
                   sample: str, values: list[str] | None = None, score: str = "value", also: list[str] | None = None,
                   seed: int = DEFAULT_SEED, resamples: int = 2000, level: float = 0.95) -> dict:
    """Each value's rate (judge only, people only, corrected) and each annotator's accuracy, with intervals."""
    rows, manifest, pop = _load(sample)
    ann = by_annotator(verdicts, task)
    if judge not in ann:
        raise ValueError(f"no verdicts of {judge!r} on task {task}; annotators: {sorted(ann)}")
    people = {h: ann.get(h, {}) for h in humans}
    if not any(people.values()):
        raise ValueError(f"no verdicts of {humans} on task {task}; annotators: {sorted(ann)}")
    clusters = {it.id: it.cluster or it.id for it in items if it.task == task}
    stratum, cell, frames = _cells(rows, manifest, pop)
    judged = ann[judge]
    sampled = {r["item_id"] for r in rows}
    labels: dict[str, list[str]] = {}
    for h in humans:
        for i, v in people[h].items():
            if i in stratum and i in sampled and v.value is not None:
                labels.setdefault(i, []).append(v.value)
    if values is None:
        from linecaster.judgments.run import task_entry

        try:
            _, _, vocabulary = task_entry(task)
            values = [*vocabulary.values, CANNOT_TELL]
        except Exception:  # noqa: BLE001
            values = sorted({v for ls in labels.values() for v in ls} | {v.value for v in judged.values() if v.value})
    by_stratum: dict[str, list[str]] = defaultdict(list)
    for i, h in stratum.items():
        by_stratum[h].append(i)
    reviewed = {h: sorted(i for i in its if i in labels) for h, its in by_stratum.items()}
    weights = {h: _weights(reviewed[h], by_stratum[h], cell, frames, h) for h in by_stratum}
    rng_seed = seed

    def f_of(i: str, v: str) -> float:
        j = judged.get(i)
        if j is None:
            return 0.0
        if score == "probability" and j.probabilities:
            return float(j.probabilities.get(v, 0.0))
        return 1.0 if j.value == v else 0.0

    def y_of(i: str, v: str) -> float:
        ls = labels[i]
        return sum(x == v for x in ls) / len(ls)

    def groups_for(yfn, ffn, pick: dict[str, list[str]] | None = None) -> dict:
        out = {}
        for h, its in by_stratum.items():
            rv = pick[h] if pick is not None else reviewed[h]
            w = _weights(rv, its, cell, frames, h) if pick is not None else weights[h]
            out[h] = (np.array([ffn(i) for i in its]), np.array([yfn(i) for i in rv]),
                      np.array([ffn(i) for i in rv]), w, len(rv), len(its))
        return out

    # the bootstrap's draws: within each stratum, the reviewed items' clusters with replacement
    rng = np.random.default_rng(rng_seed)
    draws = []
    for _ in range(resamples):
        pick = {}
        for h, rv in reviewed.items():
            by_c: dict[str, list[str]] = defaultdict(list)
            for i in rv:
                by_c[clusters.get(i, i)].append(i)
            keys = sorted(by_c)
            if len(keys) < 2:
                pick[h] = rv
                continue
            chosen = rng.integers(0, len(keys), size=len(keys))
            pick[h] = [i for k in chosen for i in by_c[keys[k]]]
        draws.append(pick)

    def interval(yfn, ffn, lam_fixed):
        stats = [_estimate(groups_for(yfn, ffn, p), lam_fixed)[0] for p in draws]
        stats = sorted(s for s in stats if not math.isnan(s))
        if not stats:
            return None
        lo = int((1 - level) / 2 * len(stats))
        hi = min(len(stats) - 1, int((1 + level) / 2 * len(stats)))
        return [round(stats[lo], 5), round(stats[hi], 5)]

    def normal(yfn, ffn, lams) -> tuple[list[float] | None, float]:
        var = 0.0
        N = sum(len(its) for its in by_stratum.values())
        for h, its in by_stratum.items():
            rv = reviewed[h]
            n_h, N_h = len(rv), len(its)
            if n_h < 2:
                continue
            lam = lams.get(h) or 0.0
            e = np.array([yfn(i) - lam * ffn(i) for i in rv])
            var += N_h ** 2 * (1 - n_h / N_h) * e.var(ddof=1) / n_h
        sd = math.sqrt(var) / N if N else float("nan")
        return sd, var

    z = {0.9: 1.6449, 0.95: 1.96, 0.99: 2.5758}.get(level, 1.96)
    N_all = sum(len(its) for its in by_stratum.values())
    out_values = []
    for v in values:
        yfn = (lambda i, v=v: y_of(i, v))
        ffn = (lambda i, v=v: f_of(i, v))
        judge_only = sum(ffn(i) for i in stratum) / N_all
        human, _ = _estimate(groups_for(yfn, ffn), 0.0)
        corrected, lams = _estimate(groups_for(yfn, ffn), None)
        sd_h, _ = normal(yfn, ffn, {})
        sd_c, _ = normal(yfn, ffn, lams)
        ys = [yfn(i) for h in reviewed for i in reviewed[h]]
        fs = [ffn(i) for h in reviewed for i in reviewed[h]]
        rho = float(np.corrcoef(ys, fs)[0, 1]) if len(ys) > 2 and np.std(ys) > 0 and np.std(fs) > 0 else None
        n = len(ys)
        out_values.append({
            "value": v, "judge_only": round(judge_only, 5),
            "people_only": round(human, 5), "people_only_ci": interval(yfn, ffn, 0.0),
            "people_only_ci_normal": [round(human - z * sd_h, 5), round(human + z * sd_h, 5)],
            "corrected": round(corrected, 5), "corrected_ci": interval(yfn, ffn, None),
            "corrected_ci_normal": [round(corrected - z * sd_c, 5), round(corrected + z * sd_c, 5)],
            "lambda": {h: (None if x is None else round(x, 4)) for h, x in lams.items()},
            "rho": None if rho is None else round(rho, 4),
            "effective_reviewed": round(n * (sd_h / sd_c) ** 2, 1) if sd_c and sd_h and n else None})
    accuracy = []
    for name in [judge, *(also or [])]:
        if name not in ann:
            raise ValueError(f"no verdicts of {name!r} on task {task}")
        other = ann[name]

        def yfn(i, other=other):
            o = other.get(i)
            return y_of(i, o.value) if o is not None and o.value is not None else 0.0

        acc, _ = _estimate(groups_for(yfn, lambda i: 0.0), 0.0)
        sd, _ = normal(yfn, lambda i: 0.0, {})
        accuracy.append({"annotator": name, "kind": next(iter(other.values())).annotator.kind,
                         "accuracy": round(acc, 5), "ci": interval(yfn, lambda i: 0.0, 0.0),
                         "ci_normal": [round(acc - z * sd, 5), round(acc + z * sd, 5)]})
    n_rev = sum(len(r) for r in reviewed.values())
    cannot = sum(1 for ls in labels.values() for x in ls if x == CANNOT_TELL)
    return {"task": task, "judge": judge, "people": humans, "sample": str(sample), "items": N_all,
            "reviewed": n_rev, "clusters_reviewed": len({clusters.get(i, i) for r in reviewed.values() for i in r}),
            "not_reviewed": len(sampled) - n_rev, "people_cannot_tell": cannot, "level": level,
            "resamples": resamples, "score": score,
            "strata": [{"stratum": h, "items": len(by_stratum[h]), "reviewed": len(reviewed[h])}
                       for h in sorted(by_stratum)],
            "values": out_values, "accuracy": accuracy}


def render(r: dict) -> str:
    def ci(x):
        return "–" if not x else f"[{x[0]:.4f}, {x[1]:.4f}]"

    lines = [f"task {r['task']}: {r['items']:,} items judged by {r['judge']}; {r['reviewed']:,} reviewed by "
             f"{', '.join(r['people'])} in {r['clusters_reviewed']:,} clusters ({r['not_reviewed']:,} sampled, not "
             f"yet reviewed; {r['people_cannot_tell']:,} cannot_tell); {int(r['level'] * 100)} % intervals, cluster "
             f"bootstrap ({r['resamples']:,})", "",
             "value: judge only (uncorrected) | people only [CI] | corrected (PPI++) [CI]; rho, effective reviewed"]
    for v in r["values"]:
        lines.append(f"  {v['value']}: {v['judge_only']:.4f} | {v['people_only']:.4f} {ci(v['people_only_ci'])} | "
                     f"{v['corrected']:.4f} {ci(v['corrected_ci'])}; {v['rho']}, {v['effective_reviewed']}")
    lines += ["", "accuracy against people over all items (design-weighted):"]
    for a in r["accuracy"]:
        lines.append(f"  {a['annotator']} ({a['kind']}): {a['accuracy']:.4f} {ci(a['ci'])}")
    lines += ["", "strata: " + ", ".join(f"{s['stratum']} {s['reviewed']}/{s['items']}" for s in r["strata"])]
    return "\n".join(lines)
