"""GLM-OCR's document-parsing pipeline, as its makers' SDK runs it (``glmocr``, self-hosted mode): PP-DocLayoutV3
finds the regions and their order, the SDK crops each region and has GLM-OCR read it with the prompt of its type
(text, table, formula), and the SDK assembles the page's Markdown and its regions (merged formula numbers, text
blocks merged across a divided word, bullet points formatted). The engine calls exactly that and keeps the result;
it reimplements none of it.

What the engine decides is where the two models come from:

* **the layout model** is the catalog's pin of ``PaddlePaddle/PP-DocLayoutV3_safetensors`` (``submodel_weights``,
  role ``PP-DocLayoutV3``, else the catalog's newest pin), the files the SDK loads through transformers; the SDK
  would otherwise download the repository's newest revision;
* **GLM-OCR** is served by a vLLM server the SDK is attached to (``endpoint``): ``VendorServer`` starts it on the
  preset's model pin, under the model's Hugging Face id, which is the name the engine asks for.

Every other setting is the SDK's own configuration as it ships (``glmocr/config.yaml``): its sampling, its
image encoding (JPEG), its prompts per region type, its layout threshold and box merging, and the region types it
leaves out of the page (``abandon``: running heads and feet, page numbers, footnotes, side notes, references) and
those it does not read (``skip``: pictures and charts, which stay pictures). One exception, an option:
``read_labels`` names abandoned region types that are read as text all the same (moved from the SDK's ``abandon``
to its ``text`` task). The SDK leaves footnotes out of every page; on printed books they are part of the page's
text, so ``glm-ocr-doclayoutv3`` reads footnotes, side notes and references (linecaster's choice, said in its card).

The page's Markdown is the transcription's raw output, verbatim. Its regions are the SDK's (``json_result``): each
a region with the SDK's label (``native_label``), a content role, its box on the page image (the SDK gives it on a
0-1000 grid) and its content as lines (``linecaster.engines.api.add_blocks``); a table's HTML is also the region's
table, a formula's LaTeX its formula, a picture a region without lines. The SDK's regions are kept as the extension
field ``glmocr__regions``.
"""
from __future__ import annotations

import io
import re
from typing import ClassVar
from urllib.parse import urlsplit

import numpy as np
from PIL import Image
from pydantic import BaseModel, ConfigDict, Field

from linecaster.data import Annotator, RawOutput, Source, Transcription

#: the SDK's layout model, as the role of its pin in a preset's ``submodels``
LAYOUT = "PP-DocLayoutV3"
#: the catalog's model of the layout model's files
LAYOUT_MODEL = "pp-doclayoutv3-safetensors"
#: the extension prefix of what the regions add
PREFIX = "glmocr"
#: the SDK's grid for region boxes
SCALE = 1000
#: the SDK's region labels (its ``native_label``) -> content roles; other labels: ``other``
LABELS = {"text": "paragraph", "abstract": "paragraph", "vertical_text": "paragraph", "doc_title": "title",
          "paragraph_title": "heading", "figure_title": "caption", "content": "toc_entry",
          "reference_content": "reference", "algorithm": "code", "vision_footnote": "footnote", "table": "table",
          "display_formula": "formula", "inline_formula": "formula", "formula": "formula", "image": "picture",
          "chart": "chart", "seal": "picture", "footnote": "footnote", "aside_text": "marginalia",
          "reference": "reference"}
#: the SDK's abandoned region types (``label_task_mapping.abandon`` of its ``config.yaml``, glmocr 0.1.5)
ABANDONED = ("header", "footer", "number", "footnote", "aside_text", "reference", "footer_image", "header_image")
#: the SDK's region types read as text (``label_task_mapping.text``, glmocr 0.1.5)
TEXT_LABELS = ("abstract", "algorithm", "content", "doc_title", "figure_title", "paragraph_title",
               "reference_content", "text", "vertical_text", "vision_footnote", "seal", "formula_number")
_FORMULA_DELIMITERS = re.compile(r"^\s*(?:\$\$|\\\[)\s*|\s*(?:\$\$|\\\])\s*$")


def blocks_of(regions: list[dict]):
    """The SDK's regions of one page (``json_result[0]``) as ``Block``s, in its order."""
    from linecaster.engines.api import Block

    out = []
    for r in regions:
        label = str(r.get("native_label") or r.get("label") or "text")
        role = LABELS.get(label)
        box = r.get("bbox_2d")
        box = [float(v) for v in box] if box and len(box) == 4 else None
        content = r.get("content") or ""
        b = Block(label, role, box, content.split("\n") if content else [])
        if r.get("label") == "image" or role in ("picture", "chart"):
            b.lines = []
        elif role == "table" and "<table" in content:
            b.table = content
        elif role == "formula" and content.strip():
            b.formula = _FORMULA_DELIMITERS.sub("", content).strip()
        out.append(b)
    return out


