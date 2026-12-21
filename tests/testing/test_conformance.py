"""``linecaster.testing``: the sample pages, the fake engines and the fake chat server, the conformance checks
(``check_engine``, ``check_component``) on engines and components built to break them, and every built-in engine and every
public component through them."""
from __future__ import annotations

import inspect
import json
import subprocess
import sys
from pathlib import Path

import pytest
from pydantic import BaseModel, ConfigDict, Field

from linecaster.backends import Chat, InProcess
from linecaster.core.page import page_of
from linecaster.catalog.registry import BUILTIN_ENGINES, SERVED_ONLY, catalog, engine_class, engine_ids, engine_spec
from linecaster.data import Annotator
from linecaster.testing import (FAKE_ENGINES, FakeLineEngine, FakeRecognitionEngine, check_component, check_engine,
                                fake_chat_server, register_fakes, sample_boxes, sample_document, sample_documents,
                                sample_layout, sample_page, sample_png)

FAKES = "linecaster.testing"


def test_importing_the_helpers_loads_no_executor_torch_engine_or_pytest():
    check = ("import sys, linecaster.testing; print([m for m in sys.modules if m.split('.')[0] in "
             "('datatrove', 'saturate', 'torch', 'pytest') or m.startswith('linecaster_')])")
    out = subprocess.run([sys.executable, "-c", check], capture_output=True, text=True, check=True).stdout
    assert out.strip() == "[]"


def test_the_sample_page():
    image = sample_page(400, 300, ["one", "two"])
    assert image.size == (400, 300) and image.mode == "RGB"
    boxes = sample_boxes(400, 300, ["one", "two"])
    assert boxes == [[40.0, 60.0, 320.0, 60.0], [40.0, 180.0, 320.0, 60.0]]
    x, y, w, h = map(int, boxes[0])
    assert min(image.crop((x, y, x + w, y + h)).convert("L").get_flattened_data()) < 100      # ink in the box
    assert min(image.crop((0, 0, 400, y)).convert("L").get_flattened_data()) == 255            # none above it
    t = sample_layout(400, 300, ["one", "two"], text=True)
    assert [ln.reading.text for ln in t.lines] == ["one", "two"] and [ln.box for ln in t.lines] == boxes
    assert t.regions[0].id == "text_0" and all(ln.region == "text_0" for ln in t.lines)
    doc = sample_document("b_0001", transcription=t, item_id="b", sequence=1)
    page = page_of(doc)
    assert (page.page_id, page.item_id, page.image.width, page.image.format) == ("b_0001", "b", 800, "png")
    assert doc.text == "one\ntwo" and page.transcriptions["ocr_new"].lines[1].reading.text == "two"
    assert [page_of(d).sequence for d in sample_documents(3)] == [1, 2, 3]


def test_the_fakes_are_engines_and_registered_only_on_request():
    assert not set(FAKE_ENGINES) & set(engine_ids()) or "fake.lines.v1" in engine_ids()
    assert register_fakes() == FAKE_ENGINES
    assert engine_class("fake.lines.v1") is FakeLineEngine and set(FAKE_ENGINES) <= set(engine_ids())
    for target in FAKE_ENGINES.values():
        check_engine(engine_class(next(k for k, v in FAKE_ENGINES.items() if v == target)))
    t = check_engine(FakeLineEngine, options={"boxes": sample_boxes()})
    assert [ln.box for ln in t.lines] == sample_boxes()
    out = check_engine(FakeRecognitionEngine, options={"template": "{line}@{width}x{height}"})
    assert out.lines[0].reading.text == "text_0_l0@800x400"


def test_the_fake_chat_server_answers_from_its_function():
    import urllib.request

    with fake_chat_server(lambda body: body["model"].upper()) as server:
        assert server.url.startswith("http://127.0.0.1:")
        req = urllib.request.Request(f"{server.url}/chat/completions", data=json.dumps({"model": "m"}).encode(),
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req) as r:
            answer = json.loads(r.read())
    assert answer["choices"][0]["message"]["content"] == "M" and server.requests == [{"model": "m"}]


