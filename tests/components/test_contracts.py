"""Component contracts and the two component shapes: every component of ``linecaster.components`` declares its contract; model
components take their parts from their preset or engine; only readers and writers know about tasks."""
import ast
import importlib
import inspect
import pkgutil
import re
import textwrap
from pathlib import Path

import pytest
from datatrove.pipeline.base import PipelineStep

import linecaster.components
import linecaster.core
from linecaster.backends import InProcess, Served
from linecaster.core.contract import Contract, Part, contract_of, parts
from linecaster.catalog.schema import PARTS, PRODUCES
from linecaster.errors import PipelineConfigError

ROOT = Path(__file__).resolve().parents[2]


def component_classes() -> list[type]:
    out = []
    for m in [*pkgutil.walk_packages(linecaster.components.__path__, "linecaster.components."),
              *pkgutil.walk_packages(linecaster.core.__path__, "linecaster.core.")]:
        module = importlib.import_module(m.name)
        for _, cls in inspect.getmembers(module, inspect.isclass):
            if cls.__module__ == module.__name__ and issubclass(cls, PipelineStep):
                out.append(cls)
    return sorted(set(out), key=lambda c: (c.__module__, c.__name__))


def family(cls: type) -> str:
    return cls.__module__.split(".")[2]


def test_every_component_has_a_contract():
    classes = component_classes()
    assert len(classes) >= 30
    missing = [c.__name__ for c in classes if not callable(getattr(c, "contract", None))]
    assert missing == []


def test_the_part_vocabulary():
    assert set(PRODUCES) < set(PARTS)
    assert {"image", "metadata", "line_regions", "hierarchy", "document"} <= set(PARTS) and "nfc" not in PARTS
    assert str(Part("lines", "ocr_new")) == "ocr_new:lines" and str(Part("image")) == "image"
    assert Part.parse("ocr_original:*") == Part("*", "ocr_original") and Part.parse("metadata") == Part("metadata")
    assert Part("*", "ocr_original").covers(Part("lines", "ocr_original"))
    assert not Part("*", "ocr_original").covers(Part("lines", "ocr_new")) and Part("*").covers(Part("text", "x"))
    assert parts(("image", "lines"), "t") == {Part("image"), Part("lines", "t")}
    with pytest.raises(PipelineConfigError):
        Part("paragraph", "ocr_new")
    with pytest.raises(PipelineConfigError):
        Contract(unit="line")


def test_glossary_names_every_part():
    glossary = (ROOT / "docs" / "reference" / "glossary.md").read_text()
    missing = [p for p in sorted(set(PARTS) - set(PRODUCES))          # every part beyond what presets produce
               if not re.search(rf"\| `{p}` \|", glossary)]
    assert missing == []


def test_model_components_take_their_parts_from_the_preset_or_the_engine():
    from linecaster.components.layout import LayoutDetector
    from linecaster.components.lines import LineDetector
    from linecaster.components.recognition import LineRecognizer
    from linecaster.components.tables import TableRecognizer

    rec = InProcess("x:Y")
    rec.preset = "kraken-ppocrv6-medium"
    c = LineRecognizer(rec).contract()
    assert c.kind == "model" and c.unit == "page"
    assert c.reads == {Part("image"), Part("lines", "ocr_new")}
    assert {p.name for p in c.adds} == {"text", "words", "word_confidences", "line_confidences"}
    # an engine without a preset: its declared capabilities (read from its source, nothing imported)
    assert {p.name for p in TableRecognizer(InProcess("linecaster_paddlex:PaddleTableEngine")).contract().adds} == {
        "tables", "html"}
    # neither: the step's default
    assert {p.name for p in TableRecognizer(InProcess("nowhere:Engine")).contract().adds} == {"tables"}
    # served: the preset the server hosts
    layout = LayoutDetector(Served("http://127.0.0.1:8100/v1", model="layout", preset="pp-doclayoutv3"))
    assert {p.name for p in layout.contract().adds} == {"regions", "reading_order"} and layout.shape == "stream"
    assert LineDetector(InProcess("x:Y"), transcription="mine").contract().adds == {Part("lines", "mine")}


