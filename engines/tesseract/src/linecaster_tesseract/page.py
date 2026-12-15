"""Tesseract on the whole page, with its own page segmentation: Tesseract as it runs when it is given a page image
and nothing else, the way large digitization services run it.

The page goes to Tesseract as its RGB pixels, without a resolution (Tesseract then warns and works with its lowest
credible one, 70 dpi, as its command line does for an image file that states none). Page segmentation mode 3 (fully
automatic, no orientation and script detection), Tesseract's default engine mode (the LSTM recognizer for tessdata's
models), its default binarization. No configuration variable is set, and linecaster does nothing to the image.

Tesseract's hOCR of the page (``GetHOCRText``: the ``ocr_page`` with its blocks, paragraphs, lines and words, as the
command line's ``hocr`` output holds it) is the transcription's raw output, verbatim. The transcription is read
from it by linecaster's hOCR reader: a region per block (``ocr_carea``, and Tesseract's classes for pictures and
separators), its lines in Tesseract's reading order with their baselines, each line's words with their boxes and
confidences. Paragraphs (``ocr_par``) are in the raw output; the data model has no place for them.
"""
from __future__ import annotations

from typing import ClassVar, Literal

import numpy as np
from pydantic import BaseModel, ConfigDict, Field

from linecaster.data import Annotator, RawOutput, Transcription

from linecaster_tesseract.models import MODEL_IDS, Tessdata, tessdata, tessdata_dir

#: the page segmentation mode: fully automatic, no orientation and script detection (Tesseract's default)
PSM = 3


def hocr_document(page: str, system: str) -> str:
    """Tesseract's hOCR of one page (``GetHOCRText``) as an hOCR document: the head its command line writes around
    it, naming ``system`` as the OCR system."""
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE html PUBLIC "-//W3C//DTD XHTML 1.0 Transitional//EN" '
            '"http://www.w3.org/TR/xhtml1/DTD/xhtml1-transitional.dtd">\n'
            '<html xmlns="http://www.w3.org/1999/xhtml" xml:lang="en" lang="en">\n <head>\n  <title></title>\n'
            '  <meta http-equiv="Content-Type" content="text/html;charset=utf-8"/>\n'
            f'  <meta name=\'ocr-system\' content=\'{system}\' />\n'
            "  <meta name='ocr-capabilities' content='ocr_page ocr_carea ocr_par ocr_line ocrx_word ocrp_wconf'/>\n"
            f" </head>\n <body>\n{page} </body>\n</html>\n")


class TesseractPageEngine:
    """linecaster engine for the recognition step: Tesseract 5 on the whole page, with its own page segmentation
    (mode 3), default engine mode and binarization, no resolution passed. ``lang`` is a tessdata language or script
    (``eng``, ``deu+lat``, ``script/Latin``), ``data`` ``best`` or ``fast``. Returns Tesseract's blocks as regions,
    its lines with their words, boxes and confidences, and its hOCR verbatim as the raw output.
    The language data: ``weights`` (a catalog pin; only its files) or ``data``'s newest pin in the catalog."""

    engine_id: ClassVar[str] = "tesseract.recognition.page.v1"
    step = "recognition"
    capabilities: ClassVar[dict] = {"unit": "page",
                                    "produces": ["regions", "reading_order", "lines", "text", "words",
                                                 "word_confidences", "line_confidences"]}

    class Options(BaseModel):
        model_config = ConfigDict(extra="forbid")

        lang: str = Field("eng", description="tessdata language or script, + for several: eng, deu+lat, "
                                             "script/Latin (Tesseract's -l)")
        data: Literal["best", "fast"] = Field("fast", description="tessdata_fast (integer, what distributions "
                                                                  "ship) or tessdata_best (float LSTM); with "
                                                                  "weights, the data set the pin belongs to")

    def __init__(self, lang: str = "eng", data: str = "fast", weights: dict | None = None):
        o = self.Options(lang=lang, data=data)
        if weights is not None and weights["model"] != MODEL_IDS[o.data]:
            raise ValueError(f"data={o.data!r} does not name the pinned weights {weights['model']!r}")
        self.options, self.weights = o, weights
        self.lang, self.data = o.lang, o.data
        self.name = f"tesseract {o.data}/{o.lang}"
        self.revision: str | None = weights["revision"] if weights else None
        self.api = None

    def load(self) -> None:
        import tesserocr

        td = Tessdata.of(self.weights) if self.weights is not None else tessdata(self.data)
        self.revision = td.commit
        path = tessdata_dir(self.lang, self.data, td=td, strict=self.weights is not None)
        self.api = tesserocr.PyTessBaseAPI(path=str(path), lang=self.lang, psm=tesserocr.PSM.AUTO,
                                           oem=tesserocr.OEM.DEFAULT)
        self.version = tesserocr.tesseract_version().split()[1]
        self.tesserocr_version = tesserocr.__version__

    def hocr(self, image: np.ndarray) -> str:
        """Tesseract's hOCR of the page image (an RGB or grey array), as ``GetHOCRText`` gives it."""
        pixels = np.ascontiguousarray(np.asarray(image, dtype=np.uint8))
        if pixels.ndim == 2:
            height, width = pixels.shape
            channels = 1
        else:
            pixels = np.ascontiguousarray(pixels[:, :, :3])
            height, width, channels = pixels.shape
        # the pixels alone: an image file's resolution is not passed, and Tesseract falls back to its own
        self.api.SetImageBytes(pixels.tobytes(), width, height, channels, width * channels)
        self.api.Recognize()
        return self.api.GetHOCRText(0)

    def __call__(self, image: np.ndarray, transcription: Transcription, **params) -> Transcription:
        return self.transcription(self.hocr(image), transcription)

    def transcription(self, hocr: str, given: Transcription | None = None) -> Transcription:
        """The page's transcription from Tesseract's hOCR of it, made anew for ``given`` (the one the engine was
        called with, whose source it keeps)."""
        from linecaster.engines.api import from_hocr

        version = getattr(self, "version", None)
        t = from_hocr(hocr_document(hocr, f"tesseract {version}"))
        source = given.source.model_copy(deep=True) if given is not None else t.source
        if given is not None:
            source.image_width = source.image_width or t.source.image_width
            source.image_height = source.image_height or t.source.image_height
        source.kind, source.format = "produced", (source.format if given is not None and source.format else "hocr")
        t.source = source
        t.annotators[0] = Annotator(
            kind="model", step=self.step, name=self.name, engine=self.engine_id, revision=self.revision,
            backend=f"tesserocr {getattr(self, 'tesserocr_version', None)} (Tesseract {version})",
            settings={"lang": self.lang, "data": self.data, "psm": PSM, "oem": "default", "resolution": None,
                      "variables": {}})
        t.add_output(RawOutput(annotator=0, content=hocr, format="hocr"))
        return t
