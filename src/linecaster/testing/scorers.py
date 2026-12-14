"""Checks of scorers: that a scorer's class follows the scorer API and its catalog entry (``check_scorer``), and how
scorers behave on a ground truth (``behavior``, ``linecaster scorers check``).

The equality of a native scorer with the reference its entry names (``implementation.equal_to``) is tested where
that reference can run: in the tests of the scorer package that hosts it, or in a test script with the reference's
own dependencies.
"""
from __future__ import annotations

import random
from typing import Any

from linecaster.evaluation.api import ElementGroup, FormulaPair, Order, TablePair, TextPair


def sample_comparison(slot: str):
    """A small comparison of ``slot`` for a scorer to score (``linecaster.evaluation.api``)."""
    from linecaster.data.transcription import Cell, Table

    def table(rows):
        cells = [Cell(start_row=i, end_row=i + 1, start_col=j, end_col=j + 1, text=s)
                 for i, row in enumerate(rows) for j, s in enumerate(row)]
        return Table(annotator=0, target="", num_rows=len(rows), num_cols=len(rows[0]), cells=cells)

    if slot == "text":
        return TextPair("The quick brown fox, 1850.", "The quiek brown fox 1850. Extra")
    if slot == "element":
        return ElementGroup(("The quick brown fox", "jumps over"), "The quiek brown fox jumps")
    if slot == "table":
        return TablePair(table([["Name", "Year"], ["Ship", "1850"]]), table([["Name", "Year"], ["Shop", "1850"]]))
    if slot == "formula":
        return FormulaPair("E=mc^{2}", "E=mc^2")
    if slot == "order":
        return Order((0, 2, 1, 3))
    raise ValueError(f"no sample comparison for the slot {slot!r}")


def check_scorer(scorer_id: str, scorer=None) -> Any:
    """Checks that the scorer of the catalog entry ``scorer_id`` follows the scorer API, and returns what it scored
    on ``sample_comparison`` of its slot. ``scorer``: the scorer built already (a scorer package's test builds its
    class with the entry's settings); default the entry's native or library class.

    The checks: the class fills the entry's slot; it scores the sample twice with the same result; its values are a
    mapping (the element slot: one per segment) of names to numbers, flags, strings or ``None``; every value a rate of the
    entry names is among them and is a number; and a rate's denominator is not zero on the sample."""
    from linecaster.catalog.registry import catalog
    from linecaster.evaluation.scorers import native

    content = catalog().scorer(scorer_id).content
    scorer = scorer if scorer is not None else native(scorer_id)
    assert scorer.slot == content["slot"], f"{scorer_id}: the class fills {scorer.slot!r}, the entry {content['slot']!r}"
    comparison = sample_comparison(content["slot"])
    first, second = scorer.score(comparison), scorer.score(comparison)
    assert first == second, f"{scorer_id}: two calls on one comparison differ"
    rows = first if isinstance(first, list) else [first]
    if content["slot"] == "element":
        assert isinstance(first, list) and len(first) == len(comparison.segments), \
            f"{scorer_id}: a scorer of the element slot returns one mapping per segment"
    assert rows and all(isinstance(r, dict) for r in rows), f"{scorer_id}: values are mappings"
    for r in rows:
        for name, value in r.items():
            assert value is None or isinstance(value, bool | int | float | str), \
                f"{scorer_id}: the value {name} is {type(value).__name__}, not a number, a flag or a string"
    for rate, how in content["rates"].items():
        names = [*how["numerator"], *(how["denominator"] if how["denominator"] != 1 else [])]
        for name in names:
            assert all(isinstance(r.get(name), int | float) and not isinstance(r.get(name), bool) for r in rows), \
                f"{scorer_id}: the rate {rate} needs the value {name}, a number, in every row"
        if how["denominator"] != 1:
            assert sum(r[n] for r in rows for n in how["denominator"]) > 0, \
                f"{scorer_id}: the rate {rate} has a zero denominator on the sample"
    return first


# ---------------------------------------------------------------------------------------------- behavior
def _changed_digits(text: str, rnd: random.Random, share: float) -> str:
    out = []
    for ch in text:
        if ch.isdigit() and rnd.random() < share:
            out.append(rnd.choice([d for d in "0123456789" if d != ch]))
        else:
            out.append(ch)
    return "".join(out)


def _as_output(truth_row: dict, transcription: str, change=None) -> dict:
    """A run's row whose output is the ground truth's transcription, ``change``d (a function of the copy)."""
    from linecaster.data.page import Page

    page = Page.model_validate(truth_row["page"])
    t = page.transcriptions[transcription].model_copy(deep=True)
    t.source.kind = "produced"
    if change is not None:
        change(t)
    out = Page(page_id=page.page_id, item_id=page.item_id, transcriptions={"ocr_new": t})
    return {"id": truth_row["id"], "page": out.record()}


