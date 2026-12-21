"""Reports of scored runs on a drawn sample (``linecaster.evaluation.report``, ``linecaster sample report``): each
page's measures from a scored folder, the furniture-neutral comparison, rates under weightings and variants, paired
differences in the same resamples, the too-few rule, and the files with every input by hash. Fixtures are written
for these tests."""
import random
from collections import Counter
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest
import yaml

from linecaster.cli import main
from linecaster.data.sampling import draw_files, read_draw
from linecaster.evaluation.estimates import estimate
from linecaster.evaluation.render import FurnitureNeutral
from linecaster.evaluation.report import (DEN, NUM, Condition, Plan, Variant, Weighting, holm, page_measures,
                                          poolings, read_measures, reweight, write_measures)
from linecaster.evaluation.report import report as _report


class _Micro(dict):
    """Every column pooled micro: the tables these tests build by hand have no metadata."""

    def __contains__(self, key):
        return True

    def __missing__(self, key):
        return "micro"


def report(*args, pooling=None, **kw):
    return _report(*args, pooling=_Micro() if pooling is None else pooling, **kw)

HEAD = "THE ANNALS OF EXAMPLE TOWN"
BODY = "It was a quiet morning in the town.\nThe mill stood by the river."


# --- the furniture-neutral comparison (the scored text furniture-neutral) ------------------------------------------

NEUTRAL = FurnitureNeutral()


def _errors(full: str, body: str, output: str, lane: str = "alnum") -> tuple[int, int]:
    from linecaster.evaluation.counts import edit_counts

    pair = NEUTRAL.pair(body, output, lane, full)
    c = edit_counts(pair.reference, pair.output)
    return c.errors, c.n


def test_furniture_lines_are_the_full_lines_that_are_not_body_lines():
    full = f"{HEAD}\n{BODY}\n12"
    assert FurnitureNeutral.furniture_lines(full, BODY) == [HEAD, "12"]


def test_a_running_head_written_or_left_out_costs_nothing():
    full = f"{HEAD}\n{BODY}\n12"
    with_head = _errors(full, BODY, f"{HEAD}\n{BODY}\n12")
    without = _errors(full, BODY, BODY)
    assert with_head[0] == 0 and without[0] == 0
    assert with_head[1] == without[1] > 0
    assert NEUTRAL.written(BODY, f"{HEAD}\n{BODY}\n12", "alnum", full) == (6, 6)
    assert NEUTRAL.written(BODY, BODY, "alnum", full) == (2, 6)  # "the" and "town" are body words too: found anywhere


def test_only_lines_mostly_of_furniture_words_at_the_ends_are_set_aside():
    from collections import Counter
    furn = Counter(["annals", "of", "example", "town"])
    # a body line that shares one word with the head stays; a head in the middle stays
    out = NEUTRAL.set_aside(f"the annals of example town\nthe town hall\nmore text\nannals of example town\nend",
                            furn, "alnum")
    assert out.splitlines()[0] == "the town hall" and "annals of example town" in out
    # at most four lines at each end
    many = Counter(["a"] * 10)
    assert NEUTRAL.set_aside("\n".join(["a"] * 6 + ["b"]), many, "alnum") == "a\na\nb"


def test_a_misread_head_still_counts_as_furniture_when_two_thirds_of_its_words_are():
    full = f"{HEAD}\n{BODY}"
    assert _errors(full, BODY, f"THE ANNALS OF EXAMPLE TOWX\n{BODY}")[0] == 0    # 4 of 5 words


# --- page measures ------------------------------------------------------------------------------------------------

def scored_folder(path: Path, pages: dict[str, tuple[int, int, str]], teds: dict[str, list[float]] | None = None):
    """A folder as linecaster score writes it: page id -> (errors, reference characters, output text)."""
    path.mkdir(parents=True)
    rows = []
    for pid, (e, n, _) in pages.items():
        for text in ("full", "body"):
            rows.append({"schema": "linecaster.score/3", "page_id": pid, "item_id": pid.split("_")[0], "level": "page",
                         "measure": "cer", "scorer": "ocrd-cer",
                         "text": text, "lane": "alnum", "s": e, "d": 0, "i": 0, "h": n - e, "n": n,
                         "linecaster": "linecaster 0.0.0"})
        rows.append({"schema": "linecaster.score/3", "page_id": pid, "item_id": pid.split("_")[0], "level": "page",
                     "measure": "recall", "scorer": "bhl-ocr-eval-recall", "text": None,
                     "lane": None, "recall_matched": n - e, "recall_reference": n, "linecaster": "linecaster 0.0.0"})
    keys = list(dict.fromkeys(k for r in rows for k in r))
    pq.write_table(pa.Table.from_pylist([{k: r.get(k) for k in keys} for r in rows]), path / "scores.parquet")
    el = [{"schema": "linecaster.score/3", "page_id": pid, "item_id": pid.split("_")[0], "level": "element",
           "measure": "teds", "scorer": "pubtabnet-teds", "text": "full",
           "lane": "alnum", "teds": v} for pid, vs in (teds or {}).items() for v in vs]
    if el:
        pq.write_table(pa.Table.from_pylist(el), path / "elements.parquet")
    (path / "evidence.yaml").write_text(yaml.safe_dump({
        "benchmark": {"ref": "example@1", "sha256": "sha256:00"},
        "scoring": {"measures": [{"name": "cer", "id": "ocrd-cer", "sha256": "sha256:01"},
                                 {"name": "recall", "id": "bhl-ocr-eval-recall", "sha256": "sha256:02"},
                                 {"name": "teds", "id": "pubtabnet-teds", "sha256": "sha256:03"}]}}))
    t = path / "prepared" / "texts"
    t.mkdir(parents=True)
    pq.write_table(pa.Table.from_pylist([{"page_id": pid, "full": f"{HEAD}\n{BODY}", "body": BODY, "output": out}
                                         for pid, (_, _, out) in pages.items()]), t / "texts.parquet")
    return path


