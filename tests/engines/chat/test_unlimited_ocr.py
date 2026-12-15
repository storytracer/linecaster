"""The Unlimited-OCR (vLLM) and Unlimited-OCR-2 (SGLang) specs, after the model cards, and
VLMServer's SGLang path (command, environment, server packages, pin check)."""
from __future__ import annotations

import base64
import io

import pytest
from PIL import Image

from linecaster.engines.chat import chat_model
from linecaster.components.servers.serve import VLMServer
from linecaster.errors import ServerError



def image(w: int, h: int, fmt: str, mode: str = "RGB") -> bytes:
    buf = io.BytesIO()
    Image.new(mode, (w, h), 200 if mode == "L" else (200, 190, 180)).save(buf, format=fmt)
    return buf.getvalue()


def completion(content, finish="stop"):
    return {"choices": [{"message": {"role": "assistant", "content": content}, "finish_reason": finish}],
            "usage": {"prompt_tokens": 3000, "completion_tokens": 120}}


def sent(body: dict) -> tuple[str, bytes]:
    head, b64 = body["messages"][0]["content"][0]["image_url"]["url"].split(",", 1)
    return head, base64.b64decode(b64)


# ------------------------------------------------------------- Unlimited-OCR
def test_v1_request_matches_the_reference():
    data = image(2400, 3600, "JPEG")
    body = chat_model("baidu/Unlimited-OCR").request(data)
    assert body["model"] == "baidu/Unlimited-OCR"
    assert body["messages"][0]["content"][1] == {"type": "text", "text": "document parsing."}
    assert (body["temperature"], body["max_tokens"], body["skip_special_tokens"]) == (0.0, 8192, False)
    assert body["vllm_xargs"] == {"ngram_size": 35, "window_size": 128}
    assert sent(body) == ("data:image/jpeg;base64", data)            # RGB JPEG: byte-for-byte


def test_v1_grey_page_becomes_full_size_rgb_png():
    head, raw = sent(chat_model("unlimited-ocr").request(image(3000, 4500, "PNG", "L")))
    with Image.open(io.BytesIO(raw)) as im:
        assert (head, im.mode, im.size) == ("data:image/png;base64", "RGB", (3000, 4500))


def test_v1_serve_args_keep_the_logits_processor_last():
    cmd = VLMServer(chat_model("unlimited-ocr"), port=8000, gpu_memory_utilization=0.8).command()
    assert cmd[:3] == ["vllm", "serve", "baidu/Unlimited-OCR"]
    args = cmd[7:]
    assert args[:2] == ["--revision", "07dea832e22aefee32ad281d4b80551282e1c168"]
    assert args[-2:] == ["--logits_processors", "vllm.model_executor.models.unlimited_ocr:NGramPerReqLogitsProcessor"]
    for flag in (["--max-model-len", "32768"], ["--mm-processor-cache-gb", "0"],
                 ["--limit-mm-per-prompt", '{"image": 1}'], ["--gpu-memory-utilization", "0.8"]):
        i = args.index(flag[0])
        assert args[i:i + 2] == flag
    assert {"--trust-remote-code", "--no-enable-prefix-caching"} <= set(args)


def test_v1_parse_is_verbatim_and_null_content_is_an_error():
    raw = "<｜begin▁of▁sentence｜><|det|>text [12, 30, 980, 64]<|/det|>PROCEEDINGS\n<|det|>image [0, 70, 990, 900]<|/det|>"
    t = chat_model("unlimited-ocr").parse(completion(raw, "length"))
    assert t.text == raw and t.outputs[0].content == raw and t.outputs[0].finish_reason == "length"
    assert t.annotators[0].revision == chat_model("unlimited-ocr").revision
    with pytest.raises(ServerError, match="no content"):
        chat_model("unlimited-ocr").parse(completion(None))
    assert chat_model("unlimited-ocr").parse(completion("")).text == ""


# ----------------------------------------------------------- Unlimited-OCR-2
def test_serve_block_vllm_spec_needs_no_preparation(monkeypatch):
    monkeypatch.setattr("subprocess.run", lambda *a, **k: pytest.fail("nothing to install"))
    assert VLMServer(chat_model("unlimited-ocr")).prepare() is None


def test_unlimited_ocr2_s_layout_blocks_are_read_by_the_html_importer():
    """Unlimited-OCR-2's blocks become regions with roles and their text (the running head and its page number as
    furniture, a footer page number by its box, a title as a heading, an empty image as nothing); the completion stays
    the raw output; a completion without blocks is read line by line."""
    from linecaster.engines.chat import chat_model
    from linecaster.evaluation.render import text

    a = chat_model("unlimited-ocr-2")
    raw = ("<PAGE><BLOCK>header[390, 36, 616, 51]<FORK>SPIRAL TWINERS.\n"
           "<BLOCK>page_number[906, 34, 943, 51]<FORK>11\n"
           "<BLOCK>title[112, 138, 865, 172]<FORK>MOVEMENTS & HABITS\n"
           "<BLOCK>title<LEVEL2>[112, 180, 865, 200]<FORK>CHAPTER I.\n"
           "<BLOCK>text[48, 66, 947, 574]<FORK>When a revolving shoot\nstrikes a stick.\n"
           "<BLOCK>image[100, 600, 900, 800]<FORK>\n"
           "<BLOCK>footnote[48, 900, 947, 930]<FORK>1 A note.\n"
           "<BLOCK>page_number[480, 960, 520, 975]<FORK>12\n")
    t = a.parse({"choices": [{"message": {"content": raw}, "finish_reason": "stop"}], "usage": {}})
    assert t.outputs[0].content == raw
    full, body = text(t, "full"), text(t, "body")
    assert "<BLOCK>" not in full and "<FORK>" not in full and "&amp;" not in full
    assert full.startswith("SPIRAL TWINERS.\n11\nMOVEMENTS & HABITS\nCHAPTER I.\nWhen a revolving shoot\nstrikes a stick.")
    assert sorted(t.heading_level(r.id) for r in t.regions if t.role(r.id) == "heading") == [1, 2]
    assert "SPIRAL TWINERS." not in body and "11" not in body.split("\n") and "12" not in body.split("\n")
    assert "When a revolving shoot" in body
    assert {t.role(r.id) for r in t.regions} >= {"header", "footer", "paragraph", "heading"}
    cut = a.parse({"choices": [{"message": {"content": "plain\nlines"}, "finish_reason": "length"}], "usage": {}})
    assert cut.text == "plain\nlines"


