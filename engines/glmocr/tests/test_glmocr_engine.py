"""linecaster-glmocr: the SDK's configuration and the page's transcription from the SDK's result. The engine's call
needs a vLLM server with the checkpoint and the layout model (a GPU): NOTES.md has the check against the SDK. Run in
an environment with the package (``uv run tests/test_glmocr_engine_catalog.py engines/glmocr/tests``)."""
import pytest

from linecaster_glmocr import GlmOcrEngine

REGIONS = [
    {"index": 0, "label": "text", "native_label": "doc_title", "bbox_2d": [100, 50, 900, 80], "content": "# THE BIRDS"},
    {"index": 1, "label": "text", "native_label": "text", "bbox_2d": [100, 100, 900, 300],
     "content": "A paragraph\nin two lines."},
    {"index": 2, "label": "table", "native_label": "table", "bbox_2d": [100, 320, 900, 500],
     "content": "<table><tr><td>Eggs</td><td>4</td></tr></table>"},
    {"index": 3, "label": "formula", "native_label": "display_formula", "bbox_2d": [100, 520, 900, 560],
     "content": "$$\nu = 0\n$$"},
    {"index": 4, "label": "image", "native_label": "image", "bbox_2d": [100, 600, 900, 900], "content": None},
    {"index": 5, "label": "text", "native_label": "seal_stamp", "bbox_2d": [0, 950, 100, 1000], "content": "x"},
]
MARKDOWN = "# THE BIRDS\n\nA paragraph\nin two lines.\n\n<table>...</table>\n\n$$\nu = 0\n$$\n\n![Image 0-0](imgs/a.jpg)"


def test_the_sdk_runs_self_hosted_on_the_endpoint_with_the_pinned_layout_model():
    config = GlmOcrEngine(endpoint="http://127.0.0.1:8123/v1").config("/models/layout")
    assert config == {"mode": "selfhosted", "ocr_api_host": "127.0.0.1", "ocr_api_port": 8123,
                      "model": "zai-org/GLM-OCR", "layout_device": None,
                      "_dotted": {"pipeline.layout.model_dir": "/models/layout",
                                  "pipeline.ocr_api.api_path": "/v1/chat/completions"}}
    assert GlmOcrEngine(device="cuda:1").config("x")["layout_device"] == "cuda:1"


def test_the_sdk_s_regions_become_regions_with_their_lines_on_the_page_image():
    t = GlmOcrEngine().transcription(MARKDOWN, REGIONS, width=2000, height=3000)
    assert t.outputs[0].content == MARKDOWN and t.outputs[0].format == "markdown"
    assert [(r.label, t.role(r.id)) for r in t.regions] == [
        ("doc_title", "title"), ("text", "paragraph"), ("table", "table"), ("display_formula", "formula"),
        ("image", "picture"), ("seal_stamp", "other")]
    assert [ln.reading.text for ln in t.lines] == [
        "THE BIRDS", "A paragraph", "in two lines.", "<table><tr><td>Eggs</td><td>4</td></tr></table>", "$$", "u = 0",
        "$$", "x"]
    assert t.heading_level(t.regions[0].id) == 1
    assert [c.text for c in t.table(t.regions[2].id).cells] == ["Eggs", "4"]
    assert t.formula(t.regions[3].id).latex == "u = 0"
    assert not [ln for ln in t.lines if ln.region == t.regions[4].id]
    assert t.regions[1].box == [200.0, 300.0, 1600.0, 600.0]                # 0-1000 put on 2000 x 3000
    assert (t.source.image_width, t.source.image_height) == (2000, 3000)
    assert t.glmocr__regions == REGIONS and t.glmocr__grounding["unknown"] == ["seal_stamp"]
    a = t.annotators[0]
    assert (a.engine, a.name, a.settings["layout_model"]) == ("glmocr.recognition.v1", "zai-org/GLM-OCR",
                                                             "pp-doclayoutv3-safetensors")


def test_only_the_pipeline_s_layout_model_is_taken():
    with pytest.raises(ValueError, match="submodels"):
        GlmOcrEngine(submodel_weights={"layout": {"model": "pp-doclayoutv3-safetensors", "revision": "x"}})
    with pytest.raises(ValueError, match="layout model's pin"):
        GlmOcrEngine(submodel_weights={"PP-DocLayoutV3": {"model": "pp-doclayoutv3-onnx", "revision": "x"}})


def test_read_labels_move_abandoned_region_types_to_the_text_task():
    config = GlmOcrEngine(read_labels=["footnote", "aside_text", "reference"]).config("/models/layout")
    dotted = config["_dotted"]
    assert dotted["pipeline.layout.label_task_mapping.abandon"] == ["header", "footer", "number", "footer_image",
                                                                    "header_image"]
    assert dotted["pipeline.layout.label_task_mapping.text"][-3:] == ["footnote", "aside_text", "reference"]
    assert "pipeline.layout.label_task_mapping.abandon" not in GlmOcrEngine().config("x")["_dotted"]
    with pytest.raises(ValueError, match="read_labels"):
        GlmOcrEngine(read_labels=["image"])


def test_the_sdk_takes_the_moved_region_types():
    glmocr = pytest.importorskip("glmocr")
    from glmocr.config import load_config

    config = GlmOcrEngine(read_labels=["footnote", "aside_text", "reference"]).config("/models/layout")
    loaded = load_config(**{k: v for k, v in config.items() if k in ("_dotted",)})
    mapping = loaded.pipeline.layout.label_task_mapping
    assert "footnote" in mapping["text"] and "footnote" not in mapping["abandon"]
    assert "header" in mapping["abandon"] and "image" in mapping["skip"]
    assert glmocr


def test_a_footnote_region_is_a_footnote_with_its_lines():
    regions = [{"index": 0, "label": "text", "native_label": "text", "bbox_2d": [80, 60, 930, 800],
                "content": "The tendril replaces the leaf*; it then loses its branches."},
               {"index": 1, "label": "text", "native_label": "footnote", "bbox_2d": [80, 900, 930, 960],
                "content": "* As the stipules grow larger, by compensation."},
               {"index": 2, "label": "text", "native_label": "aside_text", "bbox_2d": [940, 100, 990, 200],
                "content": "Tendrils."}]
    t = GlmOcrEngine(read_labels=["footnote", "aside_text"]).transcription("", regions)
    assert [t.role(r.id) for r in t.regions] == ["paragraph", "footnote", "marginalia"]
    assert [ln.reading.text for ln in t.lines][1:] == ["* As the stipules grow larger, by compensation.", "Tendrils."]
    assert t.annotators[0].settings["read_labels"] == ["footnote", "aside_text"]
