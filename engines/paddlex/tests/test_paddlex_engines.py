"""linecaster-paddlex: the engines' conformance (``linecaster.testing.check_engine``, on the CPU) and their own
helpers. Run in an environment with the package (README: the test command)."""
import numpy as np
import pytest

from linecaster.engines.api import model_entry, weights_of
from linecaster.testing import check_engine
from linecaster_paddlex import (PaddleFormulaEngine, PaddleLayoutEngine, PaddleLineEngine, PaddleRecognitionEngine,
                                PaddleTableEngine)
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