# ------------------------------------------------------------------------- check_engine finds what is wrong

class _Base:
    engine_id, step = "test.recognition.v1", "recognition"
    capabilities = {"unit": "line", "produces": ["text"]}

    class Options(BaseModel):
        model_config = ConfigDict(extra="forbid")
        prefix: str = Field("x", description="what every text starts with")

    def __init__(self, **options):
        self.options = self.Options(**options)

    def load(self):
        pass

    def __call__(self, image, t, **params):
        a = t.add_annotator(Annotator(step=self.step, name="test"))
        for ln in t.lines:
            t.read(a, ln, self.options.prefix + ln.id)
        return t


def test_check_engine_passes_a_good_engine():
    out = check_engine(_Base, options={"prefix": "y"})
    assert out.lines[0].reading.text == "ytext_0_l0" and out.lines[0].reading.annotator == 1


@pytest.mark.parametrize("change, problem", [
    ({"engine_id": "Test-Recognition"}, "is not a code id"),
    ({"engine_id": "test.layout.v1"}, "does not name its step"),
    ({"step": "page"}, "is not a catalog step"),
    ({"capabilities": {"unit": "line", "produces": ["texts"]}}, "capabilities"),
])
def test_check_engine_finds_a_wrong_declaration(change, problem):
    with pytest.raises(AssertionError, match=problem):
        check_engine(type("Wrong", (_Base,), change))


def test_check_engine_finds_wrong_behavior():
    class Undocumented(_Base):
        class Options(BaseModel):
            prefix: str = "x"

    class Baselines(_Base):             # adds what it does not declare
        def __call__(self, image, t, **params):
            for ln in t.lines:
                ln.baseline = [[0.0, 0.0], [1.0, 0.0]]
            return super().__call__(image, t)

    class Inks(_Base):                  # writes into the image it was given
        def __call__(self, image, t, **params):
            image[0, 0] = 0
            return super().__call__(image, t)

    class Moody(_Base):                 # not deterministic
        calls = 0

        def __call__(self, image, t, **params):
            Moody.calls += 1
            return super().__call__(image, t) if Moody.calls == 1 else t

    class Unknown(_Base):               # a measurement outside the vocabulary, an annotator of another engine
        def __call__(self, image, t, **params):
            t.add_annotator(Annotator(step="recognition", name="x", engine="other.recognition.v1",
                                      measurements={"lines_read": 3}))
            return t

    class Relabels(_Base):              # changes an annotation that was there
        def __call__(self, image, t, **params):
            t.regions[0].label = "paragraph"
            return super().__call__(image, t)

    class Twice(_Base):                 # appends two annotators
        def __call__(self, image, t, **params):
            t.add_annotator(Annotator(step=self.step, name="first"))
            return super().__call__(image, t)

    class Anonymous(_Base):             # its readings name another annotator
        def __call__(self, image, t, **params):
            t.add_annotator(Annotator(step=self.step, name="test"))
            for ln in t.lines:
                t.read(0, ln, ln.id)
            return t

    class File(_Base):                  # an engine's annotator says it is a file
        def __call__(self, image, t, **params):
            a = t.add_annotator(Annotator(kind="file", step=self.step, name="test"))
            for ln in t.lines:
                t.read(a, ln, ln.id)
            return t

    for cls, problem in ((Undocumented, "without a description: prefix"),
                         (Baselines, r"changed lines.baseline, which needs one of \['baselines', 'lines'\]"),
                         (Baselines, r"changed lines 'text_0_l0' \(baseline\)"),
                         (Inks, "changed the image array"), (Moody, "not deterministic"),
                         (Unknown, "measurements outside the vocabulary"),
                         (Relabels, r"changed regions 'text_0' \(label\)"),
                         (Twice, "2 annotators appended, not one"),
                         (Anonymous, "do not name the call's annotator: the reading of text_0_l0"),
                         (File, "Annotator kind 'file', not 'model' or 'rule'")):
        with pytest.raises(AssertionError, match=problem):
            check_engine(cls)
    with pytest.raises(AssertionError, match="Annotator engine 'other.recognition.v1'"):
        check_engine(Unknown)


