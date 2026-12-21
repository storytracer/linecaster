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


def _m(scorer: str, pooling: str = "micro", **own) -> dict:
    """A measure of a benchmark/5: its scorer and pooling (and its own texts or lanes)."""
    return {"scorer": scorer, "pooling": pooling, **own}


def _setup(tmp_path: Path, misread: bool = True, old: bool = False):
    """A ground truth of two pages, a run that read them (one word misread) and a benchmark; ``old``: the benchmark
    as a ``linecaster.benchmark/1`` file, with the metrics and lane names of its time."""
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
    bench = {"schema": "linecaster.benchmark/5", "id": "test-gt", "edition": 1,
             "dataset": {"repo": "example.org/gt@0123abc", "importer": "docling"},
             "pages": {"ids": IDS, "sha256": listing_sha256(IDS)}, "supports": {"roles": ["header", "footnote"]},
             "texts": ["full", "body"], "lanes": ["diplomatic", "alnum-nonmark"],
             "measures": {"cer": _m("ocrd-cer"), "bag_of_words": _m("ocrd-bag-of-words")},
             "summaries": ["role_words"], "bootstrap": {"over": "items", "seed": 0, "resamples": 50}}
    if old:
        del bench["measures"], bench["summaries"], bench["texts"]
        bench["bootstrap"] = {"seed": 0, "resamples": 50}
        bench.update({"schema": "linecaster.benchmark/1", "lanes": ["diplomatic@1", "alnum@1"],
                      "metrics": ["cer", "token_recall", "role_words"]})
    (tmp_path / "bench.yaml").write_text(yamlio.dump(bench))


def test_score_writes_scores_and_evidence_that_name_what_was_measured(tmp_path, capsys):
    _setup(tmp_path)
    cli.main(["score", str(tmp_path / "run"), str(tmp_path / "gt"), "--benchmark", str(tmp_path / "bench.yaml")])
    printed = capsys.readouterr().out
    assert "eligible" in printed and "cer_full_diplomatic" in printed
    ev = yamlio.read(tmp_path / "run" / "scores" / "evidence.yaml")
    assert ev["schema"] == "linecaster.evidence/5" and ev["recipe"] == "kraken-ppocrv6-medium-doclayoutv3"
    assert ev["run"]["run_id"] == "0" * 32 and ev["run"]["pipeline_sha256"] == "sha256:" + "1" * 64
    assert ev["benchmark"]["ref"] == "test-gt@1" and ev["scoring"]["policy"]["id"] == "page-layers"
    assert [x["id"] for x in ev["scoring"]["lanes"]] == ["diplomatic", "alnum-nonmark"]
    assert all(x["sha256"].startswith("sha256:") for x in ev["scoring"]["lanes"]) and ev["counts"]["missing"] == 0
    assert "unit" not in ev["scoring"] and ev["scoring"]["output"]["id"] == "literal"
    assert ev["scoring"]["words"]["tokenizer"] == "uax29"                     # the role words' tokenizer
    assert ev["scoring"]["aggregation"] == {"interval": "percentile-bootstrap", "over": "items"}
    assert [x["id"] for x in ev["scoring"]["texts"]] == ["full", "body"] and "elements" not in ev["scoring"]
    assert ev["benchmark"]["sha256_4"].startswith("sha256:") and ev["benchmark"]["sha256_4"] != ev["benchmark"]["sha256"]
    assert "U+FFFD" in ev["scoring"]["illegible"] and set(ev["scoring"]["software"]) == {"regex", "rapidfuzz", "uniseg"}
    assert ev["scoring"]["scorer"].startswith("linecaster ")
    # the measures, each with its scorer and the hash of the scorer's catalog entry
    from linecaster.catalog.registry import catalog

    assert ev["scoring"]["measures"] == [{"name": m, "id": s, "sha256": catalog().scorer(s).sha256, "main": main,
                                          "pooling": "micro"}
                                         for m, s, main in (("cer", "ocrd-cer", "cer"),
                                                            ("bag_of_words", "ocrd-bag-of-words", "bag_of_words"))]
    cer = ev["metrics"]["cer_full_diplomatic"]
    assert 0 < cer["value"] < 0.01 and cer["n"] == 2
    assert 0 < ev["metrics"]["bag_of_words_full_diplomatic"]["value"] < 0.05
    assert not {k for k in ev["metrics"] if k.startswith(("token_recall", "over_extraction"))}
    assert ev["metrics"]["role_recall_header"]["value"] == 1.0
    # the slices: every page in those its ground truth meets, each slice with its rates
    from linecaster.evaluation.slices import SLICES, page_slices

    want = page_slices(sample_transcription())
    assert set(ev["slices"]) == set(want) and all(ev["slices"][k]["pages"] == 2 for k in want)
    assert {ev["slices"][k]["definition"] for k in want} <= set(SLICES.values())
    assert ev["slices"][want[0]]["metrics"]["cer_full_diplomatic"] == cer
    import pyarrow.parquet as pq

    rows = pq.read_table(tmp_path / "run" / "scores" / "scores.parquet").to_pylist()
    # one record per page, text, lane and measure, each naming its measure, its scorer with the hash and the
    # linecaster that scored
    assert len(rows) == 2 * 2 * 2 * 2 and {r["benchmark"] for r in rows} == {"test-gt@1"}
    assert {r["schema"] for r in rows} == {"linecaster.score/3"} and {r["level"] for r in rows} == {"page"}
    assert {(r["measure"], r["scorer"], r["slot"], r["scorer_sha256"]) for r in rows} == {
        (m, s, "text", catalog().scorer(s).sha256) for m, s in (("cer", "ocrd-cer"), ("bag_of_words", "ocrd-bag-of-words"))}
    assert all(r["linecaster"] == ev["scoring"]["scorer"] for r in rows)
    first = [r for r in rows if r["text"] == "full" and r["lane"] == "diplomatic"]
    assert sum(r["s"] for r in first if r["scorer"] == "ocrd-cer") == 1
    assert all(r["s"] is None for r in first if r["scorer"] == "ocrd-bag-of-words")     # one table: no such value
    # the misread word and the word it should be: two differing words, on the second page
    assert [r["words_differing"] for r in first if r["scorer"] == "ocrd-bag-of-words"] == [0, 2]
    words = sum(r["words_true"] + r["words_output"] for r in first if r["scorer"] == "ocrd-bag-of-words")
    assert ev["metrics"]["bag_of_words_full_diplomatic"]["value"] == pytest.approx(2 / words)


