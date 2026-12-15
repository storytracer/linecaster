"""linecaster-paddlex: the engines' conformance (``linecaster.testing.check_engine``, on the CPU) and their own
helpers. Run in an environment with the package (README: the test command)."""
import numpy as np
import pytest

from linecaster.engines.api import model_entry, weights_of
from linecaster.testing import check_engine, fake_service
from linecaster_paddlex import (PaddleFormulaEngine, PaddleLayoutEngine, PaddleLineEngine, PaddleOCRVLEngine,
                                PaddleRecognitionEngine, PaddleTableEngine)
from linecaster_paddlex.paddleocr_vl import IGNORED, pipeline_config
from linecaster_paddlex.layout import PaddleLayout, regions_from_boxes
from linecaster_paddlex.recognizer import line_rectangle
from linecaster_paddlex.tables import cells_from_html, parse_structure
from linecaster_paddlex.weights import catalog_weights, check, model_id


@pytest.mark.network
@pytest.mark.parametrize("engine, options", [
    (PaddleLayoutEngine, {"model_name": "PP-DocLayoutV3"}),
    (PaddleLayoutEngine, {"model_name": "PP-DocLayoutV4"}),
    (PaddleLineEngine, {"model_name": "PP-OCRv6_tiny_det"}),
    (PaddleRecognitionEngine, {"model_name": "PP-OCRv6_tiny_rec"}),
    (PaddleTableEngine, {}),
], ids=["layout", "layout-v4", "lines", "recognition", "tables"])
def test_conformance_on_the_cpu(engine, options):
    out = check_engine(engine, options={**options, "device": "cpu"})
    assert out.annotators[-1].revision


@pytest.mark.network
@pytest.mark.slow
def test_formula_conformance_on_the_cpu():
    out = check_engine(PaddleFormulaEngine, options={"model_name": "PP-FormulaNet-L", "device": "cpu"})
    assert isinstance(out.formula(next(r.id for r in out.regions if out.label(r.id) == "formula")).latex, str)


def test_models_resolve_through_the_catalog():
    assert model_id("PP-OCRv6_medium_det") == "pp-ocrv6-medium-det-onnx"
    assert model_entry("pp-ocrv6-medium-det-onnx") is not None and model_entry("pp-ocrv5-server-det-onnx") is None
    assert catalog_weights("PP-OCRv5_server_det") is None          # not pinned: PaddleX downloads it itself
    assert catalog_weights("PP-OCRv6_tiny_det") == weights_of("pp-ocrv6-tiny-det-onnx")
    with pytest.raises(ValueError, match="does not name the pinned weights"):
        check("PP-OCRv6_tiny_det", weights_of("pp-ocrv6-medium-det-onnx"))


def test_a_line_rectangle_starts_top_left():
    rect = line_rectangle([[110, 40], [10, 40], [10, 10], [110, 10]])
    assert np.allclose(rect[0], [10, 10]) and np.allclose(rect[2], [110, 40])


def test_table_structure_tokens_and_html():
    assert parse_structure(["<tr>", "<td></td>", "<td", ' colspan="2"', ">", "</td>", "</tr>"]) == [
        (0, 0, 1, 1), (0, 1, 1, 2)]
    cells = cells_from_html("<table><tr><td>a</td><td>b</td></tr><tr><td colspan='2'>c</td></tr></table>")
    assert [(c.text, c.row, c.col) for c in cells] == [("a", 0, 0), ("b", 0, 1), ("c", 1, 0)]


class _Boxes:
    """A predictor that returns fixed layout boxes without ``order`` (as PP-DocLayout_plus-L does)."""

    def __init__(self, boxes):
        self.boxes = boxes

    def predict(self, image, **kwargs):
        yield {"boxes": self.boxes}


@pytest.mark.parametrize("reading_order, direction, expected", [
    ("xy-cut", None, ["text_0", "text_1", "text_2", "text_3"]),        # the aligned gaps cut across both columns
    ("xy-cut++", None, ["text_0", "text_2", "text_1", "text_3"]),
    ("xy-cut", "horizontal-rl", ["text_1", "text_0", "text_3", "text_2"]),
    ("xy-cut++", "horizontal-rl", ["text_1", "text_3", "text_0", "text_2"]),   # the right column first
])
def test_regions_without_learned_order_follow_reading_order(reading_order, direction, expected):
    boxes = [{"coordinate": c, "label": "text", "score": 0.9} for c in
             ([100, 100, 480, 500], [520, 100, 900, 500], [100, 520, 480, 1300], [520, 520, 900, 1300])]
    layout = PaddleLayout.__new__(PaddleLayout)
    layout.predictor, layout.threshold, layout.nms, layout.merge_mode = _Boxes(boxes), 0.5, True, "large"
    layout.header_zone, layout.max_containment, layout.reading_order = 0.15, 0.8, reading_order
    layout.direction = None
    regions = layout.analyze(np.zeros((1400, 1000, 3), dtype=np.uint8), direction)
    assert [r.id for r in sorted(regions, key=lambda r: r.order)] == expected


