"""PaddleOCR-VL's two-stage page pipeline, as PaddleX runs it (``paddleocr``'s ``PaddleOCRVL`` is a wrapper of the
same pipeline): the layout model finds the regions and their reading order, PaddleX filters overlapping boxes,
merges adjacent text blocks and crops each region, the VLM reads every crop with the prompt of its region type,
and PaddleX assembles the page's Markdown (headings, HTML tables, LaTeX formulas, image placeholders). The engine
calls exactly that and keeps the result; it reimplements none of it.

What the engine decides is where the two models come from:

* **the layout model** (``LAYOUT``: PP-DocLayoutV4 for the pipeline ``PaddleOCR-VL-1.8``) is the catalog's pin of its
  ONNX package (``submodel_weights``, from a preset's ``submodels``, else the catalog's newest pin), on ONNX Runtime
  like every PaddleX model of this package; Paddle Inference is not used;
* **the VLM** is served by a vLLM server the pipeline is attached to (``endpoint``; PaddleX's backend
  ``vllm-server``): ``VendorServer`` starts it on the preset's model pin, under the model's Hugging Face id, which
  is the name the engine asks for.

Every other setting is the pipeline configuration PaddleX ships (``paddlex/configs/pipelines/<pipeline>.yaml``:
the layout threshold and box merging, block merging, the request's sampling and token cap), but for the options
below. ``keep_labels`` takes region types off the list PaddleX leaves out of the Markdown (``IGNORED``: page
numbers, running heads and feet, footnotes, side notes; the VLM reads them either way).

The page's Markdown is the transcription's raw output, verbatim. Its text is that Markdown without the two things
PaddleX adds for display: a centred block (``<div style="text-align: center;">…</div>``) is its content, and a
picture's placeholder (an ``<img>`` of a crop PaddleX names after its box) becomes a picture region without lines
(``linecaster.engines.blocks.picture_placeholders``), its box on the page image. The blocks PaddleX parsed (label,
box, content, in reading order) are kept as the extension field ``paddleocr_vl__blocks``, and the page deformation
PP-DocLayoutV4 estimates as ``paddleocr_vl__warp_params`` where PaddleX reports it. From a wrapper around the
pipeline's client: the requests of the page (``regions``; ``paddleocr_vl__requests``), their prompt and completion
tokens, summed, how many stopped at the token cap (``paddleocr_vl__capped_regions``) and the time from the page's
first request to its last answer (``model_seconds``: the model's share of the step's ``seconds``, the rest its
layout model and the crops); ``finish_reason`` is ``length`` when a region's answer was cut off, else ``stop``. A
failed request is the page's error.

One page goes through the pipeline at a time (the server calls an engine serially); its regions are in flight
together (``max_concurrency``).
"""
from __future__ import annotations

import copy
import json
import re
import time
from typing import ClassVar

import numpy as np
from pydantic import BaseModel, ConfigDict, Field

from linecaster.data import Annotator, RawOutput, Source, Transcription

from linecaster_paddlex.compat import create_pipeline, paddle_image
from linecaster_paddlex.weights import catalog_weights, check, resolve

#: PaddleX's pipeline configuration -> its layout model and the Hugging Face id of its VLM
PIPELINES = {"PaddleOCR-VL-1.8": ("PP-DocLayoutV4", "PaddlePaddle/PaddleOCR-VL-1.8")}
#: the extension prefix of what the placeholders add
PREFIX = "paddleocr_vl"
#: a block PaddleX centres for display: its content is the text
CENTERED = re.compile(r"^<div style=\"text-align: center;\">(?P<content>.*)</div>$")
#: a picture's placeholder: the crop PaddleX would save, named after its box on the page image
PLACEHOLDER = re.compile(r"<img\s+src=\"imgs/img_in_\w+?_box_(?P<x1>\d+)_(?P<y1>\d+)_(?P<x2>\d+)_(?P<y2>\d+)\.\w+\""
                         r"[^<>]*>")
