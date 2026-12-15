"""The Nemotron 3.5 Parse spec: request, serve flags, plugin setup and parse, after the model card."""
from __future__ import annotations

import base64
import io
import subprocess

from PIL import Image

from linecaster.engines.chat import chat_model
from linecaster.engines.chat.nemotron_parse35 import strip_underscore_emphasis
from linecaster.components.servers.serve import VLMServer

PROMPT = chat_model("nemotron-3.5-parse").prompt

MODEL = "nvidia/Nemotron-3.5-Parse"
REV = "62cb1e4ba153d113ff64aaf2be6e068c377cf53c"


def image(w: int, h: int, fmt: str = "WEBP") -> bytes:
    buf = io.BytesIO()
    Image.new("L", (w, h), 200).save(buf, format=fmt)
    return buf.getvalue()


def test_request_is_prompt_then_full_size_png_with_card_sampling():
    b = chat_model(MODEL).request(image(2400, 3600))
    text_part, image_part = b["messages"][0]["content"]
    assert text_part == {"type": "text", "text": PROMPT}
    assert PROMPT == "</s><s><predict_bbox><predict_classes><output_markdown><predict_text_in_pic>"
    url = image_part["image_url"]["url"]
    assert url.startswith("data:image/png;base64,")
    im = Image.open(io.BytesIO(base64.b64decode(url.split(",", 1)[1])))
    assert im.format == "PNG" and im.mode == "RGB" and im.size == (2400, 3600)
    assert (b["temperature"], b["top_k"], b["repetition_penalty"], b["max_tokens"]) == (0.0, 1, 1.1, 8744)
    assert b["skip_special_tokens"] is False
    assert set(b) == {"model", "messages", "temperature", "top_k", "repetition_penalty", "max_tokens",
                      "skip_special_tokens"}


