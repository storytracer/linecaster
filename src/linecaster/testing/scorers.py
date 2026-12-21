"""Checks of scorers: that a scorer's class follows the scorer API and its catalog entry (``check_scorer``), and how
scorers behave on a ground truth (``behavior``, ``linecaster scorers check``).

The equality of an optimization with what its entry names (``implementation.equal_to``) is tested where
that reference can run: in the tests of the scorer package that hosts it, or in a test script with the reference's
own dependencies.
"""
from __future__ import annotations

import random
from typing import Any

from linecaster.evaluation.api import ElementGroup, FormulaPair, Order, TablePair, TextPair
from linecaster.data.sample import DEFAULT_SEED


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
    class with the entry's settings); default the entry's own class.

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


def _as_text(truth_row: dict, transcription: str, text: str) -> dict:
    """A run's row whose output is ``text`` read as lines: a model's completion, without regions."""
    from linecaster.data.page import Page
    from linecaster.data.transcription import Annotator, Source, Transcription

    page = Page.model_validate(truth_row["page"])
    t = Transcription(source=Source(kind="produced"))
    a = t.add_annotator(Annotator(step="recognition", name="scorers-check"))
    for i, s in enumerate(text.split("\n")):
        t.add_line(a, f"l{i}", text=s)
    out = Page(page_id=page.page_id, item_id=page.item_id, transcriptions={"ocr_new": t})
    return {"id": truth_row["id"], "page": out.record()}


#: the ways a probe writes one table of a page written as text
TABLE_FORMS = ("compact", "pretty", "header", "pipe")
#: the ways a probe writes one display formula of a page written as text
FORMULA_FORMS = ("dollars", "brackets", "dollar", "parentheses")


def table_form(html: str, form: str) -> str:
    """A table written as compact HTML (``linecaster.evaluation.omnidocbench.table_html``) in another form:
    ``pretty`` (a tag a line, indented), ``header`` (its first row in ``thead`` as ``th``, the others in ``tbody``),
    ``pipe`` (a pipe table, bars in cells escaped; a table with a spanning cell, which a pipe table cannot write,
    stays compact)."""
    import re

    if form == "compact":
        return html
    if form == "pretty":
        return re.sub(r"(<tr>|</tr>|</table>)", r"\n\1", re.sub(r"(<t[dh][ >])", r"\n  \1", html))
    rows = re.findall(r"<tr>(.*?)</tr>", html, re.S)
    if form == "header":
        if len(rows) < 2:
            return html
        head = re.sub(r"<(/?)td", r"<\1th", rows[0])
        return (f"<table><thead><tr>{head}</tr></thead><tbody>" + "".join(f"<tr>{r}</tr>" for r in rows[1:])
                + "</tbody></table>")
    if form == "pipe":
        import html as entities

        if "span=" in html or len(rows) < 2:
            return html
        cells = [[entities.unescape(c).replace("|", "\\|") for c in re.findall(r"<t[dh]>(.*?)</t[dh]>", r, re.S)]
                 for r in rows]
        width = max(len(r) for r in cells)
        if any(len(r) != width for r in cells) or any("\n" in c for r in cells for c in r):
            return html
        lines = ["| " + " | ".join(r) + " |" for r in cells]
        return "\n".join([lines[0], "|" + "---|" * width, *lines[1:]])
    raise ValueError(f"unknown table form {form!r}; known: {', '.join(TABLE_FORMS)}")


def formula_form(latex: str, form: str) -> str:
    """A display formula in one of the four delimiter forms: ``dollars`` (``$$…$$``), ``brackets`` (``\\[…\\]``),
    ``dollar`` (``$…$`` on a line of its own) or ``parentheses`` (``\\(…\\)``), on one line."""
    one = " ".join(latex.split())
    return {"dollars": f"$${one}$$", "brackets": f"\\[{one}\\]", "dollar": f"${one}$",
            "parentheses": f"\\({one}\\)"}[form]


def _rewritten(markdown: str, table: str = "compact", formula: str = "dollars") -> str:
    """A page written as Markdown (``prediction_markdown``) with its tables and display formulas in other forms."""
    blocks = []
    for block in markdown.split("\n\n"):
        if block.startswith("<table>") and block.endswith("</table>"):
            block = table_form(block, table)
        elif block.startswith("$$\n") and block.endswith("\n$$"):
            block = formula_form(block[3:-3], formula)
        blocks.append(block)
    return "\n\n".join(blocks)


