"""Surya OCR 2.5 through the ``surya-ocr`` package's full-page path, as its ``surya_ocr`` command runs it.

``RecognitionPredictor(manager)([page], full_page=True)``: one full-page request per page, the package's parser of the
model's block stream into labelled HTML blocks, its filter of text blocks over blank regions, and, when the full-page
answer is empty on a non-blank page, does not parse, loops or hits the token cap, its block mode (a layout request,
then one request per block). The engine calls exactly that and keeps the result; it reimplements none of it.

The package normally starts ``vllm/vllm-openai`` with ``docker run``. Here it attaches to a running vLLM server
(``SURYA_INFERENCE_URL``, the package's documented attach path) that serves the catalog's pin under the package's
model name: ``VendorServer`` starts it from the preset, with the flags the package's own launcher passes for
``gpu_type`` (``package_flags``). ``gpu_type`` also sets the package's client concurrency (block mode only). Every
other setting is the package's default (``fullpage_regen`` off, as the package ships it: the regeneration at rising
temperature is opt-in "for benchmarking"). The package reads its settings when it is first imported, so the engine
sets them in the environment before it imports it; one engine per process.

The page's result (the blocks in reading order: label, the model's raw label, reading order, HTML ("" for figures,
which the package does not read), skipped and error flags, confidence, box) is kept verbatim as JSON, the
transcription's first raw output (``outputs[0]``, the one its regions and lines were read from). Each block is a
region (``linecaster.engines.blocks``): its box the package's, on the page image; its label the model's raw label,
its role by ``LABELS`` (a label not listed: ``other``, counted); its HTML read as HTML (``html_lines``): a paragraph,
a line break and a table row begin a line, character references are decoded, inline markup becomes the reading's
formatting, a heading's level is its ``h1`` to ``h6``, a ``Table`` block's HTML is also the region's ``Table`` (and
so is the HTML of any other block that is one table, such as a contents list the model set as a table) and an
``Equation`` block's LaTeX its ``Formula``. What the model wrote about a picture, figure, diagram or chart (a
description, the text it saw, a chart's data) is a ``Description`` of the region, which has no lines. From a wrapper around the package's ``generate``: the full-page completion
before parsing, with its finish reason and tokens (a second raw output, not kept), and the full-page rounds, whether
the page fell back to block mode, the requests and how many block requests were capped (the extension fields
``surya__fullpage_rounds``, ``surya__fallback``, ``surya__requests``, ``surya__capped_blocks``). ``finish_reason`` is
``length`` when the page keeps a capped block's partial HTML (the package never keeps a capped full-page answer),
else ``stop``. A failed block request is the page's error.
"""
from __future__ import annotations

import json
import os
import re
import threading
from typing import ClassVar

import numpy as np
from pydantic import BaseModel, ConfigDict, Field

from linecaster.data import Annotator, RawOutput, Source, Transcription

#: the package's model name, which the server must serve the pin under
MODEL = "datalab-to/surya-ocr-2.5"
#: the extension prefix of what the blocks add
PREFIX = "surya"
#: the package's block labels -> content roles (``linecaster.data.policy.ROLES``); other labels: ``other``
LABELS = {"Text": "paragraph", "TextInlineMath": "paragraph", "Handwriting": "paragraph", "Title": "title",
          "SectionHeader": "heading", "ListGroup": "list_item", "ListItem": "list_item", "PageHeader": "header",
          "PageFooter": "footer", "Footnote": "footnote", "Caption": "caption", "Table": "table",
          "TableOfContents": "toc_entry", "Equation": "formula", "Picture": "picture", "Figure": "picture",
          "Diagram": "picture", "Chart": "chart", "Code": "code", "Form": "form", "Bibliography": "reference"}
#: a block's HTML that is one table, after rules (``<hr/>``) above it, whatever the block's label
WHOLE_TABLE = re.compile(r"(?:<hr\s*/?>\s*)*(<table\b.*</table>)", re.DOTALL)
#: the roles whose HTML is what the model wrote about the block, never the page's text
DESCRIBED = ("picture", "chart")