def test_serve_args_match_the_card_but_for_the_attention_kernel():
    """The card's flags, without its FlashAttention 3 attention config: the kernel is a serving choice, vLLM's
    default runs on Ada GPUs too."""
    args = chat_model("nemotron-3.5-parse").vllm_args(0.8)
    assert args[:2] == ["--revision", REV]
    expect = ["--max-model-len", "16384", "--trust-remote-code", "--dtype", "bfloat16",
              "--distributed-executor-backend", "uni", "--max-num-seqs", "192", "--max-num-batched-tokens",
              "16384", "--no-enable-prefix-caching", "--limit-mm-per-prompt", '{"image": 1}']
    assert args[2:2 + len(expect)] == expect and args[-2:] == ["--gpu-memory-utilization", "0.8"]
    assert "--attention-config" not in args
    # context: worst-case image tokens + output + prompt fit
    assert (2048 // 16) * ((1664 // 16) // 4) + 1 + 8744 + 64 <= 16384


def test_serve_command_installs_the_plugin_before_vllm(tmp_path):
    cmd = VLMServer(chat_model("nemotron-3.5-parse"), port=8123, gpu_memory_utilization=0.8).command()
    assert cmd[:2] == ["bash", "-c"]
    script = cmd[2]
    assert f"revision='{REV}'" in script and "inference.constraints.txt" in script
    assert "grep -v '^nemotron-parse=='" in script
    assert 'uv pip install --system --python "$PY" --constraint /tmp/np-constraints.txt /tmp/np' in script
    from linecaster.catalog.schema import VLLM_VERSION
    assert f"assert vllm.__version__ == '{VLLM_VERSION}'" in script                  # linecaster's vLLM
    assert script.splitlines()[-1].startswith(f"exec vllm serve {MODEL} --host 127.0.0.1 --port 8123 --revision {REV}")
    assert subprocess.run(["bash", "-n", "-c", script]).returncode == 0
    # the interpreter is read from the server command's shebang
    fake = tmp_path / "vllm"
    fake.write_text("#!/usr/bin/python3\n")
    fake.chmod(0o755)
    probe = "\n".join(script.splitlines()[:4]) + '\necho "$PY"'
    out = subprocess.run(["bash", "-c", probe.replace("VLLM=vllm", f"VLLM={fake}")], capture_output=True, text=True)
    assert out.stdout.strip() == "/usr/bin/python3"


def test_parse_keeps_the_block_stream_verbatim_as_its_raw_output():
    raw = "<x_0.1><y_0.1>_Corvus corax_ L.<x_0.9><y_0.2><class_Text>"
    body = {"choices": [{"message": {"content": raw}, "finish_reason": "stop"}], "usage": {}}
    t = chat_model("nemotron-3.5-parse").parse(body)
    assert t.outputs[0].content == raw and t.text == "_Corvus corax_ L."
    assert t.annotators[0].settings["sampling"]["repetition_penalty"] == 1.1


def test_strip_underscore_emphasis():
    assert strip_underscore_emphasis("_Corvus corax_ and column_1 and ___") == "Corvus corax and column_1 and ___"


STREAM = """<x_0.09><y_0.04>592 _THE MONTHLY._<x_0.79><y_0.06><class_Page-header>

<x_0.1><y_0.1>CHAPTER I.<x_0.9><y_0.12><class_Section-header>

<x_0.1><y_0.14>said, was
developed<x_0.9><y_0.2><class_Text>

<x_0.1><y_0.3>\\begin{tabular}{ccc}
1. Permian ..... & \\mbox{} & 615 feet.\\\\
\\hline 2. Upper \\& lower & \\multicolumn{2}{c}{2,000}\\\\
\\end{tabular}<x_0.9><y_0.4><class_Table>

<x_0.2><y_0.5>A
B<x_0.7><y_0.6><class_Picture>

<x_0.0><y_0.6><chart type="line">
axis[y]: Cases
</chart><x_0.5><y_0.7><class_Chart>

<x_0.1><y_0.7><class_Text>

<x_0.1><y_0.72>a sidebar<x_0.5><y_0.74><class_Sidebar>

<x_0.1><y_0.8>cut off"""


def test_the_block_stream_is_read_into_regions_without_tokens_in_the_text():
    from linecaster.engines.chat.nemotron_parse35 import tabular_table

    adapter = chat_model("nemotron-3.5-parse")
    t = adapter.parse({"choices": [{"message": {"content": STREAM}, "finish_reason": "length"}], "usage": {}})
    assert [(r.id, r.label, t.role(r.id)) for r in t.regions] == [
        ("page_header_0", "Page-header", "header"), ("section_header_1", "Section-header", "heading"),
        ("text_2", "Text", "paragraph"), ("table_3", "Table", "table"), ("picture_4", "Picture", "picture"),
        ("chart_5", "Chart", "chart"), ("sidebar_6", "Sidebar", "other")]
    texts = [ln.reading.text for ln in t.lines]
    assert texts[:4] == ["592 _THE MONTHLY._", "CHAPTER I.", "said, was", "developed"]
    assert texts[-4:] == ["A", "B", "a sidebar", "cut off"] and t.lines[-1].region is None
    assert not any("<x_" in x or "<y_" in x or "<class_" in x for x in texts)
    table = t.table("table_3")
    assert [(c.start_row, c.start_col, c.end_col, c.text) for c in table.cells] == [
        (0, 0, 1, "1. Permian ....."), (0, 1, 2, ""), (0, 2, 3, "615 feet."), (1, 0, 1, "2. Upper & lower"),
        (1, 1, 3, "2,000")]
    assert tabular_table("no table") is None
    # a chart's content is what the model read off it: a description, no lines
    assert [(d.target, d.kind) for d in t.descriptions] == [("chart_5", "data")]
    assert not [ln for ln in t.lines if ln.region == "chart_5"]
    assert t.regions[0].nemotron__box == [0.09, 0.04, 0.79, 0.06] and t.regions[0].box == [90.0, 40.0, 700.0, 20.0]
    g = adapter.grounding(t)
    # a corner without a block, and the block cut off at the token cap: taken out of the text and listed
    assert g["malformed"] == ["<x_0.1>", "<y_0.7>", "<class_Text>", "<x_0.1>", "<y_0.8>"]
    assert (g["blocks"], g["unknown"], g["generated"], g["unplaced"], g["truncated"]) == (7, ["Sidebar"], 1, 1, True)
    adapter.place(t, 2000, 3000)
    assert t.regions[0].box == [180.0, 120.0, 1400.0, 60.0] and g["coordinates"] == "page"