def test_overwritten_allows_what_was_none_to_be_set():
    from linecaster.testing.conformance import overwritten

    t = sample_layout()
    before = t.model_dump(mode="json", by_alias=True)
    a = t.add_annotator(Annotator(step="recognition", name="r"))
    t.read(a, t.lines[0], "x")                                        # a reading, from None
    t.annotators[0].run = "r1"                                       # an annotator's run, from None
    t.annotators[0].measurements = {"seconds": 1.0}                  # measurements are left out
    t.classify(a, "text_0", "role", "heading")                       # appended
    assert overwritten(before, t.model_dump(mode="json", by_alias=True, exclude_defaults=True)) == []
    t.lines[1].region = "elsewhere"
    t.orders.pop()
    t.annotators[0].name = "other"
    assert overwritten(before, t.model_dump(mode="json")) == [
        "changed or removed an annotator that was there (annotators are only appended)",
        "changed or removed orders that were there (they are only appended)",
        "changed lines 'text_0_l1' (region)"]


# ------------------------------------------------------------------------------ the built-in engines

#: a by-script engine needs strategies, which no preset gives yet
BY_SCRIPT = {
    "paragraphs.by-script.v1": {"*": {"engine": "linecaster.engines:UnicodeParagraphsEngine"}},
}


def _builtin_options(engine: str) -> dict:
    """The options of the first preset of a built-in engine, or a by-script engine's strategies."""
    if engine in BY_SCRIPT:
        return {"strategies": BY_SCRIPT[engine]}
    for pid, (_, p) in sorted(catalog().presets.items()):
        if p.engine == engine:
            return engine_spec(pid)[1]
    return {}


#: built-in engines that are clients of chat servers: they conform against a fake one (tests/engines/test_tagging.py)
CHAT_CLIENTS = {"tagging.chat.v1", "tagging.decision.v1"}
#: built-in engines that judge items of a judgment task, never pages (tests/judgments)
ITEM_JUDGES = {"tagging.judge.v1"}


@pytest.mark.parametrize("engine", sorted(set(BUILTIN_ENGINES) - SERVED_ONLY - CHAT_CLIENTS - ITEM_JUDGES))
def test_every_builtin_engine_conforms(engine):
    if engine == "import.docling.v1":
        pytest.importorskip("docling_core")                # the docling extra
    check_engine(engine_class(engine), options=_builtin_options(engine))


# ------------------------------------------------------------------------------ check_component finds what is wrong

def test_check_component_finds_an_undeclared_change():
    from linecaster.core.page import PageComponent

    class Stamps(PageComponent):
        """Writes into the page record's metadata without declaring it."""

        parts_read = ("lines",)

        def process_page(self, doc, page):
            page.metadata["stamped"] = True
            return page

    with pytest.raises(AssertionError, match=r"changed metadata, which needs one of \['metadata'\]"):
        check_component(Stamps())

    class Declares(Stamps):
        parts_replaced = ("metadata",)

    assert len(check_component(Declares())) == 2


def test_check_component_finds_an_overwritten_annotation():
    """A component changes nothing a transcription held, except the annotations of the parts its contract replaces."""
    from linecaster.core.page import PageComponent

    class Drops(PageComponent):
        """Removes a page's last line."""

        parts_read = ("lines",)
        parts_added = ("lines",)

        def process_page(self, doc, page):
            page.transcriptions["ocr_new"].lines.pop()
            return page

    with pytest.raises(AssertionError, match=r"ocr_new: removed lines 'text_0_l3'"):
        check_component(Drops())

    class Replaces(Drops):
        parts_added = ()
        parts_replaced = ("lines",)

    assert len(check_component(Replaces())) == 2


