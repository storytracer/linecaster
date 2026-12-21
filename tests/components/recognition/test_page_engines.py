"""Page engines: ``PageRecognizer`` on an in-process engine, ``VendorServer`` (the service a page preset names),
the transcribe pipeline with a page engine's preset (in the describe mode) and launching a page engine's
preset. With the fake page engine and a fake service; the engines themselves are tested in their packages."""
import sys
from pathlib import Path

import pytest

from linecaster.backends import InProcess
from linecaster.core.page import page_of
from linecaster.components.recognition.page_recognizer import PageRecognizer
from linecaster.components.servers.service import VendorServer
from linecaster.errors import PipelineConfigError, ServerError
from linecaster.templates import transcribe as transcribe_page
from linecaster.execution import run
from linecaster.execution.provenance import functional_component
from linecaster.testing import check_engine, fake_service, sample_documents
from linecaster.testing.fakes import FakePageEngine

FAKE = "linecaster.testing:FakePageEngine"


def test_the_fake_page_engine_is_an_engine():
    out = check_engine(FakePageEngine)
    assert out.text == "# page\n800x400" and out.outputs[0].content == out.text and out.regions == []


def test_page_recognition_runs_a_page_engine_in_process():
    component = PageRecognizer(InProcess(FAKE, template="{width}"))
    c = component.contract()
    assert component.shape == "unit" and component.route is None and component.adapter is None
    assert {p.name for p in c.reads} == {"image"} and {p.name for p in c.adds} == {"lines", "text", "markdown"}
    docs = list(component.run(iter(sample_documents(2))))
    t = page_of(docs[0]).transcriptions["ocr_new"]
    assert docs[0].text == "800" and t.regions == [] and t.annotators[-1].engine == "fake.recognition.page.v1"
    assert "seconds" in t.annotators[-1].measurements


def test_where_an_engine_service_is_does_not_count():
    """An engine's ``endpoint`` (where its service is) is operational: the pipeline's hash leaves it out."""
    a = InProcess(FAKE, template="x")
    b = InProcess(FAKE, template="x", endpoint="http://127.0.0.1:9/")
    c = InProcess(FAKE, template="y")
    fa, fb, fc = (functional_component(PageRecognizer(x)) for x in (a, b, c))
    assert fa == fb and fa != fc


def test_a_vendor_service_from_its_preset(monkeypatch):
    s = VendorServer("falcon-ocr")
    assert s.server == "vendor" and s.command() == ["/bin/bash", "/app/entrypoint_single.sh"]
    assert s.health() == ["http://127.0.0.1:8000/health", "http://127.0.0.1:5002/health"]
    monkeypatch.setenv("VIRTUAL_ENV", "/venv")
    monkeypatch.setenv("PATH", f"{Path(sys.prefix) / 'bin'}:/usr/bin")
    env = s.environment()
    assert "VIRTUAL_ENV" not in env and env["PATH"] == "/usr/bin" and env["VLLM_GPU"] == "0"


def test_vllm_for_an_engine_package_from_its_preset():
    s = VendorServer("surya-ocr-2.5", port=8011)
    cmd = s.command("/models/surya")
    assert cmd[:8] == ["vllm", "serve", "/models/surya", "--host", "127.0.0.1", "--port", "8011", "--no-enforce-eager"]
    assert cmd[-2:] == ["--served-model-name", "datalab-to/surya-ocr-2.5"]
    assert s.command()[2] == "<datalab-to/surya-ocr-2.5@00c843e9cae45611dca0a6dc2c9bbbf2dadaaed3>"
    assert s.health() == ["http://127.0.0.1:8011/health", "http://127.0.0.1:8011/v1/models"]
    free = VendorServer("surya-ocr-2.5")                # no port named: a free one, reserved when the task starts
    assert free.port is None and free.command()[5:7] == ["--port", "PORT"]
    with pytest.raises(PipelineConfigError, match="is a chat preset"):
        VendorServer("lightonocr-2-1b")
    with pytest.raises(PipelineConfigError, match="names no service"):
        VendorServer("indra-ocr")


