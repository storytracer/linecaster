"""A review sample of judged items, drawn by a sampling design (``linecaster.data.sampling``) that is generated from
the judge's verdicts, so that every reviewed item has a declared inclusion probability and the people's verdicts
can speak for all judged items (``linecaster.judgments.estimate``).

The design (``review_design``):

* **population**: the task's items the judge gave a verdict, one row each (the item's id as the page, its cluster);
* **strata**, the first rule that holds: ``disagree`` (the judge and another annotator, ``versus``, gave different
  values), then one stratum per value of the judge (``value-<v>``, ``cannot_tell`` among them: two orders that
  disagreed), and ``no-answer``;
* **sizes**: half of the total proportional to the strata's items, half by Neyman allocation with each stratum's
  spread estimated from the judge's confidence (``sqrt(mean(c (1 - c)))``; 1/2 for ``disagree`` and where no
  confidence is known), every stratum at least ``min_per_stratum`` items or all it has (a census), the rest scaled
  to the total;
* **sets**: one per stratum, each from its own stratum, at most ``per_cluster`` items of one cluster (raised where a
  stratum cannot be filled otherwise), in the order of ``sha256`` of the seed and the item's id; the review takes
  each set's items in that order, the strata named ``first`` (and ``disagree``) first, so any prefix of a set is a
  random sample of its stratum.

The draw record (``draw.parquet``, ``draw.yaml``, ``design.yaml``) holds every item's set, stratum, weighting cell
and inclusion probability; the population table it was drawn from is written beside it (``population.parquet``).
"""
from __future__ import annotations

import math
from pathlib import Path

from linecaster.data.sample import DEFAULT_SEED
from linecaster.judgments.records import CANNOT_TELL, JudgmentItem, Verdict, by_annotator

DISAGREE, NO_ANSWER = "disagree", "no-answer"


def stratum_name(value: str | None) -> str:
    return NO_ANSWER if value is None else f"value-{value.replace('_', '-')}"


def population(items: list[JudgmentItem], verdicts: list[Verdict], task: str, judge: str,
               versus: str | None = None) -> list[dict]:
    """One row per item of ``task`` the judge has a verdict on: id, cluster, the judge's value and confidence, and
    a boolean column per stratum."""
    ann = by_annotator(verdicts, task)
    if judge not in ann:
        raise ValueError(f"no verdicts of {judge!r} on task {task}; annotators: {sorted(ann)}")
    if versus is not None and versus not in ann:
        raise ValueError(f"no verdicts of {versus!r} on task {task}; annotators: {sorted(ann)}")
    rows = []
    for it in items:
        if it.task != task or it.id not in ann[judge]:
            continue
        v = ann[judge][it.id]
        other = ann[versus].get(it.id) if versus else None
        rows.append({"item_id": it.id, "cluster": it.cluster or it.id, "value": v.value,
                     "confidence": v.confidence, "versus": other.value if other else None,
                     DISAGREE: bool(other is not None and other.value != v.value)})
    strata = [stratum_name(r["value"]) for r in rows]
    for name in sorted(set(strata)):
        for r, s in zip(rows, strata):
            r[name] = s == name
    return rows


def allocate(counts: dict[str, int], spread: dict[str, float], total: int, minimum: int) -> dict[str, int]:
    """Sizes per stratum: half proportional, half Neyman (``counts`` times ``spread``), each at least ``minimum``
    or its count, at most its count, summing to ``total`` (or to all items, if fewer)."""
    N = sum(counts.values())
    total = min(total, N)
    ns = sum(counts[h] * spread[h] for h in counts) or 1.0
    want = {h: total * (0.5 * counts[h] / N + 0.5 * counts[h] * spread[h] / ns) for h in counts}
    floor = {h: min(counts[h], minimum) for h in counts}
    fixed: dict[str, int] = {}
    free = dict(want)
    while True:                       # strata whose share is under their floor (or over their count) are fixed
        budget = total - sum(fixed.values())
        scale = budget / sum(free.values()) if free and sum(free.values()) else 0.0
        moved = False
        for h in list(free):
            x = free[h] * scale
            if x < floor[h] or x > counts[h]:
                fixed[h] = floor[h] if x < floor[h] else counts[h]
                del free[h]
                moved = True
        if not moved:
            break
    budget = total - sum(fixed.values())
    scale = budget / sum(free.values()) if free and sum(free.values()) else 0.0
    out = dict(fixed)
    raw = {h: free[h] * scale for h in free}
    out.update({h: int(math.floor(x)) for h, x in raw.items()})
    left = total - sum(out.values())
    for h in sorted(raw, key=lambda h: (-(raw[h] - math.floor(raw[h])), h)):
        if left <= 0:
            break
        if out[h] < counts[h]:
            out[h] += 1
            left -= 1
    return {h: out[h] for h in counts}