def test_page_measures_sum_each_scorers_rate_over_the_pages_rows(tmp_path):
    f = scored_folder(tmp_path / "a", {"x_1": (2, 100, BODY), "x_2": (0, 50, f"{HEAD}\n{BODY}")},
                      teds={"x_1": [0.5, 1.0]})
    got = page_measures(f)
    c = got["columns"]
    assert c["system"] == ["a", "a"] and c["page_id"] == ["x_1", "x_2"]
    assert c["cer_full_alnum" + NUM] == [2, 0] and c["cer_full_alnum" + DEN] == [100, 50]
    assert c["recall" + NUM] == [98, 50] and c["recall" + DEN] == [100, 50]
    # a denominator of 1 counts the rows; a page without rows has nothing measured
    assert c["teds_full_alnum" + NUM] == [1.5, 0] and c["teds_full_alnum" + DEN] == [2, 0]
    assert c["cer_furniture-neutral_alnum" + NUM] == [0, 0] and c["furniture_written_alnum" + NUM] == [2, 5]
    assert set(got["inputs"]["files"]) == {"scores.parquet", "elements.parquet", "evidence.yaml",
                                            "prepared/texts/texts.parquet"}
    assert got["inputs"]["scored_by"] == ["linecaster 0.0.0"]


def test_the_measures_table_names_its_format_and_refuses_another(tmp_path):
    a = page_measures(scored_folder(tmp_path / "a", {"x_1": (1, 10, BODY)}))
    path = write_measures([a], tmp_path / "m.parquet")
    rows, meta = read_measures(path)
    assert meta["schema"] == "linecaster.page-measures/3" and rows[0]["cer_full_alnum" + NUM] == 1
    named = {m["name"]: m for m in meta["measures"]}
    assert (named["cer_full_alnum"]["measure"], named["cer_full_alnum"]["scorer"], named["cer_full_alnum"]["rate"],
            named["cer_full_alnum"]["sha256"]) == ("cer", "ocrd-cer", "cer", "sha256:01")
    # the furniture-neutral comparison by the measure's own scorer, each of its rates; the furniture is a summary
    neutral = named["cer_furniture-neutral_alnum"]
    assert (neutral["scorer"], neutral["text"], named["cer_normalized_furniture-neutral_alnum"]["rate"]) == (
        "ocrd-cer", "furniture-neutral", "normalized")
    assert named["furniture_written_alnum"]["scorer"] is None
    from linecaster.evaluation.render import scored_text

    from linecaster.evaluation.lanes import resolve

    assert meta["computed"] == {"texts": {"furniture-neutral": scored_text("furniture-neutral").sha256},
                                "lanes": {"alnum": resolve("alnum").sha256}}
    # one name, two scorers: two measures, refused in one table
    b = page_measures(scored_folder(tmp_path / "b", {"x_1": (1, 10, BODY)}))
    b["measures"] = [m if m.name != "cer_full_alnum" else type(m)(**{**m.__dict__, "scorer": "ocrd-cer-codepoint"})
                     for m in b["measures"]]
    with pytest.raises(ValueError):
        write_measures([a, b], tmp_path / "two.parquet")
    t = pq.read_table(path).replace_schema_metadata({b"linecaster.page-measures": b'{"schema": "x/9"}'})
    pq.write_table(t, tmp_path / "bad.parquet")
    with pytest.raises(ValueError, match="unknown page measures format"):
        read_measures(tmp_path / "bad.parquet")


# --- rates, variants, weightings, pairs ---------------------------------------------------------------------------

SIZES = {"big": 300, "mid": 60, **{f"small-{i:02d}": 12 + i for i in range(20)}}


def population() -> list[dict]:
    r = random.Random(7)
    rows = []
    for cluster, n in SIZES.items():
        for j in range(n):
            rows.append({"page_id": f"{cluster}_{j:04d}", "title": cluster, "table": r.random() < 0.05,
                         "footnotes": int(r.random() < 0.2)})
    return rows


def design(tmp_path: Path, cap: int | None) -> Path:
    core = {"name": "core", "from": "all", "size": {"share": "1/2"}, "why": "headline"}
    if cap:
        core["per_cluster"] = {"limit": cap, "why": "no title dominates"}
    d = {"schema": "linecaster.sampling-design/1", "id": "test", "seed": 3,
         "population": {"page": "page_id", "cluster": "title", "keep": ["footnotes"], "why": "every page"},
         "order": {"why": "one order"},
         "strata": {"rules": [{"name": "table", "where": {"table": True}, "why": "tables"}], "why": "rarest"},
         "allocation": {"remainder": "core", "why": "exactly"},
         "sets": [core, {"name": "table", "from": ["table"], "size": "equal", "when_short": "take-all",
                         "why": "targeted"}]}
    path = tmp_path / f"design-{cap}.yaml"
    path.write_text(yaml.safe_dump(d, sort_keys=False))
    return path


