"""Agreement between annotators of a judgment task: models against people, people against people, judge against
judge.

For each pair of annotators, on the items both gave a value (``cannot_tell`` is a value; an item without a usable
answer is left out and counted): the number of items, the raw agreement, **Cohen's kappa** (Cohen 1960: chance
agreement from each annotator's own shares), **Gwet's AC1** (Gwet 2008: chance agreement ``1/(q-1) sum pi_k (1 -
pi_k)`` over the scheme's ``q`` answers, which stays meaningful where one value is rare and kappa is not), the
confusion table, and per value the specific agreement (``2 n_vv / (n_v. + n_.v)``) and the second annotator's value
taken as the reference (precision and recall of the first). Over all annotators: **Krippendorff's alpha** for
nominal data (Krippendorff 2011, the coincidence matrix; any number of annotators, items with fewer than two values
left out) and **Fleiss' kappa** (Fleiss 1971) on the items every annotator judged.

Intervals are percentile bootstraps over the items' clusters (a title's items together; each item alone where no
items are given), ``resamples`` draws from ``seed``. The numbers describe the items as judged: on a sample drawn with
unequal probabilities they are the sample's, not the population's (the estimate weighs; ``estimate``).
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Sequence

import numpy as np

from linecaster.data.sample import DEFAULT_SEED
from linecaster.judgments.records import CANNOT_TELL, Verdict, by_annotator


def cohen_kappa(a: Sequence[str], b: Sequence[str]) -> float | None:
    """Cohen's kappa of two annotators' values on the same items."""
    n = len(a)
    if n == 0:
        return None
    po = sum(x == y for x, y in zip(a, b)) / n
    ca, cb = Counter(a), Counter(b)
    pe = sum(ca[k] * cb[k] for k in set(ca) | set(cb)) / (n * n)
    return None if pe == 1 else (po - pe) / (1 - pe)


def gwet_ac1(a: Sequence[str], b: Sequence[str], categories: Sequence[str]) -> float | None:
    """Gwet's AC1 of two annotators over ``categories`` (the scheme's answers, ``q`` of them)."""
    n = len(a)
    q = len(categories)
    if n == 0 or q < 2:
        return None
    po = sum(x == y for x, y in zip(a, b)) / n
    ca, cb = Counter(a), Counter(b)
    pe = sum(((ca[k] + cb[k]) / (2 * n)) * (1 - (ca[k] + cb[k]) / (2 * n)) for k in categories) / (q - 1)
    return None if pe == 1 else (po - pe) / (1 - pe)


def krippendorff_alpha(units: Sequence[Sequence[str]]) -> float | None:
    """Krippendorff's alpha for nominal values; ``units``: each item's values (one per annotator who judged it)."""
    o: Counter = Counter()
    for vals in units:
        m = len(vals)
        if m < 2:
            continue
        for i, c in enumerate(vals):
            for j, k in enumerate(vals):
                if i != j:
                    o[(c, k)] += 1 / (m - 1)
    n_c: Counter = Counter()
    for (c, _), w in o.items():
        n_c[c] += w
    n = sum(n_c.values())
    if n <= 1:
        return None
    disagree = sum(w for (c, k), w in o.items() if c != k)
    expected = sum(n_c[c] * n_c[k] for c in n_c for k in n_c if c != k)
    if expected == 0:
        return None
    return 1 - (n - 1) * disagree / expected


def fleiss_kappa(counts: np.ndarray) -> float | None:
    """Fleiss' kappa of an items x categories table of counts, each row summing to the same number of ratings."""
    counts = np.asarray(counts, dtype=float)
    if counts.ndim != 2 or len(counts) == 0:
        return None
    m = counts.sum(axis=1)
    if not np.all(m == m[0]) or m[0] < 2:
        raise ValueError("Fleiss' kappa needs the same number of ratings (two or more) of every item")
    m = m[0]
    N = len(counts)
    p = counts.sum(axis=0) / (N * m)
    P = ((counts ** 2).sum(axis=1) - m) / (m * (m - 1))
    pe = float((p ** 2).sum())
    return None if pe == 1 else float((P.mean() - pe) / (1 - pe))


def _interval(stats: list[float], level: float = 0.95) -> tuple[float | None, float | None]:
    stats = sorted(s for s in stats if s is not None and not np.isnan(s))
    if not stats:
        return None, None
    lo = int((1 - level) / 2 * len(stats))
    hi = min(len(stats) - 1, int((1 + level) / 2 * len(stats)))
    return round(stats[lo], 4), round(stats[hi], 4)


def _boot(groups: list[list[int]], fn, resamples: int, seed: int) -> tuple[float | None, float | None]:
    if not resamples or len(groups) < 2:
        return None, None
    rng = np.random.default_rng(seed)
    stats = []
    for _ in range(resamples):
        pick = rng.integers(0, len(groups), size=len(groups))
        idx = [i for g in pick for i in groups[g]]
        stats.append(fn(idx))
    return _interval(stats)


