"""Scoring a run: its page records against a ground truth's, by a benchmark, into score records and corpus rates.

``score_run(run, truth, benchmark)`` reads both folders of page records (JSON Lines, gzipped or not, or Parquet, as
linecaster's page writers write them; older formats upgraded), pairs the pages of the benchmark's page set by page
id, and scores each. A page the run lacks or failed counts as an empty output and is counted (``missing``,
``failed``); a run that lacks pages is not eligible.
"""
from __future__ import annotations

import gzip
import json
import re
import warnings
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from linecaster.data.page import Page
from linecaster.data.policy import DEFAULT_POLICY, RenderingPolicy
from linecaster.data.sample import listing_sha256
from linecaster.data.upgrade import upgrade
from linecaster.evaluation.aggregate import PER_TEXT, column, rate_keys, rates, role_rates
from linecaster.evaluation.benchmark import Benchmark
from linecaster.evaluation.metrics import score_elements, score_page
from linecaster.evaluation.slices import SLICES
from linecaster.evaluation.strata import group as strata_group, page_strata

SCORE_SCHEMA = "linecaster.score/3"


class ConventionsWarning(UserWarning):
    """A lane does not apply a normalization the ground truth declares it embodies (``score_run``'s conventions
    check)."""


def read_records(folder: str | Path) -> Iterator[dict]:
    """The stored rows (``{"schema", "id", "text", "page", "errors"?}``) of a folder of page records, upgraded."""
    folder = Path(folder)
    for f in sorted(p for p in folder.rglob("*") if p.is_file()):
        if f.name.endswith((".jsonl", ".jsonl.gz")):
            opener = gzip.open if f.name.endswith(".gz") else open
            with opener(f, "rt", encoding="utf-8") as fh:
                for line in fh:
                    if line.strip():
                        yield upgrade(json.loads(line))
        elif f.suffix == ".parquet":
            import pyarrow.parquet as pq

            for row in pq.read_table(f).to_pylist():
                for key in ("page", "errors"):
                    if isinstance(row.get(key), str):
                        row[key] = json.loads(row[key])
                yield upgrade(row)


def scorer() -> str:
    from linecaster.evaluation import scorer as named

    return named()


def _scorers(benchmark: Benchmark, *slots: str) -> list[tuple[str, str, Any]]:
    """The benchmark's measures of ``slots`` whose scorers run in this process (every kind of implementation but
    reference code): each measure with its scorer's id and the scorer."""
    from linecaster.catalog.registry import catalog
    from linecaster.evaluation.scorers import native

    bound = benchmark.bound
    return [(m, bound[m], native(bound[m])) for m in benchmark.in_slot(*slots)
            if "package" not in catalog().scorer(bound[m]).content["implementation"]]


def outside_scorers(benchmark: Benchmark) -> dict[str, list[str]]:
    """The benchmark's scorers that are reference code, by the scorer package that hosts them."""
    from linecaster.catalog.registry import catalog

    out: dict[str, list[str]] = {}
    for sid in benchmark.scorers:
        imp = catalog().scorer(sid).content["implementation"]
        if "package" in imp:
            out.setdefault(imp["package"], []).append(sid)
    return out


def record_fields(benchmark: Benchmark, policy: RenderingPolicy, run_id: str | None) -> dict[str, Any]:
    """What every score record of a scoring names: the run, the benchmark with its hash, the policy, the output
    strategy and the linecaster that scored."""
    return {"run_id": run_id, "benchmark": benchmark.ref, "benchmark_sha256": benchmark.sha256,
            "policy": policy.ref, "output": benchmark.output, "linecaster": scorer()}