#: the region types PaddleX leaves out of a page's Markdown unless a preset keeps them (``markdown_ignore_labels``)
IGNORED = ("number", "footnote", "header", "header_image", "footer", "footer_image", "aside_text")


def pipeline_config(name: str, layout_dir: str | None, endpoint: str, model: str, keep_labels=(),
                    use_layout_deform: bool = False, use_chart_recognition: bool = False,
                    use_seal_recognition: bool = False, max_concurrency: int | None = None) -> dict:
    """PaddleX's configuration of pipeline ``name`` with the layout model from ``layout_dir`` (``None``: PaddleX's
    own download) and the VLM behind the vLLM server at ``endpoint`` (.../v1), asked for as ``model``."""
    from paddlex.inference import load_pipeline_config

    unknown = set(keep_labels) - set(IGNORED)
    if unknown:
        raise ValueError(f"keep_labels: {sorted(unknown)} are not among the region types PaddleX leaves out {IGNORED}")
    config = copy.deepcopy(load_pipeline_config(name))
    config.update(use_layout_deform=use_layout_deform, use_chart_recognition=use_chart_recognition,
                  use_seal_recognition=use_seal_recognition,
                  markdown_ignore_labels=[x for x in IGNORED if x not in keep_labels])
    config["SubModules"]["LayoutDetection"]["model_dir"] = layout_dir
    genai = {"backend": "vllm-server", "server_url": endpoint, "client_kwargs": {"model_name": model}}
    if max_concurrency is not None:
        genai["max_concurrency"] = max_concurrency
    config["SubModules"]["VLRecognition"]["genai_config"] = genai
    return config


def blocks_of(result) -> list[dict]:
    """The blocks PaddleX parsed for the page (``parsing_res_list``: label, box, content, order), JSON-ready."""
    data = result.json
    inner = data.get("res") if isinstance(data, dict) else None
    blocks = inner.get("parsing_res_list") if isinstance(inner, dict) else None
    return json.loads(json.dumps(blocks or [], ensure_ascii=False, default=str))


def markdown_of(result) -> str:
    """The page's Markdown as PaddleX assembled it."""
    md = result.markdown
    text = md.get("markdown_texts") if isinstance(md, dict) else md
    return str(text or "")


