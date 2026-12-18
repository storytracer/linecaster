"""Judgments (``linecaster.judgments``, ``linecaster.engines.judging``): the task entry and the sided vocabularies, the
judge's question, orders and probabilities (a fake server), the cache, the review sample's design and draw,
agreement against worked examples, the corrected estimate against hand computations and a coverage simulation,
and the review folder, the standard exports and the import round trip. Every item here is written for these tests."""
import json
import math
import random
from pathlib import Path

import numpy as np
import pytest
from PIL import Image
from pydantic import ValidationError

from linecaster.catalog.judgment import JudgmentDoc
from linecaster.catalog.registry import catalog
from linecaster.catalog.vocabulary import VocabularyDoc
from linecaster.engines import judging
from linecaster.judgments import agreement, estimate, export, records, sample
from linecaster.judgments.records import AnnotatorRef, JudgmentItem, Verdict, read_items, read_verdicts, write_lines

TASK = "transcription-difference"


# ------------------------------------------------------------------------------------------------ the catalog

def test_mirror_pairs_both_ways_and_belongs_to_sided_schemes():
    base = {"schema": "linecaster.vocabulary", "scheme": "difference", "description": "x", "targets": ["difference"],
            "values": {"a_better": {"definition": "a"}, "b_better": {"definition": "b"}, "equal": {"definition": "e"}}}
    v = VocabularyDoc.model_validate({**base, "mirror": {"a_better": "b_better", "b_better": "a_better"}})
    assert v.mirrored("a_better") == "b_better" and v.mirrored("equal") == "equal"
    with pytest.raises(ValidationError, match="both ways"):
        VocabularyDoc.model_validate({**base, "mirror": {"a_better": "b_better"}})
    with pytest.raises(ValidationError, match="does not list"):
        VocabularyDoc.model_validate({**base, "mirror": {"a_better": "c", "c": "a_better"}})
    with pytest.raises(ValidationError, match="two sides"):
        VocabularyDoc.model_validate({**base, "targets": ["page"], "mirror": {"a_better": "b_better",
                                                                             "b_better": "a_better"}})


def test_task_entry_rules():
    ok = {"schema": "linecaster.judgment", "id": "t", "description": "d", "target": "difference",
          "scheme": "difference", "views": ["crop", "texts", "context"], "order": "both"}
    assert JudgmentDoc.model_validate(ok).sided
    with pytest.raises(ValidationError, match="two sides"):
        JudgmentDoc.model_validate({**ok, "target": "text", "views": ["crop", "texts"]})
    with pytest.raises(ValidationError, match="context"):
        JudgmentDoc.model_validate({**ok, "target": "pair", "views": ["page", "context"], "order": "fixed"})


def test_catalog_tasks_resolve_with_their_vocabulary_hash():
    c = catalog()
    for tid in ("transcription-difference", "transcription-block-difference", "output-preference",
                "error-attribution", "ground-truth-check"):
        r = c.judgment(tid)
        assert r.content["scheme"]["sha256"] == c.vocabulary_sha256(c.judgments[tid][1].scheme)
    assert c._judgment_problems(c.dirs[0]) == []
    for preset in ("gemma-4-12b-qat-judge", "qwen3-vl-8b-judge"):
        assert c.resolve(preset).engine == "tagging.judge.v1"


# ------------------------------------------------------------------------------------------------ fixtures

def _image(path: Path, color=(240, 240, 230)) -> str:
    Image.new("RGB", (64, 24), color).save(path)
    return path.name


def _items(tmp_path: Path, n: int = 12, clusters: int = 4) -> Path:
    lines = []
    for i in range(n):
        crop = _image(tmp_path / f"c{i}.png", (200 + i % 50, 200, 200))
        lines.append({"schema": records.ITEM_SCHEMA, "id": f"d{i}", "task": TASK, "cluster": f"title-{i % clusters}",
                      "page": f"https://library.test/p/{i}", "images": {"crop": crop},
                      "texts": {"a": f"wurd{i}", "b": f"word{i}"}, "context": {"before": "a", "after": "b"}})
    p = tmp_path / "items.jsonl"
    p.write_text("".join(json.dumps(x) + "\n" for x in lines))
    return p


