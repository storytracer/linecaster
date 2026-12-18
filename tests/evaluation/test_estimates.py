"""Estimates from a draw record (``linecaster.evaluation.estimates``): design weights per weighting cell, a census
without sampling error, a stratum from the set that targets it with the pages earlier sets took counted once, the
weights taken again over measured pages, the same resamples for every system, and a sentence that says which pages
a number speaks for."""
import random

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from linecaster.data.sampling import Design, draw
from linecaster.evaluation.estimates import estimate, estimates, plan, standard_targets

#: one large title (easy pages), a few middling and many small ones (written for these tests)
SIZES = {"big": 400, "mid": 80, **{f"small-{i:02d}": 10 + 2 * i for i in range(25)}}


def population() -> list[dict]:
    r = random.Random(5)
    rows = []
    for cluster, n in SIZES.items():
        hard = 0.02 if cluster == "big" else 0.08 + 0.002 * len(cluster)
        for j in range(n):
            chars = r.randint(500, 2500)
            rows.append({"page_id": f"{cluster}_{j:04d}", "title": cluster, "table": r.random() < 0.06,
                         "chars": chars, "errors": round(chars * hard * r.uniform(0.5, 1.5))})
    return rows


def design(cap: int | None = 30) -> Design:
    core = {"name": "core", "from": "all", "size": {"share": "1/2"}, "why": "headline"}
    if cap:
        core["per_cluster"] = {"limit": cap, "why": "no title dominates"}
    return Design.model_validate({
        "schema": "linecaster.sampling-design/1", "id": "test", "seed": 3,
        "population": {"page": "page_id", "cluster": "title", "why": "every page"},
        "order": {"why": "one order"},
        "strata": {"rules": [{"name": "table", "where": {"table": True}, "why": "tables"}], "why": "rarest"},
        "allocation": {"remainder": "core", "why": "exactly"},
        "sets": [core, {"name": "table", "from": ["table"], "size": "equal", "when_short": "take-all",
                        "why": "targeted"}]})


def record(total=400, cap=30):
    res = draw(design(cap), population(), total)
    return res.rows(), res.manifest()


def values(scale=1.0, drop=()):
    return {r["page_id"]: (r["errors"] * scale, r["chars"]) for r in population() if r["page_id"] not in drop}


def truth(where=lambda r: True):
    rows = [r for r in population() if where(r)]
    return sum(r["errors"] for r in rows) / sum(r["chars"] for r in rows)


def test_without_a_limit_the_design_estimate_is_the_pooled_rate():
    rows, m = record(cap=None)
    d = estimate(rows, m, values(), "population", "design", resamples=0)
    s = estimate(rows, m, values(), "population", "none", resamples=0)
    assert d.value == pytest.approx(s.value)


def test_a_capped_core_is_weighted_by_its_cells():
    rows, m = record()
    core = [r for r in rows if r["set"] == "core"]
    v = values()
    cells = {}
    for r in core:
        c = cells.setdefault(r["cell"], [0.0, 0.0, 0, r["cell_frame"]])
        c[0] += v[r["page_id"]][0]
        c[1] += v[r["page_id"]][1]
        c[2] += 1
    want = sum(c[3] / c[2] * c[0] for c in cells.values()) / sum(c[3] / c[2] * c[1] for c in cells.values())
    got = estimate(rows, m, v, "population", "design", resamples=0)
    assert "big" in cells and got.value == pytest.approx(want)
    pooled = estimate(rows, m, v, "population", "none", resamples=0).value
    # the large, easy title is held at the cap: pooled, the sample looks harder than the population
    assert abs(got.value - truth()) < abs(pooled - truth())


def test_a_census_has_no_sampling_error_and_is_exact():
    rows, m = record(total=1200)
    t = next(s for s in m["sets"] if s["name"] == "table")
    assert t["census"]
    e = estimate(rows, m, values(), "stratum:table", resamples=200)
    assert e.via == "table" and e.value == pytest.approx(truth(lambda r: r["table"]))
    assert e.lo == e.hi == e.value
    assert "census" in e.speaks_for and "counted once each" in e.speaks_for


def test_weights_are_taken_again_over_measured_pages():
    rows, m = record()
    core = [r["page_id"] for r in rows if r["set"] == "core" and r["cell"] == "rest"][:5]
    full = estimate(rows, m, values(), resamples=0)
    part = estimate(rows, m, values(drop=core), resamples=0)
    assert part.missing == 5 and part.pages == full.pages - 5
    assert part.value != full.value and part.value == pytest.approx(full.value, rel=0.2)


def test_every_system_gets_the_same_resamples():
    rows, m = record()
    a = estimate(rows, m, values(), resamples=300, seed=4)
    b = estimate(rows, m, values(scale=2.0), resamples=300, seed=4)
    assert (b.lo, b.hi) == pytest.approx((2 * a.lo, 2 * a.hi))
    c = estimate(rows, m, values(), resamples=300, seed=5)
    assert (c.lo, c.hi) != (a.lo, a.hi)
    assert a.lo < a.value < a.hi


def test_plan_names_the_set_an_estimate_comes_from():
    _, m = record()
    assert plan(m, "population") == ("population", None, "core")
    assert plan(m, "stratum:table") == ("stratum", "table", "table")
    assert plan(m, "stratum:table", via="core") == ("stratum", "table", "core")
    assert plan(m, "stratum:none") == ("stratum", "none", "core")
    with pytest.raises(ValueError, match="speaks for it"):
        plan(m, "stratum:none", via="table")
    with pytest.raises(ValueError, match="population"):
        plan(m, "population", via="table")
    with pytest.raises(ValueError, match="a target is"):
        plan(m, "everything")


def test_each_estimate_says_what_it_speaks_for():
    rows, m = record()
    out = {(e.target, e.weights): e for e in estimates(rows, m, values(), resamples=50)}
    assert set(out) == set(standard_targets(m))
    assert out[("population", "design")].speaks_for.startswith(f"the population's {len(population()):,} pages")
    assert "not the population's" in out[("population", "none")].speaks_for
    assert "at most 30 pages of one cluster" in out[("set:core", "none")].speaks_for


def test_the_cli_estimates(tmp_path, capsys):
    from linecaster.cli import main
    from linecaster.data.sampling import write_draw

    write_draw(tmp_path / "draw", draw(design(), population(), 400))
    rows = [{"page_id": p, "errors": e, "chars": c, "system": s} for s in ("a", "b")
            for p, (e, c) in values(1.0 if s == "a" else 1.5).items()]
    pq.write_table(pa.Table.from_pylist(rows), tmp_path / "values.parquet")
    main(["sample", "estimate", str(tmp_path / "draw"), str(tmp_path / "values.parquet"), "--numerator", "errors",
          "--denominator", "chars", "--by", "system", "--target", "population", "--resamples", "50", "--json"])
    lines = capsys.readouterr().out.strip().splitlines()
    assert len(lines) == 2 and '"system": "a"' in lines[0] and '"system": "b"' in lines[1]


def test_resampling_pages_instead_of_clusters():
    rows, m = record()
    by_cluster = estimate(rows, m, values(), resamples=400, seed=2)
    by_page = estimate(rows, m, values(), resamples=400, seed=2, resample="pages")
    assert by_page.value == by_cluster.value
    assert (by_page.lo, by_page.hi) != (by_cluster.lo, by_cluster.hi)
    with pytest.raises(ValueError, match="resample"):
        estimate(rows, m, values(), resample="items")