def score_pair(pid: str, truth_row: dict, out_row: dict | None, benchmark: Benchmark,
               transcription: str = "ocr_new", policy: RenderingPolicy = DEFAULT_POLICY,
               run_id: str | None = None) -> tuple[list[dict], dict]:
    """One page of the benchmark scored: its ground truth's row against the run's (``None``: the run lacks it, an
    empty output). Returns the page's score records (``linecaster.score/3``: one per measure and what it compared: a
    text and lane, an element, a table, a formula, the page's reading order; each names its measure and its scorer
    with the hash)
    and its summary (``page_id``, ``item_id``, ``roles``, ``confusion``, ``missing`` and ``failed``, the slices, the
    profile, and ``prepared``: the two strings of every text and lane, when a scorer of the text slot runs
    elsewhere)."""
    from linecaster.catalog.registry import catalog

    truth_page = Page.model_validate(truth_row["page"])
    gt = truth_page.transcriptions[benchmark.dataset.transcription]
    out = None
    flags = {"missing": out_row is None, "error": None, "finish_reason": None}
    if out_row is not None:
        page = Page.model_validate(out_row["page"])
        out = page.transcriptions.get(transcription)
        if out_row.get("errors"):
            flags["error"] = "; ".join(str(e.get("error", e)) for e in out_row["errors"]) if isinstance(
                out_row["errors"], list) else str(out_row["errors"])
            out = None
        elif out is not None and out.annotators:
            flags["finish_reason"] = next((a.measurements.get("finish_reason") for a in reversed(out.annotators)
                                           if "finish_reason" in a.measurements), None)
    roles = bool(benchmark.supports.roles) and "role_words" in benchmark.summaries
    outside = any(catalog().scorer(s).content["slot"] == "text" for ids in outside_scorers(benchmark).values()
                  for s in ids)
    got = score_page(gt, out, benchmark.all_texts, benchmark.all_lanes, policy, boxes="confusion" in benchmark.summaries,
                     strategy=benchmark.output, scorers=_scorers(benchmark, "text"), prepare=outside)
    item_id = truth_page.item_id
    common = {"schema": SCORE_SCHEMA, "page_id": pid, "item_id": item_id}
    named = record_fields(benchmark, policy, run_id)

    def record(r: dict) -> dict:
        return {**common, "level": "page", **r, "scorer_sha256": catalog().scorer(r["scorer"]).sha256, **flags,
                **named}

    records = [record(r) for r in got["rows"] if benchmark.keeps(r)]
    from linecaster.evaluation.profile import page_profile
    from linecaster.evaluation.slices import page_slices

    profile = page_profile(gt, benchmark.pages.profile_language)
    summary = {"page_id": pid, "item_id": item_id, "cluster": page_cluster(truth_page, benchmark),
               "roles": got["roles"] if roles else {},
               "confusion": got.get("confusion", []), "missing": out_row is None,
               "failed": flags["error"] is not None, "slices": page_slices(gt), "profile": profile,
               "strata": page_strata(gt)}
    if outside:
        summary["prepared"] = got["prepared"]
    if (benchmark.pages.rule or {}).get("strata"):
        from linecaster.data.sample import SampleRule, stratum_of

        summary["stratum"] = stratum_of(SampleRule(strata=benchmark.pages.rule["strata"]), profile)
    if benchmark.element_metrics:
        el = score_elements(gt, out, benchmark.element_texts, benchmark.all_lanes, policy, benchmark.output,
                            benchmark.elements.settings(), benchmark.elements.tables, benchmark.elements.lane,
                            scorers=_scorers(benchmark, "element", "table", "formula", "order"),
                            matching=benchmark.elements.matching)
        records += [record(r) for r in el["rows"] if benchmark.keeps(r)]
        summary["elements"] = el["page"]
    return records, summary


def page_cluster(page: Page, benchmark: Benchmark) -> str | None:
    """The cluster the bootstrap resamples a page with: its item (its page where it names none), or with ``over:
    clusters`` its value of the benchmark's ``bootstrap.cluster`` (``linecaster.evaluation.truth.page_values``;
    ``None`` where it records none)."""
    b = benchmark.bootstrap
    if b.over == "items":
        return page.item_id or page.page_id
    from linecaster.evaluation.truth import page_values

    return page_values(page, b.cluster, benchmark.dataset.transcription, benchmark.pages.profile_language)


def clusters_of(pages: list[dict], benchmark: Benchmark) -> dict[str, str] | None:
    """Page id -> its cluster, for ``aggregate.rates`` (``None`` over items: each record's item, as it names it).
    Over clusters, a page without a cluster value and an item split over two clusters are refused: a resample would
    split what belongs together, or take a page alone that is no cluster."""
    b = benchmark.bootstrap
    if b.over == "items":
        return None
    if any("cluster" not in p for p in pages):
        raise ValueError("page summaries without their cluster (written before linecaster 0.20): score the run again "
                         "to resample clusters")
    lacking = [p["page_id"] for p in pages if p.get("cluster") is None]
    if lacking:
        raise ValueError(f"{len(lacking):,} pages have no value of {b.cluster} to resample them by (bootstrap.cluster): "
                         f"{', '.join(lacking[:5])}{' ...' if len(lacking) > 5 else ''}")
    by_item: dict[str, set[str]] = {}
    for p in pages:
        by_item.setdefault(p.get("item_id") or p["page_id"], set()).add(p["cluster"])
    split = sorted(i for i, cs in by_item.items() if len(cs) > 1)
    if split:
        raise ValueError(f"items split over two clusters of {b.cluster}: {', '.join(split[:5])}"
                         f"{' ...' if len(split) > 5 else ''}; an item's pages are resampled together")
    return {p["page_id"]: p["cluster"] for p in pages}