def test_a_benchmark_1_file_still_scores_by_the_scorers_that_give_its_numbers(tmp_path, capsys):
    """An older definition is read as benchmark/5: its lanes by the strategies that do the same, its code-point CER
    by ``ocrd-cer-codepoint``, its word recall by ``ocrd-bag-of-words`` (with a warning: the rate is another)."""
    from linecaster.evaluation.benchmark import BenchmarkWarning

    _setup(tmp_path, old=True)
    with pytest.warns(BenchmarkWarning, match="token_recall and over_extraction are no rates any more"):
        cli.main(["score", str(tmp_path / "run"), str(tmp_path / "gt"), "--benchmark", str(tmp_path / "bench.yaml")])
    printed = capsys.readouterr().out
    assert "eligible" in printed and "cer_codepoint_full_diplomatic" in printed
    ev = yamlio.read(tmp_path / "run" / "scores" / "evidence.yaml")
    assert [x["id"] for x in ev["scoring"]["lanes"]] == ["diplomatic", "alnum-nonmark"]      # benchmark/1, upgraded
    assert [(x["name"], x["id"]) for x in ev["scoring"]["measures"]] == [("cer_codepoint", "ocrd-cer-codepoint"),
                                                                        ("bag_of_words", "ocrd-bag-of-words")]
    assert 0 < ev["metrics"]["cer_codepoint_full_diplomatic"]["value"] < 0.01
    assert "bag_of_words_full_diplomatic" in ev["metrics"] and ev["metrics"]["role_recall_header"]["value"] == 1.0