class FakeServer:
    """Answers like vLLM: the reply as JSON, the answer's token with its top log-probabilities; ``prefer`` maps
    the side shown as A's text to the key answered."""

    def __init__(self, choose):
        self.choose = choose
        self.calls = 0

    def __call__(self, who, url, key_env, body, timeout, retries):
        self.calls += 1
        text = body["messages"][0]["content"][-1]["text"]
        key, probs = self.choose(text)
        content = json.dumps({"reason": "seen", "answer": key})
        tokens = [{"token": t, "logprob": 0.0, "top_logprobs": []} for t in ('{"', "reason", '":', ' "seen', '",',
                                                                           ' "', "answer", '":', ' "')]
        tokens.append({"token": key, "logprob": math.log(probs[key]),
                       "top_logprobs": [{"token": k, "logprob": math.log(p)} for k, p in probs.items()]})
        tokens.append({"token": '"}', "logprob": 0.0, "top_logprobs": []})
        return {"choices": [{"message": {"content": content}, "finish_reason": "stop",
                             "logprobs": {"content": tokens}}], "usage": {"prompt_tokens": 10}}


def _engine(monkeypatch, tmp_path, choose):
    fake = FakeServer(choose)
    monkeypatch.setattr(judging, "post_chat", fake)
    from linecaster.judgments.run import judge_from_preset

    engine, who = judge_from_preset("gemma-4-12b-qat-judge", url="http://library.test/v1",
                                    cache_dir=str(tmp_path / "cache"), concurrency=1)
    return engine, who, fake


# ------------------------------------------------------------------------------------------------ the judge

def test_question_is_generated_from_the_task_and_vocabulary(tmp_path):
    task, _, vocab = __import__("linecaster.judgments.run", fromlist=["task_entry"]).task_entry(TASK)
    it = read_items(_items(tmp_path, 1))[0]
    q = judging.question(task, vocab, it, "ba", "short", 300)
    assert "Transcription A read here: «word0»" in q and "Transcription B read here: «wurd0»" in q
    for k, v in judging.keyed(vocab).items():
        assert f"{k}. {v}:" in q
    assert vocab.values["a_error"].definition in q and task.rubric[0] in q
    assert q.rstrip().endswith('one of 1, 2, 3, 4, 5, 6, 7, 8>"}')


def test_tasks_of_named_roles_and_of_one_text(tmp_path):
    """error-attribution names its sides by their roles and keeps them in place; ground-truth-check shows one text."""
    task_entry = __import__("linecaster.judgments.run", fromlist=["task_entry"]).task_entry
    task, _, vocab = task_entry("error-attribution")
    assert task.order == "fixed" and not vocab.mirror and judging.order_of(task, "any") == "ab"
    it = read_items(_items(tmp_path, 1))[0].model_copy(update={"task": "error-attribution"})
    q = judging.question(task, vocab, it, "ab", "short", 300)
    assert "Ground truth read here: «wurd0»" in q and "Output read here: «word0»" in q
    task, _, vocab = task_entry("ground-truth-check")
    one = it.model_copy(update={"task": "ground-truth-check", "texts": {"text": "the page's text"}})
    q = judging.question(task, vocab, one, "ab", "none", 0)
    assert "the page's text" in q and vocab.values["defect"].definition in q


