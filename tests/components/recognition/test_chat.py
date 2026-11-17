"""Chat-VLM page recognition: the LightOnOCR-2 spec's request and parse, and PageRecognizer end to end
against a fake OpenAI-compatible server (through saturate, as in production)."""
from __future__ import annotations

import base64
import io
import json

import pytest
from PIL import Image

from linecaster.engines.chat import chat_model, text_transcription
from linecaster.backends import Chat, InProcess
from linecaster.core.page import new_page_document, page_of
from linecaster.components.recognition.page_recognizer import PageRecognizer, RegionRecognizer
from linecaster.components.servers.serve import FLASHINFER_SAMPLER, VLMServer
from linecaster.data.transcription import Transcription
from linecaster.errors import PipelineConfigError, ServerError
from linecaster.testing import fake_chat_server


def image(w: int, h: int, fmt: str = "WEBP") -> bytes:
    buf = io.BytesIO()
    Image.new("L", (w, h), 200).save(buf, format=fmt)
    return buf.getvalue()


def sent_image(body: dict) -> Image.Image:
    url = body["messages"][0]["content"][0]["image_url"]["url"]
    assert url.startswith("data:image/png;base64,")
    return Image.open(io.BytesIO(base64.b64decode(url.split(",", 1)[1])))


# ------------------------------------------------------------------ request
@pytest.mark.parametrize("size, expected", [
    ((2000, 3000), (1027, 1540)),    # portrait, downscaled
    ((3000, 2000), (1540, 1027)),    # landscape
    ((700, 1000), (1078, 1540)),     # smaller than 1540: forced UP, to the card's longest_edge
    ((1000, 1540), (1000, 1540)),    # already at the target: untouched
])
def test_lighton_request_forces_longest_side_to_1540(size, expected):
    body = chat_model("lightonocr-2-1b").request(image(*size))
    im = sent_image(body)
    assert im.format == "PNG" and im.mode == "RGB" and im.size == expected


def test_lighton_request_is_image_only_with_card_sampling():
    body = chat_model("lightonai/LightOnOCR-2-1B").request(image(800, 1200, "JPEG"))
    assert body["model"] == "lightonai/LightOnOCR-2-1B"
    assert len(body["messages"]) == 1 and body["messages"][0]["role"] == "user"
    content = body["messages"][0]["content"]
    assert len(content) == 1 and content[0]["type"] == "image_url"      # no text part
    assert (body["max_tokens"], body["temperature"], body["top_p"]) == (4096, 0.2, 0.9)
    assert set(body) == {"model", "messages", "max_tokens", "temperature", "top_p", "repetition_detection"}  # vLLM's, on


def test_lighton_serve_args_match_the_preset():
    spec = chat_model("lightonocr-2-1b")
    args = spec.vllm_args(0.22)
    assert args[:2] == ["--revision", "c97bd377f04481830395218fa8951df9deaba756"]
    for flag in (["--max-model-len", "16384"], ["--limit-mm-per-prompt", '{"image": 1}'],
                 ["--mm-processor-cache-gb", "0"], ["--gpu-memory-utilization", "0.22"]):
        i = args.index(flag[0])
        assert args[i:i + 2] == flag
    assert "--no-enable-prefix-caching" in args and "--trust-remote-code" not in args
    assert "--served-model-name" not in args
    assert "--served-model-name" in chat_model("lightonocr-2-1b", served_name="ocr").vllm_args()


def test_serve_component_command():
    cmd = VLMServer(chat_model("lightonocr-2-1b"), port=8123, gpu_memory_utilization=0.3).command()
    assert cmd[:7] == ["vllm", "serve", "lightonai/LightOnOCR-2-1B", "--host", "127.0.0.1", "--port", "8123"]
    assert cmd[-2:] == ["--gpu-memory-utilization", "0.3"]


# -------------------------------------------------------------------- parse
def completion(content, finish="stop", usage=None):
    return {"choices": [{"message": {"role": "assistant", "content": content}, "finish_reason": finish}],
            "usage": usage if usage is not None else {"prompt_tokens": 2322, "completion_tokens": 7}}


