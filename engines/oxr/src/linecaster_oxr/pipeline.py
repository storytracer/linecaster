"""OXR's whole-page product as its makers' code runs it, without their image: the page pipeline of ``somark-oxr``
(github.com/SoMarkAI/OXR at ``linecaster_oxr.source.COMMIT``) called in the engine's process, its D-FINE layout
model loaded there too, and the OXR model behind a vLLM server the engine is attached to (``endpoint``:
``VendorServer`` starts it on the preset's model pin).

The makers' image runs three services on fixed ports: vLLM, the layout service and an API that calls both. Here
the same code runs with one server and no port of its own:

* **the pipeline** is ``oxr.pipeline.orchestrator.process_document``, called with the arguments the API's route
  ``POST /v1/parse/sync`` gives it for a request without ``feature_config``, ``extra`` or ``element_formats``
  (the route's own defaults, ``oxr.server.routes.ParseRequestOptions``): page headers and footers dropped,
  temperature 0, top_p 1, repetition penalty 1.0. The layout thresholds, the crops, the prompts, the 8,192 tokens a
  region may take, the second reading of a region that used them all, the reading-order request, the clean-up of
  overlapping blocks and the Markdown and JSON assembly are that function's;
* **the layout service** is the makers' own application (``dfine_la.api``, fetched and checked by
  ``linecaster_oxr.source``), called by the makers' own client through an in-process transport
  (``httpx.ASGITransport``) instead of a port: the request and the answer are the ones their two processes exchange.
  It loads ``layout_analysis/last.pth`` of the model pin with the makers' settings (FP16 on CUDA, a CUDA graph);
* **the model's server** is told by the pipeline's own settings (``oxr.config.settings``): ``endpoint`` and the
  name the server serves the pin under, the model's Hugging Face id (the makers serve it as ``oxr``).

Every other setting is the package's default, which the image runs with too (16 region requests of a page in flight,
120 s a request, 2 attempts).

One function of the makers' is replaced: ``postprocess_picture`` writes each picture's crop under
``outputs/<file name>/imgs/`` in the working folder and links it in the Markdown; ``picture_link`` writes the same
link and no file (a task's working folder is not the engine's to write to, and nothing reads the crops).

The page goes in as the makers' API receives it from linecaster's client of their service: RGB, a lossless PNG at
its own size, named ``page.png``. The answer's Markdown is the transcription's raw output, verbatim; its blocks
(JSON: type, box, content, format), the warnings and the pipeline's time are kept next to it (the extension fields
``oxr__blocks_json``, ``oxr__warnings``, ``oxr__processing_ms``). The page's text is the Markdown without the links
of its pictures (``![](outputs/page/imgs/0_13.png)``): each is a picture region without lines
(``linecaster.engines.api.picture_placeholders``), its box that of the block whose content is the link, on the page
image; a link no block holds is a region without a box. A pipeline that fails (a region that could not be read after
the makers' attempts, a layout answer it refuses) is the page's error, with the pipeline's own message.
"""
from __future__ import annotations

import asyncio
import io
import json
import os
import re
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path
from typing import ClassVar

import numpy as np
from PIL import Image
from pydantic import BaseModel, ConfigDict, Field

from linecaster.data import Annotator, RawOutput, Source, Transcription

from linecaster_oxr import source

#: the catalog's model of the pipeline's weights (the OXR model and the layout model, one repository)
MODEL = "oxr-1.0"
#: the layout model's files in the model repository
LAYOUT_WEIGHTS = "layout_analysis/last.pth"
#: the extension prefix of what the picture links add
PREFIX = "oxr"
#: the link the pipeline writes for a picture's crop
PICTURE_LINK = re.compile(r"!\[[^\]\n]*\]\((?:[^)\s]*/)?imgs/[^)\s]*\)")
#: the name the page is given, as linecaster's client of the makers' API named its upload (the picture links hold it)
FILE_NAME = "page.png"
#: zlib's level for the page's PNG: lossless at any level, so the pipeline decodes the same pixels; 1 is the fastest
PNG_LEVEL = 1