def test_served_backends_carry_the_preset(monkeypatch):
    import linecaster.catalog.registry as registry
    from linecaster.execution import run

    class R:
        ref, sha256 = "pp-doclayoutv3", "sha256:" + "0" * 64

    monkeypatch.setattr(registry, "engine_spec", lambda ref, installed=True, served=False: ("linecaster_paddlex:PaddleLayoutEngine", {}, R()))
    ap = run.parser(None)
    a = run.check(ap, ap.parse_args(["images", "out"]))
    backends, servers = run.engines(a, [{"name": "layout", "preset": "pp-doclayoutv3"}], "script.py")
    b = backends["layout"]
    assert (b.preset, b.engine, b.model) == ("pp-doclayoutv3", "linecaster_paddlex:PaddleLayoutEngine", "layout")
    assert type(servers[0]).__name__ == "EngineServer" and b.endpoint is None        # the task's own server
    assert servers[0].script.endswith("environments/linecaster-paddlex.py")                    # in its package's environment


def test_chat_recognizers():
    from linecaster.engines.chat import chat_model
    from linecaster.components.recognition import PageRecognizer, RegionRecognizer

    from linecaster.backends import Chat

    page = PageRecognizer(Chat(chat_model("lightonocr-2-1b"))).contract()
    assert page.reads == {Part("image")} and {str(p) for p in page.adds} == {"ocr_new:text", "ocr_new:markdown"}
    regions = RegionRecognizer(Chat("lightonocr-2-1b-regions")).contract()
    assert regions.reads == {Part("image"), Part("regions", "ocr_new")}
    assert {p.name for p in regions.adds} == {"lines", "text", "markdown"}
    assert PageRecognizer("lightonocr-2-1b").shape == "stream"
    with pytest.raises(PipelineConfigError, match="needs a Chat backend"):
        RegionRecognizer(Served("http://127.0.0.1:8000/v1", model="m"))
    engine = PageRecognizer(Served("http://127.0.0.1:8100/v1", model="recognition", preset="indra-ocr")).contract()
    assert engine.reads == {Part("image")} and {p.name for p in engine.adds} == {"lines", "text", "markdown"}


