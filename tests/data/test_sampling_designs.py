"""Sampling designs and their draws (``linecaster.data.sampling``): a design is checked when read; a draw is
deterministic, independent of the table's row order and byte-identical when repeated; sizes follow a total; limits
per cluster hold and are raised only as declared; a short set follows its rule; weights add up to the frames; a
nested draw contains the earlier one, and pages excluded after the fact are replaced within their set while the
other pages stay."""
import hashlib
import random
from collections import Counter

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from linecaster.data.sampling import (
    Design,
    draw,
    draw_files,
    order_key,
    read_design,
    read_draw,
    write_draw,
)
from linecaster.errors import SamplingError

#: cluster -> pages: one large title, a few middling ones, many small ones (written for these tests)
SIZES = {"big": 300, "mid-a": 60, "mid-b": 45, **{f"small-{i:02d}": 4 + i for i in range(20)}}


def population(seed: int = 7) -> list[dict]:
    """Pages of library.test titles with a few features: formulas on some, pictures on fewer, blank pages."""
    r = random.Random(seed)
    rows = []
    for cluster, n in SIZES.items():
        for j in range(n):
            pid = f"{cluster}_{j:04d}"
            rows.append({"page_id": pid, "item_id": f"https://library.test/{cluster}/{j // 50}", "title": cluster,
                         "blank": r.random() < 0.03, "picture_only": r.random() < 0.04,
                         "formulas": r.choice([0] * 9 + [1, 2, 5]) if cluster != "small-03" else 0,
                         "characters": r.randint(0, 3000)})
    return rows


def design(**changes) -> dict:
    d = {
        "schema": "linecaster.sampling-design/1", "id": "test-core-targeted", "seed": 11,
        "population": {"page": "page_id", "item": "item_id", "cluster": "title", "where": {"blank": False},
                       "keep": ["characters"], "why": "pages with text"},
        "order": {"key": "{seed}:{page}", "why": "one order for every set"},
        "strata": {"rules": [
            {"name": "plate", "where": {"picture_only": True}, "tag": {"column": "characters", "counts": "characters"},
             "why": "pictures"},
            {"name": "formula", "where": {"formulas": {"min": 1}}, "tag": {"column": "formulas", "counts": "formulas"},
             "why": "formulas"}], "otherwise": "none", "why": "the rarest feature"},
        "allocation": {"remainder": "core", "why": "the total exactly"},
        "sets": [
            {"name": "core", "from": "all", "size": {"share": "1/2"}, "per_cluster": {"limit": 40, "why": "no title "
             "dominates"}, "why": "the headline"},
            {"name": "plate", "from": ["plate"], "size": "equal", "when_short": "take-all", "halves": True,
             "per_cluster": {"limit": {"share": "1/10"}, "raise_to_fill": True, "why": "a tenth"}, "why": "targeted"},
            {"name": "formula", "from": ["formula"], "size": "equal", "when_short": "take-all", "halves": True,
             "per_cluster": {"limit": {"share": "1/10"}, "raise_to_fill": True, "why": "a tenth"}, "why": "targeted"},
        ],
    }
    for k, v in changes.items():
        d[k] = v
    return d


def run(d: dict | None = None, rows=None, total=120, **kw):
    return draw(Design.model_validate(d or design()), rows if rows is not None else population(), total, **kw)


def listing(res) -> list[tuple[str, str]]:
    return [(r["set"], r["page_id"]) for r in res.rows()]


# ------------------------------------------------------------------------------------------------- the design
def test_every_decision_says_why():
    d = design()
    del d["order"]["why"]
    with pytest.raises(ValueError, match="why"):
        Design.model_validate(d)
    d = design()
    d["sets"][0]["why"] = " "
    with pytest.raises(ValueError, match="why"):
        Design.model_validate(d)