def test_parse_keeps_the_completion_verbatim():
    raw = "\n48\n\n# THE HAWFINCH\n\nnest itself  \n"
    t = chat_model("lightonocr-2-1b").parse(completion(raw), backend="served x")
    (o,) = t.outputs
    assert o.content == raw and t.text == raw                 # not even a strip
    assert (o.finish_reason, o.prompt_tokens, o.completion_tokens, o.pass_, o.kept) == ("stop", 2322, 7, 1, True)
    assert [ln.reading.text for ln in t.lines] == raw.split("\n")
    assert all(ln.box is None and ln.polygon is None for ln in t.lines)
    assert [ln.id for ln in t.ordered_lines()] == [f"l{i}" for i in range(len(t.lines))]
    assert all(ln.output == ln.reading.output == 0 and ln.reading.annotator == 0 for ln in t.lines)
    assert t.source.kind == "produced" and t.source.format == "text"
    (m,) = t.annotators
    assert (m.kind, m.step, m.name, m.revision, m.backend) == ("model", "recognition", "lightonai/LightOnOCR-2-1B",
                                                       "c97bd377f04481830395218fa8951df9deaba756", "served x")
    assert m.measurements == {"prompt_tokens": 2322, "completion_tokens": 7, "finish_reason": "stop"}
    assert m.settings["sampling"]["temperature"] == 0.2 and m.settings["image"]["longest_side_px"] == 1540
    assert Transcription.model_validate_json(t.model_dump_json()) == t      # exact round trip


def test_parse_truncated_and_empty():
    t = chat_model("lightonocr-2-1b").parse(completion("a\na\na", finish="length"))
    assert t.outputs[0].finish_reason == "length" and t.annotators[0].measurements["finish_reason"] == "length"
    empty = chat_model("lightonocr-2-1b").parse(completion(None, usage={}))
    assert empty.text == "" and empty.outputs[0].content == "" and len(empty.lines) == 1
    assert empty.annotators[0].measurements["prompt_tokens"] is None


def test_parse_without_choices_raises():
    with pytest.raises(ServerError, match="no choices"):
        chat_model("lightonocr-2-1b").parse({"object": "error"})


def test_text_transcription_round_trips_text():
    for raw in ["", "x", "a\n\nb\n", "\n"]:
        assert text_transcription(raw).text == raw


def test_region_recognition_needs_a_chat_backend():
    with pytest.raises(PipelineConfigError, match="needs a Chat backend"):
        RegionRecognizer(InProcess("x:y"))


def test_page_recognition_takes_a_page_engine_but_no_other_unit():
    assert PageRecognizer(InProcess("x:y")).shape == "unit"
    with pytest.raises(PipelineConfigError, match="needs a Chat, InProcess or Served backend"):
        PageRecognizer(object())
    with pytest.raises(PipelineConfigError, match="reads line units, not whole pages"):
        PageRecognizer("kraken-ppocrv6-medium")


# ---------------------------------------------------- end to end, fake server
def _answer(body: dict) -> dict:
    im = sent_image(body)
    return completion(f"\npage {im.size[0]}x{im.size[1]}\n", usage={"prompt_tokens": 10, "completion_tokens": 3})


@pytest.fixture()
def chat():
    with fake_chat_server(_answer) as server:
        yield server


def seen(server) -> list[tuple[str, tuple[int, int]]]:
    """The model and image size of every request the server got."""
    return [(body["model"], sent_image(body).size) for body in server.requests]


def test_chat_page_step_end_to_end(chat):
    docs = [new_page_document(str(i), image(1000 + 100 * i, 2000)) for i in range(5)]
    errored = new_page_document("bad", image(10, 10))
    errored.metadata["errors"] = [{"step": "earlier", "error": "x"}]
    step = PageRecognizer(Chat("lightonocr-2-1b", chat.url, max_window=4))
    out = {d.id: d for d in step.run(iter([*docs, errored]))}
    assert set(out) == {"0", "1", "2", "3", "4", "bad"}
    assert len(seen(chat)) == 5 and {m for m, _ in seen(chat)} == {"lightonai/LightOnOCR-2-1B"}
    for i in range(5):
        d = out[str(i)]
        t = page_of(d).transcriptions["ocr_new"]
        w = round((1000 + 100 * i) * 1540 / 2000)
        assert t.outputs[0].content == f"\npage {w}x1540\n" and d.text == t.outputs[0].content
        assert t.annotators[0].measurements["completion_tokens"] == 3
        assert "errors" not in d.metadata
    assert "ocr_new" not in page_of(out["bad"]).transcriptions      # bypassed: an earlier step failed on it