def test_page_measures_of_a_scoring_over_many_tasks_are_those_of_one_task(tmp_path):
    """Where several tasks scored the pages, the texts export is in shards (``task-<rank>/``): the report reads
    them all, and the scored text it computes (furniture-neutral) is the same as from one export."""
    import json
    import shutil

    pages = {"x_1": (2, 100, BODY), "x_2": (0, 50, f"{HEAD}\n{BODY}"), "y_1": (1, 80, f"{HEAD}\n{BODY}")}
    one = page_measures(scored_folder(tmp_path / "one", pages))
    many = scored_folder(tmp_path / "many", pages)
    t = many / "prepared" / "texts"
    rows = pq.read_table(t / "texts.parquet").to_pylist()
    (t / "texts.parquet").unlink()
    shards = {"task-00000": ["x_1", "y_1"], "task-00001": ["x_2"]}
    for name, ids in shards.items():
        (t / name).mkdir()
        pq.write_table(pa.Table.from_pylist([r for r in rows if r["page_id"] in ids]), t / name / "texts.parquet")
    (t / "shards.json").write_text(json.dumps([{"folder": k, "pages": v} for k, v in shards.items()]))
    got = page_measures(many)
    assert any("furniture-neutral" in k for k in one["columns"])
    assert {k: v for k, v in got["columns"].items() if k != "system"} == {
        k: v for k, v in one["columns"].items() if k != "system"}
    assert got["measures"] == one["measures"]
    assert sorted(got["inputs"]["files"]) == sorted(
        [f for f in one["inputs"]["files"] if "texts.parquet" not in f]
        + [f"prepared/texts/{k}/texts.parquet" for k in shards])
    shutil.rmtree(t)                                       # no texts export at all: no scored text computed
    assert not any("furniture-neutral" in k for k in page_measures(many)["columns"])


@pytest.fixture
def drawn(tmp_path):
    pop = tmp_path / "population.parquet"
    pq.write_table(pa.Table.from_pylist(population()), pop)
    capped = draw_files(design(tmp_path, 25), pop, tmp_path / "capped", 300)
    plain = draw_files(design(tmp_path, None), pop, tmp_path / "plain", 300)
    return tmp_path, capped, plain


def measures(rows: list[dict], systems=("a", "b"), shift=0.0) -> list[dict]:
    r = random.Random(11)
    out = []
    for s in systems:
        for p in rows:
            n = r.randint(200, 900)
            hard = 0.01 if p["cluster"] == "big" else 0.05
            e = round(n * hard * r.uniform(0.5, 1.5) * (1 + (shift if s == "b" else 0)))
            out.append({"system": s, "page_id": p["page_id"], "m" + NUM: float(e), "m" + DEN: float(n)})
    return out


def test_rates_are_the_estimates_of_the_draw_record(drawn):
    tmp, capped, _ = drawn
    rec = read_draw(tmp / "capped")
    rows, manifest = rec
    ms = measures(rows)
    res = report(ms, rec, Plan(measures=["m"], targets=["population"], resamples=200, min_pages=1, min_clusters=1))
    vals = {r["page_id"]: (r["m" + NUM], r["m" + DEN]) for r in ms if r["system"] == "a"}
    for w, kind in (("as drawn", "none"), ("design", "design")):
        got = next(r for r in res["rates"] if r["system"] == "a" and r["weighting"] == w)
        want = estimate(rows, manifest, vals, "population", kind, resamples=200)
        assert got["value"] == pytest.approx(want.value) and (got["lo"], got["hi"]) == (want.lo, want.hi)
        assert got["speaks_for"] == want.speaks_for


def test_a_variant_is_a_domain_whose_outside_pages_keep_their_place(drawn):
    tmp, _, _ = drawn
    rec = read_draw(tmp / "capped")
    rows, manifest = rec
    ms = [r for r in measures(rows) if r["system"] == "a"]
    plan = Plan(measures=["m"], targets=["population"], variants=[Variant.parse("footnote pages: footnotes>=1")],
                resamples=0, min_pages=1, min_clusters=1)
    got = next(r for r in report(ms, rec, plan)["rates"] if r["variant"] == "footnote pages"
               and r["weighting"] == "design")
    core = [r for r in rows if r["set"] == "core"]
    vals = {r["page_id"]: (r["m" + NUM], r["m" + DEN]) for r in ms}
    cells: dict = {}
    for r in core:
        c = cells.setdefault(r["cell"], [0.0, 0.0, 0, r["cell_frame"]])
        if r["footnotes"] >= 1:
            c[0] += vals[r["page_id"]][0]
            c[1] += vals[r["page_id"]][1]
        c[2] += 1                                     # every measured page keeps its place in its cell
    want = sum(c[3] / c[2] * c[0] for c in cells.values()) / sum(c[3] / c[2] * c[1] for c in cells.values())
    assert got["value"] == pytest.approx(want)
    assert got["pages"] == sum(1 for r in core if r["footnotes"] >= 1)