@pytest.mark.parametrize("change, message", [
    (lambda d: d["sets"][1].update({"from": ["plates"]}), "from names strata"),
    (lambda d: d["sets"].append(dict(d["sets"][1])), "a name twice"),
    (lambda d: d["sets"][1].update({"when_short": {"give_to": "nowhere"}}), "give_to"),
    (lambda d: d["sets"][0].update({"halves": True}), "halves"),
    (lambda d: d["allocation"].update({"remainder": "nowhere"}), "remainder"),
    (lambda d: d["order"].update({"key": "{seed}:{title}"}), "order key"),
    (lambda d: d["strata"]["rules"][0].update({"where": {"picture_only": {"min": 2, "max": 1}}}), "not under"),
    (lambda d: d["sets"][0]["per_cluster"].update({"limit": 0}), "at least 1"),
    (lambda d: d["sets"][0].update({"size": {"share": "3/2"}}), "at most 1"),
])
def test_a_design_that_does_not_hold_together_is_refused(change, message):
    d = design()
    change(d)
    with pytest.raises(ValueError, match=message):
        Design.model_validate(d)


def test_the_hash_covers_the_rules_not_the_prose():
    a = Design.model_validate(design())
    d = design(description="another text")
    d["sets"][0]["why"] = "said otherwise"
    assert Design.model_validate(d).sha256() == a.sha256()
    d["sets"][0]["per_cluster"]["limit"] = 41
    assert Design.model_validate(d).sha256() != a.sha256()
    assert Design.model_validate(design(seed=12)).sha256() != a.sha256()


@pytest.mark.parametrize("total, sizes", [
    (1000, {"core": 500, "plate": 250, "formula": 250}),
    (999, {"core": 499, "plate": 250, "formula": 250}),     # floor(999/2) = 499; the other 500 shared equally
    (1001, {"core": 501, "plate": 250, "formula": 250}),    # 500 and 250 each; the remainder 1 to the core
    (7, {"core": 3, "plate": 2, "formula": 2}),
])
def test_sizes_follow_the_total(total, sizes):
    assert Design.model_validate(design()).sizes(total) == sizes


def test_sizes_of_the_rule_of_half_and_five_equal_sets():
    sets = [{"name": "core", "size": {"share": 0.5}, "why": "w"}] + [
        {"name": f"t{i}", "size": "equal", "why": "w"} for i in range(5)]
    d = Design.model_validate(design(sets=sets))
    for t in (1000, 4000, 16000, 19, 4001):
        core = t // 2
        per = (t - core) // 5
        assert d.sizes(t) == {"core": t - 5 * per, **{f"t{i}": per for i in range(5)}}


def test_read_design_reads_yaml_and_names_the_file_in_errors(tmp_path):
    from linecaster.catalog import yamlio

    p = tmp_path / "design.yaml"
    p.write_text(yamlio.dump(design()), encoding="utf-8")
    assert read_design(p).id == "test-core-targeted"
    bad = design()
    bad["sets"][1]["from"] = ["plates"]
    p.write_text(yamlio.dump(bad), encoding="utf-8")
    with pytest.raises(SamplingError, match="design.yaml"):
        read_design(p)


# ------------------------------------------------------------------------------------------------- the draw
def test_the_order_is_sha256_of_the_key():
    d = Design.model_validate(design())
    assert order_key(d, "p1", None, "t") == hashlib.sha256(b"11:p1").hexdigest()


def test_a_draw_is_deterministic_and_independent_of_row_order():
    rows = population()
    shuffled = list(rows)
    random.Random(1).shuffle(shuffled)
    a, b = run(rows=rows), run(rows=shuffled)
    assert a.rows() == b.rows()
    assert a.manifest() == b.manifest()


def test_the_record_is_byte_identical_when_drawn_again(tmp_path):
    for folder in ("a", "b"):
        write_draw(tmp_path / folder, run())
    for name in ("draw.parquet", "draw.yaml", "design.yaml"):
        assert (tmp_path / "a" / name).read_bytes() == (tmp_path / "b" / name).read_bytes(), name