def test_both_orders_mirror_back_and_inconsistency_is_cannot_tell(monkeypatch, tmp_path):
    from linecaster.judgments.run import task_entry

    task, _, vocab = task_entry(TASK)
    items = read_items(_items(tmp_path, 2))

    def choose(text):              # d0: the judge always says "A is wrong" (position bias); d1: it reads the print
        if "wurd1" in text.split("Transcription A read here:")[1].split("\n")[0]:
            return "1", {"1": 0.8, "2": 0.15, "6": 0.05}
        if "d1" and "word1" in text.split("Transcription A read here:")[1].split("\n")[0]:
            return "2", {"2": 0.7, "1": 0.2, "6": 0.1}
        return "1", {"1": 0.6, "2": 0.4}

    engine, who, fake = _engine(monkeypatch, tmp_path, choose)
    out = engine.judge(task, vocab, items, tmp_path)
    assert out[0]["value"] == "cannot_tell" and out[0]["consistent"] is False
    assert [o["value"] for o in out[0]["orders"]] == ["a_error", "b_error"]
    assert out[1]["value"] == "a_error" and out[1]["consistent"] is True
    p = out[1]["probabilities"]
    assert p["a_error"] == pytest.approx((0.8 + 0.7) / 2) and p["b_error"] == pytest.approx((0.15 + 0.2) / 2)
    assert out[1]["confidence"] == pytest.approx(0.75)
    assert fake.calls == 4
    again = engine.judge(task, vocab, items, tmp_path)           # a rerun asks nothing: the cache
    assert fake.calls == 4 and all(o["cached"] for v in again for o in v["orders"])
    assert [v["value"] for v in again] == [v["value"] for v in out]


def test_answer_probabilities_renormalize_and_report_uncovered():
    choice = {"logprobs": {"content": [{"token": "3", "top_logprobs": [
        {"token": "3", "logprob": math.log(0.6)}, {"token": "1", "logprob": math.log(0.2)},
        {"token": "x", "logprob": math.log(0.1)}]}, {"token": '"}'}]}}
    probs, uncovered = judging.answer_probabilities(choice, ["1", "2", "3"], "3")
    assert probs == pytest.approx({"1": 0.25, "2": 0.0, "3": 0.75})
    assert uncovered == pytest.approx(0.2)
    assert judging.answer_probabilities({}, ["1"], "1") == (None, None)


def test_order_per_item_is_seeded_and_fixed_for_one_sided_tasks():
    from linecaster.judgments.run import task_entry

    task, _, _ = task_entry(TASK)
    orders = [judging.order_of(task, f"i{k}") for k in range(200)]
    assert orders == [judging.order_of(task, f"i{k}") for k in range(200)]
    assert 70 < orders.count("ab") < 130


# ------------------------------------------------------------------------------------------------ sampling

def test_allocation_floors_census_and_total():
    sizes = sample.allocate({"x": 1000, "y": 100, "z": 10}, {"x": 0.1, "y": 0.5, "z": 0.5}, 200, 30)
    assert sizes["z"] == 10 and sizes["y"] >= 30 and sum(sizes.values()) == 200
    assert sample.allocate({"x": 5}, {"x": 0.5}, 50, 30) == {"x": 5}


def _verdicts(items, name, kind, fn, **extra):
    return [Verdict(item=it.id, task=TASK, annotator=AnnotatorRef(kind=kind, name=name), value=fn(it), **extra)
            for it in items]


def test_review_draw_is_stratified_by_verdict_with_disagreements_first(tmp_path):
    items = read_items(_items(tmp_path, 120, 30))
    judge = _verdicts(items, "judge", "model", lambda it: "a_error" if int(it.id[1:]) % 3 else "convention")
    other = _verdicts(items, "other", "model", lambda it: ("a_error" if int(it.id[1:]) % 3 else "convention")
                      if int(it.id[1:]) % 10 else "b_error")
    m = sample.draw_review(items, judge + other, TASK, "judge", tmp_path / "draw", 50, seed=4, versus="other",
                           min_per_stratum=10)
    names = [s["name"] for s in m["sets"]]
    assert names[0] == "disagree" and set(names) == {"disagree", "value-a-error", "value-convention"}
    m2 = sample.draw_review(items, judge + other, TASK, "judge", tmp_path / "draw2", 50, seed=4, versus="other",
                            min_per_stratum=10)
    assert (tmp_path / "draw" / "draw.parquet").read_bytes() == (tmp_path / "draw2" / "draw.parquet").read_bytes()
    from linecaster.data.sampling import read_draw

    rows, _ = read_draw(tmp_path / "draw")
    assert all(0 < r["probability"] <= 1 for r in rows) and len(rows) == m["record"]["pages"]