def test_chat_region_step_end_to_end(chat):
    from linecaster.core.page import set_page
    from linecaster.components.recognition.page_recognizer import RegionRecognizer
    from linecaster.data.transcription import Annotator

    def with_regions(page_id, regions):
        d = new_page_document(page_id, image(2000, 3000))
        page = page_of(d)
        t = Transcription(annotators=[Annotator(step="layout", name="test")])
        for rid, label, (x, y, w, h) in regions:
            t.add_region(0, rid, [x, y, w, h], [[x, y], [x + w, y], [x + w, y + h], [x, y + h]], label=label,
                         role=label)
        t.add_order(0, [r.id for r in t.regions])
        page.transcriptions["ocr_new"] = t
        set_page(d, page)
        return d

    docs = [with_regions("a", [("r1", "text", (100, 100, 800, 400)), ("pic", "picture", (0, 0, 10, 10)),
                               ("r2", "title", (100, 600, 1000, 200))]),
            with_regions("none", [("pic", "picture", (0, 0, 10, 10))])]
    step = RegionRecognizer(Chat("lightonocr-2-1b-regions", chat.url, max_window=4))
    out = {d.id: d for d in step.run(iter(docs))}
    assert set(out) == {"a", "none"} and len(seen(chat)) == 2          # the picture is not read
    t = page_of(out["a"]).transcriptions["ocr_new"]
    assert [ln.region for ln in t.lines] == ["r1", "r2"]
    assert all(ln.reading.text.startswith("\npage ") for ln in t.lines)
    assert [ln.reading.output for ln in t.lines] == [0, 1] and [o.content for o in t.outputs] == [
        ln.reading.text for ln in t.lines]                               # one raw output per request
    m = t.annotators[-1]
    assert (m.preset, m.measurements["regions"], m.measurements["prompt_tokens"]) == (
        "lightonocr-2-1b-regions", 2, 20)
    assert all(ln.annotator == ln.reading.annotator == len(t.annotators) - 1 for ln in t.lines)
    assert page_of(out["none"]).transcriptions["ocr_new"].lines == []     # passed through unchanged


def test_chat_page_step_records_server_errors(chat):
    # a route the server does not have: the page comes out with the error recorded, no transcription
    step = PageRecognizer(Chat("lightonocr-2-1b", chat.url.replace("/v1", "/nope"), served_name="m", max_window=2))
    out = list(step.run(iter([new_page_document("p", image(100, 200))])))
    assert len(out) == 1 and out[0].metadata["errors"][0]["step"] == "recognition"
    assert "404" in out[0].metadata["errors"][0]["error"]
    assert "ocr_new" not in page_of(out[0]).transcriptions


def test_serve_component_outside_venv(monkeypatch):
    import os
    import sys

    own = os.path.join(sys.prefix, "bin")
    monkeypatch.setenv("CUDA_HOME", "/usr/local/cuda")       # a CUDA toolkit: no FlashInfer variable
    monkeypatch.setenv("PATH", os.pathsep.join([own, "/usr/local/bin", "/usr/bin"]))
    monkeypatch.setenv("VIRTUAL_ENV", sys.prefix)
    component = VLMServer(chat_model("lightonocr-2-1b"), port=8123, outside_venv=True)
    cmd = component.launch_command()
    assert cmd[:4] == ["env", "-u", "VIRTUAL_ENV", "PATH=/usr/local/bin:/usr/bin"]
    assert cmd[4:] == component.command()
    assert VLMServer(chat_model("lightonocr-2-1b")).launch_command() == VLMServer(chat_model("lightonocr-2-1b")).command()


def test_minicpm_speculative_args_pin_the_draft():
    import json

    
    flag, config = chat_model("minicpm-ocr-1.0").speculative_args(chat_model("minicpm-ocr-1.0").draft_model, chat_model("minicpm-ocr-1.0").draft_revision)
    assert flag == "--speculative-config"
    assert json.loads(config) == {"method": "dspark", "model": "openbmb/MiniCPM-OCR-1.0-DSpark", "num_speculative_tokens": 15,
                                  "enable_adaptive_verification": False, "revision": chat_model("minicpm-ocr-1.0").draft_revision}


def test_job_dependencies_without_kraken():
    from linecaster.execution.jobs import ROOT, dependencies

    vlm = dependencies("abc123", ROOT / "pipelines/transcribe.py")
    deps = vlm.requirements + vlm.constraints
    assert any(d.startswith("linecaster-paddlex @ ") for d in deps)
    assert not any("kraken" in d or "lightning" in d or "git+" in d for d in deps)
    modular = dependencies("abc123", ROOT / "pipelines/transcribe.py")
    assert any(d.startswith("linecaster-paddlex @ ") for d in modular.requirements)
    assert not any("kraken" in d for d in modular.requirements + modular.constraints)   # an environment that adds it