def behavior(scorers: list[str], truth: str, benchmark_file: str, pages: int = 50, seed: int = DEFAULT_SEED,
             share: float = 0.05, dots: int = 2000) -> dict[str, Any]:
    """How ``scorers`` behave on a ground truth: at most ``pages`` pages of the benchmark's page set (its texts,
    lanes, policy and matching; its own scorers replaced by ``scorers``), scored against outputs made from the
    ground truth itself:

    * ``identical``: the ground truth's records as the output; every rate should be at its best value;
    * ``digits``: ``share`` of the digits changed (in lines and table cells); reports each rate's move;
    * ``rewritten``: every table's cells stored in another order with other spacing (the same table written another
      way); the rates should be those of ``identical``;
    * ``page_left_out``: the first page missing from the run; a rate should worsen, or the run not be eligible;
    * ``as_text``: the ground truth written as text (Markdown: a heading as ``#``, a table as HTML, a display
      formula in ``$$``; no regions), as a model that returns text writes a page; the rates of tables, formulas and
      the reading order should be at their best. The rates of texts and elements are reported without an
      expectation: a text's lines are elements of their own there, and markup counts in a lane that keeps it;
    * ``table_<form>`` (``TABLE_FORMS``): that text with every table as compact HTML, pretty-printed HTML, HTML with
      a header (``thead``, ``th``) and as a pipe table; the tables' rates should be the same in all four;
    * ``formula_<form>`` (``FORMULA_FORMS``): that text with every display formula in ``$$…$$``, ``\\[…\\]``,
      ``$…$`` and ``\\(…\\)``; the rates of formulas and elements should be the same in all four;
    * ``dots``: the ground truth's records with a paragraph of ``dots`` dots appended to each page; no expectation: the
      report names the rates that see it (``dots_seen_by``), so that one knows which lanes a run of filler shows in.

    Returns the rates of each, the expectations that did not hold (``problems``), and what was scored. Nothing is
    judged beyond those expectations: the report is the evaluation's to keep."""
    from linecaster.catalog import yamlio
    from linecaster.catalog.registry import catalog, rendering_policy
    from linecaster.data.page import Page
    from linecaster.data.transcription import producer
    from linecaster.evaluation.benchmark import read_benchmark
    from linecaster.evaluation.omnidocbench import prediction_markdown
    from linecaster.evaluation.run import read_truth, score_rows, wanted_pages

    bench = read_benchmark(yamlio.read(benchmark_file))
    # each scorer under the measure the benchmark binds it to, with its pooling; else under its id with underscores,
    # pooled micro (the behavior compares outputs of one ground truth, not poolings)
    measures = {}
    for sid in scorers:
        bound = bench.measure_of(sid) if sid in bench.scorers else None
        measures[bound or sid.replace("-", "_")] = {"scorer": sid,
                                                   "pooling": bench.pooling(bound) if bound else "micro"}
    bench = bench.model_copy(update={"measures": measures, "scoring": None})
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

    def dotted(t) -> None:
        a = t.lines[-1].annotator if t.lines else 0
        region = None
        if t.regions:                                        # a paragraph of its own, last in the reading order
            region = "scorers_check_dots"
            t.add_region(a, region, role="paragraph")
            ordered = t.order("regions")
            if ordered is not None:
                ordered.regions.append(region)
        t.add_line(a, "scorers_check_dots_l0", region=region, text="." * dots)
        ordered = t.order("lines")
        if ordered is not None:
            ordered.lines.append("scorers_check_dots_l0")
            if ordered.rows:
                ordered.rows.append(max(ordered.rows) + 1)

    def scored(outputs: dict) -> dict:
        got = score_rows(truths, outputs, bench, wanted, policy=policy)
        return {"rates": {k: v["value"] for k, v in got["rates"].items()}, "missing": got["missing"],
                "eligible": got["eligible"]}

    markdown = {p: prediction_markdown(Page.model_validate(truths[p]["page"]).transcriptions[name], policy,
                                       bench.elements.tables) for p in wanted}

    def written(table: str = "compact", formula: str = "dollars") -> dict:
        return scored({p: _as_text(truths[p], name, _rewritten(markdown[p], table, formula)) for p in wanted})

    cases = {
        "identical": scored({p: _as_output(truths[p], name) for p in wanted}),
        "digits": scored({p: _as_output(truths[p], name, digits) for p in wanted}),
        "rewritten": scored({p: _as_output(truths[p], name, rewritten) for p in wanted}),
        "page_left_out": scored({p: _as_output(truths[p], name) for p in wanted[1:]}),
        "dots": scored({p: _as_output(truths[p], name, dotted) for p in wanted}),
        "as_text": written(),
        **{f"table_{form}": written(table=form) for form in TABLE_FORMS},
        **{f"formula_{form}": written(formula=form) for form in FORMULA_FORMS},
    }
    from linecaster.evaluation.aggregate import stem

    better, slot_of = {}, {}
    for measure, sid in ((m, spec["scorer"]) for m, spec in measures.items()):
        content = catalog().scorer(sid).content
        for rate, how in content["rates"].items():
            name = stem(measure, sid, rate)
            better[name], slot_of[name] = how["better"], content["slot"]
    by_length = sorted(better, key=len, reverse=True)

    def rate_of(key: str) -> str | None:
        return next((rate for rate in by_length if key == rate or key.startswith(rate + "_")), None)

    def direction(key: str) -> str:
        return better.get(rate_of(key), "lower")

    def slot(key: str) -> str | None:
        return slot_of.get(rate_of(key))

    def best(key: str) -> float:
        return 1.0 if direction(key) == "higher" else 0.0

    problems = []
    base = cases["identical"]["rates"]
    for key, value in base.items():
        if value is None:
            continue
        if abs(value - best(key)) > 1e-9:
            problems.append(f"identical: {key} is {value:.6f}, not {best(key):g}")
        other = cases["rewritten"]["rates"].get(key)
        if other is not None and abs(other - value) > 1e-9:
            problems.append(f"rewritten: {key} is {other:.6f}, not the identical output's {value:.6f}")
    left = cases["page_left_out"]
    worse = [k for k, v in left["rates"].items() if v is not None and base.get(k) is not None and (
        v < base[k] - 1e-12 if direction(k) == "higher" else v > base[k] + 1e-12)]
    if len(wanted) > 1 and not worse and left["eligible"]:
        problems.append("page_left_out: no rate worsened and the run is eligible")
    for key, value in cases["as_text"]["rates"].items():
        if slot(key) in ("table", "formula", "order") and value is not None and abs(value - best(key)) > 1e-9:
            problems.append(f"as_text: {key} is {value:.6f}, not {best(key):g}")
    for forms, prefix, slots in ((TABLE_FORMS, "table", ("table",)), (FORMULA_FORMS, "formula", ("formula", "element"))):
        first = cases[f"{prefix}_{forms[0]}"]["rates"]
        for form in forms[1:]:
            for key, value in cases[f"{prefix}_{form}"]["rates"].items():
                if slot(key) in slots and value is not None and first.get(key) is not None \
                        and abs(value - first[key]) > 1e-9:
                    problems.append(f"{prefix}_{form}: {key} is {value:.6f}, as {forms[0]} {first[key]:.6f}")
    moved = {k: (cases["digits"]["rates"].get(k) or 0) - (v or 0) for k, v in base.items() if v is not None}
    seen = {k: (cases["dots"]["rates"].get(k) or 0) - (v or 0) for k, v in base.items() if v is not None}
    return {"schema": "linecaster.scorer-check/1", "producer": producer(), "truth": str(truth),
            "benchmark": bench.ref, "scorers": [{"id": s, "sha256": catalog().scorer(s).sha256} for s in scorers],
            "pages": len(wanted), "seed": seed, "share_of_digits_changed": share, "dots": dots, "cases": cases,
            "moved_by_digits": moved, "moved_by_dots": seen,
            "dots_seen_by": sorted(k for k, v in seen.items() if abs(v) > 1e-9), "problems": problems}


