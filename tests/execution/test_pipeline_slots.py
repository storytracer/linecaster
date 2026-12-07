"""The rule-based slots of the pipeline templates (``--hierarchy``, ``--paragraphs``, ``--document``), filled by
hand or by a recipe, the item stage they make and the texts it writes (``--text``): built in the describe mode."""
import pytest

from linecaster.errors import PipelineConfigError
from linecaster.templates import bind as BIND
from linecaster.templates import transcribe as MODULAR
from linecaster.execution import run

MODELS = ["--layout", "single-region", "--lines", "pp-ocrv6-medium-det", "--recognition", "kraken-ppocrv6-medium"]

#: the item stage's presets (bind.v1's slots)
PRESETS = ("--paragraphs", "unicode-paragraphs", "--document",
           "linked-document")


def _stages(template, argv):
    plan = run.describe(template, argv)
    plan.check()
    return [[type(b).__name__ for b in s.components] for s in plan.stages], plan


def test_the_modular_slots():
    (components,), _ = _stages(MODULAR, ["IN", "OUT", *MODELS])
    assert not {"HierarchyDetector", "ParagraphBuilder", "DocumentComposer"} & set(components)     # none picked
    (components,), plan = _stages(MODULAR, ["IN", "OUT", *MODELS, "--hierarchy", "ratios", "--document",
                                        "linked-document", "--set", "document.sections=true"])
    assert components[components.index("HierarchyDetector") + 1] == "DocumentComposer" and "ParagraphBuilder" not in components   # as laid out
    composer = next(b for b in plan.stages[0].components if type(b).__name__ == "DocumentComposer")
    assert composer.backend.overrides == {"sections": True}
    with pytest.raises(PipelineConfigError, match="pick --document"):
        run.describe(MODULAR, ["IN", "OUT", *MODELS, "--item-texts", "T", "--paragraphs",
                                      "unicode-paragraphs"])
    with pytest.raises(PipelineConfigError, match="no step 'document'"):
        run.describe(MODULAR, ["IN", "OUT", *MODELS, "--set", "document.sections=true"])
    with pytest.raises(PipelineConfigError, match="pick --layout"):        # single-region is a slot like any
        run.describe(MODULAR, ["IN", "OUT", *MODELS[2:]])


def test_the_modular_page_files_are_named_by_item_or_flat_with_a_suffix():
    def writer(*argv):
        plan = run.describe(MODULAR, ["IN", "OUT", *MODELS, "--files", "F", *argv])
        return next(b for b in plan.stages[0].components if type(b).__name__ == "PageFileWriter")

    w = writer()
    assert (w.bucket_by_item, w.suffix) == (True, "")                    # <item>/<page>.<ext>
    w = writer("--naming", "flat", "--suffix", ".paddle")
    assert (w.bucket_by_item, w.suffix) == (False, ".paddle")            # <page>.paddle.<ext>
    assert writer("--suffix", ".x").bucket_by_item


def test_a_recipe_fills_the_rule_based_slots():
    (components,), _ = _stages(MODULAR, ["IN", "OUT", "--recipe", "kraken-ppocrv6-medium-doclayoutv3"])
    assert [b for b in components if b in ("HierarchyDetector", "ParagraphBuilder", "DocumentComposer")] == [
        "HierarchyDetector", "ParagraphBuilder", "DocumentComposer"]
    (components,), plan = _stages(MODULAR, ["IN", "OUT", "--recipe", "kraken-ppocrv6-medium-doclayoutv3", "--item-texts", "T",
                                        "--text", "literal:txt", "--text", "latin-historic+unicode-marks+flow:md"])
    assert components[components.index("ItemAssembler"):] == [
        "ItemAssembler", "ParagraphBuilder", "DocumentComposer", "ItemDocumentWriter", "ItemTextWriter",
        "EngineServer", "EngineServer"]                    # one server per engine package, last
    servers = [b for b in plan.stages[0].components if type(b).__name__ == "EngineServer"]
    assert [sorted(m["name"] for m in s.models) for s in servers] == [
        ["formulas", "layout", "lines", "tables"], ["recognition"]]
    assert [s.script.rsplit("/", 2)[-2:] for s in servers] == [["environments", "linecaster-paddlex.py"],
                                                               ["environments", "linecaster-kraken.py"]]
    writer = next(b for b in plan.stages[0].components if type(b).__name__ == "ItemDocumentWriter")
    assert writer.texts == (("literal", "txt"), ("latin-historic+unicode-marks+flow", "md"))
    stages, plan = _stages(MODULAR, ["IN", "OUT", "--recipe", "kraken-ppocrv6-medium-doclayoutv3", "--item-texts", "T", "--tasks", "2"])
    assert [s.name for s in plan.stages] == ["pages", "items"]
    assert stages[1][:4] == ["PageRecordReader", "ItemAssembler", "ParagraphBuilder", "DocumentComposer"]