def _rate_keys(benchmark: Benchmark):
    """Every rate of the benchmark's measures: (the measure, its slot, the rate's name, its numerator and
    denominator; ``linecaster.evaluation.aggregate.rate_keys``)."""
    for measure, _, slot, name, rate in rate_keys(benchmark.bound):
        yield measure, slot, name, rate


def _same_scorers(records: list[dict], benchmark: Benchmark) -> None:
    """Refuse score records whose measure the benchmark binds to another scorer, or to the same one with another
    hash (a record scored by another release's entry): their rates would be reported as the benchmark's. A row of a
    scorer object given by hand (``scorer`` None) is the caller's."""
    from linecaster.catalog.registry import catalog

    c = catalog()
    want = {m: (sid, c.scorer(sid).sha256) for m, sid in benchmark.bound.items()}
    for r in records:
        m, sid = r.get("measure"), r.get("scorer")
        if m not in want or sid is None:
            continue
        got = (sid, r.get("scorer_sha256") or want[m][1])
        if got != want[m]:
            raise ValueError(f"score records of the measure {m} were scored by {got[0]} ({got[1]}); the benchmark "
                             f"binds {want[m][0]} ({want[m][1]}): score them again")


def summarize(records: list[dict], pages: list[dict], benchmark: Benchmark, warn: bool = True) -> dict[str, Any]:
    """The run's result from its pages' score records and summaries (``score_pair``'s, every page of the benchmark
    once; the rows of scorers that ran elsewhere among them): ``rates`` (rate name -> value, interval, ``n``: each
    rate of each measure, ``<measure>`` for its scorer's main rate and ``<measure>_<rate>`` for the others, then
    ``_<text>_<lane>`` for the measures of texts, elements and tables: ``linecaster.evaluation.aggregate.column``),
    ``roles`` (per
    role precision and recall), the counts ``pages_scored``, ``missing``, ``failed`` and ``eligible``,
    ``conventions`` (lane -> the ground truth's declared normalizations it does not apply, on any page: the
    conventions check; each one warned of), ``slices`` (``linecaster.evaluation.slices``: per slice its definition,
    pages and the text rates on its pages) and ``strata``."""
    b = benchmark.bootstrap
    _same_scorers(records, benchmark)
    clusters = clusters_of(pages, benchmark)

    def rated(sel: list[dict], measure: str, rate) -> dict[str, Any]:
        return rates(sel, rate, b.seed, b.resamples, b.level, benchmark.pooling(measure), clusters)

    by: dict[tuple[str, Any, Any], list[dict]] = {}
    for r in records:
        by.setdefault((r["measure"], r.get("text"), r.get("lane")), []).append(r)
    by_scorer: dict[str, list[dict]] = {}
    for r in records:
        by_scorer.setdefault(r["measure"], []).append(r)
    keys = list(_rate_keys(benchmark))
    out_rates: dict[str, Any] = {}
    for sid, slot, name, rate in keys:
        if slot in PER_TEXT:
            for text_name in benchmark.texts_of(sid):
                for ln in benchmark.lanes_of(sid):
                    sel = by.get((sid, text_name, ln), [])
                    if sel or slot == "text":
                        out_rates[column(name, slot, text_name, ln)] = rated(sel, sid, rate)
        elif by_scorer.get(sid):
            out_rates[name] = rated(by_scorer[sid], sid, rate)
    slices: dict[str, Any] = {}
    in_slice: dict[str, set[str]] = {}
    for p in pages:
        for name in p.get("slices") or ():
            in_slice.setdefault(name, set()).add(p["page_id"])
    for name in (n for n in SLICES if n in in_slice):
        ids, sl_rates = in_slice[name], {}
        for sid, slot, rate_name, rate in keys:
            if slot != "text":
                continue
            for text_name in benchmark.texts_of(sid):
                for ln in benchmark.lanes_of(sid):
                    sel = [r for r in by.get((sid, text_name, ln), []) if r["page_id"] in ids]
                    sl_rates[column(rate_name, slot, text_name, ln)] = rated(sel, sid, rate)
        slices[name] = {"definition": SLICES[name], "pages": len(ids), "rates": sl_rates}
    conventions: dict[str, list[str]] = {}
    for r in records:
        if r.get("conventions"):
            conventions[r["lane"]] = sorted(set(conventions.get(r["lane"], [])) | set(r["conventions"]))
    if warn:
        for ln, missing_n in conventions.items():
            warnings.warn(f"lane {ln}: the ground truth already applies {', '.join(missing_n)} (its conventions), "
                          f"the lane does not: the output's differences there are counted as errors",
                          ConventionsWarning, stacklevel=3)
    def first(measure: str) -> tuple:
        texts, lanes = benchmark.texts_of(measure), benchmark.lanes_of(measure)
        return (texts[0], lanes[0]) if texts and lanes else (None, None)

    strata = {**_element_strata(by, pages, benchmark, keys, first, rated),
              **_page_strata(by, pages, benchmark, keys, first, rated)}
    roles = bool(benchmark.supports.roles) and "role_words" in benchmark.summaries
    missing = sum(1 for p in pages if p.get("missing"))
    failed = sum(1 for p in pages if p.get("failed"))
    return {"records": records, "pages": pages, "rates": out_rates, "slices": slices, "strata": strata,
            "conventions": conventions,
            "roles": role_rates([p["roles"] for p in pages]) if roles else {},
            "pages_scored": len(pages), "missing": missing, "failed": failed, "eligible": missing == 0}