# ------------------------------------------------------------------------------------------------ agreement

def test_cohen_kappa_and_gwet_ac1_by_hand():
    # yes/yes 20, yes/no 5, no/yes 10, no/no 15: p_o .7, p_e .5 -> kappa .4; AC1 (.7 - .495) / .505
    a = ["y"] * 25 + ["n"] * 25
    b = ["y"] * 20 + ["n"] * 5 + ["y"] * 10 + ["n"] * 15
    assert agreement.cohen_kappa(a, b) == pytest.approx(0.4)
    assert agreement.gwet_ac1(a, b, ["y", "n"]) == pytest.approx((0.7 - 0.495) / 0.505)


def test_fleiss_kappa_worked_example():
    # Fleiss (1971) as worked in common references: 10 items, 14 raters, 5 categories -> 0.210
    t = [[0, 0, 0, 0, 14], [0, 2, 6, 4, 2], [0, 0, 3, 5, 6], [0, 3, 9, 2, 0], [2, 2, 8, 1, 1], [7, 7, 0, 0, 0],
         [3, 2, 6, 3, 0], [2, 5, 3, 2, 2], [6, 5, 2, 1, 0], [0, 2, 2, 3, 7]]
    assert agreement.fleiss_kappa(np.array(t)) == pytest.approx(0.210, abs=5e-4)


def test_krippendorff_alpha_worked_example():
    # Krippendorff (2011), "Computing Krippendorff's alpha-reliability", the nominal example: alpha = 0.743
    A = [1, 2, 3, 3, 2, 1, 4, 1, 2, None, None, None]
    B = [1, 2, 3, 3, 2, 2, 4, 1, 2, 5, None, 3]
    C = [None, 3, 3, 3, 2, 3, 4, 2, 2, 5, 1, None]
    D = [1, 2, 3, 3, 2, 4, 4, 1, 2, 5, 1, None]
    units = [[str(x) for x in u if x is not None] for u in zip(A, B, C, D)]
    assert agreement.krippendorff_alpha(units) == pytest.approx(0.743, abs=5e-4)


def test_agreement_report_pairs(tmp_path):
    items = read_items(_items(tmp_path, 40, 10))
    judge = _verdicts(items, "judge", "model", lambda it: "a_error" if int(it.id[1:]) % 4 else "b_error")
    person = _verdicts(items, "person", "human", lambda it: "a_error" if int(it.id[1:]) % 5 else "b_error")
    r = agreement.report(judge + person, TASK, items_path=str(tmp_path / "items.jsonl"), resamples=200)
    p = r["pairs"][0]
    assert p["items"] == 40 and p["clusters"] == 10
    assert p["agreement"] == pytest.approx(sum((i % 4 != 0) == (i % 5 != 0) for i in range(40)) / 40)
    assert p["agreement_ci"][0] <= p["agreement"] <= p["agreement_ci"][1]
    assert p["per_value"]["b_error"]["both"] == sum(1 for i in range(40) if i % 4 == 0 and i % 5 == 0)


# ------------------------------------------------------------------------------------------------ estimates

