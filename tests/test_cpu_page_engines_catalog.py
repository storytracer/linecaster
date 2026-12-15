# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = [
#     "linecaster",
#     "linecaster-indra2",
#     "linecaster-liteparse",
#     "pytest>=8",
# ]
#
# [tool.uv.sources]
# linecaster = { path = "..", editable = true }
# linecaster-indra2 = { path = "../engines/indra2", editable = true }
# linecaster-liteparse = { path = "../engines/liteparse", editable = true }
# ///
"""The CPU page engine packages linecaster-indra2 and linecaster-liteparse in the catalog (docs/reference/catalog.md),
with the pins of their environments, without loading a model: the engine's ``Options`` mirror its
constructor, its capabilities use the vocabulary, its preset builds through ``InProcess.from_preset`` and states its
options, and the installed catalog verifies. Skipped in the core environment; with the engine:
``uv run tests/test_cpu_page_engines_catalog.py``, and a package's tests with
``uv run tests/test_cpu_page_engines_catalog.py engines/<engine>/tests``."""
import inspect

import pytest

pytest.importorskip("linecaster_indra2")
pytest.importorskip("linecaster_liteparse")

from linecaster.backends import InProcess, resolve  # noqa: E402
from linecaster.catalog.registry import Catalog, catalog, engine_class, engine_ids  # noqa: E402
from linecaster.catalog.schema import Capabilities  # noqa: E402

ENGINES = {"indra.recognition.v2": "linecaster_indra2:IndraRecognitionEngine",
           "liteparse.recognition.v1": "linecaster_liteparse:LiteParseEngine"}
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
    assert ENGINE_PRESETS == ["indra-ocr-1.2", "indra-tiny", "liteparse-ocria-nano"]
    # the preset indra-ocr needs indra.recognition.v1, from linecaster-indra, which is not in this environment
    assert [p for p in Catalog().verify() if not p.startswith("preset indra-ocr: engine 'indra.recognition.v1'")] == []


@pytest.mark.parametrize("pid", ENGINE_PRESETS)
def test_preset_constructs_its_engine(pid):
    b = InProcess.from_preset(pid)
    p = catalog().preset(pid)
    assert b.preset == pid and b.kwargs["weights"]["revision"] == p.model.revision
    cls = resolve(b.spec)
    assert cls.engine_id == p.engine and cls.step == p.step
    model = cls(**b.kwargs)                         # constructed, not loaded
    assert model.weights == b.kwargs["weights"]
    # the preset states every option, so it does not depend on code defaults
    assert set(p.options) == set(cls.Options.model_fields)
    assert Capabilities.model_validate(cls.capabilities).produces == p.capabilities.produces
    assert p.serve is None                          # the engine holds its models, behind linecaster serve


if __name__ == "__main__":     # with arguments: those tests instead (an engine package's: engines/<engine>/tests)
    import sys

    raise SystemExit(pytest.main([*(sys.argv[1:] or [__file__]), "-q", "-p", "no:cacheprovider"]))
