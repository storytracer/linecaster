"""Qianfan-OCR spec: request body (bytes as received), serve flags, after the model card."""
from __future__ import annotations

import base64
import io

import pytest
from PIL import Image

from linecaster.engines.chat import chat_model
from linecaster.engines.chat.qianfan_ocr import sniff_mime
from linecaster.components.servers.serve import VLMServer

MODEL = "baidu/Qianfan-OCR"


def image(w: int, h: int, fmt: str, mode: str = "RGB") -> bytes:
    buf = io.BytesIO()
    Image.new(mode, (w, h), 200 if mode in ("L", "1") else (200, 190, 180)).save(buf, format=fmt)
    return buf.getvalue()


@pytest.mark.parametrize("fmt, mode, mime", [("WEBP", "RGB", "image/webp"), ("JPEG", "L", "image/jpeg"),
                                             ("PNG", "1", "image/png"), ("TIFF", "RGB", "image/tiff")])
def test_request_sends_the_bytes_as_received(fmt, mode, mime):
    data = image(3000, 4500, fmt, mode)
    b = chat_model(MODEL).request(data)
    image_part, text_part = b["messages"][0]["content"]
    head, b64 = image_part["image_url"]["url"].split(",", 1)
    assert head == f"data:{mime};base64" and base64.b64decode(b64) == data       # no resize, no conversion
    assert text_part == {"type": "text", "text": "Parse this document to Markdown."}
    assert b["model"] == MODEL
    assert (b["temperature"], b["top_p"], b["max_tokens"]) == (0.0, 1.0, 8192)
    assert b["chat_template_kwargs"] == {"enable_thinking": False}
    assert set(b) == {"model", "messages", "temperature", "top_p", "max_tokens", "chat_template_kwargs",
                      "vllm_xargs"}                                       # the no-repeat guard: linecaster's addition


def test_unknown_image_bytes_raise():
    with pytest.raises(ValueError, match="magic bytes"):
        sniff_mime(b"GIF89a....")


def test_serve_args_match_the_card():
    spec = chat_model("qianfan-ocr")
    assert VLMServer(spec, port=8000).command()[:3] == ["vllm", "serve", MODEL]
    args = spec.vllm_args(0.85)
    assert args[:2] == ["--revision", "623bf5d20d446abdb36606aa4547cd0c18886fe5"]
    for flag, value in (("--max-model-len", "16384"), ("--limit-mm-per-prompt", '{"image": 1}'),
                        ("--mm-processor-cache-gb", "0"), ("--gpu-memory-utilization", "0.85")):
        assert args[args.index(flag) + 1] == value
    assert "--no-enable-prefix-caching" in args
    assert "--trust-remote-code" not in args and "--hf-overrides" not in args


def test_parse_keeps_raw_verbatim():
    raw = "\n# THE BIRDS\n\nof Ceylon.\n"
    t = chat_model("qianfan-ocr").parse({"choices": [{"message": {"content": raw}, "finish_reason": "length"}],
                            "usage": {"prompt_tokens": 3400, "completion_tokens": 8192}})
    assert t.outputs[0].content == raw and t.text == raw and t.outputs[0].finish_reason == "length"
    assert t.annotators[0].revision == chat_model("qianfan-ocr").revision and t.annotators[0].measurements["completion_tokens"] == 8192


def test_picture_and_chart_placeholders_become_regions():
    from linecaster.engines.chat import chat_model

    raw = ("![image](<box>[[<COORD_010>, <COORD_036>, <COORD_901>, <COORD_919>]]</box>)\n\nFIG. 4.\n\n"
           "a line ![chart](<box>[[<COORD_137>, <COORD_058>, <COORD_883>, <COORD_929>]]</box>)")
    adapter = chat_model("qianfan-ocr")
    t = adapter.parse({"choices": [{"message": {"content": raw}, "finish_reason": "stop"}], "usage": {}})
    assert t.outputs[0].content == raw and t.text == "FIG. 4.\n\na line "
    assert [(r.label, t.role(r.id), r.box) for r in t.regions] == [
        ("image", "picture", [10.0, 36.0, 891.0, 883.0]), ("chart", "chart", [137.0, 58.0, 746.0, 871.0])]
    assert adapter.place(t, 2000, 1000).regions[0].box == [20.0, 36.0, 1782.0, 883.0]
    plain = adapter.parse({"choices": [{"message": {"content": "a\n\nb"}, "finish_reason": "stop"}], "usage": {}})
    assert plain.text == "a\n\nb" and plain.regions == [] and plain.source.image_width is None


def test_the_no_repeat_guard_goes_with_every_request():
    """linecaster's addition (the card gives none): vLLM's no-repeat n-gram guard, registered last on the command
    line, with its parameters in every request."""
    import io

    from PIL import Image

    from linecaster.engines.chat import chat_model

    buf = io.BytesIO()
    Image.new("RGB", (32, 32)).save(buf, format="PNG")
    a = chat_model("qianfan-ocr")
    assert a.request(buf.getvalue())["vllm_xargs"] == {"ngram_size": 35, "window_size": 128}
    assert a.vllm_args()[-2:] == ["--logits_processors",
                                  "vllm.model_executor.models.deepseek_ocr:NGramPerReqLogitsProcessor"]

