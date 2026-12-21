"""Corpus rates from score records, pooled over rows or as a mean of the pages' rates, with percentile bootstrap
intervals over clusters of pages (items, by default)."""
from __future__ import annotations

import random
from collections import defaultdict
from collections.abc import Callable, Mapping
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


#: how a rate pools its rows (``rates``): ``micro``, the summed numerators over the summed denominators of all rows;
#: ``macro``, the mean of the pages' rates (each page whose denominator is not zero once)
POOLINGS = ("micro", "macro")


def cluster_key(record: dict[str, Any]) -> str:
    """A record's cluster when the bootstrap resamples items: its item (its page where it names none)."""
    return record.get("item_id") or record["page_id"]


def rates(records: list[dict[str, Any]], rate: tuple, seed: int = DEFAULT_SEED, resamples: int = 1000,
          level: float = 0.95, *, pooling: str,
          cluster_of: Mapping[str, str] | Callable[[dict], str] | None = None) -> dict[str, Any]:
    """The corpus rate over ``records`` (one measure's rows of one text and lane), pooled by ``pooling``
    (``POOLINGS``): ``micro``, the summed numerator values over the summed denominator values (``rate``: the two
    tuples of value names, ``spec``; a denominator of 1 counts the rows); ``macro``, the mean of the pages' rates,
    each page whose denominator is not zero once. With its percentile bootstrap interval over clusters, each drawn
    with all its rows: ``cluster_of`` maps a page id to its cluster, or is a function of a record (default: the
    record's item, ``cluster_key``). Returns ``{value, lo, hi, n}`` (``n``: the pages pooled: with rows, or for
    ``macro`` the pages in the mean, those with a denominator; element rows also ``elements``)."""
    if pooling not in POOLINGS:
        raise ValueError(f"pooling {pooling!r}: one of {', '.join(POOLINGS)}")
    numerator, denominator = rate
    if cluster_of is None:
        key = cluster_key
    elif callable(cluster_of):
        key = cluster_of
    else:
        clusters = cluster_of

        def key(r: dict) -> str:
            return clusters[r["page_id"]]

    def num(r: dict) -> float:
        return _sum(r, numerator)

    def den(r: dict) -> float:
        return 1 if denominator == 1 else _sum(r, denominator)

    by_cluster: dict[str, list[dict]] = defaultdict(list)
    for r in records:
        by_cluster[key(r)].append(r)
    clusters_ = sorted(by_cluster)
    out: dict[str, Any] = {"n": len({r["page_id"] for r in records})}
    if pooling == "micro":
        a = b = 0.0
        for r in records:
            a += num(r)
            b += den(r)
        out = {"value": a / b if b else None, **out}
        parts = [(sum(num(r) for r in by_cluster[c]), sum(den(r) for r in by_cluster[c])) for c in clusters_]
    else:
        def page_rates(rows: list[dict]) -> list[float]:
            pages: dict[str, list[float]] = {}
            for r in rows:
                got = pages.setdefault(r["page_id"], [0.0, 0.0])
                got[0] += num(r)
                got[1] += den(r)
            return [x / y for x, y in pages.values() if y]

        every = page_rates(records)
        out = {"value": sum(every) / len(every) if every else None, "n": len(every)}
        parts = []
        for c in clusters_:
            got = page_rates(by_cluster[c])
            parts.append((sum(got), len(got)))
    if records and records[0].get("level") == "element":
        out["elements"] = len(records)
    if resamples and clusters_:
        rnd = random.Random(seed)
        stats = []
        for _ in range(resamples):
            a = b = 0.0
            for _k in range(len(clusters_)):
                x, y = parts[rnd.randrange(len(clusters_))]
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