def render_behavior(report: dict[str, Any]) -> str:
    """A behavior report as text: per rate its value on each output and its moves by the changed digits and the
    appended dots, the rates over the forms of tables and formulas, then the expectations that did not hold."""
    cases = report["cases"]
    keys = sorted(cases["identical"]["rates"])
    width = max([len(k) for k in keys] + [4]) + 2

    def cell(v) -> str:
        return f"{v:10.4f}" if isinstance(v, int | float) else f"{'-':>10s}"

    def table(columns: list[tuple[str, dict]]) -> list[str]:
        lines = [f"{'rate':{width}s}" + "".join(f"{name:>10s}" for name, _ in columns)]
        for k in keys:
            lines.append(f"{k:{width}s}" + "".join(cell(values.get(k)) for _, values in columns))
        return lines

    out = [f"scorers {', '.join(s['id'] for s in report['scorers'])} on {report['pages']} pages of {report['truth']}",
           "", "the ground truth's records as the output, changed:",
           *table([("identical", cases["identical"]["rates"]), ("digits", cases["digits"]["rates"]),
                   ("moved", report["moved_by_digits"]), ("rewritten", cases["rewritten"]["rates"]),
                   ("page out", cases["page_left_out"]["rates"]), ("dots", cases["dots"]["rates"]),
                   ("moved", report["moved_by_dots"])]),
           f"page left out: missing {cases['page_left_out']['missing']}, "
           f"{'eligible' if cases['page_left_out']['eligible'] else 'not eligible'}",
           f"{report['dots']} dots appended to each page are seen by: {', '.join(report['dots_seen_by']) or 'no rate'}",
           "", "the ground truth written as text (Markdown), its tables in four forms:",
           *table([("as text", cases["as_text"]["rates"]), *((f, cases[f"table_{f}"]["rates"]) for f in TABLE_FORMS)]),
           "", "its display formulas in four forms:",
           *table([(f[:10], cases[f"formula_{f}"]["rates"]) for f in FORMULA_FORMS]), ""]
    out += [f"problem: {p}" for p in report["problems"]] or ["every expectation held"]
    return "\n".join(out)


__all__ = ["FORMULA_FORMS", "TABLE_FORMS", "behavior", "check_scorer", "formula_form", "render_behavior",
           "sample_comparison", "table_form"]