def block_of(b: dict):
    """A block of the package's result as a ``linecaster.engines.blocks.Block`` (module docstring)."""
    from linecaster.engines.api import Block, html_lines

    role, html = LABELS.get(b["label"]), b["html"] or ""
    x1, y1, x2, y2 = (float(v) for v in b["bbox"])
    out = Block(b.get("raw_label") or b["label"], role, [min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2)],
                fields={"confidence": b.get("confidence")})
    if role in DESCRIBED:
        out.description = ("data" if role == "chart" else "description", html, "html")
        return out
    out.lines, out.formatting, out.level = html_lines(html)
    whole = WHOLE_TABLE.fullmatch(html.strip())
    if role == "table" and "<table" in html:
        out.table = html
    elif whole and whole.group(1).count("<table") == 1:     # a contents list, a list or text the model set as a table
        out.table = whole.group(1)
    elif role == "formula" and out.lines:
        out.formula = " ".join(line.strip("$").strip() for line in out.lines)
    return out


def package_flags(gpu_type: str) -> list[str]:
    """The vLLM flags the installed ``surya-ocr`` package's launcher passes for ``gpu_type`` (its ``spawn_fn``, without
    the model and the served name), from its own settings and arithmetic; no MTP flag, since the checkpoint declares
    no MTP head."""
    from surya.inference.backends.vllm import _gpu_settings
    from surya.settings import settings

    max_batched_tokens, max_num_seqs = _gpu_settings(gpu_type)
    return ["--no-enforce-eager", "--max-num-seqs", str(max_num_seqs), "--dtype", settings.VLLM_DTYPE,
            "--max-model-len", str(settings.VLLM_MAX_MODEL_LEN), "--max-num-batched-tokens", str(max_batched_tokens),
            "--gpu-memory-utilization", str(settings.VLLM_GPU_MEMORY_UTILIZATION), "--enable-prefix-caching",
            "--mm-processor-kwargs", json.dumps({"min_pixels": 3136, "max_pixels": 6291456})]


def blocks_of(page) -> list[dict]:
    """The package's page result as JSON-ready blocks: one dict per block, in reading order."""
    return [{"label": b.label, "raw_label": b.raw_label, "reading_order": b.reading_order, "html": b.html,
             "skipped": b.skipped, "error": b.error, "confidence": b.confidence,
             "bbox": [round(v, 1) for v in b.bbox]} for b in page.blocks]