def test_page_records_without_a_model_get_the_rule_based_steps_alone():
    """--pages without --recognition: the steps after recognition on the records' transcription (an import's), no
    image read, no server; a model's options, or nothing to do, are refused."""
    rules = ["--paragraphs", "unicode-paragraphs", "--document", "linked-document"]
    (components,), plan = _stages(MODULAR, ["OUT", "--pages", "P", "--transcription", "ocr_original", *rules,
                                        "--files", "F", "--strategy", "unicode-marks+flow"])
    assert components == ["PageRecordReader", "ParagraphBuilder", "DocumentComposer", "RejectWriter", "PageFileWriter",
                          "PageJsonlWriter"]
    reader, paragraphs, document, _, files, _ = plan.stages[0].components
    assert reader.fetch_images is False
    assert {b.transcription for b in (paragraphs, document, files)} == {"ocr_original"}
    (components,), _ = _stages(MODULAR, ["OUT", "--pages", "P", *rules, "--item-texts", "T", "--text", "flow:md"])
    assert components[-5:] == ["ItemAssembler", "ParagraphBuilder", "DocumentComposer", "ItemDocumentWriter",
                               "ItemTextWriter"]
    for argv, message in [(["OUT", "--pages", "P"], "pick --hierarchy, --paragraphs or --document"),
                          (["OUT", "--pages", "P", *rules, "--layout", "pp-doclayoutv3"], "no --recognition names one"),
                          (["IN", "OUT", *rules], "pick --recognition"),
                          (["IN", "OUT", *MODELS, "--transcription", "ocr_original"], "a model's reading is ocr_new")]:
        with pytest.raises(PipelineConfigError, match=message):
            run.describe(MODULAR, argv)


def test_bind_takes_its_presets_and_texts():
    (components,), plan = _stages(BIND, ["P", "OUT", *PRESETS, "--text", "literal:txt", "--text", "nfc+flow:md", "--jsonl"])
    assert components == ["PageRecordReader", "RejectWriter", "ItemAssembler", "ParagraphBuilder", "DocumentComposer", "ItemDocumentWriter",
                      "ItemTextWriter"]
    writer = plan.stages[0].components[-2]
    assert writer.texts == (("literal", "txt"), ("nfc+flow", "md"))
    (components,), plan = _stages(BIND, ["P", "OUT", "--document", "linked-document"])
    assert components == ["PageRecordReader", "RejectWriter", "ItemAssembler", "DocumentComposer", "ItemDocumentWriter"]
    assert plan.stages[0].components[-1].texts == (("literal", "json"),)      # by default the document as it is
    with pytest.raises(PipelineConfigError, match="pick --document"):
        run.describe(BIND, ["P", "OUT"])
    with pytest.raises(PipelineConfigError, match="no-such"):
        run.describe(BIND, ["P", "OUT", *PRESETS, "--text", "no-such:md"])
    with pytest.raises(PipelineConfigError, match="<strategy>:<format>"):
        run.describe(BIND, ["P", "OUT", *PRESETS, "--text", "literal"])


def test_one_pipeline_reads_with_a_vlm_or_line_by_line():
    """--recognition decides: a chat preset reads the page (or, with --layout, its regions), a line recognizer needs
    --layout and --lines; the page files' md comes from the page's text, so a VLM run can write it."""
    from linecaster.templates import transcribe as T

    names, _ = _stages(T, ["IN", "OUT", "--recognition", "lightonocr-2-1b", "--files", "OUT/f", "--formats", "md"])
    assert names[0][:2] == ["ImageFolderReader", "PageRecognizer"] and "PageFileWriter" in names[0]
    names, _ = _stages(T, ["IN", "OUT", "--layout", "pp-doclayoutv3", "--recognition", "minicpm-ocr-1.0"])
    assert names[0][:3] == ["ImageFolderReader", "LayoutDetector", "RegionRecognizer"]
    names, _ = _stages(T, ["IN", "OUT", *MODELS])
    assert "LineRecognizer" in names[0] and "VLMServer" not in names[0]
    for argv, said in ((["--recognition", "kraken-ppocrv6-medium"], "reads lines: pick --layout and --lines"),
                       (["--recognition", "indra-ocr", "--tables", "slanet-plus"], "is a page engine and reads"),
                       (["--recognition", "lightonocr-2-1b", "--lines", "pp-ocrv6-medium-det"], "leave out --lines"),
                       ([*MODELS, "--repair-only"], "for a vision-language model"),
                       ([], "pick --recognition")):
        with pytest.raises(PipelineConfigError, match=said):
            run.describe(T, ["IN", "OUT", *argv])


def test_a_retired_pipeline_id_finds_the_pipeline_that_took_it_over():
    from linecaster.templates import template, transcribe

    assert template("transcribe_modular.v1") is transcribe and template("transcribe_vlm.v1") is transcribe


def test_a_recipes_server_started_by_a_task_hosts_each_model_once(monkeypatch):
    """A task names every model of its server (``--preset NAME=REF``); a recipe's script then adds none of its own,
    which would load each model a second time."""
    import linecaster.cli as cli
    from linecaster.templates import transcribe as T

    seen = []
    monkeypatch.setattr(cli, "main", seen.append)

    def options(ap):
        T.options(ap)
        ap.set_defaults(recipe="kraken-ppocrv6-medium-doclayoutv3")

    given = ["--port", "8100", "--preset", "layout=pp-doclayoutv3", "--preset", "recognition=kraken-ppocrv6-medium"]
    run.serve(given, options, T.models, T.PIPELINE, T.SLOTS)
    assert seen == [["serve", *given]]
    run.serve(["--port", "8100"], options, T.models, T.PIPELINE, T.SLOTS)        # by hand: the recipe's models
    assert seen[1].count("--preset") == 5 and seen[1][-2:] == ["--port", "8100"]