def picture_boxes(blocks_json) -> dict[str, list[float]]:
    """The picture links of the answer's blocks, each with its block's box (``[x1, y1, x2, y2]`` on the page image):
    the first block whose content holds the link."""
    found: dict[str, list[float]] = {}
    pages = (blocks_json or {}).get("pages") if isinstance(blocks_json, dict) else None
    for page in pages or []:
        for block in page.get("blocks") or []:
            box, content = block.get("bbox"), block.get("content")
            if isinstance(content, str) and isinstance(box, list) and len(box) == 4:
                for link in PICTURE_LINK.findall(content):
                    found.setdefault(link, [float(v) for v in box])
    return found


def picture_link(block, image, file_name: str, page_num: int):
    """The makers' ``oxr.pipeline.postprocess.picture_postprocess.postprocess_picture`` without the file: the block
    gets the link to where that function would have written the picture's crop (``image``), and nothing is
    written."""
    from oxr.config.settings import settings
    from oxr.pipeline.models import ContentFormat

    base_name = os.path.splitext(os.path.basename(file_name))[0]
    path = os.path.join(settings.pipeline.image_output_dir, base_name, "imgs", f"{page_num}_{block.idx}.png")
    block.content = f"![]({path})"
    block.format = ContentFormat.MARKDOWN
    return block


def png(image) -> bytes:
    """The page image (an RGB array) as a lossless PNG, at its own size."""
    buf = io.BytesIO()
    Image.fromarray(np.asarray(image, dtype=np.uint8)).convert("RGB").save(buf, format="PNG", compress_level=PNG_LEVEL)
    return buf.getvalue()


