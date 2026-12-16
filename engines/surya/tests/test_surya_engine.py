"""linecaster-surya: the server flags the package implies, and the page's transcription from its blocks. The engine's
call needs a vLLM server with the checkpoint (a GPU): it is run by the pipeline (NOTES.md). Run in an environment
with the package (README: the test command)."""
import json
from pathlib import Path

import yaml

from linecaster_surya import SuryaRecognitionEngine, package_flags

PRESET = Path(__file__).resolve().parents[3] / "src/linecaster/catalog/data/presets/recognition/surya-ocr-2.5.yaml"


def test_the_preset_serves_with_the_package_s_flags():
    """The preset's vLLM flags are the ones the installed package's own launcher passes for its gpu_type."""
    preset = yaml.safe_load(PRESET.read_text())
    assert preset["serve"]["flags"] == package_flags(preset["options"]["gpu_type"])
    assert "version" not in preset["serve"] and "image" not in preset["serve"]        # linecaster's vLLM


def _block(html, error=False, label="Text", raw_label=None, bbox=(0.0, 0.0, 1.0, 1.0)):
    return {"label": label, "raw_label": raw_label or label, "reading_order": 0, "html": html, "skipped": False,
            "error": error, "confidence": 0.9, "bbox": list(bbox)}


def test_the_blocks_are_regions_and_their_html_is_read_as_html():
    engine = SuryaRecognitionEngine()
    blocks = [_block("<h1>Title</h1>", label="SectionHeader", raw_label="Section-Header", bbox=(10, 20, 110, 40)),
              _block("", label="Figure"),
              _block("<p>a <i>b</i> &amp; c<br/>d</p>"),
              _block("<table><tr><td>x</td><td>1</td></tr></table>", label="Table"),
              _block('<math display="block">u=0</math>', label="Equation", raw_label="Equation-Block"),
              _block('<p class="img-desc">A bird.</p>', label="Picture", raw_label="Image"),
              _block("<p>z</p>", label="Stamp")]
    full = [{"prompt_type": "full", "raw": "<raw>", "finish_reason": "stop", "tokens": 30, "error": False}]
    t = engine.transcription(blocks, full, [])
    blocks_output, fullpage = t.outputs
    assert blocks_output.content == blocks and blocks_output.format == "json" and blocks_output.kept
    assert json.loads(json.dumps(blocks_output.content)) == blocks
    assert [(r.id, r.label, t.role(r.id)) for r in t.regions] == [
        ("section_header_0", "Section-Header", "heading"), ("figure_1", "Figure", "picture"),
        ("text_2", "Text", "paragraph"), ("table_3", "Table", "table"), ("equation_block_4", "Equation-Block", "formula"),
        ("image_5", "Image", "picture"), ("stamp_6", "Stamp", "other")]
    assert [ln.reading.text for ln in t.lines] == ["Title", "a b & c", "d", "x 1", "$$u=0$$", "z"]
    assert t.regions[0].box == [10.0, 20.0, 100.0, 20.0] and t.regions[0].confidence == 0.9
    assert t.heading_level("section_header_0") == 1
    assert [(f.charspan, f.italic) for f in t.lines[1].reading.formatting] == [([2, 3], True)]
    assert [c.text for c in t.table("table_3").cells] == ["x", "1"] and t.formula("equation_block_4").latex == "u=0"
    # what the model wrote about a picture is a description, not the page's text
    assert [(d.target, d.text, d.format) for d in t.descriptions] == [("image_5", '<p class="img-desc">A bird.</p>', "html")]
    assert t.surya__grounding["unknown"] == ["Stamp"] and t.surya__grounding["coordinates"] == "page"
    assert all(ln.reading.output == 0 for ln in t.lines)
    assert t.annotators[0].measurements == {"completion_tokens": 30, "finish_reason": "stop"}
    assert t.surya__fallback is False and (fullpage.content, fullpage.kept, fullpage.completion_tokens) == (
        "<raw>", False, 30)
    capped = engine.transcription([_block("<p>cut", error=True)], full,
                                  [{"prompt_type": "block", "raw": "", "finish_reason": "length", "tokens": 5,
                                    "error": False}])
    assert capped.outputs[0].finish_reason == "length" and capped.surya__fallback is True
    assert capped.surya__capped_blocks == 1 and capped.surya__requests == 2


def test_the_settings_go_to_the_package_by_environment():
    env = SuryaRecognitionEngine(endpoint="http://127.0.0.1:8001/v1").environment()
    assert env["SURYA_INFERENCE_URL"] == "http://127.0.0.1:8001/v1" and env["VLLM_GPU_TYPE"] == "a100-80"
    assert env["SURYA_FULLPAGE_REGEN"] == "false"


def test_a_block_that_is_one_table_is_a_table_whatever_its_label():
    """The model sets a contents list, a list or a text block as an HTML table: the region keeps its role and has the
    table too, so the scorer reads it as a table; a block with text beside its table stays text."""
    engine = SuryaRecognitionEngine()
    toc = "<hr/><table><tr><td>Preface.....</td><td>7</td></tr><tr><td>Index.....</td><td>99</td></tr></table>"
    blocks = [_block(toc, label="TableOfContents", raw_label="Table-Of-Contents"),
              _block("<table><tr><td>1. North.</td><td>3. East.</td></tr></table>", label="ListGroup"),
              _block("<p><b>KEY</b></p><table><tr><td>A</td><td>B</td></tr></table>", label="ListGroup")]
    full = [{"prompt_type": "full", "raw": "<raw>", "finish_reason": "stop", "tokens": 30, "error": False}]
    t = engine.transcription(blocks, full, [])
    assert [tb.target for tb in t.tables] == [t.regions[0].id, t.regions[1].id]
    assert [c.text for c in t.table(t.regions[0].id).cells] == ["Preface.....", "7", "Index.....", "99"]
    assert t.role(t.regions[0].id) == "toc_entry"