def _element_strata(by: dict, pages: list[dict], benchmark: Benchmark, keys: list, first, rated) -> dict:
    """The rates of the scorers of elements and tables by strata of their first text and lane's rows (``first``: a
    measure's): by role and kind always, and by the benchmark's ``strata`` (``rated``: a selection's rate, as
    ``summarize`` pools it)."""
    scored = [(sid, name, rate) for sid, slot, name, rate in keys if slot in ("element", "table")]
    if not scored:
        return {}
    by_page = {p["page_id"]: p for p in pages}
    rows = {sid: by.get((sid, *first(sid)), []) for sid in {sid for sid, _, _ in scored}}
    strata: dict[str, Any] = {}
    for dim in dict.fromkeys(["role", "kind", *benchmark.strata]):
        if dim == "slice":
            continue
        groups = {sid: strata_group(sel, dim, by_page) for sid, sel in rows.items()}
        strata[dim] = {}
        for value in sorted({v for g in groups.values() for v in g}):
            got: dict[str, Any] = {}
            seen: set[tuple] = set()
            for sid, name, rate in scored:
                sel = groups[sid].get(value, [])
                seen.update((r["page_id"], r["side"], r["index"]) for r in sel)
                if sel:
                    got[name] = rated(sel, sid, rate)
            strata[dim][value] = {"pages": len({k[0] for k in seen}), "elements": len(seen), "rates": got}
    return strata


def _page_strata(by: dict, pages: list[dict], benchmark: Benchmark, keys: list, first, rated) -> dict:
    """The text scorers' rates by the benchmark's page strata: ``slice``, recorded schemes, the page profile's
    dimensions (``profile.<dimension>``) and ``stratum``."""
    by_page = {p["page_id"]: p for p in pages}
    scored = [(sid, name, rate) for sid, slot, name, rate in keys if slot == "text"]
    out: dict[str, Any] = {}
    for dim in benchmark.strata:
        if dim in ("role", "kind", "layer", "match", "table_kind") or not scored:
            continue
        groups = {sid: strata_group(by.get((sid, *first(sid)), []), dim, by_page, element=False)
                  for sid in {sid for sid, _, _ in scored}}
        key = f"pages:{dim}"
        out[key] = {}
        for value in sorted({v for g in groups.values() for v in g}):
            got, seen = {}, set()
            for sid, name, rate in scored:
                sel = groups[sid].get(value, [])
                seen.update(r["page_id"] for r in sel)
                if sel:
                    got[name] = rated(sel, sid, rate)
            out[key][value] = {"pages": len(seen), "elements": 0, "rates": got}
    return out


