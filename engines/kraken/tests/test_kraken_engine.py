"""linecaster-kraken: the engine's conformance (``linecaster.testing.check_engine``, on the CPU and on CUDA) and
its own helpers. Run in an environment with the package (README: the test command)."""
from types import SimpleNamespace

import pytest

from linecaster.data import Line
from linecaster.engines.api import weights_of
from linecaster.testing import check_engine, sample_layout
from linecaster_kraken import KrakenRecognitionEngine
from linecaster_kraken.models import MODEL_IDS, SIZES
from linecaster_kraken.recognizer import max_bbox, mean_confidence, record_words
from linecaster_kraken.segmentation import line_record, lines_to_segmentation


@pytest.mark.network
def test_conformance_on_the_cpu():
    out = check_engine(KrakenRecognitionEngine, options={"weights": weights_of("kraken-ppocrv6-tiny"),
                                                         "model": "tiny", "device": "cpu"})
    assert all(ln.reading.text for ln in out.lines) and all(ln.reading.words for ln in out.lines)
    assert out.annotators[-1].revision == weights_of("kraken-ppocrv6-tiny")["revision"]


@pytest.mark.gpu
@pytest.mark.network
def test_conformance_on_cuda():
    out = check_engine(KrakenRecognitionEngine, options={"weights": weights_of("kraken-ppocrv6-medium")})
    assert "cuda" in out.annotators[-1].backend and out.annotators[-1].settings["precision"] == "32-true"


def test_sizes_name_their_catalog_models():
    assert {s: weights_of(MODEL_IDS[s])["model"] for s in SIZES} == {s: f"kraken-ppocrv6-{s}" for s in SIZES}
    with pytest.raises(ValueError, match="does not name the pinned weights"):
        KrakenRecognitionEngine(model="small", weights=weights_of("kraken-ppocrv6-tiny"))


def test_words_follow_kraken_s_serializer():
    rec = SimpleNamespace(prediction="ab  c", cuts=[[[0, 0], [2, 0], [2, 4], [0, 4]], [[2, 0], [4, 0], [4, 4], [2, 4]],
                                                     [[4, 0], [5, 0], [5, 4], [4, 4]], [[5, 0], [6, 0], [6, 4], [5, 4]],
                                                     [[6, 0], [9, 0], [9, 5], [6, 5]]],
                          confidences=[0.5, 1.0, 0.9, 0.9, 0.7])
    words = record_words(rec)
    assert [(w.id, w.text, w.box, w.confidence) for w in words] == [(None, "ab", [0.0, 0.0, 4.0, 4.0], 0.75),
                                                                    (None, "c", [6.0, 0.0, 3.0, 5.0], 0.7)]
    b = max_bbox(rec.cuts[:1])
    assert (b.x0, b.y0, b.x1, b.y1) == (0, 0, 2, 4)
    assert mean_confidence(rec) == pytest.approx(0.8) and mean_confidence(SimpleNamespace()) == 0.0


def test_lines_become_kraken_records():
    t = sample_layout()
    seg = lines_to_segmentation(800, 400, t.lines)
    assert seg.type == "baselines" and [r.id for r in seg.lines] == [ln.id for ln in t.lines]
    boxed = line_record(Line(annotator=0, id="b", box=[10, 10, 2000, 20]), 800, 400)
    assert boxed.type == "bbox" and boxed.bbox == (10, 10, 799, 30)          # clipped to the page


def test_a_precision_kraken_would_not_apply_is_refused():
    """kraken runs its forward pass in 32-bit floats whatever precision is asked for: the option takes only that."""
    import pydantic

    from linecaster_kraken import KrakenRecognitionEngine

    assert KrakenRecognitionEngine().precision_setting == "32-true"
    with pytest.raises(pydantic.ValidationError):
        KrakenRecognitionEngine(precision="bf16-mixed")


def _segmentation():
    from kraken.containers import BaselineLine, Region, Segmentation

    lines = [BaselineLine(id="a", baseline=[(10, 30), (200, 30)], boundary=[(10, 10), (200, 10), (200, 40), (10, 40)],
                          regions=["r1"]),
             BaselineLine(id="b", baseline=[(10, 80), (200, 80)], boundary=[(10, 60), (200, 60), (200, 90), (10, 90)])]
    return Segmentation(type="baselines", imagename="", text_direction="horizontal-lr", script_detection=False,
                        lines=lines, regions={"text": [Region(id="r1", boundary=[(0, 0), (300, 0), (300, 50), (0, 50)])]})


class _Record:
    def __init__(self, prediction):
        self.prediction, self.cuts, self.confidences = prediction, [], [0.9] * len(prediction)


def test_the_page_engine_keeps_kraken_s_lines_order_and_text():
    """Without the models: kraken's segmentation and its records become lines in kraken's order, with baselines and
    polygons, no regions, and the text ``kraken ocr`` writes as the raw output."""
    from linecaster_kraken import KrakenPageEngine

    engine = KrakenPageEngine()
    t = engine.transcription(_segmentation(), [_Record("second line first"), _Record("")])
    assert [(ln.id, ln.reading.text, ln.region) for ln in t.lines] == [("l0", "second line first", None), ("l1", "", None)]
    assert t.lines[0].baseline == [[10.0, 30.0], [200.0, 30.0]] and t.lines[0].box == [10.0, 10.0, 190.0, 30.0]
    assert t.lines[0].kraken__region == "text" and t.regions == [] and len(t.orders) == 1
    assert t.outputs[0].content == "second line first\n" and t.text == "second line first\n"
    a = t.annotators[0]
    assert (a.engine, a.name, a.step) == ("kraken.recognition.page.v1", "kraken-ppocrv6-medium", "recognition")
    assert a.settings["segmentation"] == "kraken-blla" and a.settings["batch_size"] == 1
    assert a.settings["precision"] == "32-true" and a.settings["bidi_reordering"] is False


def test_the_page_engine_takes_only_its_own_models():
    from linecaster.engines.api import weights_of
    from linecaster_kraken import KrakenPageEngine

    engine = KrakenPageEngine(weights=weights_of("kraken-ppocrv6-medium"),
                              submodel_weights={"segmentation": weights_of("kraken-blla")})
    assert engine.revision and engine.segmentation_revision == weights_of("kraken-blla")["revision"]
    with pytest.raises(ValueError, match="does not name the pinned weights"):
        KrakenPageEngine(model="small", weights=weights_of("kraken-ppocrv6-medium"))
    with pytest.raises(ValueError, match="the segmentation model's pin"):
        KrakenPageEngine(submodel_weights={"segmentation": weights_of("kraken-ppocrv6-medium")})
    with pytest.raises(ValueError, match="submodels"):
        KrakenPageEngine(submodel_weights={"layout": weights_of("kraken-blla")})


@pytest.mark.network
def test_the_page_engine_conforms():
    from linecaster.engines.api import weights_of
    from linecaster.testing import check_engine
    from linecaster_kraken import KrakenPageEngine

    out = check_engine(KrakenPageEngine, options={"weights": weights_of("kraken-ppocrv6-medium"), "batch_size": 1,
                                                  "submodel_weights": {"segmentation": weights_of("kraken-blla")}})
    assert out.lines and all(ln.baseline and ln.polygon for ln in out.lines)
    assert out.outputs[0].content == "\n".join(ln.reading.text for ln in out.lines)

