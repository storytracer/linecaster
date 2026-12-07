# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = [
#     "linecaster",
#     "linecaster-falcon",
#     "pytest>=8",
#     # the builds of environments/linecaster-falcon.py (falcon-perception compiles its model on torch 2.11)
#     "torch==2.11.0",
#     "torchvision==0.26.0",
# ]
#
# [tool.uv.sources]
# linecaster = { path = "..", editable = true }
# linecaster-falcon = { path = "../engines/falcon", editable = true }
# ///
"""The Falcon engine package in the catalog (docs/reference/catalog.md), in the environment of
``environments/linecaster-falcon.py`` (the same pins), without loading the model: the engine's ``Options`` mirror its
constructor, its capabilities use the vocabulary, its preset builds through ``InProcess.from_preset`` and states its
options, and the installed catalog verifies. Skipped in the core environment; with the engine:
``uv run tests/test_falcon_engine_catalog.py``, and the package's tests with
``uv run tests/test_falcon_engine_catalog.py engines/falcon/tests``."""
import inspect

import pytest

pytest.importorskip("linecaster_falcon")

from linecaster.backends import InProcess, resolve  # noqa: E402
from linecaster.catalog.registry import Catalog, catalog, engine_class, engine_ids  # noqa: E402
from linecaster.catalog.schema import Capabilities  # noqa: E402

ENGINES = {"falcon-perception.recognition.v1": "linecaster_falcon:FalconPagedEngine"}
ENGINE_PRESETS = sorted(pid for pid, (_, p) in catalog().presets.items() if p.engine in ENGINES)


def test_the_engine_is_registered_under_its_id():
    assert {k: v for k, v in engine_ids().items() if k in ENGINES} == ENGINES
    for engine in ENGINES:
        assert engine_class(engine).engine_id == engine


@pytest.mark.parametrize("engine", sorted(ENGINES))
def test_options_mirror_the_constructor(engine):
    cls = engine_class(engine)
    params = {name: p.default for name, p in inspect.signature(cls.__init__).parameters.items()
              if name not in ("self", "weights") and p.kind is not p.VAR_KEYWORD}
    assert "weights" in inspect.signature(cls.__init__).parameters
    fields = cls.Options.model_fields
    assert set(params) == set(fields)
    assert {name: f.get_default(call_default_factory=True) for name, f in fields.items()} == params
    assert all(f.description for f in fields.values())
    assert cls().options == cls.Options()          # the defaults construct without loading a model
    with pytest.raises(ValueError):
        cls.Options(no_such_option=1)
    caps = Capabilities.model_validate(cls.capabilities)
    assert caps.unit == "page" and {"lines", "text"} <= set(caps.produces)


def test_the_catalog_verifies_with_the_engine_installed():
    assert ENGINE_PRESETS == ["falcon-ocr-1.5"]
    assert Catalog().verify() == []


@pytest.mark.parametrize("pid", ENGINE_PRESETS)
def test_preset_constructs_its_engine(pid):
    b = InProcess.from_preset(pid)
    p = catalog().preset(pid)
    assert b.preset == pid and b.kwargs["weights"]["revision"] == p.model.revision
    cls = resolve(b.spec)
    assert cls.engine_id == p.engine and cls.step == p.step
    model = cls(**b.kwargs)                         # constructed, not loaded
    assert model.weights == b.kwargs["weights"] and model.max_in_flight == p.options["max_in_flight"]
    # the preset states every option but the device, so it does not depend on code defaults
    assert set(p.options) == set(cls.Options.model_fields) - {"device"}
    assert Capabilities.model_validate(cls.capabilities).produces == p.capabilities.produces
    assert p.serve is None                          # no service: the engine holds the model, behind linecaster serve


if __name__ == "__main__":     # with arguments: those tests instead (the engine package's: engines/falcon/tests)
    import sys

    raise SystemExit(pytest.main([*(sys.argv[1:] or [__file__]), "-q", "-p", "no:cacheprovider"]))