def test_a_run_missing_pages_is_not_eligible(tmp_path, capsys):
    _setup(tmp_path, misread=False)
    lines = (tmp_path / "run" / "pages" / "00000.jsonl").read_text().splitlines()
    (tmp_path / "run" / "pages" / "00000.jsonl").write_text(lines[0] + "\n")
    with pytest.raises(SystemExit) as stopped:              # scored and written, and the exit code says so
        cli.main(["score", str(tmp_path / "run"), str(tmp_path / "gt"), "--benchmark", str(tmp_path / "bench.yaml")])
    assert stopped.value.code == 1
    printed = capsys.readouterr()
    assert "pages 2, missing 1, failed 0; NOT eligible" in printed.out and "lacks 1 of the benchmark's pages" in printed.err
    assert (tmp_path / "run" / "scores" / "scores.parquet").is_file()
    assert (tmp_path / "run" / "scores" / "evidence.yaml").is_file()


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
    # other measures, another scorer of a measure, one scorer of another release (its hash): not scored alike
    from linecaster.evaluation.evidence_format import read_evidence

    same = read_evidence(yamlio.read(ev))
    for change in (lambda sc: sc["measures"].pop(), lambda sc: sc["measures"][0].update(sha256="sha256:" + "0" * 64),
                   lambda sc: sc["measures"][0].update(name="char"), lambda sc: sc.update(illegible="counted"),
                   lambda sc: sc["aggregation"].update(over="clusters", cluster="metadata.title"),
                   lambda sc: sc["measures"][0].update(pooling="macro"),
                   lambda sc: sc["measures"][0].update(texts=[sc["texts"][0]]),
                   lambda sc: sc["measures"][0].update(main="normalized"),
                   lambda sc: sc["software"].update(regex="0")):
        other = yamlio.read(ev)
        change(other["scoring"])
        assert same.comparable(same) and not same.comparable(read_evidence(other))
    # other texts: in the benchmark's hashes, and compared where a record has no benchmark/4 hash
    other = yamlio.read(ev)
    other["scoring"]["texts"].pop()
    assert same.comparable(read_evidence(other))                   # a benchmark/4 hash names the texts
    other["benchmark"].pop("sha256_4")
    assert not same.comparable(read_evidence(other))
    # the same measures in another order: scored alike, as the benchmark's hash says
    other = yamlio.read(ev)
    other["scoring"]["measures"].reverse()
    assert same.comparable(read_evidence(other))
    # an id of 0.18 in this format is refused, not read as the scorer it was
    other = yamlio.read(ev)
    other["scoring"]["measures"][0]["id"] = "cer"
    with pytest.raises(ValueError, match="a scorer id of linecaster 0.18"):
        read_evidence(other)


def test_rows_of_another_scorer_or_release_are_not_summarized_as_the_benchmark_s(tmp_path, capsys):
    import pyarrow.parquet as pq

    from linecaster.evaluation.benchmark import read_benchmark
    from linecaster.evaluation.run import summarize, upgrade_scores

    _setup(tmp_path)
    cli.main(["score", str(tmp_path / "run"), str(tmp_path / "gt"), "--benchmark", str(tmp_path / "bench.yaml")])
    rows = pq.read_table(tmp_path / "run" / "scores" / "scores.parquet").to_pylist()
    bench = read_benchmark(yamlio.read(tmp_path / "bench.yaml"))
    summarize(rows, [], bench, warn=False)                                  # its own rows: fine
    for change in ({"scorer": "ocrd-cer-codepoint"}, {"scorer_sha256": "sha256:" + "0" * 64}):
        with pytest.raises(ValueError, match="score them again"):
            summarize([{**r, **change} if r["measure"] == "cer" else r for r in rows], [], bench, warn=False)
    with pytest.raises(ValueError, match="a scorer id of linecaster 0.18"):
        upgrade_scores([{**rows[0], "scorer": "cer"}])