def pair(a_name: str, b_name: str, a: dict[str, Verdict], b: dict[str, Verdict], categories: list[str],
         clusters: dict[str, str], resamples: int, seed: int) -> dict:
    """Agreement of two annotators (``a`` against ``b``: ``b`` the reference of precision and recall)."""
    common = sorted(set(a) & set(b))
    both = [i for i in common if a[i].value is not None and b[i].value is not None]
    va, vb = [a[i].value for i in both], [b[i].value for i in both]
    n = len(both)
    out: dict = {"a": a_name, "b": b_name, "items": n, "without_answer": len(common) - n}
    if not n:
        return out
    by_cluster: dict[str, list[int]] = {}
    for k, i in enumerate(both):
        by_cluster.setdefault(clusters.get(i, i), []).append(k)
    groups = list(by_cluster.values())

    def sub(idx, fn):
        return fn([va[k] for k in idx], [vb[k] for k in idx])

    raw = sum(x == y for x, y in zip(va, vb)) / n
    out.update(clusters=len(groups), agreement=round(raw, 4),
               agreement_ci=_boot(groups, lambda idx: sub(idx, lambda x, y: sum(p == q for p, q in zip(x, y)) / len(x)),
                                  resamples, seed))
    k = cohen_kappa(va, vb)
    out.update(cohen_kappa=None if k is None else round(k, 4),
               cohen_kappa_ci=_boot(groups, lambda idx: sub(idx, cohen_kappa), resamples, seed))
    ac1 = gwet_ac1(va, vb, categories)
    out.update(gwet_ac1=None if ac1 is None else round(ac1, 4),
               gwet_ac1_ci=_boot(groups, lambda idx: sub(idx, lambda x, y: gwet_ac1(x, y, categories)), resamples,
                                 seed))
    table = Counter(zip(va, vb))
    values = [c for c in categories if c in set(va) | set(vb)] + sorted((set(va) | set(vb)) - set(categories))
    out["confusion"] = {x: {y: table[(x, y)] for y in values if table[(x, y)]} for x in values
                        if any(table[(x, y)] for y in values)}
    per = {}
    ca, cb = Counter(va), Counter(vb)
    for v in values:
        both_v = table[(v, v)]
        per[v] = {"a": ca[v], "b": cb[v], "both": both_v,
                  "specific_agreement": round(2 * both_v / (ca[v] + cb[v]), 4) if ca[v] + cb[v] else None,
                  "precision": round(both_v / ca[v], 4) if ca[v] else None,
                  "recall": round(both_v / cb[v], 4) if cb[v] else None}
    out["per_value"] = per
    return out


def report(verdicts: list[Verdict], task: str, annotators: list[str] | None = None, items_path: str | None = None,
           seed: int = DEFAULT_SEED, resamples: int = 2000, categories: list[str] | None = None) -> dict:
    """Every pair's agreement and the all-annotator coefficients on task ``task``."""
    ann = by_annotator(verdicts, task)
    names = annotators or sorted(ann)
    missing = [n for n in names if n not in ann]
    if missing:
        raise ValueError(f"no verdicts of {missing} on task {task}; annotators: {sorted(ann)}")
    clusters: dict[str, str] = {}
    if items_path:
        from linecaster.judgments.records import read_items

        clusters = {it.id: it.cluster or it.id for it in read_items(items_path) if it.task == task}
    if categories is None:
        try:
            from linecaster.judgments.run import task_entry

            _, _, vocabulary = task_entry(task)
            categories = [*vocabulary.values, CANNOT_TELL]
        except Exception:  # noqa: BLE001 - a task outside the catalog: the values seen
            categories = sorted({v.value for v in verdicts if v.value is not None})
    pairs = [pair(a, b, ann[a], ann[b], categories, clusters, resamples, seed)
             for i, a in enumerate(names) for b in names[i + 1:]]
    items = sorted({i for n in names for i in ann[n]})
    units = [[ann[n][i].value for n in names if i in ann[n] and ann[n][i].value is not None] for i in items]
    alpha = krippendorff_alpha(units)
    full = [u for u in units if len(u) == len(names)]
    fleiss = None
    if len(names) >= 2 and full:
        cats = sorted({v for u in full for v in u})
        fleiss = fleiss_kappa(np.array([[u.count(c) for c in cats] for u in full]))
    kinds = {n: next(iter(ann[n].values())).annotator.kind for n in names}
    return {"task": task, "annotators": [{"name": n, "kind": kinds[n], "items": len(ann[n])} for n in names],
            "krippendorff_alpha": None if alpha is None else round(alpha, 4),
            "fleiss_kappa": None if fleiss is None else round(fleiss, 4), "fleiss_items": len(full),
            "pairs": pairs}


def render(r: dict) -> str:
    """The report as text."""
    def ci(x):
        return "" if not x or x[0] is None else f" [{x[0]:.3f}, {x[1]:.3f}]"

    lines = [f"task {r['task']}: " + ", ".join(f"{a['name']} ({a['kind']}, {a['items']:,})" for a in r["annotators"]),
             f"Krippendorff's alpha (nominal): {r['krippendorff_alpha']}; Fleiss' kappa: {r['fleiss_kappa']} on "
             f"{r['fleiss_items']:,} items all judged", ""]
    for p in r["pairs"]:
        lines.append(f"{p['a']} vs {p['b']}: {p['items']:,} items" + (f" in {p.get('clusters', 0):,} clusters"
                                                                      if p["items"] else ""))
        if not p["items"]:
            continue
        lines.append(f"  agreement {p['agreement']:.3f}{ci(p['agreement_ci'])}, Cohen's kappa "
                     f"{p['cohen_kappa']}{ci(p['cohen_kappa_ci'])}, Gwet's AC1 {p['gwet_ac1']}{ci(p['gwet_ac1_ci'])}")
        lines.append(f"  per value (a / b / both; specific agreement; precision, recall of a against b):")
        for v, s in p["per_value"].items():
            lines.append(f"    {v}: {s['a']} / {s['b']} / {s['both']}; {s['specific_agreement']}; "
                         f"{s['precision']}, {s['recall']}")
        lines.append("  confusion (rows a, columns b): " + "; ".join(
            f"{x}: " + ", ".join(f"{y} {n}" for y, n in row.items()) for x, row in p["confusion"].items()))
        lines.append("")
    return "\n".join(lines)