def test_contracts_of_the_components_without_a_model(tmp_path):
    from linecaster.components.items import ItemAssembler, ItemSplitter
    from linecaster.components.document import DocumentComposer
    from linecaster.components.hierarchy import HierarchyDetector
    from linecaster.components.paragraphs import ParagraphBuilder
    from linecaster.components.images import ImageConverter
    from linecaster.components.lines import LineAssigner
    from linecaster.components.readers import ImageFolderReader, ManifestReader, PageRecordReader
    from linecaster.components.servers import EngineServer
    from linecaster.components.writers import ItemDocumentWriter, ItemTextWriter, PageFileWriter, PageJsonlWriter

    def names(ps):
        return sorted(map(str, ps))

    assert names(ImageFolderReader("x").contract().adds) == ["image", "metadata"]
    assert ManifestReader(str(tmp_path), existing_ocr=True).contract().adds >= {Part("transcription_file")}
    assert ManifestReader(str(tmp_path)).contract().adds == {Part("image"), Part("metadata")}
    assert PageRecordReader(str(tmp_path)).contract().adds == {Part("*"), Part("image"), Part("metadata")}
    r = PageRecordReader(str(tmp_path), fetch_images=False, provides=["ocr_new:lines", Part("text", "ocr_new")])
    assert names(r.contract().adds) == ["metadata", "ocr_new:lines", "ocr_new:text"] and not r.whole_items
    assert PageRecordReader(str(tmp_path), item_shards=True).whole_items
    a = LineAssigner().contract()
    assert names(a.adds) == ["ocr_new:line_regions"] and Part("lines", "ocr_new") in a.replaces
    assert names(HierarchyDetector("ratios").contract().adds) == ["ocr_new:hierarchy"]
    assert names(DocumentComposer("linked-document").contract().adds) == ["ocr_new:document"]
    assert names(DocumentComposer("linked-document").contract().reads) == ["ocr_new:lines", "ocr_new:regions"]
    assert DocumentComposer("linked-document", unit="item").contract().adds == {Part("document")}
    assert DocumentComposer("linked-document", unit="item").contract().unit == "item"
    r = ParagraphBuilder("unicode-paragraphs").contract()
    assert names(r.adds) == ["ocr_new:paragraphs"] and names(r.reads) == ["ocr_new:lines", "ocr_new:regions"]
    assert r.replaces == r.adds                    # paragraphs made anew where they exist
    assert ParagraphBuilder("unicode-paragraphs", unit="item").contract().unit == "item"
    assert ItemAssembler().contract() == Contract(unit="page", unit_out="item", kind="binder")
    assert ItemSplitter().contract() == Contract(unit="item", unit_out="page", kind="splitter")
    assert ItemTextWriter(str(tmp_path)).contract() == Contract(unit="item", kind="writer",
                                                               reads=frozenset({Part("document")}))
    assert ItemDocumentWriter(str(tmp_path)).contract() == Contract(unit="item", kind="writer",
                                                                   reads=frozenset({Part("document")}))
    files = PageFileWriter(str(tmp_path), formats=("hocr", "md", "json", "plot", "transcription")).contract()
    assert names(files.reads) == ["image", "ocr_new:document", "ocr_new:lines", "ocr_new:text"]
    assert PageJsonlWriter(str(tmp_path)).contract() == Contract(unit="page", kind="writer")
    assert EngineServer([]).contract().unit == "any" and EngineServer([]).contract().kind == "server"
    assert names(ImageConverter(str(tmp_path), "working-image", keep_bytes=True).contract().replaces) == [
        "image", "metadata"]
    assert ImageConverter(str(tmp_path), "working-image", keep_bytes=True).contract().removes == frozenset()
    without = ImageConverter(str(tmp_path), "working-image").contract()      # the page leaves without its bytes
    assert names(without.replaces) == ["metadata"] and names(without.removes) == ["image"]
    assert without.describe()["removes"] == ["image"]
    from linecaster.components.writers import ImageFilesWriter

    files = ImageFilesWriter(str(tmp_path)).contract()           # image.uri and extra name the copy
    assert names(files.reads) == ["image"] and names(files.replaces) == ["metadata"]
    assert contract_of(object()) == Contract(unit="page", kind="transform")


# ------------------------------------------------------------------------------------------------ component shapes

TASK = ("rank", "world_size")


def task_uses(cls: type) -> list[str]:
    """Where a class's methods use the ``rank`` or ``world_size`` they are given, other than passing them on to a
    ``run`` call (``super().run(data, rank, world_size)``)."""
    tree = ast.parse(textwrap.dedent(inspect.getsource(cls)))
    out = []
    for fn in ast.walk(tree):
        if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        given = {a.arg for a in [*fn.args.args, *fn.args.kwonlyargs]} & set(TASK)
        if not given:
            continue
        passed = set()
        for node in ast.walk(fn):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "run":
                passed |= {id(a) for a in node.args} | {id(k.value) for k in node.keywords}
        out += [f"{cls.__name__} line {n.lineno}: {n.id}" for n in ast.walk(fn)
                if isinstance(n, ast.Name) and n.id in given and id(n) not in passed]
    return out


def test_only_readers_and_writers_know_about_tasks():
    offenders = []
    for cls in component_classes():
        if family(cls) in ("readers", "writers"):
            continue
        offenders += task_uses(cls)
    assert offenders == []