def review_design(rows: list[dict], total: int, seed: int, per_cluster: int = 3, min_per_stratum: int = 30,
                  first: list[str] | None = None, task: str = "", judge: str = "", versus: str | None = None) -> dict:
    """The sampling design (``linecaster.sampling-design/1``) of a review sample of ``rows`` (``population``)."""
    names = [DISAGREE] if any(r[DISAGREE] for r in rows) else []
    names += sorted({stratum_name(r["value"]) for r in rows if not r[DISAGREE]},
                    key=lambda s: (s == NO_ANSWER, s))
    stratum = {}
    for r in rows:
        stratum[r["item_id"]] = DISAGREE if r[DISAGREE] else stratum_name(r["value"])
    counts = {h: sum(1 for r in rows if stratum[r["item_id"]] == h) for h in names}
    spread = {}
    for h in names:
        cs = [r["confidence"] for r in rows if stratum[r["item_id"]] == h and r["confidence"] is not None]
        spread[h] = 0.5 if h in (DISAGREE, NO_ANSWER, stratum_name(CANNOT_TELL)) or not cs else max(
            0.05, math.sqrt(sum(c * (1 - c) for c in cs) / len(cs)))
    sizes = allocate(counts, spread, total, min_per_stratum)
    order = [DISAGREE] if DISAGREE in names else []
    order += [h for h in (first or []) if h in names and h not in order]
    order += [h for h in names if h not in order]
    rules = []
    for h in names:
        where = {h: True} if h == DISAGREE else {DISAGREE: False, h: True}
        why = (f"the judge {judge} and {versus} gave different values: the items a review decides most"
               if h == DISAGREE else f"the judge's value {h.removeprefix('value-')}"
               if h != NO_ANSWER else "the judge gave no usable answer")
        rules.append({"name": h, "where": where, "why": why})
    sets = [{"name": h, "from": [h], "size": sizes[h],
             "per_cluster": {"limit": per_cluster, "raise_to_fill": True,
                             "why": "spread over many clusters: the number of clusters decides the precision"},
             "when_short": "take-all",
             "why": f"stratum {h}: {counts[h]} items, spread {spread[h]:.3f}; half proportional, half Neyman, "
                    f"at least {min_per_stratum} or all"} for h in order]
    return {"schema": "linecaster.sampling-design/1", "id": f"review-{task}" if task else "review",
            "description": f"A review sample of the items of task {task} judged by {judge}, stratified by its "
                           "verdict" + (f", the disagreements with {versus} first" if versus else ""),
            "seed": seed,
            "population": {"page": "item_id", "cluster": "cluster",
                           "keep": ["value", "confidence", "versus"],
                           "why": "every item the judge gave a verdict, one row each"},
            "order": {"key": "{seed}\t{page}", "why": "a fixed random order per item, from the seed"},
            "strata": {"rules": rules, "otherwise": "other", "why": "by the judge's verdict: the people's verdicts "
                       "per verdict correct the judge (stratified prediction-powered inference)"},
            "allocation": {"total": sum(sizes.values()), "why": "half proportional, half Neyman, a floor per stratum"},
            "sets": sets}


def draw_review(items: list[JudgmentItem], verdicts: list[Verdict], task: str, judge: str, out: str | Path, total: int,
                seed: int = DEFAULT_SEED, versus: str | None = None, per_cluster: int = 3, min_per_stratum: int = 30,
                first: list[str] | None = None) -> dict:
    """Draw a review sample and write its record into ``out``; returns the manifest."""
    import pyarrow as pa
    import pyarrow.parquet as pq

    from linecaster.catalog import yamlio
    from linecaster.data.sampling import Design, draw, write_draw

    rows = population(items, verdicts, task, judge, versus)
    if not rows:
        raise ValueError(f"no items of task {task} with a verdict of {judge}")
    spec = review_design(rows, total, seed, per_cluster, min_per_stratum, first, task, judge, versus)
    design = Design.model_validate(spec)
    result = draw(design, rows, None)
    out = Path(out)
    write_draw(out, result, yamlio.dump(spec))
    pq.write_table(pa.Table.from_pylist(rows), out / "population.parquet")
    return result.manifest()