def test_population_filters_and_strata():
    res = run()
    rows = population()
    kept = [r for r in rows if not r["blank"]]
    assert res.population["pages"] == len(kept)
    assert res.population["not_where"] == len(rows) - len(kept)
    for r in res.rows():
        src = next(x for x in rows if x["page_id"] == r["page_id"])
        want = "plate" if src["picture_only"] else "formula" if src["formulas"] >= 1 else "none"
        assert r["stratum"] == want                  # the first rule that holds, rarest first
        assert not src["blank"]


def test_the_core_is_the_first_pages_in_order_skipping_clusters_at_their_limit():
    res = run(total=300)
    core = [r for r in res.rows() if r["set"] == "core"]
    assert len(core) == 150
    counts = Counter(r["cluster"] for r in core)
    assert max(counts.values()) == 40 and counts["big"] == 40
    pages = sorted((p for p in population() if not p["blank"]), key=lambda p: hashlib.sha256(
        f"11:{p['page_id']}".encode()).hexdigest())
    want, seen = [], Counter()
    for p in pages:
        if len(want) == 150:
            break
        if seen[p["title"]] < 40:
            want.append(p["page_id"])
            seen[p["title"]] += 1
    assert [r["page_id"] for r in core] == want


def test_one_set_per_page_and_targeted_sets_from_outside_earlier_sets():
    res = run(total=200)
    ids = [p for _, p in listing(res)]
    assert len(ids) == len(set(ids))
    for r in res.rows():
        if r["set"] != "core":
            assert r["stratum"] == r["set"]


def test_the_limit_is_raised_to_the_lowest_that_fills_and_reported():
    res = run(total=200)                                   # formula: 50 pages, limit floor(50/10) = 5 at first
    f = next(s for s in res.manifest()["sets"] if s["name"] == "formula")
    frame = [r for r in run(total=200).rows() if r["set"] == "formula"]
    assert f["drawn"] == 50
    k = f["limit"]
    assert max(Counter(r["cluster"] for r in frame).values()) <= k
    assert f["limit_raised"] == (k != 5)


def test_a_short_frame_is_taken_whole_and_reported():
    res = run(total=400)                                   # 100 pages wanted per targeted set: more than exist
    m = {s["name"]: s for s in res.manifest()["sets"]}
    assert m["plate"]["census"] and m["plate"]["drawn"] == m["plate"]["frame"]
    assert m["plate"]["short"] == 100 - m["plate"]["frame"] > 0
    assert all(r["weight"] == 1 for r in res.rows() if r["set"] == "plate")


def test_a_short_frame_under_error_stops_the_draw():
    d = design()
    d["sets"][1]["when_short"] = "error"
    with pytest.raises(SamplingError, match="plate"):
        run(d, total=400)


def test_give_to_grows_the_receiving_set_until_the_total_holds():
    d = design()
    for s in d["sets"][1:]:
        s["when_short"] = {"give_to": "core"}
    d["sets"][0].pop("per_cluster")
    res = run(d, total=600)
    m = res.manifest()
    assert m["record"]["pages"] == 600
    assert m["given"] and all(g["to"] == "core" for g in m["given"])


def test_weights_add_up_to_each_frame_and_cells_follow_the_limit():
    res = run(total=300)
    rows = res.rows()
    for s in res.manifest()["sets"]:
        mine = [r for r in rows if r["set"] == s["name"]]
        assert sum(r["weight"] for r in mine) == pytest.approx(s["frame"])
        for r in mine:
            assert r["probability"] == pytest.approx(1 / r["weight"])
    core = [r for r in rows if r["set"] == "core"]
    assert {r["cell"] for r in core if r["cluster"] == "big"} == {"big"}     # held at its limit: a cell of its own
    assert {r["cell"] for r in core if r["cluster"].startswith("small")} == {"rest"}


def test_tags_and_halves():
    res = run(total=200)
    f = [r for r in res.rows() if r["set"] == "formula"]
    assert all(r["tag_counts"] == "formulas" and r["tag"] >= 1 for r in f)
    less = [r["tag"] for r in f if r["half"] == "less"]
    more = [r["tag"] for r in f if r["half"] == "more"]
    assert len(less) == len(f) // 2 and max(less) <= min(more)
    assert all(r["half"] is None for r in res.rows() if r["set"] == "core")


