# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = [
#     "linecaster",
#     # the engines whose catalog presets the test loads (they bring kraken and the OpenCV stub)
#     "linecaster-kraken",
#     "linecaster-paddlex",
#     "linecaster-tesseract",
#     "pytest>=8",
# ]
#
# [tool.uv.sources]
# linecaster = { path = "..", editable = true }
# linecaster-kraken = { path = "../engines/kraken", editable = true }
# linecaster-paddlex = { path = "../engines/paddlex", editable = true }
# linecaster-tesseract = { path = "../engines/tesseract", editable = true }
# ///
"""The engine packages in the catalog (docs/reference/catalog.md), without loading any model: every engine's ``Options``
mirror its constructor, capabilities use the vocabulary, every preset builds through ``InProcess.from_preset``,
and the installed catalog (core + engines) verifies. Skipped in the core environment; with the engines:
``uv run tests/test_engines_catalog.py``."""
import inspect
from pathlib import Path

import pytest

for _pkg in ("linecaster_kraken", "linecaster_paddlex", "linecaster_tesseract"):
    pytest.importorskip(_pkg)

from linecaster.backends import InProcess, resolve  # noqa: E402
from linecaster.catalog.registry import Catalog, catalog, engine_class, engine_ids  # noqa: E402
from linecaster.catalog.schema import Capabilities  # noqa: E402
from linecaster.core.component import ENGINE_OPERATIONAL  # noqa: E402

ENGINES = {
    "kraken.recognition.v1": "linecaster_kraken:KrakenRecognitionEngine",
    "kraken.recognition.page.v1": "linecaster_kraken:KrakenPageEngine",
    "paddlex.layout.v1": "linecaster_paddlex:PaddleLayoutEngine",
    "paddlex.lines.v1": "linecaster_paddlex:PaddleLineEngine",
    "paddlex.recognition.v1": "linecaster_paddlex:PaddleRecognitionEngine",
    "paddlex.tables.v1": "linecaster_paddlex:PaddleTableEngine",
    "paddlex.formulas.v1": "linecaster_paddlex:PaddleFormulaEngine",
    "paddlex.recognition.paddleocr-vl.v1": "linecaster_paddlex:PaddleOCRVLEngine",
    "tesseract.recognition.v1": "linecaster_tesseract:TesseractRecognitionEngine",
    "tesseract.recognition.page.v1": "linecaster_tesseract:TesseractPageEngine",
}
#: options added to an engine after some of its presets were released: (options, 1)
#: (paddlex.layout.v1's reading_order came after pp-doclayoutv3, which PP-DocLayoutV3's own order makes indifferent)
ADDED_LATER = {"kraken.recognition.v1": ({"compile_backbone"}, 1), "paddlex.layout.v1": ({"reading_order", "direction"}, 1),
               "tesseract.recognition.v1": ({"preserve_interword_spaces"}, 1)}
ENGINE_PRESETS = sorted(pid for pid, (_, p) in catalog().presets.items() if p.engine in ENGINES)


def test_engines_are_registered_under_their_ids():
    assert {k: v for k, v in engine_ids().items() if k in ENGINES} == ENGINES
    for engine in ENGINES:
        assert engine_class(engine).engine_id == engine


@pytest.mark.parametrize("engine", sorted(ENGINES))
def test_options_mirror_the_constructor(engine):
    cls = engine_class(engine)
    params = {name: p.default for name, p in inspect.signature(cls.__init__).parameters.items()
              if name not in ("self", "weights", "submodel_weights") and p.kind is not p.VAR_KEYWORD}
    assert "weights" in inspect.signature(cls.__init__).parameters
    fields = cls.Options.model_fields
    assert set(params) == set(fields)
    assert {name: f.default for name, f in fields.items()} == params
    assert all(f.description for f in fields.values()), [n for n, f in fields.items() if not f.description]
    model = cls()                                   # the defaults construct without loading a model
    assert model.options == cls.Options()
    with pytest.raises(ValueError):                 # unknown options are errors, in presets too
        cls.Options(no_such_option=1)


@pytest.mark.parametrize("engine", sorted(ENGINES))
def test_capabilities_use_the_vocabulary(engine):
    cls = engine_class(engine)
    caps = Capabilities.model_validate(cls.capabilities)
    assert caps.unit in ("line", "region", "page") and caps.produces


def test_the_catalog_verifies_with_the_engines_installed():
    """With the engines installed, verify also checks that every preset's engine is registered."""
    assert len(ENGINE_PRESETS) == 36
    assert Catalog().verify() == []


