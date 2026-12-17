"""DeepSeek-OCR and -OCR-2 specs: request body, n-gram guard, serve flags, grounding strip, after the model card."""
from __future__ import annotations

import base64
import io

import pytest
from PIL import Image

from linecaster.engines.chat import chat_model
from linecaster.engines.chat.deepseek_ocr import strip_grounding
from linecaster.components.servers.serve import VLMServer

LOGITS_PROCESSOR = "vllm.model_executor.models.deepseek_ocr:NGramPerReqLogitsProcessor"   # the card's

REVISIONS = {"deepseek-ai/DeepSeek-OCR": "9f30c71f441d010e5429c532364a86705536c53a",
             "deepseek-ai/DeepSeek-OCR-2": "aaa02f3811945a91062062994c5c4a3f4c0af2b0"}


def image(w: int, h: int, fmt: str, mode: str = "RGB") -> bytes:
    buf = io.BytesIO()
    Image.new(mode, (w, h), 200 if mode == "L" else (200, 190, 180)).save(buf, format=fmt)
    return buf.getvalue()


def sent(body: dict) -> tuple[str, bytes]:
    head, b64 = body["messages"][0]["content"][0]["image_url"]["url"].split(",", 1)
    return head, base64.b64decode(b64)


@pytest.mark.parametrize("model", sorted(REVISIONS))
def test_request_matches_the_reference(model):
    data = image(2400, 3600, "JPEG")
    b = chat_model(model).request(data)
    assert b["model"] == model
    image_part, text_part = b["messages"][0]["content"]
    assert image_part["type"] == "image_url"
    assert text_part == {"type": "text", "text": "<|grounding|>Convert the document to markdown."}
    assert sent(b) == ("data:image/jpeg;base64", data)                  # RGB JPEG: byte-for-byte, full size
    assert (b["temperature"], b["max_tokens"], b["skip_special_tokens"]) == (0.0, 4096, False)
    assert b["vllm_xargs"] == {"ngram_size": 30, "window_size": 90, "whitelist_token_ids": [128821, 128822]}
    assert set(b) == {"model", "messages", "temperature", "max_tokens", "skip_special_tokens", "vllm_xargs"}
    assert "mm_processor_kwargs" not in b                               # vLLM's default resolution (Gundam)


@pytest.mark.parametrize("fmt, mode", [("WEBP", "RGB"), ("PNG", "L"), ("JPEG", "L")])
def test_other_images_become_full_size_rgb_png(fmt, mode):
    head, raw = sent(chat_model("deepseek-ocr").request(image(3000, 4500, fmt, mode)))
    assert head == "data:image/png;base64"
    with Image.open(io.BytesIO(raw)) as im:
        assert (im.format, im.mode, im.size) == ("PNG", "RGB", (3000, 4500))


@pytest.mark.parametrize("model", sorted(REVISIONS))
def test_serve_args_match_the_card(model):
    spec = chat_model(model)
    args = spec.vllm_args(0.8, ["--max-num-seqs", "8"])
    assert args[:2] == ["--revision", REVISIONS[model]]
    for flag, value in (("--max-model-len", "8192"), ("--limit-mm-per-prompt", '{"image": 1}'),
                        ("--mm-processor-cache-gb", "0"), ("--gpu-memory-utilization", "0.8")):
        assert args[args.index(flag) + 1] == value
    assert "--trust-remote-code" in args and "--no-enable-prefix-caching" in args
    assert args[-2:] == ["--logits_processors", LOGITS_PROCESSOR]       # last, after the deployment's extras
    cmd = VLMServer(spec, port=8000, gpu_memory_utilization=0.8).command()
    assert cmd[:3] == ["vllm", "serve", model] and cmd[-1] == LOGITS_PROCESSOR


def test_v2_is_v1_but_the_checkpoint():
    assert chat_model("deepseek-ocr-2").adapter == chat_model("deepseek-ocr").adapter == "deepseek-ocr"
    assert chat_model("deepseek-ocr-2").settings() == chat_model("deepseek-ocr").settings()


def test_the_markdown_preset_is_v2_but_the_prompt():
    grounded, plain = chat_model("deepseek-ocr-2").settings(), chat_model("deepseek-ocr-2-markdown").settings()
    assert grounded.pop("prompt") == "<|grounding|>Convert the document to markdown."
    assert plain.pop("prompt") == "Convert the document to markdown."
    assert plain == grounded
    assert chat_model("deepseek-ocr-2-markdown").adapter == "deepseek-ocr"