def test_too_few_pages_or_clusters_give_no_value(drawn):
    tmp, _, _ = drawn
    rec = read_draw(tmp / "capped")
    ms = measures(rec[0])
    res = report(ms, rec, Plan(measures=["m"], targets=["set:table"], resamples=50, min_pages=10_000,
                               min_clusters=1), page="page_id")
    assert all(r["value"] is None and r["too_few"] for r in res["rates"])


def test_excluded_pages_have_no_value_and_their_cell_stands_for_them(drawn):
    tmp, _, _ = drawn
    rec = read_draw(tmp / "capped")
    rows, manifest = rec
    ms = [r for r in measures(rows) if r["system"] == "a"]
    gone = {rows[0]["page_id"], rows[5]["page_id"]}
    got = next(r for r in report(ms, rec, Plan(measures=["m"], targets=["population"], resamples=0, min_pages=1,
                                               min_clusters=1), exclude=gone)["rates"] if r["weighting"] == "design")
    vals = {r["page_id"]: (r["m" + NUM], r["m" + DEN]) for r in ms if r["page_id"] not in gone}
    assert got["value"] == pytest.approx(estimate(rows, manifest, vals, "population", "design", resamples=0).value)


def test_pairs_use_the_same_resamples_and_a_copy_differs_by_nothing(drawn):
    tmp, _, _ = drawn
    rec = read_draw(tmp / "capped")
    ms = measures(rec[0], ("a", "b"), shift=0.5)
    ms += [{**r, "system": "c"} for r in ms if r["system"] == "a"]
    plan = Plan(measures=["m"], targets=["population"], pair_measures=["m"], pair_weightings=["design"],
                resamples=300, min_pages=1, min_clusters=1, noise=0.0001)
    res = report(ms, rec, plan)
    pairs = {(r["system_a"], r["system_b"]): r for r in res["pairs"]}
    ac = pairs[("a", "c")]
    assert ac["difference"] == 0 and ac["lo"] == 0 and ac["hi"] == 0 and not ac["separates"]
    ab = pairs[("a", "b")]
    assert ab["difference"] == pytest.approx(ab["rate_a"] - ab["rate_b"]) and ab["difference"] < 0
    assert ab["separates"] and ab["hi"] < 0 and ab["beyond_noise"] and ab["p"] <= 2 / 301
    assert len(res["pairs"]) == 3 and {r["family"] for r in res["pairs"]} == {"among"}


def test_a_systems_own_flags_restrict_its_rate_and_both_sides_of_a_pair(drawn):
    tmp, _, _ = drawn
    rec = read_draw(tmp / "capped")
    ms = measures(rec[0])
    core = [r["page_id"] for r in rec[0] if r["set"] == "core"]
    flags = {("a", core[0]): {"loop": True}, ("b", core[1]): {"loop": True}}
    plan = Plan(measures=["m"], targets=["population"], variants=[Variant.parse("no loop: !loop")],
                pair_measures=["m"], pair_variants=["no loop"], resamples=0, min_pages=1, min_clusters=1)
    flags_all = {(s, p): {"loop": False} for s in "ab" for p in core} | flags
    res = report(ms, rec, plan, flags=flags_all)
    a = next(r for r in res["rates"] if r["system"] == "a" and r["variant"] == "no loop" and r["weighting"] == "design")
    full = next(r for r in res["rates"] if r["system"] == "a" and r["variant"] == "all pages"
                and r["weighting"] == "design")
    assert a["pages"] == full["pages"] - 1
    pair = next(r for r in res["pairs"] if r["weighting"] == "design")
    assert pair["pages"] == full["pages"] - 2


def test_reweighting_to_a_draws_own_cells_is_its_design(drawn):
    tmp, _, _ = drawn
    rec = read_draw(tmp / "capped")
    rows, manifest = rec
    again, _ = reweight(rows, manifest, rows, manifest, "core", "frame")
    assert [(r["cell"], r["cell_frame"]) for r in again] == [(r["cell"], r["cell_frame"]) for r in rows]
    ms = measures(rows)
    plan = Plan(measures=["m"], targets=["population"], resamples=100, min_pages=1, min_clusters=1,
                weightings=[Weighting.parse("design=design"), Weighting.parse(f"own=cells:{tmp / 'capped'}")])
    res = report(ms, rec, plan, records={str(tmp / "capped"): rec})
    by = {(r["system"], r["weighting"]): r for r in res["rates"]}
    assert by[("a", "own")]["value"] == pytest.approx(by[("a", "design")]["value"])