class PaddleOCRVLEngine:
    """linecaster engine for the recognition step: a whole page through PaddleX's PaddleOCR-VL pipeline (the layout
    model on ONNX Runtime, the VLM behind a vLLM server ``VendorServer`` starts), the page's Markdown as a text-only
    transcription and PaddleX's parsed blocks next to it."""

    engine_id: ClassVar[str] = "paddlex.recognition.paddleocr-vl.v1"
    step = "recognition"
    capabilities: ClassVar[dict] = {"unit": "page", "produces": ["regions", "lines", "text", "markdown"]}

    class Options(BaseModel):
        model_config = ConfigDict(extra="forbid")

        endpoint: str = Field("http://127.0.0.1:8000/v1", description="the vLLM server's .../v1 URL (on loopback), "
                                                                      "which serves the VLM's pin under the model's "
                                                                      "Hugging Face id")
        pipeline: str = Field("PaddleOCR-VL-1.8", description="PaddleX's pipeline configuration (PaddleOCR-VL-1.8: "
                                                              "PP-DocLayoutV4, then PaddleOCR-VL-1.8-0.9B)")
        device: str = Field("auto", description="the layout model's device: auto, cpu, cuda, tensorrt or coreml "
                                                "(ONNX Runtime providers)")
        keep_labels: tuple[str, ...] = Field((), description="region types kept in the page's Markdown among those "
                                                             "PaddleX leaves out (number, footnote, header, "
                                                             "header_image, footer, footer_image, aside_text)")
        use_layout_deform: bool = Field(False, description="rectify a page by the deformation PP-DocLayoutV4 "
                                                           "estimates before its regions are cropped (PaddleX's "
                                                           "default: off)")
        use_chart_recognition: bool = Field(False, description="read charts with the VLM (PaddleX's default: off, a "
                                                               "chart stays an image)")
        use_seal_recognition: bool = Field(False, description="read seals with the VLM (PaddleX's default: off, a "
                                                              "seal stays an image)")
        max_concurrency: int | None = Field(None, description="requests of one page in flight at most; None: "
                                                              "PaddleX's own")

    def __init__(self, endpoint: str = "http://127.0.0.1:8000/v1", pipeline: str = "PaddleOCR-VL-1.8",
                 device: str = "auto", keep_labels: tuple[str, ...] = (), use_layout_deform: bool = False,
                 use_chart_recognition: bool = False, use_seal_recognition: bool = False,
                 max_concurrency: int | None = None, weights: dict | None = None,
                 submodel_weights: dict[str, dict] | None = None):
        o = self.Options(endpoint=endpoint, pipeline=pipeline, device=device, keep_labels=keep_labels,
                         use_layout_deform=use_layout_deform, use_chart_recognition=use_chart_recognition,
                         use_seal_recognition=use_seal_recognition, max_concurrency=max_concurrency)
        if o.pipeline not in PIPELINES:
            raise ValueError(f"pipeline {o.pipeline!r}: not one of {sorted(PIPELINES)}")
        self.layout_name, self.name = PIPELINES[o.pipeline]
        unknown = set(o.keep_labels) - set(IGNORED)
        if unknown:
            raise ValueError(f"keep_labels: {sorted(unknown)} are not among the region types PaddleX leaves out "
                             f"{IGNORED}")
        unknown = set(submodel_weights or {}) - {self.layout_name}
        if unknown:
            raise ValueError(f"submodels: {sorted(unknown)} are not models of the pipeline ({self.layout_name})")
        check(self.layout_name, (submodel_weights or {}).get(self.layout_name))
        self.options, self.weights, self.submodel_weights = o, weights, submodel_weights or {}
        self.revision: str | None = weights["revision"] if weights else None
        self.layout_revision: str | None = None
        self.pipeline = None
        self._traces = False                       # whether the pipeline's client is wrapped (``_traced``)
        self._calls: list | None = None            # the requests of the page in the pipeline (one page at a time)

    @property
    def served_name(self) -> str:
        """The name the vLLM server serves the VLM under: the pin's Hugging Face id (``VendorServer``'s)."""
        source = (self.weights or {}).get("source") or {}
        return source.get("ref") or self.name

    def load(self) -> None:
        o = self.options
        w = self.submodel_weights.get(self.layout_name) or catalog_weights(self.layout_name)
        layout_dir, self.layout_revision = resolve(self.layout_name, w)
        config = pipeline_config(o.pipeline, layout_dir, o.endpoint, self.served_name, o.keep_labels,
                                 o.use_layout_deform, o.use_chart_recognition, o.use_seal_recognition,
                                 o.max_concurrency)
        self.pipeline = create_pipeline(config, o.device)       # attaches: fails when no server answers
        self._traced(self.pipeline)
        import paddlex

        self.version = paddlex.__version__

    def _traced(self, pipeline) -> None:
        """Record what each of a page's requests returned (finish reason, tokens); the answers go back unchanged.
        PaddleX's client keeps neither, so without its ``chat.completions.create`` nothing is recorded."""
        client = getattr(getattr(pipeline, "vl_rec_model", None), "genai_client", None)
        completions = getattr(getattr(getattr(client, "openai_client", None), "chat", None), "completions", None)
        inner = getattr(completions, "create", None)
        if inner is None:
            return
        engine, self._traces = self, True

        async def create(*args, **kwargs):
            started = time.perf_counter()
            answer = await inner(*args, **kwargs)
            calls = engine._calls
            if calls is not None:
                choice = (getattr(answer, "choices", None) or [None])[0]
                usage = getattr(answer, "usage", None)
                calls.append({"finish_reason": getattr(choice, "finish_reason", None),
                              "tokens": getattr(usage, "completion_tokens", None),
                              "prompt_tokens": getattr(usage, "prompt_tokens", None),
                              "started": started, "ended": time.perf_counter()})
            return answer

        completions.create = create

    def read(self, image: np.ndarray) -> tuple[object, list[dict] | None]:
        """PaddleX's result for the page image (an RGB array), and the requests it made (``None``: not traced)."""
        self._calls = [] if self._traces else None
        try:
            # the arguments paddleocr's PaddleOCRVL.predict passes: everything the configuration's, the crop's
            # shape by the layout's polygon where there is one
            results = list(self.pipeline.predict(paddle_image(image), layout_shape_mode="auto"))
        finally:
            calls, self._calls = self._calls, None
        if len(results) != 1:
            raise RuntimeError(f"PaddleX returned {len(results)} results for one page")
        return results[0], calls

    def __call__(self, image: np.ndarray, transcription: Transcription, **params) -> Transcription:
        result, calls = self.read(image)
        warp = None
        try:
            warp = result.get("layout_det_res", {}).get("warp_params")
        except Exception:  # noqa: BLE001 - an extra of some PaddleX results, never the page's error
            warp = None
        return self.transcription(markdown_of(result), blocks_of(result), calls, transcription, warp)

    def transcription(self, markdown: str, blocks: list[dict], calls: list[dict] | None = None,
                      given: Transcription | None = None, warp=None) -> Transcription:
        """The page's transcription from PaddleX's Markdown and blocks and the requests that made them, made anew for
        ``given`` (the one the engine was called with, whose source it keeps)."""
        o = self.options
        capped = sum(1 for c in calls or [] if c.get("finish_reason") == "length")
        tokens = sum(int(c.get("tokens") or 0) for c in calls or []) if calls is not None else None
        finish = ("length" if capped else "stop") if calls is not None else None
        source = given.source.model_copy(deep=True) if given is not None else Source()
        source.format = source.format or "text"
        extensions = {"paddleocr_vl__blocks": blocks}
        if calls is not None:
            extensions.update(paddleocr_vl__requests=len(calls), paddleocr_vl__capped_regions=capped)
        if warp is not None:
            extensions["paddleocr_vl__warp_params"] = json.loads(json.dumps(warp, default=float))
        t = Transcription(source=source, **extensions)
        measurements = {}
        if calls is not None:
            prompt = sum(int(c.get("prompt_tokens") or 0) for c in calls)
            measurements = {"prompt_tokens": prompt, "completion_tokens": tokens, "finish_reason": finish,
                            "regions": len(calls)}
            timed = [c for c in calls if "started" in c]
            if timed:                             # the model's share of the page's time: first request to last answer
                measurements["model_seconds"] = round(max(c["ended"] for c in timed) - min(c["started"] for c in timed), 4)
        a = t.add_annotator(Annotator(
            kind="model", step=self.step, name=self.name, engine=self.engine_id, revision=self.revision,
            backend=f"paddlex {getattr(self, 'version', None)} {o.pipeline} (onnxruntime, vLLM {o.endpoint})",
            settings={"pipeline": o.pipeline, "layout": self.layout_name, "layout_revision": self.layout_revision,
                      "keep_labels": list(o.keep_labels), "use_layout_deform": o.use_layout_deform,
                      "use_chart_recognition": o.use_chart_recognition,
                      "use_seal_recognition": o.use_seal_recognition},
            measurements=measurements))
        out = t.add_output(RawOutput(annotator=a, content=markdown, finish_reason=finish, completion_tokens=tokens,
                                     prompt_tokens=measurements.get("prompt_tokens")))
        from linecaster.engines.api import picture_placeholders

        text = "\n".join(m.group("content") if (m := CENTERED.match(line)) else line for line in markdown.split("\n"))
        return picture_placeholders(t, a, out, PLACEHOLDER, PREFIX, None, text=text)