def test_unlimited_ocr2_on_vllm_sends_the_page_marker_and_the_page_guard():
    """Unlimited-OCR-2's preset, on vLLM: the prompt with its page marker and image token written out (vLLM refuses
    a request without them), vLLM's page-count guard with its parameters, the preset's vLLM release, and the reading
    of the answer."""
    from linecaster.engines.chat import chat_model, preset_ref

    a = chat_model("unlimited-ocr-2")
    assert (a.server, a.vllm_version, a.model) == ("vllm", "0.35.0", "baidu/Unlimited-OCR-2")
    assert preset_ref("baidu/Unlimited-OCR-2") == "unlimited-ocr-2" and a.served_name == "baidu/Unlimited-OCR-2"
    b = a.request(image(64, 64, "JPEG"))
    image_part, text_part = b["messages"][0]["content"]
    assert image_part["type"] == "image_url" and text_part == {"type": "text", "text": "<PAGE><image>Multi page parsing."}
    assert (b["temperature"], b["max_tokens"], b["skip_special_tokens"]) == (0.0, 8000, False)
    assert b["vllm_xargs"] == {"page_token_id": 128827, "eos_token_id": 1, "max_page_tokens": 20000,
                               "ngram_size": 35, "window_size": 128}             # the card's parameters
    assert "images_config" not in b and "custom_logit_processor" not in b
    args = a.vllm_args()
    assert args[-3:] == ["--logits_processors",
                         "vllm.model_executor.models.unlimited_ocr2:PageCountGuardLogitsProcessor",
                         "linecaster_vllm_no_repeat_ngram:NoRepeatNGramLogitsProcessor"]
    assert args[args.index("--mm-processor-kwargs") + 1] == '{"crop_mode": true}' and "--no-enable-prefix-caching" in args
    raw = "<PAGE><BLOCK>title<LEVEL1>[1, 2, 3, 4]<FORK>A TITLE\n<BLOCK>text[1, 5, 3, 9]<FORK>Some text.\n"
    t = a.parse({"choices": [{"message": {"content": raw}, "finish_reason": "stop"}], "usage": {}})
    assert t.text == "A TITLE\nSome text." and t.outputs[0].content == raw


def test_the_no_repeat_guard_bans_what_would_complete_an_n_gram_in_the_window():
    """The rule of the guard the vLLM preset brings to its server: a token is banned when it would complete an
    n-gram that already stands in the last window of the output."""
    from linecaster.engines.chat.vllm_no_repeat_ngram import banned

    assert banned([1, 2, 3, 1, 2], 3, 100) == {3}
    assert banned([1, 2, 3, 1, 2], 3, 4) == set()                 # the earlier 1 2 3 begins before the window
    assert banned([1, 2, 3, 1, 2], 3, 5) == {3}
    assert banned([7] * 34, 35, 128) == set() and banned([7] * 35, 35, 128) == {7}     # a run ends at 35 tokens
    assert banned([1, 2, 1, 3, 1], 2, 100) == {2, 3} and banned([5, 5], 1, 100) == {5}
    assert banned([1, 2], 3, 100) == set()


def test_the_guard_reaches_the_server_through_the_setup_script(tmp_path):
    """The preset's setup script writes the guard where the server's Python finds it, under the name the preset's
    flag gives; the server command runs it before ``vllm serve``."""
    import subprocess
    import sys

    from linecaster.components.servers.serve import VLMServer
    from linecaster.engines.chat import chat_model

    a = chat_model("unlimited-ocr-2")
    probe = ("import linecaster_vllm_no_repeat_ngram as m; "
             "print(m.NoRepeatNGramLogitsProcessor.__name__, m.banned([1, 2, 1], 2, 9))")
    done = subprocess.run(["bash", "-c", f"set -euo pipefail\n{a.serve_setup()}\nexec {sys.executable} -c '{probe}'"],
                          capture_output=True, text=True, check=True, env={"PATH": "/usr/bin:/bin", "TMPDIR": str(tmp_path)})
    assert done.stdout.strip() == "NoRepeatNGramLogitsProcessor {2}"
    command = VLMServer(a).command()
    assert command[:2] == ["bash", "-c"] and "LINECASTER_GUARD_EOF" in command[2] and "exec vllm serve" in command[2]
    assert a.settings()["logits_processors"][-1] == "linecaster_vllm_no_repeat_ngram:NoRepeatNGramLogitsProcessor"