def test_the_rule_finds_a_component_that_uses_its_rank():
    class Peeks(PipelineStep):
        def run(self, data, rank: int = 0, world_size: int = 1):
            for doc in data:
                doc.metadata["rank"] = rank
                yield doc

    class Passes(PipelineStep):
        def run(self, data, rank: int = 0, world_size: int = 1):
            yield from super().run(data, rank, world_size)

    assert task_uses(Peeks) == ["Peeks line 4: rank"] and task_uses(Passes) == []
    assert task_uses(importlib.import_module("linecaster.components.writers.rejects").RejectWriter)  # a writer may


def test_the_two_shapes():
    from linecaster.core.page import PageComponent
    from linecaster.components.lines import LineAssigner, LineDetector

    assert PageComponent.shape == "unit" and LineAssigner().shape == "unit"
    assert LineDetector(InProcess("x:Y")).shape == "unit"
    assert LineDetector(Served("http://127.0.0.1:8100/v1", model="lines")).shape == "stream"


# ------------------------------------------------------------------------------------------------ to_dict

def _one_of_each(tmp_path) -> list:
    """One component of every class in ``linecaster.components``, with what its constructor needs."""
    from linecaster.engines.chat import chat_model
    from linecaster.backends import Chat
    from linecaster.secrets import EnvVar

    served = Served("https://api.example.org/v1", model="m", api_key=EnvVar("LC_TEST_KEY"), headers={"X-Team": "ocr"})
    needs = {
        "ModelComponent": {"backend": InProcess("pkg:Engine", size=3)},
        "LayoutDetector": {"backend": InProcess("pkg:Layout")}, "LineDetector": {"backend": InProcess("pkg:Lines")},
        "LineRecognizer": {"backend": served}, "TableRecognizer": {"backend": InProcess("pkg:Tables")},
        "FormulaRecognizer": {"backend": InProcess("pkg:Formulas")},
        "PageRecognizer": {"backend": Chat(chat_model("lightonocr-2-1b"), api_key=EnvVar("LC_TEST_KEY"))},
        "RegionRecognizer": {"backend": "lightonocr-2-1b-regions"},
        "VLMServer": {"spec": "lightonocr-2-1b"}, "VendorServer": {"preset": "falcon-ocr"},
        "EngineServer": {"models": [{"name": "lines", "spec": "pkg:Lines", "kwargs": {"x": 1}}]},
        "RecipeStamper": {"recipe": "kraken-ppocrv6-medium-doclayoutv3", "recipe_sha256": "sha256:" + "0" * 64},
        "ManifestReader": {"data_folder": str(tmp_path)},
        "ResourceReader": {"data_folder": str(tmp_path / "in"), "item_key": "lccn",
                           "templates": {"marcxml": "https://catalog.library.test/{item}/marcxml"}},
        "RuleComponent": {"preset": InProcess("pkg:Rules", x=1)}, "HierarchyDetector": {"preset": "ratios"},
        "ParagraphBuilder": {"preset": "unicode-paragraphs", "unit": "item"},
        "DocumentComposer": {"preset": "linked-document", "options": {"sections": True}},
        "Tagger": {"preset": "geometry-tags"},
        "ImageConverter": {"output_folder": str(tmp_path / "webp"), "preset": "working-image"},
        "PageScorer": {"truth": str(tmp_path / "truth"), "benchmark": {"schema": "linecaster.benchmark/2"}},
    }
    out = []
    for cls in component_classes():
        if cls.__name__ in needs:
            out.append(cls(**needs[cls.__name__]))
        elif "data_folder" in inspect.signature(cls.__init__).parameters:
            out.append(cls(str(tmp_path / "in")))
        elif "output_folder" in inspect.signature(cls.__init__).parameters:
            out.append(cls(str(tmp_path / cls.__name__)))
        else:
            out.append(cls())
    return out


