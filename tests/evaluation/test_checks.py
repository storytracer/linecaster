"""Truth checks (``linecaster.evaluation.checks``, ``linecaster.catalog.checks``): signals of ground-truth pages built
by hand, the bounds of a check set, findings and their files, the catalog's check sets and the command."""
from __future__ import annotations

import gzip
import json

import pyarrow.parquet as pq
import pytest
from pydantic import ValidationError

from linecaster.catalog.checks import CheckSetDoc
from linecaster.catalog.registry import canonical_sha256, catalog
from linecaster.data import Page
from linecaster.data.transcription import Annotator, Cell, RawOutput, Source, Table, Transcription
from linecaster.evaluation import checks

BODY = ("The harbor of the town lay quiet under a grey sky while the boats rested at their moorings and the men "
        "mended nets along the wall beside the old church tower")


def truth(*regions: tuple[str, str, list[str]]) -> Transcription:
    t = Transcription(source=Source(kind="ground_truth"))
    a = t.add_annotator(Annotator(step="import", name="test", kind="human"))
    for rid, role, texts in regions:
        t.add_region(a, rid, role=role)
        for n, text in enumerate(texts):
            t.add_line(a, f"{rid}_l{n}", region=rid, text=text)
    return t


def answered(t: Transcription, revision: str = "r1", **yes: float) -> Transcription:
    """``t`` with a decision tagger's raw output: the probability of yes per scheme."""
    a = t.add_annotator(Annotator(kind="model", step="tagging", name="m", engine="tagging.decision.v1",
                                  revision=revision))
    t.add_output(RawOutput(annotator=a, format="json",
                           content=json.dumps({s: {"question": "?", "yes": p} for s, p in yes.items()})))
    return t


def page(pid: str, t: Transcription, reference: str | None = None, item: str = "item", sequence: int = 1) -> Page:
    p = Page(page_id=pid, item_id=item, sequence=sequence, transcriptions={"ground_truth": t})
    if reference is not None:
        p.transcriptions["ocr_original"] = truth(("r", "paragraph", [reference]))
    return p


def check_set(**more) -> CheckSetDoc:
    data = {"schema": "linecaster.check-set", "id": "test-checks", "description": "for tests",
            "tagger": {"engine": "tagging.decision.v1", "revision": "r1"},
            "patterns": {"template": r"\{\{|\}\}"},
            "checks": [
                {"id": "extra", "finds": "non_corresponding", "when": {"model.extra": {"min": 0.5}},
                 "action": "review", "reason": "text not on the page"},
                {"id": "missing", "finds": "partial", "action": "exclude", "reason": "a block is missing",
                 "when": {"truth.words": {"min": 5}, "reference.precision": {"min": 0.8},
                          "reference.missing": {"min": 10}, "reference.coverage": {"below": 0.6}},
                 "score": "reference.coverage"},
                {"id": "table", "finds": "structure", "action": "review", "reason": "a table not transcribed",
                 "when": {"model.has_table": {"min": 0.5}, "truth.tables": {"max": 0}}},
                {"id": "edge", "finds": "partial", "action": "review", "reason": "an edge",
                 "when": {"item.edge": {"min": 1}, "reference.coverage": {"below": 0.8}}},
                {"id": "template", "finds": "markup", "action": "review", "reason": "a template left",
                 "when": {"pattern.template": {"min": 1}}}],
            **more}
    return CheckSetDoc.model_validate(data)


@pytest.fixture
def set_file(tmp_path):
    from linecaster.catalog import yamlio

    path = tmp_path / "checks.yaml"
    path.write_text(yamlio.dump(check_set().model_dump(mode="json", by_alias=True, exclude_none=True)),
                    encoding="utf-8")
    return str(path)


def test_words_are_runs_of_letters_and_digits_casefolded():
    assert checks.words("The cat, the CAT's 2 hats_x") == {"the": 2, "cat": 2, "s": 1, "2": 1, "hats": 1, "x": 1}
    assert checks.words("<table><tr><td>Ox</td></tr></table> $\\frac {a}{2}$", markup=True) == {"ox": 1, "a": 1, "2": 1}
    assert sum(checks.words("a < b and c > d", markup=True).values()) == 5
    assert sum(checks.words("<td>x</td> \\frac").values()) == 4


def test_reference_signals_compare_multisets_of_words():
    s = checks.reference_signals("a b c d", "a b c d e f g h", r"[^\W\d_]{3,}")
    assert s == {"reference.words": 8, "reference.shared": 4, "reference.missing": 4, "reference.missing_real": 0,
                 "reference.coverage": 0.5, "reference.precision": 1.0}
    s = checks.reference_signals("", "harbor boats 12 x", r"(?=[^\W\d_]*[aeiouy])[^\W\d_]{3,}")
    assert s["reference.missing_real"] == 2 and "reference.precision" not in s      # no words of the truth