def test_an_uncapped_draw_post_stratified_to_a_capped_draws_cells(drawn):
    tmp, _, _ = drawn
    plain, capped = read_draw(tmp / "plain"), read_draw(tmp / "capped")
    rows, manifest = plain
    at_limit = {c["cell"]: c["frame"] for c in capped[1]["sets"][0]["cells"] if c["cell"] not in ("rest", "all")}
    assert at_limit, "the capped draw holds a cluster at its limit"
    re_rows, _ = reweight(rows, manifest, *capped, "core", "frame")
    for r in re_rows:
        if r["set"] == "core":
            assert r["cell"] == (r["cluster"] if r["cluster"] in at_limit else "rest")
    ms = measures(rows)
    plan = Plan(measures=["m"], targets=["population"], resamples=0, min_pages=1, min_clusters=1,
                weightings=[Weighting.parse(f"post=cells:{tmp / 'capped'}")])
    got = next(r for r in report(ms, plain, plan, records={str(tmp / "capped"): capped})["rates"]
               if r["system"] == "a")
    vals = {r["page_id"]: (r["m" + NUM], r["m" + DEN]) for r in ms if r["system"] == "a"}
    cells: dict = {}
    sizes = {c["cell"]: c["frame"] for c in capped[1]["sets"][0]["cells"]}
    for r in rows:
        if r["set"] != "core":
            continue
        cell = r["cluster"] if r["cluster"] in at_limit else "rest"
        c = cells.setdefault(cell, [0.0, 0.0, 0])
        c[0] += vals[r["page_id"]][0]
        c[1] += vals[r["page_id"]][1]
        c[2] += 1
    want = (sum(sizes[k] / c[2] * c[0] for k, c in cells.items())
            / sum(sizes[k] / c[2] * c[1] for k, c in cells.items()))
    assert got["value"] == pytest.approx(want)


def test_conditions_and_holm():
    page = {"footnotes": 2, "set": "core", "flag": None}
    assert Condition.parse("footnotes>=1").holds(page) and not Condition.parse("footnotes<1").holds(page)
    assert Condition.parse("set==core").holds(page) and Condition.parse("set!=table").holds(page)
    assert Condition.parse("!flag").holds(page) and not Condition.parse("flag").holds(page)
    assert Condition.parse("flag!=x").holds(page) and not Condition.parse("flag==x").holds(page)
    # a value with outer whitespace (a cluster named "A title | ") matches as written without it
    assert not Condition.parse("cluster!=A title | ").holds({"cluster": "A title | "})
    with pytest.raises(ValueError, match="no such column"):
        Condition.parse("nothing").holds(page)
    v = Variant.parse("core footnotes: set==core; footnotes>=1")
    assert v.name == "core footnotes" and v.holds(page) and v.describe() == "set == core and footnotes >= 1"
    assert holm([0.01, 0.04, 0.03, 0.005]) == pytest.approx([0.03, 0.06, 0.06, 0.02])


# --- the command --------------------------------------------------------------------------------------------------

def test_sample_report_writes_rates_pairs_and_every_input_by_hash(drawn, capsys):
    tmp, _, _ = drawn
    rows, _ = read_draw(tmp / "capped")
    r = random.Random(3)
    folders = []
    for s in ("a", "b"):
        pages = {p["page_id"]: (r.randint(0, 5), 100, BODY) for p in rows}
        folders.append(f"{s}={scored_folder(tmp / ('scored-' + s), pages)}")
    findings = tmp / "findings.parquet"
    pq.write_table(pa.Table.from_pylist([{"page_id": rows[0]["page_id"], "check": "omission", "action": "review"}]),
                   findings)
    out = tmp / "report"
    main(["sample", "report", str(tmp / "capped"), *folders, "--out", str(out), "--measure", "cer_furniture-neutral_alnum",
          "--measure", "cer_full_alnum", "--pairs", "cer_full_alnum", "--variant", "footnote pages: footnotes>=1",
          "--pages", str(findings), "--variant", "truth not flagged: !flagged", "--split", "set",
          "--resamples", "50", "--min-pages", "1", "--min-clusters", "1", "--ground-truth", "example/truth@0123",
          "--noise", "0.0004"])
    for f in ("measures.parquet", "rates.parquet", "rates.csv", "pairs.parquet", "pairs.csv", "report.md",
              "report.yaml"):
        assert (out / f).exists(), f
    man = yaml.safe_load((out / "report.yaml").read_text())
    assert man["schema"] == "linecaster.report/1" and man["ground_truth"] == "example/truth@0123"
    assert set(man["draw"]["files"]) == {"draw.parquet", "draw.yaml", "design.yaml"}
    assert all(v.startswith("sha256:") for v in man["draw"]["files"].values())
    assert {i["system"] for i in man["measures"]["inputs"]} == {"a", "b"}
    assert man["pages"][0]["sha256"].startswith("sha256:")
    rates = pq.read_table(out / "rates.parquet").to_pylist()
    assert {r["variant"] for r in rates} >= {"all pages", "footnote pages", "truth not flagged", "set: core"}
    md = (out / "report.md").read_text()
    assert "## `cer_full_alnum`" in md and "## Paired differences" in md
    assert "pairs of 2 systems" in capsys.readouterr().out


