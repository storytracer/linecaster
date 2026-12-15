"""kraken on the whole page, as its command line runs it: ``kraken -i image.png output.txt segment -bl ocr -m
medium.safetensors``.

kraken's baseline segmenter (its default model) finds the page's lines and their order (``segmenter.py``), and
kraken's recognizer reads them (``recognizer.py``): the ``Segmentation`` the segmenter returns goes to the recognizer
as it is, both through kraken's own task classes. No layout model, no line assignment and no table or formula step
of linecaster takes part.

The page's transcription holds kraken's lines in kraken's order, each with its baseline, its boundary polygon and
its reading (text, confidence, words by kraken's rule), without regions: ``kraken ocr`` writes every line in that
order whatever region the segmenter put it in, and a line notes that region's type (``kraken__region``). The raw
output is the page's text as ``kraken ocr`` writes it: the lines' text joined by newlines.
"""
from __future__ import annotations

from typing import ClassVar, Literal

import numpy as np
from PIL import Image
from pydantic import BaseModel, ConfigDict, Field

from linecaster.data import Annotator, RawOutput, Source, Transcription
from linecaster.data.geometry import BBox, xywh

from linecaster_kraken.models import MODEL_IDS, SIZES, fetch_weights, size_weights
from linecaster_kraken.recognizer import KrakenRecognizer, mean_confidence, record_words
from linecaster_kraken.segmenter import MODEL_ID as SEGMENTER, KrakenSegmenter


def _points(points) -> list[list[float]]:
    return [[float(x), float(y)] for x, y in points]