def wanted_pages(benchmark: Benchmark, truths=None) -> list[str]:
    """The benchmark's page set, checked against its hash: its ids; else its sample rule (``linecaster.data.sample``)
    applied to the ground truth, ``truths`` its rows by id or the folder of its page records (a rule that
    ``stratify``s by the pages' values, ``linecaster.evaluation.truth.page_values``, or has strata rules over their profiles); else
    every ground-truth page."""
    ps = benchmark.pages
    if ps.ids is not None:
        wanted = ps.ids
    elif ps.rule is not None and truths is not None:
        wanted = _sampled(ps.rule, truths, benchmark.dataset.transcription, ps.profile_language)
    else:
        wanted = sorted(truths or ())
    if listing_sha256(wanted) != ps.sha256:
        raise ValueError(f"the ground truth's pages are not the benchmark's page set ({ps.sha256})")
    return wanted


def _sampled(rule: dict, truths, transcription: str, language: str | None = None) -> list[str]:
    from linecaster.data.page import Page
    from linecaster.data.sample import SampleRule, sample_pairs
    from linecaster.evaluation.truth import page_values, profiles, read_rows

    rows = truths.values() if isinstance(truths, dict) else read_rows(str(truths))
    pairs, strata, found = [], {}, {}
    r = SampleRule(**{k: v for k, v in rule.items() if v is not None})
    for row in rows:
        page = Page.model_validate(row["page"])
        pairs.append((page.item_id, row["id"]))
        if r.stratify:
            strata[row["id"]] = page_values(page, r.stratify, transcription, language)
        if r.strata:
            found.update(profiles([page], transcription, language))
    return [s.page_id for s in sample_pairs(pairs, r, strata if r.stratify else None,
                                            found if r.strata else None).selected]


def score_outside(records: list[dict], pages: list[dict], benchmark: Benchmark, out, truths: dict[str, dict],
                  outputs: dict[str, dict | None], transcription: str, policy: RenderingPolicy,
                  run_id: str | None, workers: int = 1) -> list[dict]:
    """The rows of the benchmark's scorers that are reference code (``linecaster.evaluation.outside``): the text
    pairs the pages' summaries hold and the page slot's export written to ``out/prepared`` (``out``: the scores
    folder; ``None``: a temporary one), in shards by the tasks that scored the pages (``outside.shards_of``), each
    scorer package run in its environment (a shard's suite up to ``workers`` at once), its rows completed as score
    records. Nothing to do, and ``[]``, for a benchmark without such scorers."""
    from linecaster.catalog.registry import catalog
    from linecaster.evaluation import outside

    packages = outside_scorers(benchmark)
    if not packages:
        return []
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(out) if out is not None else Path(tmp)
        outside.write_prepared(pages, folder / outside.PREPARED)
        exports = {catalog().scorer(s).content["settings"]["export"] for ids in packages.values() for s in ids
                   if catalog().scorer(s).content["slot"] == "page"}
        shards = outside.shards_of(pages, list(truths))
        for kind in sorted(exports):
            outside.write_export(kind, folder / outside.PREPARED, truths, outputs, benchmark, transcription, policy,
                                 shards)
        rows = outside.run_outside(packages, folder, workers)
    flags = {p["page_id"]: {"missing": bool(p.get("missing")), "error": "failed" if p.get("failed") else None,
                            "finish_reason": None} for p in pages}
    named = record_fields(benchmark, policy, run_id)
    rows = [{"schema": SCORE_SCHEMA, "measure": benchmark.measure_of(r["scorer"]), **r,
             "scorer_sha256": catalog().scorer(r["scorer"]).sha256, **flags.get(r["page_id"], {}), **named}
            for r in rows]
    return [r for r in rows if benchmark.keeps(r)]