def test_check_component_finds_an_undeclared_removal(tmp_path):
    """``ImageConverter`` without ``keep_bytes`` passes pages on without their image: its contract must say so."""
    from linecaster.core.contract import Contract, parts
    from linecaster.components.images import ImageConverter

    class Hides(ImageConverter):
        def contract(self):
            return Contract(unit="page", kind=self.kind, reads=parts(("metadata",), None),
                            replaces=parts(("metadata",), None))

    with pytest.raises(AssertionError, match=r"removed \['image'\]; the contract removes nothing"):
        check_component(Hides(str(tmp_path / "webp"), "working-image"))
    out = check_component(ImageConverter(str(tmp_path / "webp"), "working-image"))
    assert [d.media for d in out] == [[], []]


# ------------------------------------------------------------------------------ every public component

def _on_disk(tmp_path: Path) -> list:
    """Sample pages whose image URIs name files that exist."""
    docs = sample_documents(2)
    (tmp_path / "scans").mkdir(exist_ok=True)
    for d in docs:
        page = page_of(d)
        path = tmp_path / "scans" / f"{d.id}.png"
        path.write_bytes(d.media[0].media_bytes)
        page.image.uri = str(path)
        from linecaster.core.page import set_page

        set_page(d, page)
    return docs


def _inputs(tmp_path: Path) -> dict[str, str]:
    """Folders for the readers: images, a Parquet table, a PDF, page records."""
    import pyarrow as pa
    import pyarrow.parquet as pq

    from linecaster.components.writers import PageJsonlWriter

    images = tmp_path / "images" / "item1"
    images.mkdir(parents=True)
    for k in (1, 2):
        (images / f"item1_{k:04d}.png").write_bytes(sample_png(200, 100))
    (tmp_path / "parquet").mkdir()
    pq.write_table(pa.table({"id": ["p1"], "image": [{"bytes": sample_png(200, 100), "path": None}]}),
                   tmp_path / "parquet" / "part-0.parquet")
    (tmp_path / "pdf").mkdir()
    sample_page(200, 100).save(tmp_path / "pdf" / "a.pdf", format="PDF", resolution=72.0)
    list(PageJsonlWriter(str(tmp_path / "pages")).run(iter(_on_disk(tmp_path))))
    return {k: str(tmp_path / k) for k in ("images", "parquet", "pdf", "pages")}


def _alto_docs() -> list:
    from datatrove.data import Media, MediaType

    from linecaster.formats import to_alto

    docs = sample_documents(1)
    xml = to_alto(sample_layout(text=True), image_width=800, image_height=400)
    docs[0].media.append(Media(id=docs[0].id, type=MediaType.DOCUMENT, url="a.xml",
                               media_bytes=xml.encode() if isinstance(xml, str) else xml,
                               metadata={"format": "alto"}))
    return docs