class KrakenPageEngine:
    """linecaster engine for the recognition step: kraken on the whole page, its baseline segmenter (BLLA, kraken's
    default model) and its PP-OCRv6 recognizer, as ``kraken segment -bl ocr`` runs them. Returns kraken's lines in
    kraken's reading order with their baselines, polygons and readings, and the text ``kraken ocr`` writes as the
    raw output.

    The model files: ``weights`` (the recognizer's catalog pin, as a preset passes it) or the newest pin of
    ``model``'s size; ``submodel_weights`` (role ``segmentation``: the segmentation model's pin) or the newest pin
    of the catalog's ``kraken-blla``."""

    engine_id: ClassVar[str] = "kraken.recognition.page.v1"
    step = "recognition"
    capabilities: ClassVar[dict] = {"unit": "page", "produces": ["lines", "reading_order", "text", "words",
                                                                 "word_confidences", "line_confidences"]}

    class Options(BaseModel):
        model_config = ConfigDict(extra="forbid")

        model: str = Field("medium", description="PP-OCRv6 size (tiny, small, medium); with weights, the size the "
                                                 "pin is of")
        device: str = Field("auto", description="auto (CUDA if available), cpu or cuda")
        batch_size: int = Field(1, description="lines per forward pass of the recognizer (the command line's "
                                               "default; a larger batch reads a few very short lines "
                                               "differently)")
        text_direction: Literal["horizontal-lr", "horizontal-rl", "vertical-lr", "vertical-rl"] = Field(
            "horizontal-lr", description="kraken's principal text direction (segment -d), which its reading order "
                                         "follows")

    def __init__(self, model: str = "medium", device: str = "auto", batch_size: int = 1,
                 text_direction: str = "horizontal-lr", weights: dict | None = None,
                 submodel_weights: dict[str, dict] | None = None):
        o = self.Options(model=str(model), device=device, batch_size=batch_size, text_direction=text_direction)
        size = o.model.lower()
        if size not in SIZES:
            raise ValueError(f"model={o.model!r}: not one of {SIZES}")
        if weights is not None and MODEL_IDS[size] != weights["model"]:
            raise ValueError(f"model={o.model!r} does not name the pinned weights {weights['model']!r}")
        unknown = set(submodel_weights or {}) - {"segmentation"}
        if unknown:
            raise ValueError(f"submodels: {sorted(unknown)}; the engine has one, segmentation")
        segmentation = (submodel_weights or {}).get("segmentation")
        if segmentation is not None and segmentation["model"] != SEGMENTER:
            raise ValueError(f"the segmentation model's pin is {segmentation['model']!r}, not {SEGMENTER!r}")
        self.options, self.weights, self.segmentation_weights = o, weights, segmentation
        self.model, self.device, self.batch_size, self.text_direction = size, o.device, o.batch_size, o.text_direction
        self.name = MODEL_IDS[size]
        self.revision: str | None = weights["revision"] if weights else None
        self.segmentation_revision: str | None = segmentation["revision"] if segmentation else None
        self.segmenter: KrakenSegmenter | None = None
        self.recognizer: KrakenRecognizer | None = None

    def load(self) -> None:
        from importlib.metadata import version

        from linecaster.engines.api import weights_of

        weights = self.weights if self.weights is not None else size_weights(self.model)
        segmentation = self.segmentation_weights if self.segmentation_weights is not None else weights_of(SEGMENTER)
        self.revision, self.segmentation_revision = weights["revision"], segmentation["revision"]
        self.segmenter = KrakenSegmenter(fetch_weights(segmentation), self.device, self.text_direction)
        # bidi_reordering off: the command line passes its --base-dir, which is unset, as the reordering's base
        # direction, so `kraken ocr` without options writes a line's characters in display order
        self.recognizer = KrakenRecognizer(fetch_weights(weights), self.device, self.batch_size,
                                           text_direction=self.text_direction, bidi_reordering=False)
        self.version = version("kraken")

    def read(self, image: np.ndarray):
        """kraken's ``Segmentation`` of the page and its records, one per line, in kraken's order."""
        im = Image.fromarray(np.asarray(image, dtype=np.uint8))
        segmentation = self.segmenter.segment(im)
        records = self.recognizer.predict(im, segmentation) if segmentation.lines else []
        return segmentation, records

    def __call__(self, image: np.ndarray, transcription: Transcription, **params) -> Transcription:
        segmentation, records = self.read(image)
        return self.transcription(segmentation, records, transcription)

    def transcription(self, segmentation, records, given: Transcription | None = None) -> Transcription:
        """The page's transcription from kraken's ``segmentation`` and the records of its lines, made anew for
        ``given`` (the one the engine was called with, whose source it keeps)."""
        source = given.source.model_copy(deep=True) if given is not None else Source(kind="produced")
        source.format = source.format or "text"
        t = Transcription(source=source)
        device = self.recognizer.device if self.recognizer is not None else None
        a = t.add_annotator(Annotator(
            kind="model", step=self.step, name=self.name, engine=self.engine_id, revision=self.revision,
            backend=f"kraken {getattr(self, 'version', None)}/torch ({device})",
            settings={"segmentation": SEGMENTER, "segmentation_revision": self.segmentation_revision,
                      "batch_size": self.batch_size, "precision": "32-true", "text_direction": self.text_direction,
                      "bidi_reordering": False}))
        texts = [rec.prediction or "" for rec in records]
        out = t.add_output(RawOutput(annotator=a, content="\n".join(texts)))
        kinds = {r.id: str(kind) for kind, found in (segmentation.regions or {}).items() for r in found}
        ids = []
        for i, (ln, rec) in enumerate(zip(segmentation.lines, records, strict=True)):
            boundary, baseline = _points(ln.boundary or []), _points(ln.baseline or [])
            geometry = {}
            if len(boundary) >= 3:
                geometry = {"box": [float(v) for v in xywh(BBox.of(np.asarray(boundary)))], "polygon": boundary}
            kind = next((kinds[r] for r in (ln.regions or []) if r in kinds), None)
            line = t.add_line(a, f"l{i}", baseline=baseline or None, output=out,
                              **geometry, **({"kraken__region": kind} if kind else {}))
            t.read(a, line, rec.prediction or "", mean_confidence(rec), words=record_words(rec), output=out)
            ids.append(line.id)
        t.add_order(a, lines=ids)
        return t