def test_vllm_with_a_model_s_own_plugin_is_built_by_uv(monkeypatch):
    """A preset that installs into its server (``serve.server_packages``: OXR's vLLM plugin, from the model
    repository at the pinned revision) gets vLLM in an environment of its own, whatever vLLM is on PATH; ``{model}``
    in a flag is the fetched pin's folder."""
    from linecaster.components.servers import provision

    s = VendorServer("oxr-1.0", port=8011, server_env="auto")
    revision = s.weights["revision"]
    assert s.server == "vllm" and revision.startswith("c708407f")
    assert s.packages() == [["transformers==5.13.1"], [
        "--no-deps", f"git+https://huggingface.co/SoMarkAI/OXR-1.0@{revision}#subdirectory=plugins/vllm"]]
    cmd = s.command("/models/oxr")
    assert cmd[cmd.index("--chat-template") + 1] == "/models/oxr/chat_template.jinja"
    assert cmd[cmd.index("--attention-config") + 1] == '{"backend":"TRITON_ATTN"}'       # braces of JSON are kept
    assert cmd[-2:] == ["--served-model-name", "SoMarkAI/OXR-1.0"]
    assert s.command()[s.command().index("--chat-template") + 1] == f"<SoMarkAI/OXR-1.0@{revision}>/chat_template.jinja"
    assert s.environment()["VLLM_PLUGINS"] == "oxr"
    assert VendorServer("surya-ocr-2.5").packages() == [] and VendorServer("falcon-ocr").packages() == []
    with pytest.raises(ServerError, match="installs packages into its server"):
        VendorServer("oxr-1.0").prepare()                                 # server_env path: the vLLM on PATH stays as it is
    # auto: uv's, with the packages, even where the vLLM on PATH is the preset's release
    built = []
    monkeypatch.setattr(provision, "found_release", lambda server, path: "0.25.1")
    monkeypatch.setattr(provision, "server_env", lambda server, version, packages=(): (
        built.append((server, version, packages)), Path("/envs/vllm-oxr"))[1])
    monkeypatch.setattr("linecaster.catalog.fetch.hf_snapshot", lambda weights: "/models/oxr")
    assert s.prepare() == "/models/oxr"
    assert built == [("vllm", "0.25.1", s.packages())] and s.server_env == "uv" and s.vllm == "/envs/vllm-oxr/bin/vllm"
    plain = VendorServer("surya-ocr-2.5", server_env="auto")              # nothing to install: the one on PATH
    monkeypatch.setattr(provision, "found_release", lambda server, path: provision.release_of(
        plain.serve.get("version") or "0.30.0"))
    plain.prepare()
    assert plain.server_env == "path" and len(built) == 1


def test_a_run_s_share_of_the_gpu_replaces_the_preset_s():
    """``gpu_memory_utilization`` (``--gpu-memory-utilization``) is vLLM's share of the GPU's memory in the
    preset's place: the deployment's choice (tasks that share a GPU), not the recipe's."""
    preset = VendorServer("oxr-1.0").command("/m")
    assert preset[preset.index("--gpu-memory-utilization") + 1] == "0.70"
    cmd = VendorServer("oxr-1.0", gpu_memory_utilization=0.3).command("/m")
    assert cmd[cmd.index("--gpu-memory-utilization") + 1] == "0.3" and cmd.count("--gpu-memory-utilization") == 1
    assert [a for a in cmd if a != "0.3"] == [a for a in preset if a != "0.70"]            # nothing else changes
    s = VendorServer("glm-ocr-doclayoutv3", gpu_memory_utilization=0.4)                    # a preset without the flag
    assert s.flags("/m")[-2:] == ["--gpu-memory-utilization", "0.4"]
    s.serve = {**s.serve, "flags": ["--gpu-memory-utilization=0.9", "--dtype", "bfloat16"]}
    assert s.flags("/m") == ["--gpu-memory-utilization=0.4", "--dtype", "bfloat16"]
    for share in (0, 1.5, -0.1):
        with pytest.raises(PipelineConfigError, match="gpu_memory_utilization"):
            VendorServer("oxr-1.0", gpu_memory_utilization=share)


