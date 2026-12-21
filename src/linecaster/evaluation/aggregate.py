"""Corpus rates from score records, with percentile bootstrap intervals over items."""
from __future__ import annotations

import random
from collections import defaultdict
from typing import Any
from linecaster.data.sample import DEFAULT_SEED


def _sum(row: dict, fields) -> float:
    return sum(row.get(f) or 0 for f in fields)                 # a value a row lacks (None) adds nothing


def spec(scorer_id: str, rate: str) -> tuple[tuple[str, ...], tuple[str, ...] | int]:
    """The numerator's and the denominator's values of a scorer's ``rate`` (its catalog entry's ``rates``; a
    denominator of 1: a mean)."""
    from linecaster.catalog.registry import catalog

    found = catalog().scorer(scorer_id).content["rates"][rate]
    den = found["denominator"]
    return tuple(found["numerator"]), (1 if den == 1 else tuple(den))


#: the slots whose rates are given for each text and lane (the others once: formulas, the reading order, a suite)
PER_TEXT = ("text", "element", "table")


def stem(measure: str, scorer_id: str, rate: str) -> str:
    """The name of a measure's ``rate`` (one of its scorer's): the measure alone for the scorer's main rate
    (``ScorerDoc.main_rate``), else ``<measure>_<rate>``."""
    from linecaster.catalog.registry import catalog

    return measure if rate == catalog().scorers[scorer_id][1].main_rate else f"{measure}_{rate}"


def column(name: str, slot: str, text: str | None, lane: str | None) -> str:
    """A rate's column of a scoring: ``<name>_<text>_<lane>`` for the slots of texts, elements and tables
    (``PER_TEXT``), the name alone for the others."""
    return f"{name}_{text}_{lane}" if slot in PER_TEXT else name


def rate_keys(measures: dict[str, str]):
    """Every rate of ``measures`` (measure -> scorer id): (the measure, its scorer's id, the slot, the rate's name,
    ``stem``, its numerator and denominator, ``spec``), in the measures' order."""
    from linecaster.catalog.registry import catalog

    for measure, sid in measures.items():
        content = catalog().scorer(sid).content
        for rate in content["rates"]:
            yield measure, sid, content["slot"], stem(measure, sid, rate), spec(sid, rate)


def rates(records: list[dict[str, Any]], rate: tuple, seed: int = DEFAULT_SEED, resamples: int = 1000,
          level: float = 0.95) -> dict[str, Any]:
    """The corpus (micro) rate over ``records`` (one scorer's rows of one text and lane): the summed numerator
    values over the summed denominator values (``rate``: the two tuples of value names, ``spec``; a denominator of 1
    counts the rows), and its percentile bootstrap interval over items (an item's pages drawn together):
    ``{value, lo, hi, n}`` (``n``: pages; element rows also ``elements``)."""
    numerator, denominator = rate

    def num(r: dict) -> float:
        return _sum(r, numerator)

    def den(r: dict) -> float:
        return 1 if denominator == 1 else _sum(r, denominator)

    by_item: dict[str, list[dict]] = defaultdict(list)
    for r in records:
        by_item[r.get("item_id") or r["page_id"]].append(r)
    items = sorted(by_item)
    a = b = 0.0
    for r in records:
        a += num(r)
        b += den(r)
    out = {"value": a / b if b else None, "n": len({r["page_id"] for r in records})}
    if records and records[0].get("level") == "element":
        out["elements"] = len(records)
    if resamples and items:
        rnd = random.Random(seed)
        sums = [(sum(num(r) for r in by_item[i]), sum(den(r) for r in by_item[i])) for i in items]
        stats = []
        for _ in range(resamples):
            a = b = 0.0
            for _k in range(len(items)):
                x, y = sums[rnd.randrange(len(items))]
                a += x
                b += y
            if b:
                stats.append(a / b)
        stats.sort()
        if stats:
            lo_k = int((1 - level) / 2 * len(stats))
            hi_k = min(len(stats) - 1, int((1 + level) / 2 * len(stats)))
            out.update(lo=stats[lo_k], hi=stats[hi_k])
    return out


def role_rates(pages: list[dict[str, Any]]) -> dict[str, dict[str, float | None]]:
    """Per content role, the precision and recall of the words the output puts in that role, pooled over pages
    (each page's ``roles`` as ``score_page`` gives it)."""
    tot: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0])
    for p in pages:
        for role, c in p.items():
            t = tot[role]
            t[0] += c["true"]
            t[1] += c["output"]
            t[2] += c["both"]
    return {role: {"precision": b / o if o else None, "recall": b / t if t else None}
            for role, (t, o, b) in sorted(tot.items())}