def behavior(scorers: list[str], truth: str, benchmark_file: str, pages: int = 50, seed: int = 0,
             share: float = 0.05) -> dict[str, Any]:
    """How ``scorers`` behave on a ground truth: at most ``pages`` pages of the benchmark's page set (its texts,
    lanes, policy and matching; its own scorers replaced by ``scorers``), scored against four outputs made from the
    ground truth itself:

    * ``identical``: the ground truth as the output; every rate should be at its best value;
    * ``digits``: ``share`` of the digits changed (in lines and table cells); reports each rate's move;
    * ``rewritten``: every table's cells stored in another order with other spacing (the same table written another
      way); the rates should be those of ``identical``;
    * ``page_left_out``: the first page missing from the run; a rate should worsen, or the run not be eligible.

    Returns the rates of each, the expectations that did not hold (``problems``), and what was scored. Nothing is
    judged beyond those expectations: the report is the evaluation's to keep."""
    from linecaster.catalog import yamlio
    from linecaster.catalog.registry import catalog, rendering_policy
    from linecaster.data.transcription import producer
    from linecaster.evaluation.benchmark import read_benchmark
    from linecaster.evaluation.run import read_truth, score_rows, wanted_pages

    bench = read_benchmark(yamlio.read(benchmark_file))
    bench = bench.model_copy(update={"scorers": list(scorers), "scoring": None})
    bench = type(bench).model_validate(bench.model_dump(mode="json", by_alias=True))
    wanted = wanted_pages(bench, truth if bench.pages.ids is None and bench.pages.rule else None)[:pages]
    truths = read_truth(truth, set(wanted))
    wanted = [p for p in wanted if p in truths]
    bench.pages.ids, bench.pages.rule = None, None          # the pages checked, not the whole page set
    name = bench.dataset.transcription
    policy = rendering_policy(bench.policy)
    rnd = random.Random(seed)

    def digits(t) -> None:
        for ln in t.lines:
            if ln.reading is not None:
                ln.reading.text = _changed_digits(ln.reading.text, rnd, share)
        for tb in t.tables:
            for c in tb.cells:
                c.text = _changed_digits(c.text or "", rnd, share)

    def rewritten(t) -> None:
        for tb in t.tables:
            tb.cells = list(reversed(tb.cells))
            for c in tb.cells:
                c.text = "  ".join((c.text or "").split()) + " " if c.text else c.text

    def scored(outputs: dict) -> dict:
        from linecaster.data.sample import listing_sha256

        bench.pages.sha256 = listing_sha256(wanted)
        got = score_rows(truths, outputs, bench, wanted, policy=policy)
        return {"rates": {k: v["value"] for k, v in got["rates"].items()}, "missing": got["missing"],
                "eligible": got["eligible"]}

    cases = {
        "identical": scored({p: _as_output(truths[p], name) for p in wanted}),
        "digits": scored({p: _as_output(truths[p], name, digits) for p in wanted}),
        "rewritten": scored({p: _as_output(truths[p], name, rewritten) for p in wanted}),
        "page_left_out": scored({p: _as_output(truths[p], name) for p in wanted[1:]}),
    }
    better = {}
    for sid in scorers:
        for rate, how in catalog().scorer(sid).content["rates"].items():
            better[rate] = how["better"]

    def direction(key: str) -> str:
        return next((b for rate, b in sorted(better.items(), key=lambda kv: -len(kv[0])) if key == rate or
                     key.startswith(rate + "_")), "lower")

    problems = []
    base = cases["identical"]["rates"]
    for key, value in base.items():
        if value is None:
            continue
        best = 1.0 if direction(key) == "higher" else 0.0
        if abs(value - best) > 1e-9:
            problems.append(f"identical: {key} is {value:.6f}, not {best:g}")
        other = cases["rewritten"]["rates"].get(key)
        if other is not None and abs(other - value) > 1e-9:
            problems.append(f"rewritten: {key} is {other:.6f}, not the identical output's {value:.6f}")
    left = cases["page_left_out"]
    worse = [k for k, v in left["rates"].items() if v is not None and base.get(k) is not None and (
        v < base[k] - 1e-12 if direction(k) == "higher" else v > base[k] + 1e-12)]
    if len(wanted) > 1 and not worse and left["eligible"]:
        problems.append("page_left_out: no rate worsened and the run is eligible")
    moved = {k: (cases["digits"]["rates"].get(k) or 0) - (v or 0) for k, v in base.items() if v is not None}
    return {"schema": "linecaster.scorer-check/1", "producer": producer(), "truth": str(truth),
            "benchmark": bench.ref, "scorers": [{"id": s, "sha256": catalog().scorer(s).sha256} for s in scorers],
            "pages": len(wanted), "seed": seed, "share_of_digits_changed": share, "cases": cases,
            "moved_by_digits": moved, "problems": problems}


def render_behavior(report: dict[str, Any]) -> str:
    """A behavior report as text: per rate its value on each output and its move by the changed digits, then the
    expectations that did not hold."""
    cases = report["cases"]
    keys = sorted(cases["identical"]["rates"])
    out = [f"scorers {', '.join(s['id'] for s in report['scorers'])} on {report['pages']} pages of {report['truth']}",
           f"{'rate':40s}{'identical':>11s}{'digits':>11s}{'moved':>11s}{'rewritten':>11s}{'page out':>11s}"]

    def cell(v) -> str:
        return f"{v:11.4f}" if isinstance(v, int | float) else f"{'-':>11s}"

    for k in keys:
        out.append(f"{k:40s}" + cell(cases["identical"]["rates"].get(k)) + cell(cases["digits"]["rates"].get(k))
                   + cell(report["moved_by_digits"].get(k)) + cell(cases["rewritten"]["rates"].get(k))
                   + cell(cases["page_left_out"]["rates"].get(k)))
    out.append(f"page left out: missing {cases['page_left_out']['missing']}, "
               f"{'eligible' if cases['page_left_out']['eligible'] else 'not eligible'}")
    out += [f"problem: {p}" for p in report["problems"]] or ["every expectation held"]
    return "\n".join(out)


__all__ = ["behavior", "check_scorer", "render_behavior", "sample_comparison"]
