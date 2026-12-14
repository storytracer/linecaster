"""``linecaster score`` end to end: a run's page records against a ground truth's, by a benchmark, into score
records and an evidence record that names the run, the benchmark and the scoring; ``linecaster evidence``."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

pytest.importorskip("rapidfuzz")

from linecaster import cli  # noqa: E402
from linecaster.catalog import yamlio  # noqa: E402
from linecaster.data import Page  # noqa: E402
from linecaster.data.sample import listing_sha256  # noqa: E402
from linecaster.testing import sample_transcription  # noqa: E402

IDS = ["library.test_item1_0001", "library.test_item1_0002"]


def _records(folder: Path, name: str, transcriptions: dict) -> None:
    folder.mkdir(parents=True)
    with open(folder / "00000.jsonl", "w") as f:
        for pid, t in transcriptions.items():
            page = Page(page_id=pid, item_id="library.test_item1", transcriptions={name: t})
            f.write(json.dumps({"schema": "linecaster.page/3", "id": pid, "text": t.text, "page": page.record()})
                    + "\n")


def _setup(tmp_path: Path, misread: bool = True):
    truth = {}
    for pid in IDS:
        t = sample_transcription()
        t.source.kind, t.annotators[0].kind = "ground_truth", "human"
        truth[pid] = t
    out = {}
    for pid in IDS:
        t = sample_transcription()
        if misread and pid == IDS[1]:
            t.lines[2].reading.text = t.lines[2].reading.text.replace("species", "spccies")
        out[pid] = t
    _records(tmp_path / "gt", "ground_truth", truth)
    _records(tmp_path / "run" / "pages", "ocr_new", out)
    (tmp_path / "run" / "run.yaml").write_text(yamlio.dump({"run_id": "0" * 32, "pipeline_sha256": "sha256:" + "1" * 64,
                                                            "recipe": {"ref": "kraken-ppocrv6-medium-doclayoutv3"}}))
    bench = {"schema": "linecaster.benchmark/1", "id": "test-gt", "edition": 1,
             "dataset": {"repo": "example.org/gt@0123abc", "importer": "docling"},
             "pages": {"ids": IDS, "sha256": listing_sha256(IDS)}, "supports": {"roles": ["header", "footnote"]},
             "lanes": ["diplomatic@1", "alnum@1"], "metrics": ["cer", "token_recall", "role_words"],
             "bootstrap": {"seed": 0, "resamples": 50}}
    (tmp_path / "bench.yaml").write_text(yamlio.dump(bench))


def test_score_writes_scores_and_evidence_that_name_what_was_measured(tmp_path, capsys):
    _setup(tmp_path)
    cli.main(["score", str(tmp_path / "run"), str(tmp_path / "gt"), "--benchmark", str(tmp_path / "bench.yaml")])
    printed = capsys.readouterr().out
    assert "eligible" in printed and "cer_full_diplomatic" in printed
    ev = yamlio.read(tmp_path / "run" / "scores" / "evidence.yaml")
    assert ev["schema"] == "linecaster.evidence/3" and ev["recipe"] == "kraken-ppocrv6-medium-doclayoutv3"
    assert ev["run"]["run_id"] == "0" * 32 and ev["run"]["pipeline_sha256"] == "sha256:" + "1" * 64
    assert ev["benchmark"]["ref"] == "test-gt@1" and ev["scoring"]["policy"]["id"] == "page-layers"
    assert [x["id"] for x in ev["scoring"]["lanes"]] == ["diplomatic", "alnum-nonmark"]      # benchmark/1, upgraded
    assert all(x["sha256"].startswith("sha256:") for x in ev["scoring"]["lanes"]) and ev["counts"]["missing"] == 0
    assert ev["scoring"]["unit"] == "codepoint" and ev["scoring"]["output"]["id"] == "literal"
    assert ev["scoring"]["scorer"].startswith("linecaster ")
    cer = ev["metrics"]["cer_full_diplomatic"]
    assert 0 < cer["value"] < 0.01 and cer["n"] == 2
    assert ev["metrics"]["role_recall_header"]["value"] == 1.0
    # the slices: every page in those its ground truth meets, each slice with its rates
    from linecaster.evaluation.slices import SLICES, page_slices

    want = page_slices(sample_transcription())
    assert set(ev["slices"]) == set(want) and all(ev["slices"][k]["pages"] == 2 for k in want)
    assert {ev["slices"][k]["definition"] for k in want} <= set(SLICES.values())
    assert ev["slices"][want[0]]["metrics"]["cer_full_diplomatic"] == cer
    import pyarrow.parquet as pq

    rows = pq.read_table(tmp_path / "run" / "scores" / "scores.parquet").to_pylist()
    assert len(rows) == 2 * 2 * 2 and {r["benchmark"] for r in rows} == {"test-gt@1"}
    assert sum(r["s"] for r in rows if r["text"] == "full" and r["lane"] == "diplomatic") == 1


def test_a_run_missing_pages_is_not_eligible(tmp_path, capsys):
    _setup(tmp_path, misread=False)
    lines = (tmp_path / "run" / "pages" / "00000.jsonl").read_text().splitlines()
    (tmp_path / "run" / "pages" / "00000.jsonl").write_text(lines[0] + "\n")
    cli.main(["score", str(tmp_path / "run"), str(tmp_path / "gt"), "--benchmark", str(tmp_path / "bench.yaml")])
    assert "NOT eligible" in capsys.readouterr().out


def test_evidence_compare_only_like_with_like(tmp_path, capsys):
    _setup(tmp_path)
    cli.main(["score", str(tmp_path / "run"), str(tmp_path / "gt"), "--benchmark", str(tmp_path / "bench.yaml")])
    ev = tmp_path / "run" / "scores" / "evidence.yaml"
    cli.main(["evidence", "check", str(ev)])
    cli.main(["evidence", "compare", str(ev), str(ev)])
    assert "cer_full_alnum-nonmark" in capsys.readouterr().out
    other = yamlio.read(ev)
    other["scoring"]["lanes"] = other["scoring"]["lanes"][:1]
    (tmp_path / "other.yaml").write_text(yamlio.dump(other))
    with pytest.raises(SystemExit):
        cli.main(["evidence", "compare", str(ev), str(tmp_path / "other.yaml")])


def test_a_benchmark_checks_its_page_set_and_what_its_ground_truth_supports():
    from linecaster.evaluation.benchmark import Benchmark, read_benchmark

    base = {"schema": "linecaster.benchmark/2", "id": "b", "dataset": {"repo": "x@1", "importer": "alto"},
            "pages": {"ids": IDS, "sha256": listing_sha256(IDS)}}
    assert Benchmark.model_validate(base).sha256 == Benchmark.model_validate({**base, "description": "x"}).sha256
    assert Benchmark.model_validate(base).sha256 != Benchmark.model_validate({**base, "unit": "codepoint"}).sha256
    for bad in ({"pages": {"ids": IDS, "sha256": "sha256:0"}}, {"dataset": {"repo": "x", "importer": "alto"}},
                {"metrics": ["confusion"]}, {"lanes": ["nowhere"]}, {"output": "casefold"}):
        with pytest.raises(ValueError):
            Benchmark.model_validate({**base, **bad})
    old = read_benchmark({**base, "schema": "linecaster.benchmark/1", "lanes": ["alnum@2", "alnum@1"]})
    assert (old.lanes, old.unit, old.schema_) == (["alnum", "alnum-nonmark"], "codepoint", "linecaster.benchmark/2")
    with pytest.raises(ValueError, match="unknown benchmark format"):
        read_benchmark({**base, "schema": "linecaster.benchmark/9"})


def test_evidence_from_before_0_10_is_read_upgraded_and_compared_with_none():
    from linecaster.evaluation.evidence_format import Evidence3, read_evidence

    old = {"schema": "linecaster.evidence/2", "recipe": "kraken-ppocrv6-medium-doclayoutv3@2", "source": "own-run",
           "benchmark": {"ref": "b@1", "sha256": "sha256:" + "0" * 64},
           "scoring": {"policy": "page-layers@1", "lanes": ["alnum@2"], "scorer": "linecaster-scorer@1"},
           "metrics": {"cer": {"value": 0.1}}, "date": "2026-11-14"}
    ev = read_evidence(old)
    assert isinstance(ev, Evidence3) and ev.upgraded_from == "linecaster.evidence/2"
    assert [x.id for x in ev.scoring.lanes] == ["alnum"] and ev.scoring.unit == "codepoint"
    assert not ev.comparable(ev)                      # no hashes: comparable to no record


def test_the_conventions_check_warns_where_a_lane_does_not_apply_the_ground_truths_normalizations(tmp_path, capsys):
    """A ground truth that declares what its transcription already is (``Source.normalized``): each score record
    names what the lane does not apply (``conventions``), and the run warns of it once per lane."""
    from linecaster.evaluation.lanes import uncovered
    from linecaster.evaluation.run import ConventionsWarning

    assert uncovered(["nfc", "long-s", "r-rotunda"], "alnum") == ["r-rotunda"]          # nfkc subsumes long-s
    assert uncovered(["long-s"], "diplomatic") == ["long-s"]
    assert uncovered(["long-s"], "diplomatic", output="latin-historic") == []           # the output strategy does
    assert uncovered(["divided-words"], "alnum", output="unicode-marks+flow") == ["divided-words"]   # structure: no
    _setup(tmp_path)
    for f in (tmp_path / "gt").glob("*.jsonl"):
        rows = [json.loads(x) for x in f.read_text().splitlines()]
        for r in rows:
            r["page"]["transcriptions"]["ground_truth"]["source"]["normalized"] = ["nfc", "long-s"]
        f.write_text("".join(json.dumps(r) + "\n" for r in rows))
    with pytest.warns(ConventionsWarning, match="lane diplomatic: the ground truth already applies long-s"):
        cli.main(["score", str(tmp_path / "run"), str(tmp_path / "gt"), "--benchmark", str(tmp_path / "bench.yaml")])
    assert "conventions: lane diplomatic does not apply long-s" in capsys.readouterr().out
    import pyarrow.parquet as pq

    rows = pq.read_table(tmp_path / "run" / "scores" / "scores.parquet").to_pylist()
    assert {r["lane"]: tuple(r["conventions"]) for r in rows} == {"diplomatic": ("long-s",),
                                                                 "alnum-nonmark": ("long-s",)}


def test_a_benchmark_s_sample_rule_chooses_its_pages(tmp_path):
    from linecaster.data.sample import SampleRule, sample_pairs
    from linecaster.evaluation.benchmark import read_benchmark
    from linecaster.evaluation.run import score_run, wanted_pages

    _setup(tmp_path)
    rule = {"pages": 1, "seed": 3}
    want = [s.page_id for s in sample_pairs([("library.test_item1", p) for p in IDS], SampleRule(**rule)).selected]
    bench = yamlio.read(tmp_path / "bench.yaml")
    bench["pages"] = {"rule": rule, "sha256": listing_sha256(want)}
    bench = read_benchmark(bench)
    assert wanted_pages(bench, tmp_path / "gt") == want
    assert score_run(tmp_path / "run" / "pages", tmp_path / "gt", bench)["pages_scored"] == 1
    bench.pages.sha256 = listing_sha256(IDS)
    with pytest.raises(ValueError, match="page set"):
        wanted_pages(bench, tmp_path / "gt")


def _profiled(tmp_path: Path):
    """A ground truth of six pages of two items (two blank, two with digits, two of text) and a run that read them."""
    from linecaster.data.transcription import Annotator, Source, Transcription

    def page(text: str | None) -> Transcription:
        t = Transcription(source=Source(kind="ground_truth", dataset="example.org/gt@0123abc", format="text"))
        a = t.add_annotator(Annotator(step="import", name="test", kind="human"))
        t.add_region(a, "p", role="paragraph")
        if text is not None:
            t.add_line(a, "p_l0", region="p", text=text)
        return t

    texts = [None, "1848 1849 1850 12", "The quick brown fox", None, "Table of 44 55 66 77", "jumps over the lazy dog"]
    ids = [f"library.test_item{n // 3 + 1}_{n % 3 + 1:04d}" for n in range(6)]
    for name, folder in (("ground_truth", tmp_path / "gt"), ("ocr_new", tmp_path / "run" / "pages")):
        folder.mkdir(parents=True)
        with open(folder / "00000.jsonl", "w") as f:
            for pid, text in zip(ids, texts):
                t = page(text if name == "ground_truth" or text is None else text.replace("quick", "quiek"))
                p = Page(page_id=pid, item_id=pid.rsplit("_", 1)[0], transcriptions={name: t})
                f.write(json.dumps({"schema": "linecaster.page/3", "id": pid, "text": t.text, "page": p.record()})
                        + "\n")
    (tmp_path / "run" / "run.yaml").write_text(yamlio.dump({"run_id": "0" * 32, "pipeline_sha256": "sha256:" + "1" * 64,
                                                            "recipe": {"ref": "kraken-ppocrv6-medium-doclayoutv3"}}))
    (tmp_path / "strata.yaml").write_text(yamlio.dump({"strata": [
        {"name": "blank", "where": {"blank": True}, "take": 1},
        {"name": "numeric", "where": {"digit_share": {"min": 0.5}}, "take": "all"},
        {"name": "other", "where": {}, "take": "all"}]}))
    return ids


def test_profile_and_strata_rules_from_the_ground_truth_to_the_evidence(tmp_path, capsys):
    """``ground-truth profile``, ``benchmark init --strata``, ``score``: rates by stratum and by profile dimension."""
    import pyarrow.parquet as pq

    from linecaster.evaluation.benchmark import read_benchmark

    ids = _profiled(tmp_path)
    cli.main(["ground-truth", "profile", str(tmp_path / "gt"), "--language", "en", "--out",
              str(tmp_path / "profile.parquet")])
    table = pq.read_table(tmp_path / "profile.parquet")
    rows = {r["page_id"]: r for r in table.to_pylist()}
    assert [rows[i]["blank"] for i in ids] == [True, False, False, True, False, False]
    assert rows[ids[1]]["digit_share"] == 1.0 and rows[ids[0]]["long_tail_characters"] is None
    assert table.schema.metadata[b"language"] == b"en" and table.schema.metadata[b"cldr"]
    assert {(r["language"], r["language_source"]) for r in rows.values()} == {("en", "given")}
    assert all(r["passage_languages"] == [] for r in rows.values())
    printed = capsys.readouterr().out
    assert "blank" in printed and "given on 6 pages (en 6)" in printed
    assert "languages recorded on passages: on 0 pages" in printed
    cli.main(["benchmark", "init", str(tmp_path / "gt"), str(tmp_path / "bench.yaml"), "--strata",
              str(tmp_path / "strata.yaml"), "--profile-language", "en", "--seed", "1"])
    data = yamlio.read(tmp_path / "bench.yaml")
    assert data["pages"]["stratum_counts"] == [{"name": "blank", "listed": 2, "selected": 1},
                                               {"name": "numeric", "listed": 2, "selected": 2},
                                               {"name": "other", "listed": 2, "selected": 2}]
    assert data["pages"]["no_stratum"] == 0 and data["pages"]["profile_language"] == "en"
    assert data["pages"]["rule"]["strata"][0] == {"name": "blank", "where": {"blank": True}, "take": 1}
    assert data["strata"] == ["stratum"] and len(data["pages"]["ids"]) == 5
    out = capsys.readouterr().out
    assert "stratum blank: 1 of 2 pages" in out
    bench = read_benchmark(data)
    # the counts describe the page set and are not part of what the benchmark does; the language is
    assert read_benchmark({**data, "pages": {k: v for k, v in data["pages"].items()
                                             if k not in ("stratum_counts", "no_stratum")}}).sha256 == bench.sha256
    assert read_benchmark({**data, "pages": {**data["pages"], "profile_language": "de"}}).sha256 != bench.sha256
    # the rule alone gives the same page set
    from linecaster.evaluation.run import wanted_pages

    ruled = read_benchmark({**data, "pages": {k: v for k, v in data["pages"].items() if k != "ids"}})
    assert set(wanted_pages(ruled, tmp_path / "gt")) == set(data["pages"]["ids"])
    data["strata"] = ["stratum", "profile.blank", "profile.digit_share"]
    (tmp_path / "bench.yaml").write_text(yamlio.dump(data))
    cli.main(["score", str(tmp_path / "run"), str(tmp_path / "gt"), "--benchmark", str(tmp_path / "bench.yaml")])
    evidence = yamlio.read(next((tmp_path / "run" / "scores").glob("evidence*.yaml")))
    strata = evidence["strata"]
    assert {k: v["pages"] for k, v in strata["pages:stratum"].items()} == {"blank": 1, "numeric": 2, "other": 2}
    assert {k: v["pages"] for k, v in strata["pages:profile.blank"].items()} == {"no": 4, "yes": 1}
    assert set(strata["pages:profile.digit_share"]) == {"0.0", "0.5", "1.0"}
    assert strata["pages:stratum"]["other"]["metrics"]["cer"]["value"] > 0
    assert strata["pages:stratum"]["numeric"]["metrics"]["cer"]["value"] == 0


def test_a_benchmark_checks_the_profile_dimensions_its_strata_name(tmp_path):
    from linecaster.evaluation.benchmark import read_benchmark

    _setup(tmp_path)
    bench = yamlio.read(tmp_path / "bench.yaml")
    with pytest.raises(ValueError, match="page profile's dimensions"):
        read_benchmark({**bench, "strata": ["profile.density"]})
    read_benchmark({**bench, "strata": ["profile.footnotes"]})
