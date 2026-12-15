"""LiteParse with OCRia-nano on a whole page, as ``lit parse --format markdown`` runs it with the ``ocria-nano``
backend: LiteParse reads the page image's file (``image_input = "bytes"``), OCRia-nano's models find the text lines,
route each to a recognizer by script and read it, and LiteParse orders the page, finds its tables and renders the
page as Markdown. The engine calls exactly that and keeps the result; it reimplements none of it.

What the engine decides is where the models come from: the catalog's pin of ``llamaindex/OCRia-nano`` (the model
package release LiteParse is built for; it checks every file against its own checksums) is installed as LiteParse's
``ocria-nano`` package (``models.pull(from_dir=...)``, into LiteParse's model folder, which fetches the ONNX Runtime
the package names), not whatever LiteParse's model index names at the time.

The settings are LiteParse's defaults but for three: the backend (``ocria-nano``), the output (``markdown``: its
Markdown rendering, the documented product, where its default is JSON) and the OCR workers (``num_workers``, one per
task, since a task reads one page at a time; a serving choice). Running heads and feet are left out of the Markdown
as LiteParse does by default (``keep_headers_footers``), and a systemic OCR failure is the page's error
(``ocr_failure_fatal``), never a silent fall back to another backend.

The page's Markdown is its text, verbatim (the transcription's raw output).
"""
from __future__ import annotations

from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field

from linecaster.data import Annotator, RawOutput, Source, Transcription

#: the catalog's model of OCRia-nano
MODEL_ID = "ocria-nano"


class LiteParseEngine:
    """linecaster engine for the recognition step: LiteParse with its OCRia-nano models on the whole page, on the CPU,
    from the page image's file (``image_input = "bytes"``). Returns the page's Markdown as a text-only transcription.
    The models: ``weights`` (a catalog pin) or the catalog's newest pin of ``ocria-nano``."""

    engine_id: ClassVar[str] = "liteparse.recognition.v1"
    step = "recognition"
    capabilities: ClassVar[dict] = {"unit": "page", "produces": ["lines", "text", "markdown"]}
    #: the page image's file bytes, as the reader brought them: LiteParse decodes the file itself
    image_input: ClassVar[str] = "bytes"

    class Options(BaseModel):
        model_config = ConfigDict(extra="forbid")

        keep_headers_footers: bool = Field(False, description="keep running heads and feet in the Markdown "
                                                              "(LiteParse's default: off)")
        num_workers: int = Field(1, ge=1, description="LiteParse's concurrent OCR workers (one per task: a task "
                                                      "reads one page at a time)")

    def __init__(self, keep_headers_footers: bool = False, num_workers: int = 1, weights: dict | None = None):
        o = self.Options(keep_headers_footers=keep_headers_footers, num_workers=num_workers)
        if weights is not None and weights["model"] != MODEL_ID:
            raise ValueError(f"the pinned weights are {weights['model']!r}, not {MODEL_ID!r}")
        self.options, self.weights = o, weights
        self.name = "llamaindex/OCRia-nano"
        self.revision: str | None = weights["revision"] if weights else None
        self.parser = None

    def settings(self) -> dict:
        o = self.options
        return {"ocr_enabled": True, "ocr_backend": "ocria-nano", "output_format": "markdown",
                "keep_headers_footers": o.keep_headers_footers, "ocr_failure_fatal": True,
                "num_workers": o.num_workers, "quiet": True}

    def load(self) -> None:
        from importlib.metadata import version

        from liteparse import LiteParse, models

        from linecaster.engines.api import hf_snapshot, weights_of

        weights = self.weights if self.weights is not None else weights_of(MODEL_ID)
        self.revision = weights["revision"]
        models.pull("ocria-nano", from_dir=str(hf_snapshot(weights)), quiet=True)
        installed = [m for m in models.list() if m.name == "ocria-nano"]
        if not installed or not installed[0].complete:
            raise RuntimeError(f"ocria-nano is not installed completely: {installed}")
        self.model_version = installed[0].version
        self.parser = LiteParse(**self.settings())
        self.version = version("liteparse")

    def __call__(self, image: bytes, transcription: Transcription, **params) -> Transcription:
        result = self.parser.parse(bytes(image))
        if result.page_errors:
            raise RuntimeError(f"LiteParse failed on the page: {result.page_errors}")
        if result.num_pages != 1:
            raise RuntimeError(f"LiteParse read {result.num_pages} pages from one page image")
        return self.transcription(result.text or "", transcription)

    def transcription(self, markdown: str, given: Transcription | None = None) -> Transcription:
        """The page's transcription from LiteParse's Markdown, made anew for ``given`` (whose source it keeps)."""
        source = given.source.model_copy(deep=True) if given is not None else Source(kind="produced")
        source.format = source.format or "text"
        t = Transcription(source=source)
        a = t.add_annotator(Annotator(
            kind="model", step=self.step, name=self.name, engine=self.engine_id, revision=self.revision,
            backend=f"liteparse {getattr(self, 'version', None)}, ocria-nano {getattr(self, 'model_version', None)} "
                    "(ONNX Runtime, cpu)",
            settings=self.settings(), measurements={"device": "cpu"}))
        out = t.add_output(RawOutput(annotator=a, content=markdown, format="markdown"))
        ids = []
        for i, text in enumerate(markdown.split("\n")):
            line = t.add_line(a, f"l{i}", output=out)
            t.read(a, line, text, output=out)
            ids.append(line.id)
        t.add_order(a, lines=ids)
        return t