def test_model_signals_come_from_the_tagger_s_raw_output_of_the_revision_named():
    t = answered(truth(("p", "paragraph", [BODY])), extra=0.2, omission=0.7)
    answered(t, revision="other", extra=0.9)
    assert checks.model_signals(t, revision="r1") == {"model.extra": 0.2, "model.omission": 0.7}
    assert checks.model_signals(t)["model.extra"] == 0.9                            # the last annotator wins
    assert checks.model_signals(t, engine="tagging.chat.v1") == {}


def test_truth_signals_count_what_the_ground_truth_records():
    t = truth(("p", "paragraph", ["one two three"]), ("f", "picture", []))
    t.tables.append(Table(annotator=0, target="p", num_rows=1, num_cols=2,
                          cells=[Cell(start_row=0, end_row=1, start_col=j, end_col=j + 1, text=str(j)) for j in (0, 1)]))
    s = checks.truth_signals(t)
    # the region with the table's structure is read as the table (its two cells), as Transcription.text writes it
    assert (s["truth.words"], s["truth.pictures"], s["truth.tables"], s["truth.blank"]) == (2, 1, 1, 0)


def test_a_check_finds_a_page_when_every_bound_holds_and_skips_it_without_a_signal():
    doc = check_set()
    found, unchecked = checks.apply(doc, {"model.extra": 0.5, "truth.tables": 0, "pattern.template": 0})
    assert [f["check"] for f in found] == ["extra"] and found[0]["score"] == 0.5
    assert unchecked == ["missing", "table", "edge"]
    found, _ = checks.apply(doc, {"model.extra": 0.49, "model.has_table": 0.6, "truth.tables": 1, "pattern.template": 2})
    assert [f["check"] for f in found] == ["template"]


def test_run_checks_reports_findings_with_hashes_and_edges_of_the_item():
    wrong = page("p1", answered(truth(("p", "paragraph", [BODY])), extra=0.84, has_table=0.2), reference=BODY,
                 sequence=1)
    partial = page("p2", answered(truth(("p", "paragraph", ["the harbor of the town lay quiet"])), extra=0.16,
                                  has_table=0.8),
                   reference="the harbor of the town lay quiet " + BODY[40:], sequence=2)
    leak = page("p3", answered(truth(("p", "paragraph", ["{{nowrap|" + BODY])), extra=0.17, has_table=0.17),
                reference=BODY, sequence=3)
    result = checks.run_checks([wrong, partial, leak], _catalogless(check_set()))
    got = sorted((f["page_id"], f["check"]) for f in result["findings"])
    assert got == [("p1", "extra"), ("p2", "missing"), ("p2", "table"), ("p3", "template")]
    missing = next(f for f in result["findings"] if f["check"] == "missing")
    n = sum(checks.words(BODY[40:]).values())
    assert missing["action"] == "exclude" and missing["score"] == pytest.approx(7 / (7 + n))
    doc = check_set()
    assert result["check_set"]["sha256"] == canonical_sha256(doc.functional())
    assert missing["check_sha256"] == canonical_sha256(doc.check_functional("missing"))
    assert result["summary"]["edge"]["found"] == 0                 # p1 and p3 are the edges; both covered
    edges = checks.run_checks([partial], _catalogless(check_set()))   # alone, p2 is its item's only page: an edge
    assert ("p2", "edge") in {(f["page_id"], f["check"]) for f in edges["findings"]}
    inside = checks.run_checks([partial], _catalogless(check_set()), item_extents={"item": (1, 3)})
    assert "edge" not in {f["check"] for f in inside["findings"]}


def _catalogless(doc: CheckSetDoc) -> str:
    """A check set as a file of one's own (``run_checks`` takes an id or a YAML file)."""
    import tempfile
    from pathlib import Path

    from linecaster.catalog import yamlio

    path = Path(tempfile.mkdtemp()) / "set.yaml"
    path.write_text(yamlio.dump(doc.model_dump(mode="json", by_alias=True, exclude_none=True)), encoding="utf-8")
    return str(path)