def test_a_quadrilateral_is_the_region_s_polygon_and_the_list_is_the_order():
    """PP-DocLayoutV4: one quadrilateral per box, an ``order`` on every box (``None`` for some), the list in order."""
    boxes = [{"label": "number", "score": 0.9, "coordinate": [10, 10, 60, 40], "order": 1,
              "quad": np.array([[10.4, 10.2], [60.1, 11.0], [59.8, 40.3], [10.0, 39.6]])},
             {"label": "header", "score": 0.9, "coordinate": [100, 10, 300, 40], "order": None,
              "quad": np.array([[100.0, 10.0], [300.0, 10.0], [300.0, 40.0], [100.0, 40.0]])},
             {"label": "text", "score": 0.9, "coordinate": [10, 100, 300, 500], "order": 2}]
    regions, learned = regions_from_boxes(boxes, page_height=1000)
    assert learned and [r.order for r in regions] == [0, 1, 2]
    assert [r.label for r in regions] == ["page_header", "page_header", "text"]
    assert regions[0].polygon.tolist() == [[10.4, 10.2], [60.1, 11.0], [59.8, 40.3], [10.0, 39.6]]
    assert len(regions[2].polygon) == 4                                  # no quadrilateral: the rectangle


def _chat(body):
    """An OpenAI-compatible answer to a region's request: its prompt, cut off for a table."""
    prompt = next(c["text"] for c in body["messages"][0]["content"] if c["type"] == "text")
    return {"id": "x", "object": "chat.completion", "created": 0, "model": body["model"],
            "choices": [{"index": 0, "message": {"role": "assistant", "content": f"read {prompt}"},
                         "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 5, "completion_tokens": 7, "total_tokens": 12}}


_MODELS = {"object": "list", "data": [{"id": "PaddlePaddle/PaddleOCR-VL-1.8", "object": "model", "created": 0,
                                       "owned_by": "test"}]}


@pytest.mark.network
def test_paddleocr_vl_conformance_with_the_layout_on_the_cpu():
    """PaddleX's pipeline with PP-DocLayoutV4 on the CPU and a fake vLLM server for the VLM."""
    with fake_service({"GET /v1/models": lambda b: _MODELS, "POST /v1/chat/completions": _chat}) as svc:
        out = check_engine(PaddleOCRVLEngine, options={"endpoint": f"{svc.url}/v1", "device": "cpu"})
        a = out.annotators[-1]
        assert a.settings["layout"] == "PP-DocLayoutV4" and a.settings["layout_revision"]
        assert out.outputs[0].content == out.text and isinstance(out.paddleocr_vl__blocks, list)
        sent = [body for method, path, body in svc.requests if path == "/v1/chat/completions"]
        assert out.paddleocr_vl__requests * 2 == len(sent)                    # check_engine calls twice
        if sent:                                                              # the sample page's regions
            assert a.measurements["finish_reason"] == "stop" == out.outputs[0].finish_reason
            assert {b["model"] for b in sent} == {"PaddlePaddle/PaddleOCR-VL-1.8"}
            assert all(b["temperature"] == 0 for b in sent)


def test_paddleocr_vl_configuration_and_transcription():
    config = pipeline_config("PaddleOCR-VL-1.8", "/models/layout", "http://127.0.0.1:8000/v1", "org/vlm",
                             keep_labels=("footnote", "aside_text"), max_concurrency=8)
    assert config["markdown_ignore_labels"] == ["number", "header", "header_image", "footer", "footer_image"]
    layout, vlm = config["SubModules"]["LayoutDetection"], config["SubModules"]["VLRecognition"]
    assert (layout["model_name"], layout["model_dir"], layout["threshold"]) == ("PP-DocLayoutV4", "/models/layout", 0.3)
    assert vlm["genai_config"] == {"backend": "vllm-server", "server_url": "http://127.0.0.1:8000/v1",
                                   "client_kwargs": {"model_name": "org/vlm"}, "max_concurrency": 8}
    assert not (config["use_layout_deform"] or config["use_chart_recognition"] or config["use_seal_recognition"])
    assert pipeline_config("PaddleOCR-VL-1.8", None, "u", "m")["markdown_ignore_labels"] == list(IGNORED)
    with pytest.raises(ValueError, match="keep_labels"):
        PaddleOCRVLEngine(keep_labels=("table",))
    with pytest.raises(ValueError, match="not one of"):
        PaddleOCRVLEngine(pipeline="PaddleOCR-VL-9")
    with pytest.raises(ValueError, match="does not name the pinned weights"):
        PaddleOCRVLEngine(submodel_weights={"PP-DocLayoutV4": weights_of("pp-doclayoutv3-onnx")})

    engine = PaddleOCRVLEngine(weights=weights_of("paddleocr-vl-1.8"))
    assert engine.served_name == "PaddlePaddle/PaddleOCR-VL-1.8" and engine.revision
    calls = [{"finish_reason": "stop", "tokens": 30}, {"finish_reason": "length", "tokens": 4096}]
    t = engine.transcription("# Title\n\ntext", [{"block_label": "doc_title"}], calls)
    assert t.text == "# Title\n\ntext" == t.outputs[0].content
    assert (t.paddleocr_vl__requests, t.paddleocr_vl__capped_regions) == (2, 1)
    assert t.outputs[0].finish_reason == "length" and t.annotators[0].measurements["completion_tokens"] == 4126
    # what PaddleX adds for display is not the page's text: a centred block is its content, a picture's placeholder
    # a picture region with the box its crop is named after
    shown = engine.transcription('<div style="text-align: center;">FIG. 4.</div>\n\n<div style="text-align: center;">'
                                 '<img src="imgs/img_in_image_box_563_1655_990_1959.jpg" alt="Image" width="19%" />'
                                 '</div>\n\ntext', [])
    assert shown.text == "FIG. 4.\n\ntext" and "<div" in shown.outputs[0].content
    assert [(r.id, shown.role(r.id), r.box) for r in shown.regions] == [("picture_0", "picture", [563.0, 1655.0, 427.0, 304.0])]
    untraced = engine.transcription("text", [])                       # a client the engine could not wrap
    assert untraced.outputs[0].finish_reason is None and untraced.annotators[0].measurements == {}