class SuryaRecognitionEngine:
    """linecaster engine for the recognition step: Surya OCR 2.5 on the whole page through the ``surya-ocr`` package
    (full-page mode with its block-mode fallback), attached to a vLLM server that serves the pinned checkpoint
    (``VendorServer`` starts it). Returns the page's blocks as regions with their lines, the package's result
    verbatim as JSON its raw output."""

    engine_id: ClassVar[str] = "surya.recognition.v1"
    step = "recognition"
    capabilities: ClassVar[dict] = {"unit": "page", "produces": ["regions", "reading_order", "lines", "text"]}

    class Options(BaseModel):
        model_config = ConfigDict(extra="forbid")

        endpoint: str = Field("http://127.0.0.1:8000/v1", description="the vLLM server's .../v1 URL (on loopback), "
                                                                      "which serves the pin under the package's "
                                                                      "model name")
        gpu_type: str = Field("a100-80", description="the package's VLLM_GPU_TYPE: the server flags it implies "
                                                     "(package_flags) and the client's concurrency in block mode")
        fullpage_regen: bool = Field(False, description="the package's SURYA_FULLPAGE_REGEN: ask a looping or "
                                                        "unparseable full-page answer again at rising temperature "
                                                        "before block mode (off by default)")

    def __init__(self, endpoint: str = "http://127.0.0.1:8000/v1", gpu_type: str = "a100-80",
                 fullpage_regen: bool = False, weights: dict | None = None):
        o = self.Options(endpoint=endpoint, gpu_type=gpu_type, fullpage_regen=fullpage_regen)
        self.options, self.weights = o, weights
        self.name = MODEL
        self.revision: str | None = weights["revision"] if weights else None
        self.predictor = None
        self._trace = threading.local()

    def environment(self) -> dict[str, str]:
        """The package's settings, as environment variables (it reads them when it is first imported)."""
        o = self.options
        return {"SURYA_INFERENCE_URL": o.endpoint, "SURYA_INFERENCE_BACKEND": "vllm", "VLLM_GPU_TYPE": o.gpu_type,
                "SURYA_FULLPAGE_REGEN": "true" if o.fullpage_regen else "false", "DISABLE_TQDM": "true"}

    def load(self) -> None:
        os.environ.update(self.environment())
        import surya
        from surya.inference import SuryaInferenceManager
        from surya.recognition import RecognitionPredictor
        from surya.settings import settings

        if settings.SURYA_MODEL_CHECKPOINT != MODEL:
            raise RuntimeError(f"surya-ocr's model is {settings.SURYA_MODEL_CHECKPOINT}, not {MODEL}")
        if settings.SURYA_INFERENCE_URL != self.options.endpoint:
            raise RuntimeError("surya-ocr was imported before the engine set its settings (one engine per process)")
        manager = SuryaInferenceManager(method="vllm")
        manager.start()                                   # attaches; fails when the server does not serve MODEL
        backend, inner = manager.backend, manager.backend.generate

        def traced(batch):              # records what each request returned; the outputs go back unchanged
            outputs = inner(batch)
            calls = getattr(self._trace, "calls", None)
            if calls is not None:
                for item, out in zip(batch, outputs, strict=True):
                    calls.append({"prompt_type": str(item.prompt_type), "raw": out.raw,
                                  "finish_reason": out.finish_reason, "tokens": out.token_count,
                                  "error": bool(out.error)})
            return outputs

        backend.generate = traced
        self.predictor = RecognitionPredictor(manager)
        self.version = getattr(surya, "__version__", None) or _version("surya-ocr")

    def read(self, image: np.ndarray) -> tuple[object, list[dict]]:
        """The package's page result for the page image (an RGB array), with the requests it made."""
        from PIL import Image

        self._trace.calls = []
        try:
            page = self.predictor([Image.fromarray(np.asarray(image, dtype=np.uint8)).convert("RGB")],
                                  full_page=True)[0]
        finally:
            calls, self._trace.calls = self._trace.calls, None
        return page, calls

    def __call__(self, image: np.ndarray, transcription: Transcription, **params) -> Transcription:
        from surya.inference.prompts import PROMPT_TYPE_HIGH_ACCURACY_BBOX

        page, calls = self.read(image)
        full = [c for c in calls if c["prompt_type"] == str(PROMPT_TYPE_HIGH_ACCURACY_BBOX)]
        other = [c for c in calls if c["prompt_type"] != str(PROMPT_TYPE_HIGH_ACCURACY_BBOX)]
        failed = sum(1 for c in other if c["error"])
        if failed:
            raise RuntimeError(f"surya-ocr: {failed} block request(s) failed")
        return self.transcription(blocks_of(page), full, other, transcription)

    def transcription(self, blocks: list[dict], full: list[dict], other: list[dict],
                      given: Transcription | None = None) -> Transcription:
        """The page's transcription from its blocks and the requests that made them (full-page and block mode), made
        anew for ``given`` (the one the engine was called with, whose source it keeps)."""
        first = full[0] if full else {}
        capped = any(b["error"] and b["html"] for b in blocks)
        finish = "length" if capped else "stop"
        tokens = sum(int(c.get("tokens") or 0) for c in [*full, *other])
        o = self.options
        source = given.source.model_copy(deep=True) if given is not None else Source()
        source.format = source.format or "text"
        t = Transcription(source=source, surya__fullpage_rounds=len(full),
                          surya__fallback=bool(other), surya__requests=len(full) + len(other),
                          surya__capped_blocks=sum(1 for c in other if c["finish_reason"] == "length"))
        a = t.add_annotator(Annotator(kind="model", step=self.step, name=self.name, engine=self.engine_id,
                                      revision=self.revision,
                                      backend=f"surya-ocr {getattr(self, 'version', None)} (vLLM {o.endpoint})",
                                      settings={"mode": "full_page", "gpu_type": o.gpu_type,
                                                "fullpage_regen": o.fullpage_regen},
                                      measurements={"completion_tokens": tokens, "finish_reason": finish}))
        out = t.add_output(RawOutput(annotator=a, content=blocks, format="json", finish_reason=finish,
                                     completion_tokens=tokens))
        if full:                                       # the full-page completion before the package parsed it
            t.add_output(RawOutput(annotator=a, content=first.get("raw") or "", kept=False,
                                   finish_reason=first.get("finish_reason"), completion_tokens=first.get("tokens")))
        from linecaster.engines.api import add_blocks

        add_blocks(t, a, out, [block_of(b) for b in blocks], PREFIX)
        return t


def _version(dist: str) -> str | None:
    from importlib.metadata import PackageNotFoundError, version

    try:
        return version(dist)
    except PackageNotFoundError:
        return None