def test_exclusions_leave_the_population_first():
    d = design()
    d["population"]["exclude"] = [{"pages": ["big_0001", "nowhere"], "why": "the truth covers part of the page"}]
    res = run(d, exclusions=[{"big_0001", "nowhere"}])
    assert "big_0001" not in {r["page_id"] for r in res.rows()}
    blank = next(r["blank"] for r in population() if r["page_id"] == "big_0001")
    n = 0 if blank else 1
    assert res.population["excluded"] == [{"source": "pages", "listed": 2, "in_population": n, "out": n}]


# ------------------------------------------------------------------------------------------------- nesting
def nested(total, earlier_res, extra_exclusions=()):
    d = design(nest={"record": "earlier", "why": "a larger draw contains the earlier one"})
    if extra_exclusions:
        d["population"]["exclude"] = [{"pages": list(extra_exclusions), "why": "found partial later"}]
    earlier = {r["page_id"]: r["set"] for r in earlier_res.rows()}
    return run(d, total=total, earlier=earlier, exclusions=[set(extra_exclusions)] if extra_exclusions else None)


def test_a_larger_nested_draw_contains_the_earlier_one():
    small = run(total=120)
    big = nested(300, small)
    assert {p for _, p in listing(small)} <= {p for _, p in listing(big)}
    n = big.manifest()["nest"]
    assert n["carried"] == len(small.rows()) and n["missing"] == 0


def test_without_nesting_the_limits_rule_alone_need_not_nest():
    # the limit per cluster grows with the set, so a page taken in a small draw can fall behind others; nesting
    # is what guarantees containment (the manifest counts what a fresh draw would not have taken)
    small = run(total=120)
    big = nested(300, small)
    fresh = {p for _, p in listing(run(total=300))}
    assert big.manifest()["nest"]["out_of_order"] == len({p for _, p in listing(big)} - fresh)


def test_a_page_excluded_later_is_replaced_in_its_set_and_the_rest_stay():
    first = run(total=200)
    rows = first.rows()
    victims = [next(r["page_id"] for r in rows if r["set"] == "formula"),
               next(r["page_id"] for r in rows if r["set"] == "core")]
    again = nested(200, first, victims)
    before = dict((p, s) for s, p in listing(first))
    after = dict((p, s) for s, p in listing(again))
    assert len(after) == len(before)
    assert not set(victims) & set(after)
    stayed = {p: s for p, s in before.items() if p not in victims}
    assert all(after[p] == s for p, s in stayed.items())          # every other page in its set, as it was
    new = {p: s for p, s in after.items() if p not in before}
    assert sorted(new.values()) == ["core", "formula"]           # one replacement in each set that lost a page
    assert again.manifest()["nest"]["excluded"] == 2


def test_an_earlier_draw_larger_than_a_set_is_refused():
    big = run(total=300)
    with pytest.raises(SamplingError, match="at least as large"):
        nested(120, big)


def test_earlier_sets_are_mapped_by_name():
    small = run(total=120)
    renamed = {r["page_id"]: ("formulas" if r["set"] == "formula" else r["set"]) for r in small.rows()}
    d = design(nest={"record": "x", "sets": {"formulas": "formula"}, "why": "renamed"})
    res = run(d, total=200, earlier=renamed)
    assert res.manifest()["nest"]["missing"] == 0
    d = design(nest={"record": "x", "why": "not renamed"})
    with pytest.raises(SamplingError, match="formulas"):
        run(d, total=200, earlier=renamed)