def _service(health: str, command: list[str]) -> VendorServer:
    s = VendorServer("falcon-ocr", boot_timeout=20)
    s.serve = {**s.serve, "command": command, "health": [health]}
    return s


def test_the_service_starts_waits_for_its_health_and_stops():
    with fake_service({"GET /health": lambda body: {}}) as svc:
        s = _service(f"{svc.url}/health", [sys.executable, "-c", "import time; time.sleep(60)"])
        pages = list(s.run(iter(sample_documents(1))))
        assert len(pages) == 1 and s._proc is None and svc.requests[0][:2] == ("GET", "/health")


def test_a_service_that_exits_fails_the_task():
    s = _service("http://127.0.0.1:9/health", [sys.executable, "-c", "raise SystemExit(3)"])
    with pytest.raises(ServerError, match="exited with code 3"):
        s.warm_up()
    assert s._proc is None


def test_a_service_that_exits_during_the_run_stops_the_task():
    """Pages that pass after the service has exited stop the task (``ServerError``) rather than each failing as a
    page the model cannot read."""
    import time

    s = VendorServer("falcon-ocr", boot_timeout=20)
    s.serve = {**s.serve, "health": [], "command": [sys.executable, "-c", "import time; time.sleep(1)"]}
    pages = s.run(iter(["page 1", "page 2", "page 3"]))
    assert next(pages) == "page 1"
    s._proc.wait(20)
    time.sleep(0.2)
    with pytest.raises(ServerError, match="exited with code 0 during the run"):
        next(pages)
    assert s._proc is None

def test_a_service_ends_with_the_process_that_started_it(tmp_path):
    """A task that is killed (no ``finally``, no ``atexit``) leaves no server behind: the service runs under the
    guard, which ends it when the task's process is gone."""
    import os
    import signal
    import subprocess
    import textwrap
    import time

    pidfile = tmp_path / "service.pid"
    task = textwrap.dedent(f"""
        import sys, time
        from linecaster.components.servers.service import VendorServer
        s = VendorServer("falcon-ocr", boot_timeout=20)
        s.serve = {{**s.serve, "health": [], "command": [sys.executable, "-c",
                   "import os, sys, time; open(sys.argv[1], 'w').write(str(os.getpid())); time.sleep(120)", {str(pidfile)!r}]}}
        s.warm_up()
        time.sleep(120)
    """)
    proc = subprocess.Popen([sys.executable, "-c", task], stderr=subprocess.DEVNULL)
    try:
        deadline = time.monotonic() + 30
        while not (pidfile.exists() and pidfile.read_text()) and time.monotonic() < deadline:
            time.sleep(0.1)
        service = int(pidfile.read_text())
        os.kill(service, 0)                                  # the service runs
        proc.send_signal(signal.SIGKILL)
        proc.wait(10)
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            try:
                os.kill(service, 0)
            except ProcessLookupError:
                break
            time.sleep(0.1)
        else:
            os.kill(service, signal.SIGKILL)
            raise AssertionError("the service outlived the process that started it")
    finally:
        if proc.poll() is None:
            proc.kill()


def _components(argv):
    plan = run.describe(transcribe_page, ["IN", "OUT", *argv])
    plan.check()
    return plan.stages[0].components