def score_run(run: str | Path, truth: str | Path, benchmark: Benchmark, transcription: str = "ocr_new",
              policy: RenderingPolicy = DEFAULT_POLICY, run_id: str | None = None,
              out: str | Path | None = None) -> dict[str, Any]:
    """Scores the run's page records against the ground truth's, in this process (``score_pair`` for each page of
    the benchmark, the scorers that are reference code in their packages' environments (``score_outside``; ``out``:
    the scores folder their prepared comparisons are kept in), then ``summarize``); ``linecaster score`` does the
    same over many tasks. Returns ``summarize``'s result: ``records`` (score records), ``pages`` (per page:
    ``page_id``, ``item_id``, ``roles``, ``confusion``), ``rates``, ``roles``, ``pages_scored``, ``missing``,
    ``failed``, ``eligible``, ``conventions``."""
    if policy.ref != benchmark.policy:
        raise ValueError(f"the benchmark renders with {benchmark.policy}, not {policy.ref}")
    truths = {r["id"]: r for r in read_records(truth)}
    wanted = wanted_pages(benchmark, truths)
    want = set(wanted)
    outputs = {r["id"]: r for r in read_records(run) if r["id"] in want}
    return score_rows(truths, outputs, benchmark, wanted, transcription, policy, run_id, out)


def score_rows(truths: dict[str, dict], outputs: dict[str, dict | None], benchmark: Benchmark, wanted: list[str],
               transcription: str = "ocr_new", policy: RenderingPolicy = DEFAULT_POLICY, run_id: str | None = None,
               out: str | Path | None = None) -> dict[str, Any]:
    """``score_run`` on rows in memory: the ground truth's and the run's page-record rows by page id, the pages
    ``wanted`` scored in that order."""
    records, pages = [], []
    for pid in wanted:
        tr = truths.get(pid)
        if tr is None:
            raise ValueError(f"page {pid} of the page set is not in the ground truth")
        recs, summary = score_pair(pid, tr, outputs.get(pid), benchmark, transcription, policy, run_id)
        records += recs
        pages.append(summary)
    records += score_outside(records, pages, benchmark, out, {p: truths[p] for p in wanted},
                             {p: outputs.get(p) for p in wanted}, transcription, policy, run_id)
    return summarize(records, pages, benchmark)


#: a record's id near the start of its line (linecaster's writers put ``schema`` and ``id`` first)
_ID = re.compile(r'"id":\s*"((?:[^"\\]|\\.)*)"')


def truth_ids(folder: str) -> set[str]:
    """Every page id in a folder of page records (local path or fsspec URI; JSON Lines, gzipped or not), read from
    each line's start without decoding the line."""
    from datatrove.io import get_datafolder

    df = get_datafolder(folder)
    found: set[str] = set()
    for name in df.list_files(glob_pattern="**/*.jsonl*"):
        with df.open(name, "rt", compression="gzip" if name.endswith(".gz") else None, encoding="utf-8") as fh:
            for line in fh:
                m = _ID.search(line, 0, 400)
                if m:
                    found.add(json.loads(f'"{m.group(1)}"'))
    return found


def read_truth(folder: str, ids: set[str]) -> dict[str, dict]:
    """The rows of ``ids`` from a folder of page records (local path or fsspec URI; JSON Lines, gzipped or not):
    every file streamed once, only the lines of those ids decoded (the id read from the line's start)."""
    from datatrove.io import get_datafolder

    found: dict[str, dict] = {}
    if not ids:
        return found
    df = get_datafolder(folder)
    for name in sorted(df.list_files(glob_pattern="**/*.jsonl*")):
        with df.open(name, "rt", compression="gzip" if name.endswith(".gz") else None, encoding="utf-8") as fh:
            for line in fh:
                m = _ID.search(line, 0, 400)
                if m is None or json.loads(f'"{m.group(1)}"') not in ids:
                    continue
                row = upgrade(json.loads(line))
                found.setdefault(row["id"], row)
        if len(found) == len(ids):
            break
    return found