RAW = ("<|ref|>title<|/ref|><|det|>[[120, 80, 880, 130]]<|/det|>\n# THE BIRDS\n\n\n\n"
       "<|ref|>text<|/ref|><|det|>[[100, 150, 900, 600]]<|/det|>\nof Ceylon.\n")


def test_parse_keeps_the_completion_verbatim_as_its_raw_output_and_strip_removes_the_grounding():
    t = chat_model("deepseek-ocr").parse({"choices": [{"message": {"content": RAW}, "finish_reason": "stop"}], "usage": {}})
    assert t.outputs[0].content == RAW and "<|" not in t.text
    assert strip_grounding(RAW) == "# THE BIRDS\n\nof Ceylon."
    with pytest.raises(ValueError, match="grounding markup"):
        strip_grounding("text <|det|>[[1, 2, 3, 4]]")


GROUNDED = """<|ref|>title<|/ref|><|det|>[[184, 139, 856, 269]]<|/det|>
# THE BIRDS
OF CEYLON

<|ref|>text<|/ref|><|det|>[[486, 352, 953, 394], [41, 393, 955, 633]]<|/det|>
A paragraph over two columns.

<|ref|>image<|/ref|><|det|>[[234, 134, 792, 477]]<|/det|>


<|ref|>figure_title<|/ref|><|det|>[[342, 488, 680, 503]]<|/det|>
THE HAWFINCH.

<|ref|>table<|/ref|><|det|>[[144, 456, 852, 691]]<|/det|>
<table><tr><td>Eggs</td><td>4</td></tr></table>

<|ref|>equation<|/ref|><|det|>[[135, 652, 882, 672]]<|/det|>
 \\[ u=0 \\] 

<|ref|>plate<|/ref|><|det|>[[0, 0, 999, 999]]<|/det|>
PLATE IV.

<|ref|>text<|/ref|><|det|>[[1, 2"""


def grounded(raw=GROUNDED, finish="stop"):
    adapter = chat_model("deepseek-ocr-2")
    t = adapter.parse({"choices": [{"message": {"content": raw}, "finish_reason": finish}], "usage": {}})
    return adapter, t


def test_a_grounded_completion_is_read_into_regions_without_markup_in_the_text():
    adapter, t = grounded()
    assert t.outputs[0].content == GROUNDED
    assert [(r.id, r.label, t.role(r.id)) for r in t.regions] == [
        ("title_0", "title", "heading"), ("text_1", "text", "paragraph"), ("image_2", "image", "picture"),
        ("figure_title_3", "figure_title", "caption"), ("table_4", "table", "table"),
        ("equation_5", "equation", "formula"), ("plate_6", "plate", "other")]
    assert [ln.reading.text for ln in t.lines] == [
        "THE BIRDS", "OF CEYLON", "A paragraph over two columns.", "THE HAWFINCH.",
        "<table><tr><td>Eggs</td><td>4</td></tr></table>", " \\[ u=0 \\] ", "PLATE IV."]
    assert "<|" not in t.text and "[[" not in t.text
    assert t.heading_level("title_0") == 1
    assert [c.text for c in t.table("table_4").cells] == ["Eggs", "4"] and t.formula("equation_5").latex == "u=0"
    assert not [ln for ln in t.lines if ln.region == "image_2"]
    # several boxes: one region over all of them, the boxes kept
    assert t.regions[1].box == [41.0, 352.0, 914.0, 281.0]
    assert t.regions[1].deepseek__boxes == [[486.0, 352.0, 953.0, 394.0], [41.0, 393.0, 955.0, 633.0]]
    g = adapter.grounding(t)
    assert (g["blocks"], g["unknown"], g["malformed"], g["coordinates"]) == (
        7, ["plate"], ["<|ref|>text<|/ref|><|det|>[[1, 2"], "0-999")


def test_the_boxes_are_placed_on_the_page_image_once():
    adapter, t = grounded()
    adapter.place(t, 1998, 2997)
    assert t.regions[0].box == [368.0, 417.0, 1344.0, 390.0] and t.lines[0].box == [368.0, 417.0, 1344.0, 195.0]
    assert (t.source.image_width, t.source.image_height) == (1998, 2997)
    adapter.place(t, 1998, 2997)
    assert t.regions[0].box == [368.0, 417.0, 1344.0, 390.0] and adapter.grounding(t)["coordinates"] == "page"


def test_a_completion_without_grounding_is_its_lines_and_says_so():
    adapter, t = grounded("just text\n\nmore")
    assert t.regions == [] and [ln.reading.text for ln in t.lines] == ["just text", "", "more"]
    assert adapter.grounding(t)["missing"] is True
    _, cut = grounded(GROUNDED, finish="length")
    assert cut.regions[-1].deepseek__truncated is True