class GlmOcrEngine:
    """linecaster engine for the recognition step: GLM-OCR's document-parsing pipeline through the makers' SDK
    (PP-DocLayoutV3 layout, GLM-OCR on every region), attached to a vLLM server that serves the pinned checkpoint
    (``VendorServer`` starts it). Returns the SDK's regions with their lines, its Markdown verbatim as the raw output.
    The layout model: ``submodel_weights`` (role ``PP-DocLayoutV3``) or the catalog's newest pin."""

    engine_id: ClassVar[str] = "glmocr.recognition.v1"
    step = "recognition"
    capabilities: ClassVar[dict] = {"unit": "page", "produces": ["regions", "reading_order", "lines", "text",
                                                                 "markdown"]}

    class Options(BaseModel):
        model_config = ConfigDict(extra="forbid")

        endpoint: str = Field("http://127.0.0.1:8000/v1", description="the vLLM server's .../v1 URL (on loopback), "
                                                                      "which serves the pin under the model's "
                                                                      "Hugging Face id")
        device: str = Field("auto", description="where the layout model runs: auto (CUDA if available), cpu, cuda "
                                                "or cuda:N")
        read_labels: list[str] = Field(default_factory=list,
                                       description="region types the SDK abandons that are read as text all the same "
                                                   f"(of {', '.join(ABANDONED)}); none: the SDK as it ships")

    def __init__(self, endpoint: str = "http://127.0.0.1:8000/v1", device: str = "auto", weights: dict | None = None,
                 submodel_weights: dict[str, dict] | None = None, read_labels: list[str] | None = None):
        o = self.Options(endpoint=endpoint, device=device, read_labels=list(read_labels or []))
        unread = sorted(set(o.read_labels) - set(ABANDONED))
        if unread:
            raise ValueError(f"read_labels: {unread} are not region types the SDK abandons ({', '.join(ABANDONED)})")
        unknown = set(submodel_weights or {}) - {LAYOUT}
        if unknown:
            raise ValueError(f"submodels: {sorted(unknown)}; the pipeline has one, {LAYOUT}")
        layout = (submodel_weights or {}).get(LAYOUT)
        if layout is not None and layout["model"] != LAYOUT_MODEL:
            raise ValueError(f"the layout model's pin is {layout['model']!r}, not {LAYOUT_MODEL!r}")
        self.options, self.weights, self.layout_weights = o, weights, layout
        self.revision: str | None = weights["revision"] if weights else None
        self.layout_revision: str | None = layout["revision"] if layout else None
        self.parser = None

    @property
    def served_name(self) -> str:
        """The name the vLLM server serves GLM-OCR under: the pin's Hugging Face id (``VendorServer``'s)."""
        source = (self.weights or {}).get("source") or {}
        return source.get("ref") or "zai-org/GLM-OCR"

    def config(self, layout_dir: str) -> dict:
        """The SDK's keyword arguments: self-hosted mode on ``endpoint``, the layout model from ``layout_dir``."""
        u = urlsplit(self.options.endpoint)
        device = None if self.options.device == "auto" else self.options.device
        dotted = {"pipeline.layout.model_dir": layout_dir,
                  "pipeline.ocr_api.api_path": u.path.rstrip("/") + "/chat/completions"}
        read = [x for x in ABANDONED if x in self.options.read_labels]
        if read:
            dotted["pipeline.layout.label_task_mapping.abandon"] = [x for x in ABANDONED if x not in read]
            dotted["pipeline.layout.label_task_mapping.text"] = [*TEXT_LABELS, *read]
        return {"mode": "selfhosted", "ocr_api_host": u.hostname, "ocr_api_port": u.port or 80,
                "model": self.served_name, "layout_device": device, "_dotted": dotted}

    def load(self) -> None:
        from importlib.metadata import version

        from glmocr import GlmOcr

        from linecaster.engines.api import hf_snapshot, weights_of

        layout = self.layout_weights if self.layout_weights is not None else weights_of(LAYOUT_MODEL)
        self.layout_revision = layout["revision"]
        self.parser = GlmOcr(**self.config(str(hf_snapshot(layout))))     # attaches: fails when no server answers
        self.version = version("glmocr")

    def read(self, image: np.ndarray):
        """The SDK's result for the page image (an RGB array), given to it as a lossless PNG."""
        buf = io.BytesIO()
        Image.fromarray(np.asarray(image, dtype=np.uint8)).save(buf, format="PNG")
        return self.parser.parse(buf.getvalue(), save_layout_visualization=False)

    def __call__(self, image: np.ndarray, transcription: Transcription, **params) -> Transcription:
        r = self.read(image)
        pages = r.json_result if isinstance(r.json_result, list) else []
        height, width = np.asarray(image).shape[:2]
        return self.transcription(r.markdown_result or "", pages[0] if pages else [], transcription, width, height)

    def transcription(self, markdown: str, regions: list[dict], given: Transcription | None = None,
                      width: int | None = None, height: int | None = None) -> Transcription:
        """The page's transcription from the SDK's Markdown and regions, made anew for ``given`` (the one the engine
        was called with, whose source it keeps), its boxes put on a ``width`` x ``height`` page image (without them,
        the boxes stay on the SDK's 0-1000 grid)."""
        from linecaster.engines.api import add_blocks, place_blocks

        source = given.source.model_copy(deep=True) if given is not None else Source(kind="produced")
        source.format = source.format or "text"
        t = Transcription(source=source, glmocr__regions=regions)
        a = t.add_annotator(Annotator(
            kind="model", step=self.step, name=self.served_name, engine=self.engine_id, revision=self.revision,
            backend=f"glmocr {getattr(self, 'version', None)} (vLLM {self.options.endpoint})",
            settings={"layout": LAYOUT, "layout_model": LAYOUT_MODEL, "layout_revision": self.layout_revision,
                      "config": "the SDK's own (glmocr/config.yaml)",
                      **({"read_labels": list(self.options.read_labels)} if self.options.read_labels else {})}))
        out = t.add_output(RawOutput(annotator=a, content=markdown, format="markdown"))
        add_blocks(t, a, out, blocks_of(regions), PREFIX, SCALE)
        if width and height:
            place_blocks(t, PREFIX, int(width), int(height))
        return t