def aggregate(scores: str, truth: str, benchmark: Benchmark, transcription: str = "ocr_new",
              policy: RenderingPolicy = DEFAULT_POLICY, run_id: str | None = None,
              pages_folder: str | None = None, workers: int = 1) -> dict[str, Any]:
    """The run's result from the score files ``linecaster score``'s tasks wrote (``scores/records/*.jsonl.gz``
    and ``scores/pages/*.jsonl.gz``, local or fsspec): every page of the benchmark the run lacks scored as an empty
    output, the scorers that are reference code run in their packages' environments (``score_outside``; a scorer of
    the page slot needs ``pages_folder``, the run's page records, for its export; its shards, those of the tasks,
    run up to ``workers`` at once), then ``summarize``. Score files
    of ``linecaster.score/1`` are read as rows of linecaster's own scorers (``upgrade_scores``)."""
    from datatrove.io import get_datafolder

    df = get_datafolder(scores)

    def rows(sub: str) -> list[dict]:
        got = []
        for name in sorted(df.list_files(subdirectory=sub, glob_pattern="*.jsonl*")):
            with df.open(name, "rt", compression="gzip" if name.endswith(".gz") else None, encoding="utf-8") as fh:
                got += [json.loads(line) for line in fh if line.strip()]
        return got

    records, pages = upgrade_scores(rows("records")), rows("pages")
    wanted = wanted_pages(benchmark, truth if benchmark.pages.ids is None and benchmark.pages.rule else None)
    want = set(wanted)
    seen = {p["page_id"] for p in pages}
    records = [r for r in records if r["page_id"] in want]
    pages = [p for p in pages if p["page_id"] in want]
    lacking = [pid for pid in wanted if pid not in seen]
    truths = read_truth(truth, set(lacking))
    for pid in lacking:
        if pid not in truths:
            raise ValueError(f"page {pid} of the page set is not in the ground truth")
        recs, summary = score_pair(pid, truths[pid], None, benchmark, transcription, policy, run_id)
        records += recs
        pages.append(summary)
    order = {pid: k for k, pid in enumerate(wanted)}
    pages.sort(key=lambda p: order[p["page_id"]])
    packages = outside_scorers(benchmark)
    if packages:
        from linecaster.catalog.registry import catalog

        whole_pages = any(catalog().scorer(s).content["slot"] == "page" for ids in packages.values() for s in ids)
        if whole_pages and pages_folder is None:
            raise ValueError("a scorer of the page slot needs the run's page records (pages_folder)")
        all_truths = read_truth(truth, want) if whole_pages else {}
        outputs = read_truth(pages_folder, want) if whole_pages else {}
        records += score_outside(records, pages, benchmark, scores, {p: all_truths[p] for p in wanted if p in all_truths},
                                 {p: outputs.get(p) for p in wanted}, transcription, policy, run_id, workers)
    records.sort(key=lambda r: order[r["page_id"]])
    return summarize(records, pages, benchmark)


#: a score/1 row's values -> linecaster's own scorers whose rows hold them (``upgrade_scores``)
_PAGE_1 = {"cer": ("s", "d", "i", "h", "n"), "bag-of-words": ("words_true", "words_output", "words_both")}