def test_a_benchmark_checks_its_page_set_and_what_its_ground_truth_supports():
    from linecaster.evaluation.benchmark import Benchmark, read_benchmark

    base = {"schema": "linecaster.benchmark/5", "id": "b", "dataset": {"repo": "x@1", "importer": "alto"},
            "pages": {"ids": IDS, "sha256": listing_sha256(IDS)}, "measures": {"cer": _m("ocrd-cer")},
            "texts": ["full", "body"], "lanes": ["diplomatic"], "bootstrap": {"over": "items"}}
    assert Benchmark.model_validate(base).sha256 == Benchmark.model_validate({**base, "description": "x"}).sha256
    assert Benchmark.model_validate(base).sha256 != Benchmark.model_validate(
        {**base, "measures": {"cer": _m("ocrd-cer-codepoint")}}).sha256
    for bad in ({"pages": {"ids": IDS, "sha256": "sha256:0"}}, {"dataset": {"repo": "x", "importer": "alto"}},
                {"summaries": ["confusion"]}, {"summaries": ["role_words"]}, {"summaries": ["cer"]},
                {"lanes": ["nowhere"]}, {"output": "casefold"}, {"metrics": ["cer"]}, {"unit": "codepoint"},
                {"scorers": ["ocrd-cer"]}, {"measures": {"cer": _m("cer")}}, {"measures": {"CER": _m("ocrd-cer")}},
                {"measures": {"cer": _m("ocrd-cer"), "char": _m("ocrd-cer")}},
                {"measures": {"cer": _m("ocrd-cer@1")}}, {"measures": {}}):
        with pytest.raises(ValueError):
            Benchmark.model_validate({**base, **bad})
    Benchmark.model_validate({**base, "summaries": ["confusion", "role_words"],
                              "supports": {"boxes": True, "roles": ["header"]}})
    with pytest.raises(ValueError):
        Benchmark.model_validate({**base, "schema": "linecaster.benchmark/3"})      # older formats: read_benchmark
    old = {k: v for k, v in base.items() if k not in ("measures", "texts", "bootstrap")}
    old = read_benchmark({**old, "schema": "linecaster.benchmark/1", "lanes": ["alnum@2", "alnum@1"],
                          "metrics": ["cer"]})
    assert (old.lanes, old.bound, old.schema_) == (["alnum", "alnum-nonmark"], {"cer_codepoint": "ocrd-cer-codepoint"},
                                                      "linecaster.benchmark/5")
    with pytest.raises(ValueError, match="unknown benchmark format"):
        read_benchmark({**base, "schema": "linecaster.benchmark/9"})


def test_evidence_from_before_0_10_is_read_upgraded_and_compared_with_none():
    from linecaster.evaluation.evidence_format import Evidence5, read_evidence

    old = {"schema": "linecaster.evidence/2", "recipe": "kraken-ppocrv6-medium-doclayoutv3@2", "source": "own-run",
           "benchmark": {"ref": "b@1", "sha256": "sha256:" + "0" * 64},
           "scoring": {"policy": "page-layers@1", "lanes": ["alnum@2"], "scorer": "linecaster-scorer@1"},
           "metrics": {"cer": {"value": 0.1}}, "date": "2026-11-14"}
    ev = read_evidence(old)
    assert isinstance(ev, Evidence5) and ev.upgraded_from == "linecaster.evidence/2"
    assert [x.id for x in ev.scoring.lanes] == ["alnum"] and ev.scoring.measures == []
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
              str(tmp_path / "strata.yaml"), "--profile-language", "en", "--seed", "1", "--measure", "cer=ocrd-cer"])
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


def _pooled(tmp_path: Path, **bench) -> dict:
    data = yamlio.read(tmp_path / "bench.yaml")
    data.update(bench)
    (tmp_path / "bench.yaml").write_text(yamlio.dump(data))
    out = tmp_path / ("scores-" + str(len(list(tmp_path.glob("scores-*")))))
    cli.main(["score", str(tmp_path / "run"), str(tmp_path / "gt"), "--benchmark", str(tmp_path / "bench.yaml"),
              "--out", str(out)])
    return yamlio.read(out / "evidence.yaml")


def test_a_measure_names_its_pooling_and_macro_is_the_mean_of_the_pages_rates(tmp_path):
    import pyarrow.parquet as pq

    _setup(tmp_path)
    micro = _pooled(tmp_path)
    macro = _pooled(tmp_path, measures={"cer": _m("ocrd-cer", "macro"), "bag_of_words": _m("ocrd-bag-of-words")})
    rows = [r for r in pq.read_table(tmp_path / "scores-1" / "scores.parquet").to_pylist()
            if r["measure"] == "cer" and r["text"] == "full" and r["lane"] == "diplomatic"]
    by_page = [(r["s"] + r["d"] + r["i"]) / r["n"] for r in rows]
    assert macro["metrics"]["cer_full_diplomatic"]["value"] == pytest.approx(sum(by_page) / len(by_page))
    assert micro["metrics"]["cer_full_diplomatic"]["value"] == pytest.approx(
        sum(r["s"] + r["d"] + r["i"] for r in rows) / sum(r["n"] for r in rows))
    assert macro["metrics"]["bag_of_words_full_diplomatic"] == micro["metrics"]["bag_of_words_full_diplomatic"]
    assert [(m["name"], m["pooling"]) for m in macro["scoring"]["measures"]] == [("cer", "macro"),
                                                                                ("bag_of_words", "micro")]
    from linecaster.evaluation.evidence_format import read_evidence

    assert macro["benchmark"]["sha256"] != micro["benchmark"]["sha256"]
    assert not read_evidence(macro).comparable(read_evidence(micro))