def test_strata_weights_sum_a_census_exactly_and_post_stratify_the_sampled_stratum(drawn):
    tmp, _, _ = drawn
    rows, manifest = read_draw(tmp / "capped")
    table = next(s for s in manifest["strata"] if s["name"] == "table")
    assert table["sampled"] == table["pages"], "the fixture's table stratum is a census"
    vals = {r["page_id"]: (r["m" + NUM], r["m" + DEN]) for r in measures(rows) if r["system"] == "a"}
    core = next(s for s in manifest["sets"] if s["name"] == "core")
    frames = {c["cell"]: c["frame"] for c in core["cells"]}
    for r in rows:                                     # the census pages leave the cells' frames of stratum none
        if r["stratum"] == "table":
            frames[r["cluster"] if r["cluster"] in frames and r["cluster"] != "rest" else "rest"] -= 1
    y = sum(vals[r["page_id"]][0] for r in rows if r["stratum"] == "table")
    x = sum(vals[r["page_id"]][1] for r in rows if r["stratum"] == "table")
    cells: dict = {}
    for r in rows:
        if r["stratum"] == "none":
            c = cells.setdefault(r["cell"], [0.0, 0.0, 0])
            c[0] += vals[r["page_id"]][0]
            c[1] += vals[r["page_id"]][1]
            c[2] += 1
    y += sum(frames[k] / c[2] * c[0] for k, c in cells.items())
    x += sum(frames[k] / c[2] * c[1] for k, c in cells.items())
    got = estimate(rows, manifest, vals, "population", "strata", resamples=200)
    assert got.value == pytest.approx(y / x) and got.lo < got.value < got.hi
    assert "table (a census, each page once)" in got.speaks_for and "post-stratified" in got.speaks_for
    # the census alone has no sampling error
    only = estimate(rows, manifest, vals, "stratum:table", "strata", resamples=200)
    assert only.lo == only.hi == pytest.approx(only.value)
    # the weighted pages add up to the population's pages
    from linecaster.evaluation.estimates import Estimator
    _, pages, *_ = Estimator(rows, manifest, "population", "strata", resamples=0)._totals(
        {p: (0.0, 1.0) for p in vals}, None)
    assert pages == pytest.approx(manifest["population"]["pages"])


def test_the_title_balanced_rate_is_the_mean_over_clusters(drawn):
    tmp, _, _ = drawn
    rec = read_draw(tmp / "capped")
    rows, _ = rec
    ms = measures(rows)
    plan = Plan(measures=["m"], targets=["set:core"], weightings=[Weighting.parse("titles=clusters")],
                pair_measures=["m"], resamples=100, min_pages=1, min_clusters=1)
    res = report(ms, rec, plan)
    got = next(r for r in res["rates"] if r["system"] == "a")
    vals = {r["page_id"]: (r["m" + NUM], r["m" + DEN]) for r in ms if r["system"] == "a"}
    by: dict = {}
    for r in rows:
        if r["set"] == "core":
            c = by.setdefault(r["cluster"], [0.0, 0.0])
            c[0] += vals[r["page_id"]][0]
            c[1] += vals[r["page_id"]][1]
    assert got["value"] == pytest.approx(sum(e / n for e, n in by.values()) / len(by))
    assert got["clusters"] == len(by) and got["lo"] < got["value"] < got["hi"]
    assert res["pairs"][0]["difference"] == pytest.approx(res["pairs"][0]["rate_a"] - res["pairs"][0]["rate_b"])


def test_a_measure_at_page_is_the_mean_of_the_pages_rates(drawn):
    tmp, _, _ = drawn
    rec = read_draw(tmp / "capped")
    rows, _ = rec
    ms = measures(rows)
    plan = Plan(measures=["m@page"], targets=["set:core"], weightings=[Weighting.parse("as drawn=none")],
                pair_measures=[], resamples=0, min_pages=1, min_clusters=1)
    got = next(r for r in report(ms, rec, plan)["rates"] if r["system"] == "a")
    core = {r["page_id"] for r in rows if r["set"] == "core"}
    rates = [r["m" + NUM] / r["m" + DEN] for r in ms if r["system"] == "a" and r["page_id"] in core and r["m" + DEN]]
    assert got["measure"] == "m@page" and got["value"] == pytest.approx(sum(rates) / len(rates))


def test_groups_are_the_largest_sets_no_pair_separates():
    from linecaster.evaluation.report import groups
    key = {"measure": "m", "target": "t", "weighting": "w", "variant": "all pages"}
    rates = [{"system": s, "value": v, **key} for s, v in (("a", 0.1), ("b", 0.11), ("c", 0.2), ("d", 0.21))]
    apart = {("a", "c"), ("a", "d"), ("b", "d")}
    pairs = [{"system_a": x, "system_b": y, "family": "among", "separates_holm": (x, y) in apart, **key}
             for x, y in (("a", "b"), ("a", "c"), ("a", "d"), ("b", "c"), ("b", "d"), ("c", "d"))]
    got = {r["system"]: r["groups"] for r in groups(rates, pairs)}
    assert got == {"a": "a", "b": "ab", "c": "bc", "d": "c"}