def test_region_recognizer_pad_explicit_wins_over_the_adapter():
    from linecaster.components.recognition.page_recognizer import DEFAULT_PAD, RegionRecognizer

    assert chat_model("minicpm-ocr-1.0").region_pad == 0
    assert RegionRecognizer("minicpm-ocr-1.0").pad == 0                 # the adapter's region_pad is the default
    assert RegionRecognizer("minicpm-ocr-1.0", pad=4).pad == 4          # an explicit pad wins
    assert RegionRecognizer("minicpm-ocr-1.0", pad=0).pad == 0
    backend = Chat("minicpm-ocr-1.0")
    backend.adapter.region_pad = None
    assert RegionRecognizer(backend).pad == DEFAULT_PAD == 8              # neither says


def test_region_recognizer_declares_the_lines_it_replaces():
    from linecaster.components.layout import LayoutDetector
    from linecaster.components.lines import LineDetector
    from linecaster.components.readers import ImageFolderReader
    from linecaster.components.recognition.page_recognizer import RegionRecognizer
    from linecaster.execution.builder import build

    c = RegionRecognizer("minicpm-ocr-1.0").contract()
    assert {str(p) for p in c.replaces} == {"ocr_new:lines", "ocr_new:text"}
    assert {"ocr_new:lines", "ocr_new:text"} <= {str(p) for p in c.adds}
    # after a line step, the earlier lines are replaced: not a part added twice
    plan = build([ImageFolderReader("x"), LayoutDetector("single-region"), LineDetector(InProcess("x:Y")),
                  RegionRecognizer("minicpm-ocr-1.0")])
    assert plan.problems == []


# ------------------------------------------------------------------------------------ FlashInfer's sampler
@pytest.fixture()
def no_toolkit(monkeypatch, tmp_path):
    for var in ("CUDA_HOME", "CUDA_PATH", FLASHINFER_SAMPLER):
        monkeypatch.delenv(var, raising=False)
    empty = tmp_path / "bin"
    empty.mkdir()
    monkeypatch.setenv("PATH", str(empty))
    return empty


def test_vllm_starts_without_flashinfers_sampler_where_there_is_no_cuda_toolkit(no_toolkit, monkeypatch):
    component = VLMServer(chat_model("lightonocr-2-1b"))
    assert component.flashinfer_env() == {FLASHINFER_SAMPLER: "0"}
    cmd = component.launch_command()
    assert cmd[0] == "env" and f"{FLASHINFER_SAMPLER}=0" in cmd and cmd[cmd.index("vllm"):] == component.command()
    nvcc = no_toolkit / "nvcc"                                      # a fake nvcc on PATH: a toolkit
    nvcc.write_text("#!/bin/sh\n")
    nvcc.chmod(0o755)
    assert component.flashinfer_env() == {} and component.launch_command() == component.command()
    nvcc.unlink()
    monkeypatch.setenv("CUDA_HOME", "/opt/cuda")
    assert component.flashinfer_env() == {}
    monkeypatch.delenv("CUDA_HOME")
    monkeypatch.setenv("CUDA_PATH", "/opt/cuda")
    assert component.flashinfer_env() == {}
    monkeypatch.delenv("CUDA_PATH")
    monkeypatch.setenv(FLASHINFER_SAMPLER, "1")                    # set already: left as it is
    assert component.flashinfer_env() == {} and f"{FLASHINFER_SAMPLER}=0" not in component.launch_command()
    monkeypatch.delenv(FLASHINFER_SAMPLER)
    assert VLMServer(chat_model("unlimited-ocr-2")).flashinfer_env() == {}     # SGLang: not vLLM's variable


def test_the_flashinfer_rule_is_logged_once(no_toolkit, monkeypatch):
    from loguru import logger

    from linecaster.components.servers import serve
    from linecaster.serving import process

    started = []

    class FakeLaunched:
        def __init__(self, cmd, what="server", pass_fds=()):
            started.append(cmd)

        def start(self):
            return self

        def wait_ready(self, url, timeout=1800, **kw):
            pass

        def stop(self):
            pass

    monkeypatch.setattr(process, "Launched", FakeLaunched)
    monkeypatch.setattr(serve, "_flashinfer_logged", False)
    seen = []
    sink = logger.add(lambda m: seen.append(m.record["message"]), level="INFO")
    try:
        for _ in range(2):
            component = VLMServer(chat_model("lightonocr-2-1b"))
            component.warm_up()
            serve._stop(component)
    finally:
        logger.remove(sink)
    assert len(started) == 2 and all(f"{FLASHINFER_SAMPLER}=0" in cmd for cmd in started)
    assert sum(FLASHINFER_SAMPLER in m for m in seen) == 1