def test_the_page_pipeline_starts_the_preset_s_service():
    components = _components(["--recognition", "falcon-ocr"])
    names = [type(b).__name__ for b in components]
    # the engine in its package's server, the vendor's service last: it starts before the engine loads
    assert names[1] == "PageRecognizer" and names[-2:] == ["EngineServer", "VendorServer"]
    rec = components[1]
    assert rec.backend.preset == "falcon-ocr" and rec.backend.engine == "linecaster_services:FalconRecognitionEngine"
    assert components[-2].script.endswith("environments/linecaster-services.py")
    components = _components(["--recognition", "oxr-1.0", "--recognition-endpoint", "http://127.0.0.1:8123/v1"])
    assert "VendorServer" not in [type(b).__name__ for b in components]
    assert components[-1].models[0]["kwargs"]["endpoint"] == "http://127.0.0.1:8123/v1"
    assert components[-1].script.endswith("environments/linecaster-oxr.py")
    assert "VendorServer" not in [type(b).__name__ for b in _components(["--recognition", "indra-ocr"])]
    # vLLM for an engine package: the engine server's model is of the service's preset, so a task can tell it the port
    components = _components(["--recognition", "surya-ocr-2.5"])
    assert components[-1].server == "vllm" and components[-1].port is None
    assert components[-2].models[0]["preset"] == components[-1].ref
    assert components[-1].gpu_memory_utilization is None
    # the makers' pipeline of OXR in its engine package's server, attached to vLLM with the run's share of the GPU
    components = _components(["--recognition", "oxr-1.0", "--gpu-memory-utilization", "0.3"])
    assert [type(b).__name__ for b in components][-2:] == ["EngineServer", "VendorServer"]
    assert components[-1].server == "vllm" and components[-1].port is None
    assert components[-1].gpu_memory_utilization == 0.3 and components[-2].models[0]["preset"] == components[-1].ref
    assert components[1].backend.engine == "linecaster_oxr:OxrRecognitionEngine"


def test_a_page_engine_reads_the_page_itself():
    with pytest.raises(PipelineConfigError, match="is a page engine and reads the page itself: leave out --lines"):
        _components(["--recognition", "indra-ocr", "--lines", "pp-ocrv6-medium-det"])
    with pytest.raises(PipelineConfigError, match="reads lines: pick --layout and --lines"):
        _components(["--recognition", "kraken-ppocrv6-medium"])


def test_an_engine_can_take_the_image_file_s_bytes():
    """An engine whose ``image_input`` is ``"bytes"`` (a vendor's package that decodes the file itself) gets the page
    image as the reader brought it; every other engine an RGB array."""
    from types import SimpleNamespace

    from linecaster.core.model import page_image
    from linecaster.testing import sample_png

    data = sample_png(fmt="WEBP")
    assert page_image(SimpleNamespace(image_input="bytes"), data) is data
    assert page_image(FakePageEngine(), data).shape == (400, 800, 3)


def test_a_vendor_server_starts_vllm_without_flashinfer_s_sampler(monkeypatch):
    """As VLMServer does: vLLM's warm-up would compile FlashInfer's sampler, which needs a CUDA compiler that a
    server's image may not have. A value set already wins; a vendor's own service gets nothing."""
    from linecaster.components.servers.service import VendorServer

    monkeypatch.delenv("VLLM_USE_FLASHINFER_SAMPLER", raising=False)
    s = VendorServer("surya-ocr-2.5")
    assert s.environment()["VLLM_USE_FLASHINFER_SAMPLER"] == "0"
    assert s.launch_command()[:2] == ["env", "VLLM_USE_FLASHINFER_SAMPLER=0"]
    monkeypatch.setenv("VLLM_USE_FLASHINFER_SAMPLER", "1")
    assert VendorServer("surya-ocr-2.5").environment()["VLLM_USE_FLASHINFER_SAMPLER"] == "1"
    assert "VLLM_USE_FLASHINFER_SAMPLER" not in VendorServer("falcon-ocr").environment() or \
        VendorServer("falcon-ocr").environment()["VLLM_USE_FLASHINFER_SAMPLER"] == "1"