def _world(tmp_path, n=600, seed=0, err=0.2, total=150):
    """A judge that says a_error on 70 % of items and is wrong on ``err`` of them; people tell the truth."""
    r = random.Random(seed)
    lines = [{"schema": records.ITEM_SCHEMA, "id": f"w{i}", "task": TASK, "cluster": f"t{i % 60}",
              "texts": {"a": "x", "b": "y"}} for i in range(n)]
    (tmp_path / "items.jsonl").write_text("".join(json.dumps(x) + "\n" for x in lines))
    items = read_items(tmp_path / "items.jsonl")
    truth = {it.id: ("a_error" if r.random() < 0.6 else "convention") for it in items}
    jv = {}
    for it in items:
        t = truth[it.id]
        jv[it.id] = t if r.random() > err else ("convention" if t == "a_error" else "a_error")
    judge = _verdicts(items, "judge", "model", lambda it: jv[it.id])
    sample.draw_review(items, judge, TASK, "judge", tmp_path / "draw", total, seed=seed, min_per_stratum=20)
    from linecaster.data.sampling import read_draw

    rows, _ = read_draw(tmp_path / "draw")
    sampled = {x["item_id"] for x in rows}
    person = _verdicts([it for it in items if it.id in sampled], "person", "human", lambda it: truth[it.id])
    return items, judge + person, truth, rows


def test_estimate_by_hand_equals_the_stratified_mean(tmp_path):
    items, verdicts, truth, rows = _world(tmp_path)
    r = estimate.estimate_rates(items, verdicts, TASK, "judge", ["person"], str(tmp_path / "draw"),
                                values=["a_error"], resamples=100)
    jv = {v.item: v.value for v in verdicts if v.annotator.name == "judge"}
    by = {}                        # per stratum: design-weighted mean (cell's items in the frame over its sample)
    for x in rows:
        by.setdefault(x["stratum"], []).append((x["cell_frame"] / x["cell_sampled"],
                                                truth[x["item_id"]] == "a_error"))
    N = {h: sum(1 for i in jv if sample.stratum_name(jv[i]) == h) for h in by}
    hand = sum(N[h] * sum(w * y for w, y in v) / sum(w for w, _ in v) for h, v in by.items()) / len(items)
    v = r["values"][0]
    assert v["people_only"] == pytest.approx(hand, abs=1e-5) and v["corrected"] == pytest.approx(hand, abs=1e-5)
    assert v["judge_only"] == pytest.approx(sum(x == "a_error" for x in jv.values()) / len(items), abs=1e-5)
    assert v["corrected_ci"][0] <= v["corrected"] <= v["corrected_ci"][1]
    acc = r["accuracy"][0]
    assert acc["annotator"] == "judge" and 0.6 < acc["accuracy"] < 0.95


def test_estimate_covers_the_truth(tmp_path):
    """Over repeated draws, the 95 % normal interval of the corrected rate covers the population's true rate about
    95 % of the time (at least 85 % of 40 draws here)."""
    covered = 0
    runs = 40
    for s in range(runs):
        d = tmp_path / f"r{s}"
        d.mkdir()
        items, verdicts, truth, _ = _world(d, n=400, seed=s, total=100)
        r = estimate.estimate_rates(items, verdicts, TASK, "judge", ["person"], str(d / "draw"),
                                    values=["a_error"], resamples=0)
        true = sum(t == "a_error" for t in truth.values()) / len(truth)
        lo, hi = r["values"][0]["corrected_ci_normal"]
        covered += lo <= true <= hi
    assert covered >= 0.85 * runs


# ------------------------------------------------------------------------------------------------ export, import