def test_the_bootstrap_resamples_clusters_of_a_page_value_and_refuses_pages_without_one(tmp_path):
    _setup(tmp_path)
    for name in ("gt", "run/pages"):                              # every page of the one item has its title
        f = tmp_path / name / "00000.jsonl"
        lines = [json.loads(x) for x in f.read_text().splitlines()]
        for x in lines:
            x["page"]["metadata"] = {"title": "A history"}
        f.write_text("".join(json.dumps(x) + "\n" for x in lines))
    ev = _pooled(tmp_path, bootstrap={"seed": 0, "resamples": 50, "over": "clusters", "cluster": "metadata.title"})
    assert "sha256_4" not in ev["benchmark"]                      # benchmark/4 resampled items only
    assert ev["scoring"]["aggregation"]["over"] == "clusters"
    assert ev["scoring"]["aggregation"]["cluster"] == "metadata.title"
    with pytest.raises(ValueError, match="no value of metadata.volume"):
        _pooled(tmp_path, bootstrap={"seed": 0, "resamples": 50, "over": "clusters", "cluster": "metadata.volume"})
    with pytest.raises(ValueError, match="over clusters names the page value"):
        from linecaster.evaluation.benchmark import read_benchmark

        read_benchmark({**yamlio.read(tmp_path / "bench.yaml"), "bootstrap": {"over": "clusters"}})


def test_an_item_split_over_two_clusters_is_refused():
    from types import SimpleNamespace

    from linecaster.evaluation.run import clusters_of

    bench = SimpleNamespace(bootstrap=SimpleNamespace(over="clusters", cluster="metadata.title"))
    pages = [{"page_id": "a_1", "item_id": "a", "cluster": "x"}, {"page_id": "a_2", "item_id": "a", "cluster": "y"}]
    with pytest.raises(ValueError, match="items split over two clusters of metadata.title: a"):
        clusters_of(pages, bench)
    assert clusters_of([{**p, "cluster": "x"} for p in pages], bench) == {"a_1": "x", "a_2": "x"}


def test_a_measure_compares_its_own_texts_and_lanes(tmp_path):
    """A measure of texts, elements or tables may name its own texts and lanes in place of the benchmark's: every
    text and lane is prepared once, and each measure keeps its own rows and rates."""
    import pyarrow.parquet as pq

    _setup(tmp_path)
    ev = _pooled(tmp_path, measures={"cer": _m("ocrd-cer"),
                                     "bag_of_words": _m("ocrd-bag-of-words", texts=["body"], lanes=["alnum"])})
    rows = pq.read_table(tmp_path / "scores-0" / "scores.parquet").to_pylist()
    assert {(r["text"], r["lane"]) for r in rows if r["measure"] == "bag_of_words"} == {("body", "alnum")}
    assert {(r["text"], r["lane"]) for r in rows if r["measure"] == "cer"} == {
        (t, ln) for t in ("full", "body") for ln in ("diplomatic", "alnum-nonmark")}
    assert [k for k in ev["metrics"] if k.startswith("bag_of_words")] == ["bag_of_words_body_alnum"]
    (bow,) = [m for m in ev["scoring"]["measures"] if m["name"] == "bag_of_words"]
    assert [x["id"] for x in bow["texts"]] == ["body"] and [x["id"] for x in bow["lanes"]] == ["alnum"]
    assert [x["id"] for x in ev["scoring"]["lanes"]] == ["diplomatic", "alnum-nonmark"]   # the benchmark's own
    assert "sha256_4" not in ev["benchmark"]