def test_the_files_name_their_format_and_the_check_set(tmp_path, set_file):
    p = page("p1", answered(truth(("p", "paragraph", [BODY])), extra=0.9), reference=BODY)
    result = checks.run_checks([p], set_file)
    checks.write_findings(result, tmp_path / "f.parquet")
    checks.write_signals(result, tmp_path / "s.parquet")
    f = pq.read_table(tmp_path / "f.parquet")
    meta = json.loads(f.schema.metadata[b"linecaster"])
    assert meta["schema"] == "linecaster.truth-findings/1" and meta["check_set"]["id"] == "test-checks"
    assert f.to_pylist()[0]["check"] == "extra"
    s = pq.read_table(tmp_path / "s.parquet").to_pylist()
    assert s[0]["model.extra"] == 0.9 and s[0]["reference.coverage"] == 1.0
    assert "check set test-checks" in checks.render(result)


def test_a_check_set_is_refused_when_it_names_what_does_not_exist():
    with pytest.raises(ValidationError, match="no signal"):
        check_set(checks=[{"id": "x", "finds": "partial", "when": {"coverage": {"min": 1}}, "action": "review",
                           "reason": "r"}])
    with pytest.raises(ValidationError, match="reference signals are"):
        check_set(checks=[{"id": "x", "finds": "partial", "when": {"reference.recall": {"min": 1}},
                           "action": "review", "reason": "r"}])
    with pytest.raises(ValidationError, match="names no pattern"):
        check_set(checks=[{"id": "x", "finds": "markup", "when": {"pattern.link": {"min": 1}}, "action": "review",
                           "reason": "r"}])
    with pytest.raises(ValidationError, match="min, above, max or below"):
        check_set(checks=[{"id": "x", "finds": "markup", "when": {"pattern.template": {}}, "action": "review",
                           "reason": "r"}])
    with pytest.raises(ValidationError):
        check_set(checks=[{"id": "x", "finds": "partial", "when": {"model.extra": {"min": 1}}, "action": "drop",
                           "reason": "r"}])


def test_the_hash_ignores_prose():
    a = check_set()
    b = check_set(description="other words", provenance=["somewhere"])
    b.checks[0].why = "a reason"
    assert canonical_sha256(a.functional()) == canonical_sha256(b.functional())
    c = check_set()
    c.checks[0].when["model.extra"].min = 0.6
    assert canonical_sha256(a.functional()) != canonical_sha256(c.functional())


def test_the_catalog_s_check_sets_load_and_flag_only_for_review():
    c = catalog()
    assert c.check_sets
    for cid, (_, doc) in c.check_sets.items():
        assert {ch.action for ch in doc.checks} == {"review"}, cid         # what to exclude is a project's policy
        for ch in doc.checks:
            for name in ch.when:
                if name.startswith("model."):
                    scheme = name.split(".", 1)[1]
                    assert c.vocabulary(scheme).property, (cid, scheme)


def test_the_command_reports_and_writes_the_findings(tmp_path, set_file, capsys):
    from linecaster.cli import main

    truth_dir = tmp_path / "truth"
    truth_dir.mkdir()
    p = page("p1", answered(truth(("p", "paragraph", [BODY])), extra=0.9), reference=BODY)
    with gzip.open(truth_dir / "00000.jsonl.gz", "wt", encoding="utf-8") as fh:
        fh.write(json.dumps({"schema": "linecaster.page/6", "id": "p1", "text": BODY,
                             "page": p.model_dump(mode="json", exclude_none=True)}) + "\n")
    out = tmp_path / "findings.parquet"
    main(["ground-truth", "check", str(truth_dir), "--checks", set_file, "--findings", str(out)])
    printed = capsys.readouterr().out
    assert "check set test-checks" in printed and "pages found by any check: 1" in printed
    assert [r["check"] for r in pq.read_table(out).to_pylist()] == ["extra"]
    with pytest.raises(SystemExit):
        main(["ground-truth", "check", str(truth_dir), "--findings", str(out)])


def test_patterns_do_not_read_formulas():
    s = checks.pattern_signals("a {{sc|Name}} and $e^{{\\frac {a}{b}}}$ costs $5 or $6", {"t": r"\{\{|\}\}"})
    assert s == {"pattern.t": 2.0}


def test_removed_signals_read_the_lines_a_rendering_leaves_out():
    t = truth(("p", "paragraph", ["a {{template}} here"]), ("x", "paragraph", ["Lua execution error in a module"]))
    t.classify(0, "x", "status", "removed")
    doc = check_set(patterns={"template": r"\{\{|\}\}", "error": r"(?i)lua (?:execution )?error"})
    s = checks.page_signals(page("p1", t), doc)
    assert (s["pattern.template"], s["pattern.error"], s["removed.template"], s["removed.error"]) == (2, 0, 0, 1)
