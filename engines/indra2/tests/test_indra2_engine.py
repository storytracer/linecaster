"""linecaster-indra2: the engine's conformance (``linecaster.testing.check_engine``, with the pinned models) and its
handling of the package's page. Run in an environment with the package (README: the test command)."""
from types import SimpleNamespace

import pytest

from linecaster.engines.api import weights_of
from linecaster.testing import check_engine, sample_png
from linecaster_indra2 import IndraRecognitionEngine


@pytest.mark.network
@pytest.mark.parametrize("variant, model", [("default", "indra-ocr"), ("tiny", "indra-tiny")])
def test_conformance(variant, model):
    pin = weights_of(model)
    out = check_engine(IndraRecognitionEngine, options={"variant": variant, "weights": pin})
    assert "species" in out.text and out.outputs[0].content == out.text and out.annotators[0].revision == pin["revision"]
    assert out.annotators[0].name == pin["source"]["ref"]


def test_a_variant_takes_only_its_own_repository_s_pin():
    with pytest.raises(ValueError, match="variant 'tiny' reads datalab-to/indra-tiny"):
        IndraRecognitionEngine(variant="tiny", weights=weights_of("indra-ocr"))
    assert IndraRecognitionEngine().options.math is None                 # the variant's own default


class _Converter:
    """A stand-in for the package's ``Converter``: reads the file it is given and answers one page."""

    def __init__(self, page):
        self.page, self.paths = page, []

    def convert(self, path):
        from PIL import Image

        self.paths.append(path)
        self.size = Image.open(path).size
        yield 0, self.page


def _engine(page) -> IndraRecognitionEngine:
    engine = IndraRecognitionEngine()
    engine.converter, engine.version = _Converter(page), "test"
    return engine


def test_the_page_s_file_goes_through_a_temporary_file():
    page = SimpleNamespace(source="ocr", note="", markdown="# Title\nbody", blocks=[{"label": "text",
                           "bbox": [1, 2, 3, 4], "text": "body"}], rotation=0, skew=0.0)
    engine = _engine(page)
    image = sample_png(fmt="WEBP")
    out = engine(image, None)
    assert out.text == "# Title\nbody" and out.indra__blocks[0]["bbox"] == [1.0, 2.0, 3.0, 4.0]
    assert out.outputs[0].content == out.text and (out.indra__source, out.indra__rotation) == ("ocr", 0)
    assert engine.converter.size == (800, 400) and engine.converter.paths[0].endswith(".webp")   # the file as given
    import os

    assert not os.path.exists(engine.converter.paths[0])                  # removed after the read
    blank = _engine(SimpleNamespace(source="ocr", note="", markdown=None, blocks=[], rotation=0, skew=0.0))
    assert blank(image, None).text == ""


def test_a_failed_page_is_the_page_s_error():
    engine = _engine(SimpleNamespace(source="error", note="unreadable", markdown=None, blocks=[], rotation=0,
                                     skew=0.0))
    with pytest.raises(RuntimeError, match="unreadable"):
        engine(sample_png(), None)