def test_every_component_family_goes_into_the_run_record_as_built(tmp_path, monkeypatch):
    import json

    from linecaster.components.composites import ModularTranscriber
    from linecaster.catalog import yamlio
    from linecaster.execution import provenance
    from linecaster.execution.builder import build
    from linecaster.execution.record import RunRecord

    monkeypatch.setenv("LC_TEST_KEY", "s3cret-value")
    components = _one_of_each(tmp_path)
    assert {family(type(b)) for b in components} >= {"items", "document", "images", "layout", "lines", "readers",
                                                     "recognition", "servers", "validation", "writers"}
    composite = ModularTranscriber(InProcess("pkg:Lines"), InProcess("pkg:Text"), "single-region")
    plan = build([*components, composite])            # contracts need not fit: every component is described
    rec = provenance.run_record({"on": "local", "tasks": 1}, plan)
    back = yamlio.load(yamlio.dump(rec))
    assert back == rec == json.loads(json.dumps(rec))       # JSON-compatible, and the YAML round trip is exact
    RunRecord.model_validate(back)
    entries = rec["pipeline"][0]["components"]
    assert "s3cret-value" not in yamlio.dump(rec)
    for component, entry in zip([*components, *[b for b, _ in composite.expanded()]], entries):
        d = component.to_dict()
        assert entry["component"] == d["component"] == type(component).__name__ and entry["class"] == d["class"]
        assert entry["params"] == json.loads(json.dumps(d["params"]))
        own = [p for p, x in list(inspect.signature(type(component).__init__).parameters.items())[1:]
               if x.kind not in (x.VAR_KEYWORD, x.VAR_POSITIONAL)]
        assert set(own) <= set(d["params"]), type(component).__name__        # every constructor parameter
        assert entry["contract"]["kind"] == component.contract().kind
    by_name = {e["component"]: e for e in entries[:len(components)]}
    assert by_name["LineRecognizer"]["params"]["backend"] == {
        "backend": "served", "endpoint": "https://api.example.org/v1", "model": "m", "max_window": 32,
        "initial_window": 4, "read_timeout": 600.0, "api_key": {"env": "LC_TEST_KEY"}, "headers": {"X-Team": "ocr"}}
    assert by_name["ModelComponent"]["params"]["backend"] == {"backend": "in-process", "engine": "pkg:Engine",
                                                          "options": {"size": 3}}
    chat = by_name["PageRecognizer"]["params"]["backend"]
    assert chat["backend"] == "chat" and chat["preset"] == "lightonocr-2-1b"
    assert "endpoint" not in chat and chat["api_key"] == {"env": "LC_TEST_KEY"}      # the task's own server
    assert by_name["RegionRecognizer"]["params"]["backend"]["preset"] == "lightonocr-2-1b-regions"
    from linecaster.catalog.registry import catalog

    composer = by_name["DocumentComposer"]["params"]
    assert composer["preset"] == {"backend": "in-process", "engine": "linecaster.engines:LinkedDocumentEngine",
                                  "options": {"sections": True}, "preset": "linked-document",
                                  "preset_sha256": catalog().resolve("linked-document").sha256,
                                  "overrides": {"sections": True}}
    assert composer["unit"] == "page" and by_name["ParagraphBuilder"]["params"]["unit"] == "item"
    assert by_name["RuleComponent"]["params"]["preset"] == {"backend": "in-process", "engine": "pkg:Rules",
                                                        "options": {"x": 1}}
    assert by_name["ImageFolderReader"]["params"]["data_folder"] == str(tmp_path / "in")
    # composites as groups: their components carry the group in the record, and the composite's own dict lists them
    assert [e.get("composite") for e in entries[-4:]] == ["modular transcriber"] * 4
    group = composite.to_dict()
    assert group["composite"] == "modular transcriber" and [b["component"] for b in group["components"]] == [
        "LayoutDetector", "LineDetector", "LineAssigner", "LineRecognizer"]
    assert group["params"]["lines"] == {"backend": "in-process", "engine": "pkg:Lines", "options": {}}
