# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = [
#     "linecaster",
#     "linecaster-oxr",
#     "pytest>=8",
#     # the builds of environments/linecaster-oxr.py
#     "torch==2.11.0",
#     "torchvision==0.26.0",
#     "pillow==12.3.0",
# ]
#
# [tool.uv.sources]
# linecaster = { path = "..", editable = true }
# linecaster-oxr = { path = "../engines/oxr", editable = true }
# ///
"""The OXR engine package in the catalog (docs/reference/catalog.md), in the environment of
``environments/linecaster-oxr.py`` (the same pins), without loading a model: the engine's ``Options`` mirror its
constructor, its capabilities use the vocabulary, its preset builds through ``InProcess.from_preset`` and states its
options, its server is vLLM with the model's own plugin, and the installed catalog verifies. Skipped in the core
environment; with the engine: ``uv run tests/test_oxr_engine_catalog.py``, and the package's tests with
``uv run tests/test_oxr_engine_catalog.py engines/oxr/tests``."""
import inspect

import pytest

pytest.importorskip("linecaster_oxr")

from linecaster.backends import InProcess, resolve  # noqa: E402
from linecaster.catalog.registry import Catalog, catalog, engine_class, engine_ids  # noqa: E402
from linecaster.catalog.schema import Capabilities  # noqa: E402

ENGINES = {"oxr.recognition.v2": "linecaster_oxr:OxrRecognitionEngine"}
ENGINE_PRESETS = sorted(pid for pid, (_, p) in catalog().presets.items() if p.engine in ENGINES)


def test_the_engine_is_registered_under_its_id():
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
    assert {name: f.get_default(call_default_factory=True) for name, f in fields.items()} == params
    assert all(f.description for f in fields.values())
    assert cls().options == cls.Options()          # the defaults construct without loading a model
    with pytest.raises(ValueError):
        cls.Options(no_such_option=1)
    caps = Capabilities.model_validate(cls.capabilities)
    assert caps.unit == "page" and {"lines", "text"} <= set(caps.produces)


def test_the_catalog_verifies_with_the_engine_installed():
    assert ENGINE_PRESETS == ["oxr-1.0"]
    assert Catalog().verify() == []


@pytest.mark.parametrize("pid", ENGINE_PRESETS)
def test_preset_constructs_its_engine(pid):
    b = InProcess.from_preset(pid)
    p = catalog().preset(pid)
    assert b.preset == pid and b.kwargs["weights"]["revision"] == p.model.revision
    cls = resolve(b.spec)
    assert cls.engine_id == p.engine and cls.step == p.step
    model = cls(**b.kwargs)                         # constructed, not loaded
    assert model.served_name == "SoMarkAI/OXR-1.0"
    assert model.options.output_formats == ("markdown", "json") and model.options.device == "cuda"
    assert Capabilities.model_validate(cls.capabilities).produces == p.capabilities.produces


def test_the_preset_s_server_is_vllm_with_the_model_s_plugin():
    """The makers' image serves the model on vLLM 0.25.1 with the plugin of the model repository; the preset names
    the same release, installs the plugin from the pinned revision and passes the makers' flags."""
    from linecaster.components.servers.service import VendorServer
    from linecaster_oxr import source

    p = catalog().preset("oxr-1.0")
    assert (p.serve.server, p.serve.version, p.serve.env) == ("vllm", "0.25.1", {"VLLM_PLUGINS": "oxr"})
    assert not p.serve.command and not p.serve.health and p.serve.weights_dir is None      # no vendor entrypoint
    assert any(source.COMMIT in ref for ref in p.provenance.derived_from)
    server = VendorServer("oxr-1.0", server_env="auto")
    assert server.packages() == [["transformers==5.13.1"], [
        "--no-deps", f"git+https://huggingface.co/SoMarkAI/OXR-1.0@{p.model.revision}#subdirectory=plugins/vllm"]]
    command = server.command("/models/oxr")
    assert command[:3] == ["vllm", "serve", "/models/oxr"] and command[-2:] == ["--served-model-name", "SoMarkAI/OXR-1.0"]
    assert command[command.index("--chat-template") + 1] == "/models/oxr/chat_template.jinja"
    assert command[command.index("--gpu-memory-utilization") + 1] == "0.70"
    assert command[command.index("--attention-config") + 1] == '{"backend":"TRITON_ATTN"}'


if __name__ == "__main__":     # with arguments: those tests instead (the engine package's: engines/oxr/tests)
    import sys

    raise SystemExit(pytest.main([*(sys.argv[1:] or [__file__]), "-q", "-p", "no:cacheprovider"]))