@pytest.mark.parametrize("pid", ENGINE_PRESETS)
def test_preset_constructs_its_engine(pid):
    b = InProcess.from_preset(pid)
    p = catalog().preset(pid)
    assert b.preset == pid and b.preset_sha256.startswith("sha256:")
    assert b.kwargs["weights"]["model"] == p.model.id and b.kwargs["weights"]["revision"] == p.model.revision
    cls = resolve(b.spec)
    assert cls.engine_id == p.engine and cls.step == p.step
    model = cls(**b.kwargs)                         # constructed, not loaded
    assert model.weights == b.kwargs["weights"]
    # the preset states every option but the device, where a service is (and what its submodels replace), so it
    # does not depend on code defaults; presets from before an option was added leave it out (its default keeps
    # the old behavior)
    replaced = {"submodel_revisions"} if p.submodels else set()
    later, upto = ADDED_LATER.get(p.engine, (set(), 0))
    unstated = later - set(p.options)          # a preset from before the option leaves it out
    assert set(p.options) == set(cls.Options.model_fields) - {"device"} - ENGINE_OPERATIONAL - replaced - unstated
    assert model.options.model_dump(exclude={"device"}) == cls.Options(**p.options).model_dump(exclude={"device"})
    assert Capabilities.model_validate(cls.capabilities).produces == p.capabilities.produces


def test_weights_must_name_the_model():
    from linecaster_kraken import KrakenRecognitionEngine
    from linecaster_paddlex import PaddleLineEngine
    from linecaster_tesseract import TesseractRecognitionEngine

    def w(pid):
        return InProcess.from_preset(pid).kwargs["weights"]

    with pytest.raises(ValueError):
        KrakenRecognitionEngine(model="tiny", weights=w("kraken-ppocrv6-medium"))
    with pytest.raises(ValueError):
        PaddleLineEngine(model_name="PP-OCRv6_tiny_det", weights=w("pp-ocrv6-medium-det"))
    with pytest.raises(ValueError):
        TesseractRecognitionEngine(data="fast", weights=w("tesseract-best-eng"))


def test_names_resolve_through_the_catalog():
    from linecaster_kraken.models import size_weights
    from linecaster_paddlex.weights import catalog_weights, model_id
    from linecaster_tesseract import models as tess

    for size in ("tiny", "small", "medium"):
        assert size_weights(size)["revision"] == catalog().preset(f"kraken-ppocrv6-{size}").model.revision
    assert model_id("PP-DocLayout_plus-L") == "pp-doclayout-plus-l-onnx"
    assert catalog_weights("PP-FormulaNet_plus-L", "safetensors")["model"] == "pp-formulanet-plus-l-safetensors"
    assert catalog_weights("PP-OCRv5_server_det") is None     # not in the catalog: PaddleX downloads it
    assert {k: td.commit for k, td in tess.TESSDATA.items()} == {
        k: catalog().model(tess.MODEL_IDS[k]).pins[-1].revision for k in ("best", "fast", "standard")}


def test_layout_labels_are_the_codes_mapping():
    from linecaster_paddlex.layout import LABEL_MAP

    for pid in ("pp-doclayoutv3", "pp-doclayoutv4", "pp-doclayout-plus-l"):
        labels = catalog().preset(pid).labels
        assert labels and labels == {k: LABEL_MAP[k] for k in labels}
        assert "number" not in labels                # placed by position (page header or footer)


def test_layout_presets_state_the_model_defaults():
    from linecaster_paddlex.layout import MODEL_DEFAULTS

    for pid, name in (("pp-doclayoutv3", "PP-DocLayoutV3"), ("pp-doclayoutv4", "PP-DocLayoutV4"),
                      ("pp-doclayout-plus-l", "PP-DocLayout_plus-L")):
        o = engine_class("paddlex.layout.v1").Options(**catalog().preset(pid).options)
        assert (o.threshold, o.merge_mode) == (MODEL_DEFAULTS[name]["threshold"], MODEL_DEFAULTS[name]["merge_mode"])


def test_table_submodels_are_pinned_models():
    from linecaster_paddlex import PaddleTableEngine
    from linecaster_paddlex.weights import model_id

    p = catalog().preset("slanet-plus")
    assert set(p.submodels) == set(PaddleTableEngine.SUBMODELS)
    for name, ref in p.submodels.items():
        assert ref.id == model_id(name)
        catalog().model(ref.id).pin(ref.revision)
    b = InProcess.from_preset("slanet-plus")
    assert set(b.kwargs["submodel_weights"]) == set(PaddleTableEngine.SUBMODELS)


def test_the_engine_packages_ship_no_catalog():
    """One catalog: the engines' presets and models live in linecaster's (``src/linecaster/catalog/data``)."""
    import importlib

    for pkg in ("linecaster_kraken", "linecaster_paddlex", "linecaster_tesseract"):
        assert not (Path(importlib.import_module(pkg).__file__).parent / "catalog").exists()


if __name__ == "__main__":     # with arguments: those tests instead (an engine package's: engines/<engine>/tests)
    import sys

    raise SystemExit(pytest.main([*(sys.argv[1:] or [__file__]), "-q", "-p", "no:cacheprovider"]))