def public_components(tmp_path: Path, chat_url: str) -> dict[str, tuple[object, dict]]:
    """One component of every public component class (and the composite), runnable here: fake engines, a fake chat server,
    sample inputs; with the ``check_component`` arguments each needs, by a label (the class, and what is special)."""
    from linecaster.components import composites, document, formulas, hierarchy, images, importers, items, layout, lines
    from linecaster.components import paragraphs, readers, recognition
    from linecaster.components import tables as table_components
    from linecaster.components import scoring, servers, tagging, validation, writers
    from linecaster.components.document import DocumentComposer
    from linecaster.data.sample import listing_sha256

    i = _inputs(tmp_path)
    fake = {step: InProcess(f"{FAKES}:{name}") for step, name in (
        ("layout", "FakeLayoutEngine"), ("lines", "FakeLineEngine"), ("recognition", "FakeRecognitionEngine"),
        ("tables", "FakeTableEngine"), ("formulas", "FakeFormulaEngine"))}
    tables = sample_documents(1)
    t = page_of(tables[0]).transcriptions["ocr_new"]
    for rid, label in (("table_1", "table"), ("formula_2", "formula")):
        t.add_region(0, rid, [0, 0, 10, 10], [[0, 0], [10, 0], [10, 10], [0, 10]], label=label, role=label)
    from linecaster.core.page import set_page

    page = page_of(tables[0])
    page.transcriptions["ocr_new"] = t
    set_page(tables[0], page)
    item_docs = list(DocumentComposer("linked-document", unit="item").run(
        iter(list(items.ItemAssembler().run(iter(sample_documents(2)))))))
    out = tmp_path / "out"
    entries = [
        (readers.ImageFolderReader(i["images"], item_from_parent=True), {}),
        (readers.ImageParquetReader(i["parquet"]), {}),
        (readers.PdfReader(i["pdf"], dpi=72), {}),
        (readers.PageRecordReader(i["pages"]), {}),
        (readers.ManifestReader(str(tmp_path)), {"run": False}),       # its manifests come over http(s)
        (readers.ResourceReader(str(tmp_path), item_key="lccn",            # its resources come over http(s)
                                templates={"marcxml": "https://catalog.library.test/{item}/marcxml"}), {"run": False}),
        (layout.LayoutDetector(fake["layout"]), {}),
        (lines.LineDetector(fake["lines"]), {}),
        (lines.LineAssigner(), {}),
        (recognition.LineRecognizer(fake["recognition"]), {}),
        (table_components.TableRecognizer(fake["tables"]), {"docs": tables}),
        (formulas.FormulaRecognizer(fake["formulas"]), {"docs": tables}),
        (recognition.PageRecognizer(Chat("lightonocr-2-1b", chat_url, max_window=2)), {}),
        (recognition.PageRecognizer(InProcess(f"{FAKES}:FakePageEngine")), {}),
        (recognition.RegionRecognizer(Chat("lightonocr-2-1b-regions", chat_url, max_window=2)), {}),
        (images.ImageFetcher(), {"docs": _on_disk(tmp_path)}),
        (images.ImageConverter(str(out / "webp"), "working-image"), {}),
        (images.ImageConverter(str(out / "webp2"), "working-image", keep_bytes=True), {}),
        (importers.TranscriptionImporter("auto-import", transcription="ocr_original",
                                          options={"ground_truth": False}), {"docs": _alto_docs()}),
        (hierarchy.HierarchyDetector("ratios"), {}),
        (paragraphs.ParagraphBuilder("unicode-paragraphs"), {}),
        (paragraphs.ParagraphBuilder("unicode-paragraphs", unit="item"), {}),
        (document.DocumentComposer("linked-document"), {}),
        (document.DocumentComposer("linked-document", unit="item"), {}),
        (tagging.Tagger("geometry-tags"), {}),
        (items.ItemAssembler(), {}),
        (items.ItemSplitter(), {}),
        (validation.PageValidator(required=("ocr_new",)), {}),
        (validation.RecipeStamper("kraken-ppocrv6-medium-doclayoutv3", catalog().resolve_recipe("kraken-ppocrv6-medium-doclayoutv3").sha256), {}),
        (servers.EngineServer([{"name": "lines", "spec": f"{FAKES}:FakeLineEngine", "kwargs": {}}]), {"run": False}),
        (servers.VLMServer("lightonocr-2-1b"), {"run": False}),
        (servers.VendorServer("falcon-ocr"), {"run": False}),
        (writers.PageJsonlWriter(str(out / "jsonl")), {}),
        (writers.PageParquetWriter(str(out / "parquet")), {}),
        (writers.PageFileWriter(str(out / "files"), formats=("hocr", "alto", "page", "txt", "md")), {}),
        (writers.ImageFilesWriter(str(out / "images")), {}),
        (scoring.PageScorer(str(tmp_path / "truth"), {     # the sample pages are outside its page set: passed on
            "schema": "linecaster.benchmark/4", "id": "conformance", "measures": {"cer": "ocrd-cer"},
            "dataset": {"repo": "example.org/gt@0", "importer": "docling"},
            "pages": {"ids": ["elsewhere"], "sha256": listing_sha256(["elsewhere"])}}), {}),
        (writers.RejectWriter(str(out / "rejects")), {}),
        (writers.ScoreWriter(str(out / "scores")), {}),
        (writers.ResourceFilesWriter(str(out / "resources")), {}),
        (writers.ResourceRecordWriter(str(out / "resources" / "records")), {}),
        (writers.ItemTextWriter(str(out / "texts")), {"docs": item_docs}),
        (writers.ItemDocumentWriter(str(out / "documents")), {"docs": item_docs}),
        (composites.ModularTranscriber(fake["lines"], fake["recognition"], "single-region"), {}),
    ]
    labels: dict[str, tuple[object, dict]] = {}
    for component, kwargs in entries:
        name = type(component).__name__
        while name in labels:
            name += "+"
        labels[name] = (component, kwargs)
    return labels