def test_a_page_list_is_a_simple_random_sample_whose_rate_is_the_plain_pooled_one(drawn, capsys):
    tmp, _, _ = drawn
    rows, _ = read_draw(tmp / "capped")
    listed = [{"page_id": p["page_id"], "cluster": p["cluster"], "volume": p["page_id"][:-1]}
              for p in rows if p["set"] == "core"]
    r = random.Random(5)
    folders, sums = [], {}
    for s in ("a", "b"):
        pages = {p["page_id"]: (r.randint(0, 5), 100, BODY) for p in listed}
        sums[s] = sum(v[0] for v in pages.values()) / sum(v[1] for v in pages.values())
        folders.append(f"{s}={scored_folder(tmp / ('list-' + s), pages)}")
    plist = tmp / "pages.parquet"
    pq.write_table(pa.Table.from_pylist(listed), plist)
    counts = tmp / "counts.csv"
    clusters = Counter(p["cluster"] for p in listed)
    counts.write_text("cell,pages\n" + "".join(f"{c},{3 * n}\n" for c, n in clusters.items()))
    out = tmp / "list-report"
    main(["sample", "report", str(plist), *folders, "--out", str(out), "--measure", "cer_full_alnum",
          "--frame", "100000", "--resample", "pages", "--weighting", "plain=design",
          "--weighting", f"by title=post:{counts}", "--pairs", "cer_full_alnum", "--resamples", "100",
          "--min-pages", "1", "--min-clusters", "1", "--target", "population"])
    rates = {(x["system"], x["weighting"]): x for x in pq.read_table(out / "rates.parquet").to_pylist()}
    for s in ("a", "b"):
        assert rates[(s, "plain")]["value"] == pytest.approx(sums[s])
        assert rates[(s, "plain")]["pages"] == len(listed)
    assert "post-stratified" in rates[("a", "by title")]["speaks_for"]
    man = yaml.safe_load((out / "report.yaml").read_text())
    assert man["draw"]["page_list"] and man["draw"]["frame"] == 100000
    # a cluster model from another column: the volumes, resampled as clusters
    main(["sample", "report", str(plist), *folders, "--out", str(tmp / "vol"), "--measure", "cer_full_alnum",
          "--cluster-column", "volume", "--weighting", "titles=clusters", "--resamples", "50", "--min-pages", "1",
          "--min-clusters", "1", "--target", "population"])
    got = pq.read_table(tmp / "vol" / "rates.parquet").to_pylist()
    assert got[0]["clusters"] == len({p["volume"] for p in listed})
    # without --frame the list is resampled (its frame unknown); with --census it is not
    main(["sample", "report", str(plist), *folders, "--out", str(tmp / "nf"), "--measure", "cer_full_alnum",
          "--resample", "pages", "--resamples", "50", "--min-pages", "1", "--min-clusters", "1",
          "--target", "population", "--weighting", "plain=design"])
    nf = pq.read_table(tmp / "nf" / "rates.parquet").to_pylist()[0]
    assert nf["lo"] < nf["value"] < nf["hi"] and "drawn from" in nf["speaks_for"]
    main(["sample", "report", str(plist), *folders, "--out", str(tmp / "cen"), "--measure", "cer_full_alnum",
          "--census", "--resamples", "50", "--min-pages", "1", "--min-clusters", "1", "--target", "population",
          "--weighting", "census=design"])
    cen = pq.read_table(tmp / "cen" / "rates.parquet").to_pylist()[0]
    assert cen["lo"] == cen["hi"] == pytest.approx(cen["value"])


def test_poststratify_pools_small_clusters_into_one_cell():
    from linecaster.evaluation.report import OTHER, poststratify
    rows = [{"page_id": f"p{i}", "set": "s", "cluster": "big" if i < 6 else "small"} for i in range(8)]
    got = poststratify(rows, "s", {"big": 600, "small": 50, "unsampled": 25})
    assert {r["cell"] for r in got} == {"big", OTHER}
    assert next(r for r in got if r["cell"] == OTHER)["cell_frame"] == 75
    assert next(r for r in got if r["cell"] == "big")["cell_frame"] == 600
    with pytest.raises(ValueError, match="no page count"):
        poststratify(rows, "s", {"big": 600})


def test_poststratify_by_expected_pages_pools_what_the_counts_make_small():
    from linecaster.evaluation.report import OTHER, poststratify
    rows = [{"page_id": f"p{i}", "set": "s", "cluster": "big" if i < 15 else "mid"} for i in range(20)]
    # 20 pages: big expects 20 * 600/1000 = 12, mid 20 * 300/1000 = 6, so only big has its own cell
    got = poststratify(rows, "s", {"big": 600, "mid": 300, "unsampled": 100}, min_expected=10)
    assert {r["cell"] for r in got} == {"big", OTHER}
    assert next(r for r in got if r["cell"] == OTHER)["cell_frame"] == 400
    assert Weighting.parse("t=post-expected:counts.csv").sizes == "expected"


def test_the_furniture_rule_takes_its_lines_and_share():
    furn = Counter("the annals of example town".split())
    out = "THE ANNALS OF EXAMPLE TOWN\nA B C\n" + BODY
    assert FurnitureNeutral(lines=0).set_aside(out, furn, "alnum") == out
    assert FurnitureNeutral(lines=2, share="1/2").set_aside(out, furn, "alnum") == "A B C\n" + BODY
    half = "THE ANNALS OF other words\n" + BODY        # 3 of 5 words: past 1/2, short of 2/3
    assert FurnitureNeutral(share="1/2").set_aside(half, furn, "alnum") == BODY
    assert FurnitureNeutral(share="2/3").set_aside(half, furn, "alnum") == half


def test_normal_p_values_the_margin_test_and_the_finite_population_correction():
    import numpy as np

    from linecaster.evaluation.report import _p_normal, _shrink
    assert _p_normal(0.002, 0.001) == pytest.approx(0.0455, abs=1e-4)
    assert _p_normal(0.0003, 0.001, margin=0.00036) == 1.0
    assert _p_normal(-0.00236, 0.001, margin=0.00036) == pytest.approx(0.0455, abs=1e-4)
    boot = np.array([0.9, 1.1])
    assert _shrink(1.0, boot, 0.19).tolist() == pytest.approx([0.91, 1.09])
    assert _shrink(1.0, boot, 0.0) is boot