def test_export_and_import_round_trip(tmp_path):
    items_path = _items(tmp_path, 30, 6)
    items = read_items(items_path)
    judge = _verdicts(items, "judge", "model", lambda it: "a_error", confidence=0.9)
    write_lines(tmp_path / "judge.jsonl", judge)
    sample.draw_review(items, judge, TASK, "judge", tmp_path / "draw", 10, min_per_stratum=5)
    out = tmp_path / "review"
    w = export.export(str(items_path), [str(tmp_path / "judge.jsonl")], TASK, str(out), sample=str(tmp_path / "draw"),
                      mode="blind")
    data = json.loads((out / "data.js").read_text().removeprefix("window.REVIEW = ").rstrip().rstrip(";"))
    assert len(data["items"]) == 10 and all("verdicts" not in e and "stratum" not in e for e in data["items"])
    assert all((out / e["images"]["crop"]).exists() for e in data["items"])
    assert [v["key"] for v in data["scheme"]["values"]][-1] == "0"
    assert (out / "index.html").read_text().count("linecaster.verdict/1") == 1
    page = json.loads((out / "web-annotation.jsonld").read_text())
    assert page["type"] == "AnnotationPage" and page["items"][0]["motivation"] == "assessing"
    assert page["items"][0]["body"][0] == {"type": "TextualBody", "purpose": "classifying", "value": "a_error"}
    tasks = json.loads((out / "label-studio" / "tasks.json").read_text())
    assert "predictions" not in tasks[0] and '<Choice value="a_faithful"' in (out / "label-studio" / "config.xml").read_text()
    assert len((out / "argilla" / "records.jsonl").read_text().splitlines()) == 10
    # what the review tool downloads: the value already read back to the item's sides
    e = data["items"][0]
    tool = {"schema": "linecaster.verdict/1", "item": e["id"], "item_sha256": e["sha256"], "task": TASK,
            "task_sha256": data["task"]["sha256"], "annotator": {"kind": "human", "name": "reviewer-1"},
            "value": "b_error", "mode": "blind", "shown_order": e["order"], "lead_time_s": 7.5}
    (tmp_path / "tool.jsonl").write_text(json.dumps(tool) + "\n")
    # a Label Studio export of the same item, the choice as shown
    shown = "a_error" if e["order"] == "ba" else "b_error"
    ls = [{"data": tasks[0]["data"], "annotations": [{"completed_by": 3, "result": [
        {"from_name": "verdict", "to_name": "image", "type": "choices", "value": {"choices": [shown]}}]}]}]
    (tmp_path / "ls.json").write_text(json.dumps(ls))
    n = export.import_verdicts([str(tmp_path / "tool.jsonl"), str(tmp_path / "ls.json")], str(tmp_path / "people.jsonl"),
                               items=str(items_path), sample=str(tmp_path / "draw"))
    assert n == 2
    got = read_verdicts([tmp_path / "people.jsonl"])
    assert [v.value for v in got] == ["b_error", "b_error"]
    assert all(v.annotator.kind == "human" and v.sample.pi for v in got)
    bad = dict(tool, item_sha256="sha256:other")
    (tmp_path / "bad.jsonl").write_text(json.dumps(bad) + "\n")
    with pytest.raises(ValueError, match="other content"):
        export.import_verdicts([str(tmp_path / "bad.jsonl")], str(tmp_path / "x.jsonl"), items=str(items_path))
    assert w["review"].endswith("index.html")


def test_export_shows_a_guide_and_one_text_items(tmp_path):
    """A one-text task's review folder carries the review's criteria (with their hash) and no check of the items."""
    crop = _image(tmp_path / "p.png")
    item = {"schema": records.ITEM_SCHEMA, "id": "p1", "task": "ground-truth-check", "cluster": "t",
            "images": {"page": crop}, "texts": {"text": "the page's text"}, "meta": {"check": "omission"}}
    (tmp_path / "items.jsonl").write_text(json.dumps(item) + "\n")
    (tmp_path / "criteria.md").write_text("A defect is a block of text missing.\n")
    from linecaster.judgments.export import export

    export(str(tmp_path / "items.jsonl"), [], "ground-truth-check", str(tmp_path / "out"), mode="blind",
           formats=["review"], guide=str(tmp_path / "criteria.md"))
    js = (tmp_path / "out" / "data.js").read_text()
    data = json.loads(js[js.index("{"):js.rindex("}") + 1])
    assert data["guide"]["text"].startswith("A defect") and data["guide"]["sha256"].startswith("sha256:")
    assert "omission" not in js and data["items"][0]["texts"] == {"text": "the page's text"}