def test_a_text_only_a_measure_of_texts_compares_is_not_cut_into_elements(tmp_path):
    """A measure of the text slot may compare a scored text the scorers of elements do not (furniture-neutral):
    the elements are compared in the texts of the measures of elements, tables and formulas alone."""
    import pyarrow.parquet as pq

    from linecaster.evaluation.benchmark import read_benchmark

    _setup(tmp_path)
    measures = {"cer": _m("ocrd-cer"), "cer_set_aside": _m("ocrd-cer-codepoint", texts=["furniture-neutral"]),
                "element_cer": _m("ocrd-cer-element"), "formula_ned": _m("omnidocbench-edit-formula")}
    data = {**yamlio.read(tmp_path / "bench.yaml"), "measures": measures,
            "elements": {"matching": "ngram-containment"}}
    assert read_benchmark(data).element_texts == ["full", "body"]
    assert read_benchmark({**data, "measures": {**measures, "element_cer": _m("ocrd-cer-element", texts=["body"]),
                                                "formula_ned": measures["formula_ned"]}}).element_texts == [
        "full", "body"]
    no_formula = {k: v for k, v in measures.items() if k != "formula_ned"}
    no_formula["element_cer"] = _m("ocrd-cer-element", texts=["body"])
    assert read_benchmark({**data, "measures": no_formula}).element_texts == ["body"]
    ev = _pooled(tmp_path, measures=measures, elements={"matching": "ngram-containment"})
    assert "cer_set_aside_furniture-neutral_diplomatic" in ev["metrics"]
    el = pq.read_table(tmp_path / "scores-0" / "elements.parquet").to_pylist()
    assert {r["text"] for r in el if r["measure"] == "element_cer"} == {"full", "body"}


def test_benchmark_5_names_what_linecaster_decides():
    """Nothing linecaster decides is a default: the texts, each measure's pooling, what the bootstrap resamples, and
    the matching where a measure compares elements."""
    from linecaster.evaluation.benchmark import Benchmark

    base = {"schema": "linecaster.benchmark/5", "id": "b", "dataset": {"repo": "x@1", "importer": "alto"},
            "pages": {"ids": IDS, "sha256": listing_sha256(IDS)}, "measures": {"cer": _m("ocrd-cer")},
            "texts": ["full", "body"], "lanes": ["diplomatic"], "bootstrap": {"over": "items"}}
    Benchmark.model_validate(base)
    for gone, said in (("texts", "texts: name the scored texts"), ("lanes", r"lanes: name the lanes \(lanes: "
                                                                             r"\[diplomatic\]"),
                       ("bootstrap", "bootstrap")):
        with pytest.raises(ValueError, match=said):
            Benchmark.model_validate({k: v for k, v in base.items() if k != gone})
    with pytest.raises(ValueError, match="bootstrap.over"):
        Benchmark.model_validate({**base, "bootstrap": {"seed": 1}})
    with pytest.raises(ValueError, match=r"a measure names its scorer and its pooling \(cer: \{scorer: ocrd-cer"):
        Benchmark.model_validate({**base, "measures": {"cer": "ocrd-cer"}})
    with pytest.raises(ValueError, match="pooling"):
        Benchmark.model_validate({**base, "measures": {"cer": {"scorer": "ocrd-cer"}}})
    with pytest.raises(ValueError, match="pooling"):
        Benchmark.model_validate({**base, "measures": {"cer": _m("ocrd-cer", "mean")}})
    # a scoring recipe names its texts and lanes; a benchmark/4 is read naming 0.19's default lane
    recipe = {k: v for k, v in base.items() if k not in ("measures", "texts", "lanes")}
    assert Benchmark.model_validate({**recipe, "scoring": "omnidocbench-suite"}).lanes == ["diplomatic"]
    import warnings

    from linecaster.evaluation.benchmark import read_benchmark

    old = {k: v for k, v in base.items() if k not in ("texts", "lanes", "bootstrap")}
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        b4 = read_benchmark({**old, "schema": "linecaster.benchmark/4", "measures": {"cer": "ocrd-cer"}})
    assert b4.lanes == ["diplomatic"] and b4.texts == ["full", "body"]
    assert any("its lanes diplomatic" in str(w.message) for w in caught)
    b4 = read_benchmark({**old, "schema": "linecaster.benchmark/4", "measures": {"cer": "ocrd-cer"},
                         "lanes": ["alnum"]})
    assert b4.lanes == ["alnum"]
    element = {**base, "measures": {"cer": _m("ocrd-cer"), "element_ned": _m("omnidocbench-edit-element")}}
    with pytest.raises(ValueError, match="elements.matching: element_ned compare elements: name the matching"):
        Benchmark.model_validate(element)
    b = Benchmark.model_validate({**element, "elements": {"matching": "ngram-containment"}})
    assert b.elements.matching == "ngram-containment"
    # a measure's own texts and lanes: only where its slot compares texts in lanes
    with pytest.raises(ValueError, match="fills the formula slot, which takes the benchmark's texts and lanes"):
        Benchmark.model_validate({**base, "measures": {"cer": _m("ocrd-cer"), "formula_ned": _m(
            "omnidocbench-edit-formula", texts=["body"])}, "elements": {"matching": "ngram-containment"}})
    with pytest.raises(ValueError, match="lanes: unknown"):
        Benchmark.model_validate({**base, "measures": {"cer": _m("ocrd-cer", lanes=["nowhere"])}})
    with pytest.raises(ValueError, match="texts: unknown"):
        Benchmark.model_validate({**base, "measures": {"cer": _m("ocrd-cer", texts=["margins"])}})
    with pytest.raises(ValueError, match="name one at least"):
        Benchmark.model_validate({**base, "measures": {"cer": _m("ocrd-cer", texts=[])}})
    # a scoring recipe names its measures' pooling, texts and matching
    rc = Benchmark.model_validate({k: v for k, v in base.items() if k not in ("measures", "texts")}
                                  | {"scoring": "ocrd-pubtabnet-omnidocbench"})
    assert rc.texts == ["full", "body"] and rc.elements.matching == "ngram-containment"
    assert {rc.pooling(m) for m in rc.measures} == {"micro"}