# ------------------------------------------------------------------------------------------------- files
def test_draw_files_reads_exclusions_and_the_earlier_record_relative_to_the_design(tmp_path):
    from linecaster.catalog import yamlio

    rows = population()
    pq.write_table(pa.Table.from_pylist(rows), tmp_path / "population.parquet")
    pq.write_table(pa.Table.from_pylist([{"page_id": "big_0002", "partial": True},
                                         {"page_id": "big_0003", "partial": False}]), tmp_path / "partial.parquet")
    (tmp_path / "designs").mkdir()
    d = design()
    d["population"]["exclude"] = [{"file": "../partial.parquet", "where": {"partial": True}, "why": "partial"}]
    (tmp_path / "designs" / "v1.yaml").write_text(yamlio.dump(d), encoding="utf-8")
    first = draw_files(tmp_path / "designs" / "v1.yaml", tmp_path / "population.parquet", tmp_path / "v1", 120)
    assert first.population["excluded"][0]["listed"] == 1
    d["nest"] = {"record": "../v1", "why": "contains v1"}
    (tmp_path / "designs" / "v2.yaml").write_text(yamlio.dump(d), encoding="utf-8")
    second = draw_files(tmp_path / "designs" / "v2.yaml", tmp_path / "population.parquet", tmp_path / "v2", 300)
    rows2, manifest = read_draw(tmp_path / "v2")
    assert manifest["nest"]["record"] == "../v1" and manifest["nest"]["sha256"].startswith("sha256:")
    assert {r["page_id"] for r in first.rows()} <= {r["page_id"] for r in rows2}
    assert manifest["record"]["pages"] == len(rows2) == len(second.rows())
    assert (tmp_path / "v2" / "design.yaml").read_text() == (tmp_path / "designs" / "v2.yaml").read_text()


def test_the_cli_draws(tmp_path, capsys):
    from linecaster.catalog import yamlio
    from linecaster.cli import main

    pq.write_table(pa.Table.from_pylist(population()), tmp_path / "population.parquet")
    (tmp_path / "design.yaml").write_text(yamlio.dump(design()), encoding="utf-8")
    main(["sample", "draw", str(tmp_path / "design.yaml"), str(tmp_path / "population.parquet"),
          str(tmp_path / "out"), "--total", "100"])
    assert "core: 50 of 50" in capsys.readouterr().out
    rows, manifest = read_draw(tmp_path / "out")
    assert len(rows) == manifest["record"]["pages"] == 100


def test_the_seed_defaults_to_linecaster_s_and_the_flag_replaces_the_design_s(tmp_path):
    from linecaster.catalog import yamlio
    from linecaster.cli import main
    from linecaster.data.sample import DEFAULT_SEED

    pq.write_table(pa.Table.from_pylist(population()), tmp_path / "population.parquet")
    d = design()
    del d["seed"]
    assert Design.model_validate(d).seed == DEFAULT_SEED
    (tmp_path / "design.yaml").write_text(yamlio.dump(d), encoding="utf-8")
    args = [str(tmp_path / "design.yaml"), str(tmp_path / "population.parquet")]
    main(["sample", "draw", *args, str(tmp_path / "default"), "--total", "100"])
    main(["sample", "draw", *args, str(tmp_path / "flag"), "--total", "100", "--seed", "5"])
    (tmp_path / "design5.yaml").write_text(yamlio.dump({**d, "seed": 5}), encoding="utf-8")
    main(["sample", "draw", str(tmp_path / "design5.yaml"), args[1], str(tmp_path / "design5"), "--total", "100"])
    default, flag, five = (read_draw(tmp_path / x) for x in ("default", "flag", "design5"))
    assert default[1]["seed"] == DEFAULT_SEED and flag[1]["seed"] == five[1]["seed"] == 5
    assert [r["page_id"] for r in flag[0]] == [r["page_id"] for r in five[0]]
    assert [r["page_id"] for r in flag[0]] != [r["page_id"] for r in default[0]]


def test_the_reference_page_s_example_is_a_valid_design():
    import re
    from pathlib import Path

    from linecaster.catalog import yamlio

    page = (Path(__file__).resolve().parents[2] / "docs" / "reference" / "sampling.md").read_text(encoding="utf-8")
    block = re.search(r"```yaml\n(schema: linecaster.sampling-design/1\n.*?)```", page, re.S).group(1)
    d = Design.model_validate(yamlio.load(block))
    assert d.sizes(1000) == {"core": 500, "formula": 250, "data table": 250}
    assert "data_table_cells" in d.columns()
