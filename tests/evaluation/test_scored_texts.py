"""Scored texts: catalog entries that say what of a page both sides are compared by (``linecaster.evaluation.render``)."""
from __future__ import annotations

from pathlib import Path

import pytest

from linecaster.catalog.schema import ScoredTextDoc
from linecaster.data import Annotator, Transcription
from linecaster.evaluation.render import scored_text, text


def _page() -> Transcription:
    t = Transcription()
    a = t.add_annotator(Annotator(step="import", name="test", kind="human"))
    for k, (role, s) in enumerate([("header", "THE HISTORY"), ("paragraph", "Body text."), ("page_number", "12")]):
        t.add_region(a, f"r{k}", [0, 60 * k, 1000, 50], role=role)
        t.add_line(a, f"r{k}_l0", region=f"r{k}", text=s)
    t.add_order(a, [r.id for r in t.regions], [ln.id for ln in t.lines])
    return t


def test_full_and_body_are_entries_with_the_layers_of_both_sides():
    full, body = scored_text("full"), scored_text("body")
    assert full.truth == full.output == ("body", "furniture", "notes") and full.maker is None
    assert body.truth == body.output == ("body", "notes")
    assert full.slots == ("text", "element", "table", "formula")
    assert full.sha256 != body.sha256 and full.sha256.startswith("sha256:")
    t = _page()
    assert text(t, "full") == text(t, ("body", "furniture", "notes")) == "THE HISTORY\nBody text.\n12"
    assert text(t, "body") == "Body text."
    assert full.texts(t, Transcription()) == ("THE HISTORY\nBody text.\n12", "")
    with pytest.raises(KeyError, match="unknown scored text 'both'"):
        scored_text("both")


def test_an_entry_names_known_layers_and_settings_only_with_a_class():
    base = {"schema": "linecaster.scored-text", "id": "x", "description": "d", "truth": ["body"], "output": ["body"]}
    assert ScoredTextDoc.model_validate(base).functional() == {"truth": ["body"], "output": ["body"], "settings": {}}
    with pytest.raises(ValueError, match="unknown layers"):
        ScoredTextDoc.model_validate({**base, "truth": ["bodies"]})
    with pytest.raises(ValueError, match="settings are a class's"):
        ScoredTextDoc.model_validate({**base, "settings": {"lines": 4}})
    # the description and the sources describe and are no part of the hash
    a = ScoredTextDoc.model_validate({**base, "description": "other", "sources": ["example.org"]})
    assert a.functional() == ScoredTextDoc.model_validate(base).functional()


FROZEN = Path(__file__).parent / "frozen" / "0.19.2"


def _benchmark(**over) -> dict:
    from linecaster.catalog import yamlio

    data = yamlio.read(FROZEN / "benchmark.yaml")
    return {**data, "measures": {"cer": "ocrd-cer", "wer": "ocrd-wer", "bag_of_words": "ocrd-bag-of-words",
                                 "cer_codepoint": "ocrd-cer-codepoint"},
            "texts": ["full", "body", "furniture-neutral"], "lanes": ["alnum", "diplomatic"],
            "strata": [], "bootstrap": {"seed": 42, "resamples": 0}, **over}


def test_furniture_neutral_is_scored_as_the_texts_export_computes_it(tmp_path):
    """Two paths to the furniture-neutral comparison: the scoring's rows of the scored text, and the page measures
    computed from the texts export (``page_measures``), are the same numbers."""
    import shutil
    import warnings

    import pyarrow as pa
    import pyarrow.parquet as pq

    from linecaster import cli
    from linecaster.catalog import yamlio
    from linecaster.evaluation.report import page_measures

    pytest.importorskip("rapidfuzz")
    (tmp_path / "benchmark.yaml").write_text(yamlio.dump(_benchmark()))
    out = tmp_path / "scored"
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        cli.main(["score", str(FROZEN / "run"), str(FROZEN / "gt"), "--benchmark", str(tmp_path / "benchmark.yaml"),
                  "--out", str(out)])
    shutil.copytree(FROZEN / "scores" / "prepared", out / "prepared")
    rows = pq.read_table(out / "scores.parquet").to_pylist()
    neutral = [r for r in rows if r["text"] == "furniture-neutral"]
    assert {(r["measure"], r["lane"]) for r in neutral} == {(m, ln) for m in ("cer", "wer", "bag_of_words",
                                                                              "cer_codepoint")
                                                           for ln in ("alnum", "diplomatic")}
    evidence = yamlio.read(out / "evidence.yaml")
    assert "cer_furniture-neutral_alnum" in evidence["metrics"]
    other = tmp_path / "other"
    shutil.copytree(out, other)
    pq.write_table(pa.Table.from_pylist([r for r in rows if r["text"] != "furniture-neutral"]),
                   other / "scores.parquet")
    scored = page_measures(out, "x", lanes=("alnum", "diplomatic"))
    computed = page_measures(other, "x", lanes=("alnum", "diplomatic"))
    assert scored["columns"] == computed["columns"]
    assert "cer_furniture-neutral_diplomatic.numerator" in scored["columns"]
    assert sum(scored["columns"]["cer_furniture-neutral_alnum.denominator"]) > 0


def test_furniture_neutral_is_compared_by_scorers_of_texts_only():
    from linecaster.evaluation.benchmark import read_benchmark
    from linecaster.evaluation.metrics import score_elements

    with pytest.raises(ValueError, match="furniture-neutral is compared by no scorer of the element slot"):
        read_benchmark(_benchmark(measures={"element_cer": "ocrd-cer-element"}))
    with pytest.raises(ValueError, match="not compared by scorers of the element slot"):
        score_elements(_page(), _page(), ["furniture-neutral"], ["alnum"], scorers=["ocrd-cer-element"], matching="ngram-containment")
    assert scored_text("furniture-neutral").slots == ("text",)


def test_the_furniture_of_the_ground_truth_is_set_aside_in_the_output():
    from linecaster.evaluation.metrics import score_page

    t = _page()
    out = Transcription()
    a = out.add_annotator(Annotator(step="recognition", name="test", kind="model"))
    out.add_region(a, "r0", [0, 0, 1000, 50], role="paragraph")
    for k, s in enumerate(["THE HISTORY", "Body text.", "12"]):
        out.add_line(a, f"l{k}", region="r0", text=s)
    rows = score_page(t, out, texts=["full", "body", "furniture-neutral"], lanes=["diplomatic"], scorers=["ocrd-cer"])["rows"]
    by = {r["text"]: r for r in rows}
    assert by["furniture-neutral"]["s"] + by["furniture-neutral"]["d"] + by["furniture-neutral"]["i"] == 0
    assert by["body"]["i"] > 0 and by["full"]["n"] > by["furniture-neutral"]["n"] == by["body"]["n"]


def test_the_scoring_functions_take_no_silent_default_of_what_linecaster_decides():
    """``score_page`` names its texts and ``score_elements`` its matching: no default stands in for them."""
    from linecaster.evaluation.metrics import score_elements, score_page

    with pytest.raises(TypeError, match="texts"):
        score_page(_page(), _page(), scorers=["ocrd-cer"])
    with pytest.raises(TypeError, match="matching"):
        score_elements(_page(), _page(), ["full"], ["alnum"], scorers=["ocrd-cer-element"])