class OxrRecognitionEngine:
    """linecaster engine for the recognition step: a whole page through OXR's page pipeline (D-FINE layout, the OXR
    model per region and for the reading order, the makers' assembly), the makers' code in the engine's process,
    attached to a vLLM server that serves the pinned checkpoint (``VendorServer`` starts it). Returns the pipeline's
    Markdown verbatim as the raw output, its text as lines and its pictures as regions."""

    engine_id: ClassVar[str] = "oxr.recognition.v2"
    step = "recognition"
    capabilities: ClassVar[dict] = {"unit": "page", "produces": ["regions", "lines", "text", "markdown"]}

    class Options(BaseModel):
        model_config = ConfigDict(extra="forbid")

        endpoint: str = Field("http://127.0.0.1:8000/v1", description="the vLLM server's .../v1 URL (on loopback), "
                                                                      "which serves the pin under the model's "
                                                                      "Hugging Face id")
        output_formats: tuple[str, ...] = Field(("markdown", "json"), description="the formats asked of the "
                                                                                  "pipeline; the page's text is the "
                                                                                  "markdown")
        device: str = Field("cuda", description="where the layout model runs: cuda (the makers' setting: FP16, a "
                                                "CUDA graph), cpu (FP32) or auto (CUDA if available)")

    def __init__(self, endpoint: str = "http://127.0.0.1:8000/v1",
                 output_formats: tuple[str, ...] = ("markdown", "json"), device: str = "cuda",
                 weights: dict | None = None):
        o = self.Options(endpoint=endpoint, output_formats=tuple(output_formats), device=device)
        if o.device not in ("cuda", "cpu", "auto"):
            raise ValueError(f"device: {o.device!r} (cuda, cpu or auto)")
        if "markdown" not in o.output_formats or set(o.output_formats) - {"markdown", "json"}:
            raise ValueError(f"output_formats: {list(o.output_formats)} (markdown, and json or not)")
        self.options, self.weights = o, weights
        self.name = "SoMarkAI/OXR-1.0"
        self.revision: str | None = weights["revision"] if weights else None
        self.version: str | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._layout = None

    @property
    def served_name(self) -> str:
        """The name the vLLM server serves OXR under: the pin's Hugging Face id (``VendorServer``'s)."""
        ref = ((self.weights or {}).get("source") or {}).get("ref")
        return ref or self.name

    # ---------------------------------------------------------------------------------------------- loading
    def served(self) -> None:
        """Checks that the vLLM server at ``endpoint`` serves the model (``GET /models`` names it), as the makers'
        entrypoint does before it starts the pipeline."""
        url = f"{self.options.endpoint.rstrip('/')}/models"
        try:
            with urllib.request.urlopen(url, timeout=30) as r:
                names = [m.get("id") for m in json.load(r).get("data") or []]
        except (OSError, urllib.error.HTTPError, ValueError) as e:
            raise ConnectionError(f"no vLLM server answers at {url} ({type(e).__name__}: {e}): start it "
                                  "(VendorServer) or give its endpoint") from e
        if self.served_name not in names:
            raise ConnectionError(f"the server at {url} serves {names}, not {self.served_name!r}")

    def configure(self) -> None:
        """The pipeline's settings (``oxr.config.settings.settings``, the package's defaults) with what says where
        its two models are: the vLLM server and the name it serves, and the layout service inside this process (its
        URL is a name only, never opened: ``attach``)."""
        from oxr.config.settings import settings

        settings.oxr_model.url = self.options.endpoint.rstrip("/")
        settings.oxr_model.model_name = self.served_name
        settings.layout_analyze_model.url = "http://layout.in-process"

    def layout_settings(self, snapshot: str):
        """The layout service's settings: the pin's ``layout_analysis/last.pth`` (and the ``metadata.json`` beside
        it, which the service checks the weights against), ``device``, and the image's CUDA graph and parallel
        preprocessing."""
        from dfine_la.config import Settings

        return Settings(model_path=Path(snapshot, *LAYOUT_WEIGHTS.split("/")), device=self.options.device,
                        cuda_graph_enabled=True, parallel_preprocess=True)

    def layout_app(self, snapshot: str):
        """The makers' layout service (``dfine_la.api``, a FastAPI application) on the pin's layout model; its model
        loads when the application starts (``attach``)."""
        from dfine_la.api import create_app
        from dfine_la.runtime import ModelRuntime

        own = self.layout_settings(snapshot)
        return create_app(runtime_factory=lambda _from_environment: ModelRuntime(own))

    async def attach(self, app) -> None:
        """Start the layout application ``app`` in this process (its start-up, which loads the model) and give the
        pipeline the makers' client of it over an in-process transport, no socket; replace the pipeline's picture
        step (module docstring)."""
        import httpx
        from oxr.config.settings import settings
        from oxr.model.layout_client import LayoutAnalyzeClient
        from oxr.pipeline import layout, recognition
        from oxr.pipeline.postprocess import picture_postprocess

        if recognition.postprocess_picture not in (picture_postprocess.postprocess_picture, picture_link):
            raise RuntimeError("oxr.pipeline.recognition does not use the picture step this engine replaces")
        self._lifespan = app.router.lifespan_context(app)
        await self._lifespan.__aenter__()
        http = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=settings.layout_analyze_model.url,
                                 trust_env=False)
        layout.layout_client = LayoutAnalyzeClient(http_client=http)
        recognition.postprocess_picture = picture_link
        self._layout = app

    def start(self, app=None, snapshot: str | None = None) -> None:
        """The pipeline's own thread and event loop (its clients and its limit of requests in flight belong to one
        loop), the settings, and the layout service: ``app``, else the makers' on ``snapshot``."""
        self.configure()
        self._loop = asyncio.new_event_loop()
        threading.Thread(target=self._loop.run_forever, name="oxr-pipeline", daemon=True).start()

        async def begin():
            await self.attach(app if app is not None else self.layout_app(snapshot))

        asyncio.run_coroutine_threadsafe(begin(), self._loop).result()

    def close(self) -> None:
        """Stop the layout service and the pipeline's loop."""
        loop, self._loop = self._loop, None
        if loop is None:
            return

        async def end():
            from oxr.model.client import model_client
            from oxr.pipeline import layout

            await model_client.aclose()
            await layout.layout_client.aclose()
            await self._lifespan.__aexit__(None, None, None)

        try:
            asyncio.run_coroutine_threadsafe(end(), loop).result(30)
        finally:
            loop.call_soon_threadsafe(loop.stop)

    def load(self) -> None:
        """Fetches the model pin (every pinned file checked) and the makers' layout service code (its git tree id
        checked), loads the layout model, and checks that the vLLM server serves the model."""
        from importlib.metadata import version

        from linecaster.engines.api import hf_snapshot, weights_of

        if self.weights is None:
            self.weights = weights_of(MODEL)
            self.revision = self.weights["revision"]
        snapshot = str(hf_snapshot(self.weights))
        code = str(source.layout_code())
        if code not in sys.path:
            sys.path.append(code)
        self.installed_from()
        self.version = version("somark-oxr")
        self.start(snapshot=snapshot)
        self.served()

    @staticmethod
    def installed_from() -> str | None:
        """The URL ``somark-oxr`` was installed from, where its installation records one; a URL of the makers'
        repository at another commit than ``linecaster_oxr.source.COMMIT`` is a ``RuntimeError`` (the layout
        service's code is that commit's)."""
        from importlib.metadata import PackageNotFoundError, distribution

        try:
            record = distribution("somark-oxr").read_text("direct_url.json")
        except PackageNotFoundError:
            return None
        url = (json.loads(record).get("url") if record else None) or None
        if url and source.REPOSITORY.lower() in url.lower() and source.COMMIT not in url:
            raise RuntimeError(f"somark-oxr is installed from {url}, not from the commit {source.COMMIT[:12]} the "
                               "layout service's code is taken from")
        return url

    # ---------------------------------------------------------------------------------------------- reading
    def request_options(self):
        """What the makers' route makes of a request with these ``output_formats`` and no ``feature_config``,
        ``extra`` or ``element_formats`` (its own parsing, ``oxr.server.routes``): the pipeline's arguments and the
        answer's warnings."""
        from oxr.server.routes import _parse_request_options

        options, errors = _parse_request_options(list(self.options.output_formats), None, None, None)
        if errors or options is None:
            raise ValueError(f"the OXR pipeline refuses the request: {'; '.join(errors)}")
        return options

    async def _read(self, data: bytes) -> dict:
        from oxr.pipeline.orchestrator import process_document

        o = self.request_options()
        result = await process_document(data, FILE_NAME, o.output_formats, keep_header_footer=o.keep_header_footer,
                                        model_options=o.model_options, element_formats=o.element_formats)
        return {**result, "warnings": list(o.warnings)}

    def read(self, image) -> dict:
        """The pipeline's result for the page image (an RGB array): ``{"file_name", "outputs", "metadata"}``, with
        the ``warnings`` the makers' route answers with."""
        if self._loop is None:
            raise RuntimeError("the engine is not loaded")
        return asyncio.run_coroutine_threadsafe(self._read(png(image)), self._loop).result()

    def transcription(self, outputs: dict, given: Transcription | None = None, warnings: list | None = None,
                      processing_ms: int | None = None) -> Transcription:
        """The pipeline's ``outputs`` (``markdown``, ``json``) as the page's transcription, made anew for ``given``
        (the one the engine was called with, whose source it keeps); outputs without Markdown are a
        ``ValueError``."""
        from linecaster.engines.api import picture_placeholders

        raw = (outputs or {}).get("markdown")
        if not isinstance(raw, str):
            raise ValueError(f"the OXR pipeline answered without markdown: {sorted(outputs or {})}")
        o = self.options
        a = Annotator(kind="model", step=self.step, name=self.name, engine=self.engine_id, revision=self.revision,
                      backend=f"somark-oxr {self.version} (vLLM {o.endpoint})",
                      settings={"pipeline": f"{source.REPOSITORY.removeprefix('https://')}@{source.COMMIT}",
                                "output_formats": list(o.output_formats), "layout": LAYOUT_WEIGHTS,
                                "layout_device": o.device})
        s = given.source.model_copy(deep=True) if given is not None else Source(kind="produced")
        s.format = s.format or "text"
        t = Transcription(source=s, oxr__blocks_json=outputs.get("json"), oxr__warnings=list(warnings or []),
                          oxr__processing_ms=processing_ms)
        by = t.add_annotator(a)
        out = t.add_output(RawOutput(annotator=by, content=raw))
        boxes = picture_boxes(outputs.get("json"))
        return picture_placeholders(t, by, out, PICTURE_LINK, PREFIX, None, box_of=lambda m: boxes.get(m.group(0)))

    def __call__(self, image, transcription: Transcription, **params) -> Transcription:
        result = self.read(image)
        return self.transcription(result.get("outputs") or {}, transcription, warnings=result.get("warnings"),
                                  processing_ms=(result.get("metadata") or {}).get("processing_time_ms"))