def test_an_evidence_4_record_is_read_naming_what_0_19_scored_with():
    from linecaster.catalog.registry import catalog
    from linecaster.evaluation.benchmark import TEXTS_0_19
    from linecaster.evaluation.evidence_format import read_evidence, texts_0_19

    assert TEXTS_0_19 == {t: catalog().scored_text(t).sha256 for t in ("full", "body")}
    assert texts_0_19(["cer_body_diplomatic", "cer"], ["diplomatic"]) == ["body"]
    assert texts_0_19(["cer_full_alnum-nonmark", "cer_body_alnum-nonmark"], ["alnum-nonmark"]) == ["full", "body"]
    assert texts_0_19(["omnidocbench_text_ned"], ["diplomatic"]) == ["full", "body"]     # none named: the default
    # the measures of 0.19's suite recipes, which named the text full
    suite = [("omnidocbench", "omnidocbench-suite")]
    assert texts_0_19(["omnidocbench_text_ned"], ["diplomatic"], suite) == ["full"]
    assert texts_0_19(["omnidocbench_text_ned", "omnidocbench_formula"], ["diplomatic"],
                      [*suite, ("omnidocbench_formula", "omnidocbench-cdm-suite")]) == ["full"]
    assert texts_0_19(["omnidocbench_text_ned", "recall"], ["diplomatic"],
                      [*suite, ("recall", "bhl-ocr-eval-recall")]) == ["full", "body"]
    assert texts_0_19(["cer_body_diplomatic"], ["diplomatic"], suite) == ["body"]        # what the rates name first
    record = yamlio.read(Path(__file__).parent / "frozen" / "0.19.2" / "scores" / "evidence.yaml")
    record["scoring"]["measures"] = [{"name": "omnidocbench", "id": "omnidocbench-suite",
                                      "sha256": "sha256:" + "0" * 64}]
    record["metrics"] = {"omnidocbench_text_ned": record["metrics"][next(iter(record["metrics"]))]}
    record.pop("slices", None)
    record.pop("strata", None)
    assert [t.id for t in read_evidence(record).scoring.texts] == ["full"]
    ev = read_evidence(yamlio.read(Path(__file__).parent / "frozen" / "0.19.2" / "scores" / "evidence.yaml"))
    assert ev.benchmark.sha256_4 == ev.benchmark.sha256 and ev.upgraded_from == "linecaster.evidence/4"
    assert {m.pooling for m in ev.scoring.measures} == {"micro"} and ev.scoring.aggregation.over == "items"