#: the labels of ``public_components`` (a class built twice: ``+``)
LABELS = ("ImageFolderReader", "ImageParquetReader", "PdfReader", "PageRecordReader", "ManifestReader", "ResourceReader",
          "LayoutDetector", "LineDetector", "LineAssigner", "LineRecognizer", "TableRecognizer", "FormulaRecognizer",
          "PageRecognizer", "PageRecognizer+", "RegionRecognizer", "ImageFetcher", "ImageConverter", "ImageConverter+",
          "TranscriptionImporter", "HierarchyDetector", "ParagraphBuilder", "ParagraphBuilder+", "DocumentComposer", "DocumentComposer+", "Tagger", "ItemAssembler", "ItemSplitter", "PageValidator",
          "RecipeStamper", "EngineServer", "VLMServer", "VendorServer", "PageJsonlWriter", "PageParquetWriter",
          "PageFileWriter", "ImageFilesWriter", "PageScorer", "RejectWriter", "ScoreWriter", "ResourceFilesWriter",
          "ResourceRecordWriter",
          "ItemTextWriter", "ItemDocumentWriter",
          "ModularTranscriber")


def test_every_public_component_class_is_covered(tmp_path):
    from linecaster.core.component import Component
    from linecaster.docs.components import FAMILIES

    public = set()
    for family in FAMILIES:
        m = __import__(f"linecaster.components.{family}", fromlist=["__all__"])
        public |= {name for name in m.__all__ if inspect.isclass(cls := getattr(m, name)) and issubclass(cls, Component)
                   and not cls.__module__.startswith("linecaster.core")}
    built = public_components(tmp_path, "http://127.0.0.1:1/v1")
    assert tuple(built) == LABELS
    assert public - {type(b).__name__ for b, _ in built.values()} == set()


@pytest.fixture(scope="module")
def chat_url():
    with fake_chat_server(lambda body: "a\nb") as server:
        yield server.url


#: components whose contract is known not to describe what they do
KNOWN = {"PageRecognizer": "it replaces the whole transcription with a text-only one (lines without geometry; "
                           "regions gone), which its contract (adds text and the preset's parts) does not declare",
         "PageRecognizer+": "a page engine's transcription replaces the whole transcription too (as PageRecognizer)"}


@pytest.mark.parametrize("label", [pytest.param(b, marks=pytest.mark.xfail(strict=True, reason=KNOWN[b]))
                                   if b in KNOWN else b for b in LABELS])
def test_every_public_component_conforms(label, tmp_path, chat_url):
    component, kwargs = public_components(tmp_path, chat_url)[label]
    check_component(component, **kwargs)



@pytest.mark.parametrize("label", LABELS)
def test_every_public_component_comes_back_from_its_dict(label, tmp_path, chat_url):
    """``Component.from_dict(c.to_dict())`` describes itself as ``c`` does: a pipeline can be rebuilt from its
    record."""
    import json

    from linecaster import Component

    component, _ = public_components(tmp_path, chat_url)[label]
    data = json.loads(json.dumps(component.to_dict()))
    assert Component.from_dict(data).to_dict() == data