def upgrade_scores(records: list[dict]) -> list[dict]:
    """Score records as ``linecaster.score/3``. Those of ``score/2`` name a scorer of linecaster 0.18: they name
    this release's scorer that computes the same numbers and the measure that keeps the old rates' names
    (``linecaster.evaluation.benchmark.SCORERS_0_18``), with the scorer's hash they were scored with. Those of
    ``score/1`` (one row per text and lane, or per element, with every measure's values) become rows of the scorers
    that hold the same values first: ``cer`` (or ``cer-codepoint``, by the row's ``unit``) and ``bag-of-words`` for a
    page row; ``element-cer`` and ``ned``, ``teds`` and ``teds-structure``, ``formula-cer`` and ``formula-ned`` for an
    element row (each with this release's scorer's hash: score/1 named none). Rows of ``score/3`` pass as they are.
    The reading order's counts of ``score/1`` are in the pages' summaries, not in rows: its rates need the pages
    scored again."""
    from linecaster.catalog.registry import catalog
    from linecaster.evaluation.benchmark import SCORERS_0_18

    out: list[dict] = []
    old = 0
    formulas: set[tuple] = set()

    def row(r: dict, sid: str, slot: str, values: dict, drop: tuple = ()) -> dict:
        keep = {k: v for k, v in r.items() if k not in _VALUES_1 and k not in drop and k not in ("scorer", "unit", "words")}
        new, measure = SCORERS_0_18[sid]
        return {**keep, "schema": SCORE_SCHEMA, "slot": slot, "measure": measure, "scorer": new,
                "scorer_sha256": catalog().scorer(new).sha256, **values, "linecaster": r.get("scorer")}

    for r in records:
        if r.get("schema") == "linecaster.score/2":
            if r["scorer"] not in SCORERS_0_18:
                raise ValueError(f"a score/2 record names {r['scorer']!r}, no scorer of linecaster 0.18")
            new, measure = SCORERS_0_18[r["scorer"]]
            got = {}
            for k, v in r.items():                 # the measure before the scorer, as this release writes them
                if k == "scorer":
                    got["measure"], got["scorer"] = measure, new
                else:
                    got[k] = v
            got["schema"] = SCORE_SCHEMA
            out.append(got)
            old += 1
            continue
        if r.get("schema") != "linecaster.score/1":
            if r.get("scorer") in SCORERS_0_18:
                raise ValueError(f"a {r.get('schema')} record names {r['scorer']!r}, a scorer id of linecaster 0.18: "
                                 f"this format names {SCORERS_0_18[r['scorer']][0]!r}")
            out.append(r)
            continue
        old += 1
        if r.get("level") != "element":
            sid = "cer-codepoint" if r.get("unit") == "codepoint" else "cer"
            out.append(row({**r, "level": "page"}, sid, "text", {k: r[k] for k in _PAGE_1["cer"]}))
            if r.get("words_true") is not None:
                counts = {k: r[k] for k in _PAGE_1["bag-of-words"]}
                counts["words_differing"] = r["words_true"] + r["words_output"] - 2 * r["words_both"]
                out.append(row({**r, "level": "page"}, "bag-of-words", "text", counts))
            continue
        edits = {k: r[k] for k in ("s", "d", "i", "h", "n", "m")}
        out.append(row(r, "element-cer", "element", edits))
        out.append(row(r, "ned", "element", edits))
        if r.get("side") == "truth" and r.get("kind") == "table" and r.get("teds") is not None:
            out.append(row(r, "teds", "table", {"teds": r["teds"]}))
            out.append(row(r, "teds-structure", "table", {"teds_s": r["teds_s"]}))
        if r.get("latex_n") is not None and (r["page_id"], r.get("index")) not in formulas:
            formulas.add((r["page_id"], r.get("index")))      # score/1 repeated a formula's counts per text and lane
            latex = {k: r[f"latex_{k}"] for k in ("s", "d", "i", "h", "n", "m")}
            out.append(row({**r, "lane": None}, "formula-cer", "formula", latex))
            out.append(row({**r, "lane": None}, "formula-ned", "formula", latex))
    first = sum(1 for r in records if r.get("schema") == "linecaster.score/1")
    if first:
        warnings.warn(f"{first:,} score records of linecaster.score/1 read as rows of linecaster's own scorers; their "
                      f"reading-order counts are not in rows (score the pages again for the reading order's "
                      f"measures)", UserWarning, stacklevel=2)
    elif old:
        warnings.warn(f"{old:,} score records of linecaster.score/2 read as score/3: their scorers of linecaster 0.18 "
                      f"by this release's ids, each under the measure that keeps its rates' names", UserWarning,
                      stacklevel=2)
    return out


#: the values a score/1 row held for all measures at once
_VALUES_1 = ("s", "d", "i", "h", "n", "m", "words_true", "words_output", "words_both", "teds", "teds_s", "latex_s",
             "latex_d", "latex_i", "latex_h", "latex_n", "latex_m")


def write_scores(records: list[dict], path: str | Path) -> Path:
    """The score records as Parquet (zstd), the file's metadata naming the linecaster that wrote it; element rows
    (``score_elements``) in ``elements.parquet`` beside it, a table of their own (their fields are not a page row's)."""
    page_rows = _uniform([r for r in records if r.get("level") != "element"])
    element_rows = _uniform([r for r in records if r.get("level") == "element"])
    _write_parquet(page_rows, path)
    if element_rows:
        text = str(path)
        sibling = text[:text.rstrip("/").rfind("/") + 1] + "elements.parquet" if "/" in text else "elements.parquet"
        _write_parquet(element_rows, sibling)
    return path


def _uniform(rows: list[dict]) -> list[dict]:
    """``rows`` with every row holding every field of any (``None`` where a scorer has no such value): the rows of
    different scorers are one table."""
    fields = list(dict.fromkeys(k for r in rows for k in r))
    return [{k: r.get(k) for k in fields} for r in rows]


def _write_parquet(rows: list[dict], path: str | Path) -> None:
    import pyarrow as pa
    import pyarrow.parquet as pq

    from linecaster.data.transcription import producer

    table = pa.Table.from_pylist(rows)
    table = table.replace_schema_metadata({**(table.schema.metadata or {}), b"linecaster": producer().encode()})
    if "://" in str(path):                                  # object storage: through fsspec
        import fsspec

        with fsspec.open(str(path), "wb") as fh:
            pq.write_table(table, fh, compression="zstd")
        return
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(table, path, compression="zstd")