def test_pairs_with_normal_p_values_and_the_margin_after_holm(drawn):
    tmp, _, _ = drawn
    rec = read_draw(tmp / "capped")
    ms = measures(rec[0], ("a", "b"), shift=0.5)
    plan = Plan(measures=["m"], targets=["population"], pair_measures=["m"], pair_weightings=["design"],
                resamples=300, min_pages=1, min_clusters=1, p_value="normal", noise=0.0)
    got = report(ms, rec, plan)["pairs"]
    assert got and all(r["se"] is not None and 0 <= r["p"] <= 1 for r in got)
    assert all(r["beyond_noise_holm"] == (r["p_beyond_noise_holm"] < 0.05) for r in got)
    # with a margin of 0 the margin test is the normal test
    assert all(r["p_beyond_noise"] == pytest.approx(r["p"]) for r in got)


# --- two ways of one measure --------------------------------------------------------------------------------------

def test_two_ways_of_one_measure_differ_by_nothing_and_an_offset_is_found(drawn):
    """A quick scorer and the suite it stands for, as two parts of one column: identical ways differ by 0 [0, 0];
    one that counts an error more on every page is found apart (the pair separates)."""
    from linecaster.evaluation.report import ways

    tmp, _, _ = drawn
    rec = read_draw(tmp / "capped")
    r = random.Random(5)
    folder = scored_folder(tmp / "scored", {p["page_id"]: (r.randint(0, 5), 100, BODY) for p in rec[0]})
    with pytest.raises(ValueError, match="no rate cer_full_reading"):
        ways(folder, "cer", "cer_full_alnum", "cer_full_reading")
    same = ways(folder, "cer", "cer_full_alnum", "cer_body_alnum")
    assert [p["columns"]["system"][0] for p in same] == ["scored:quick", "scored:suite"]
    offset = [same[0], {**same[1], "columns": {**same[1]["columns"], "cer" + NUM: [
        v + 1 for v in same[1]["columns"]["cer" + NUM]]}}]
    plan = Plan(measures=["cer"], targets=["population"], pair_measures=["cer"], pair_weightings=["as drawn"],
                resamples=200, min_pages=1, min_clusters=1)
    for parts, apart in ((same, False), (offset, True)):
        path = write_measures(parts, tmp / f"ways-{apart}.parquet")
        rows, meta = read_measures(path)
        assert meta["ways"]["cer"]["quick"] == {"rate": "cer_full_alnum", "scorer": "ocrd-cer",
                                                "sha256": "sha256:01", "text": "full", "lane": "alnum"}
        assert meta["ways"]["cer"]["suite"]["rate"] == "cer_body_alnum"
        (pair,) = report(rows, rec, plan, pooling=poolings(meta))["pairs"]
        if apart:
            assert pair["separates"] and pair["difference"] < 0 and pair["hi"] < 0
        else:
            assert (pair["difference"], pair["lo"], pair["hi"], pair["separates"]) == (0, 0, 0, False)


# --- pooling ------------------------------------------------------------------------------------------------------

def test_a_macro_measure_is_the_mean_of_the_pages_rates_in_the_report_as_in_the_evidence(tmp_path):
    """A measure the benchmark pools macro: page measures record each column's pooling, and the report's rate (as
    drawn, the scored pages as a census) is the evidence's, the mean of the pages' rates, not the ratio of sums."""
    import sys

    sys.path.insert(0, str(Path(__file__).parent))
    from test_score_run import _m, _pooled, _setup

    from linecaster.evaluation.report import page_list_record

    _setup(tmp_path)
    ev = _pooled(tmp_path, measures={"cer": _m("ocrd-cer", "macro"), "bag_of_words": _m("ocrd-bag-of-words")})
    folder = tmp_path / "scores-0"
    path = write_measures([page_measures(folder, lanes=())], tmp_path / "measures.parquet")
    rows, meta = read_measures(path)
    pooled = poolings(meta)
    assert pooled["cer_full_diplomatic"] == "macro" and pooled["bag_of_words_full_diplomatic"] == "micro"
    rec = page_list_record([{"page_id": r["page_id"], "item_id": r["item_id"]} for r in rows], census=True)
    plan = Plan(measures=["cer_full_diplomatic", "bag_of_words_full_diplomatic"], targets=["population"],
                weightings=[Weighting("as drawn", "none")], resamples=0, min_pages=1, min_clusters=1)
    got = {r["measure"]: r["value"] for r in _report(rows, rec, plan, pooling=pooled)["rates"]}
    for name in plan.measures:
        assert got[name] == pytest.approx(ev["metrics"][name]["value"])
    # pages of other lengths: the mean of the pages' rates, not the ratio of the sums
    c = "cer_full_diplomatic"
    longer = [{**r, c + NUM: 1.0, c + DEN: 10.0} if k == 0 else {**r, c + NUM: 1.0, c + DEN: 100.0}
              for k, r in enumerate(rows)]
    for pool, want in (("macro", (0.1 + 0.01) / 2), ("micro", 2 / 110)):
        (rate,) = [r for r in _report(longer, rec, plan, pooling={**pooled, c: pool})["rates"] if r["measure"] == c]
        assert rate["value"] == pytest.approx(want)
    with pytest.raises(ValueError, match="no pooling named"):
        _report(rows, rec, plan, pooling={})
