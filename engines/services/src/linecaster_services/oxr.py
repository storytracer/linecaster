"""OXR's whole-page product: the vendor's all-in-one service (an image built from SoMarkAI/OXR's
``docker/Dockerfile.allinone``: vLLM with the OXR model on port 8080, the D-FINE layout service on 8081, the ``oxr``
API on 8000), one page per request.

The engine sends the page as RGB, lossless PNG at its own size (the layout model
resizes as it needs), as the file of a multipart ``POST /v1/parse/sync`` with ``api_key`` and one
``output_formats`` field per format (markdown and json, as the vendor's README asks; httpx's encoding of a list).
No ``feature_config`` or ``element_formats`` are sent, so the vendor's defaults apply (page headers and footers
dropped). The API answers 200 with a non-zero ``code`` when the pipeline fails: that is the page's error. The
answer's Markdown is the transcription's raw output, verbatim; its blocks (JSON: type, box, content, format),
warnings and processing time are kept next to it (the extension fields ``oxr__blocks_json``, ``oxr__warnings``,
``oxr__processing_ms``). The page's text is the Markdown without the links the service writes for the crops of its
pictures (``![](outputs/page/imgs/0_13.png)``): each is a picture region without lines
(``linecaster.engines.api.picture_placeholders``), its box that of the block whose content is the link, on the page
image; a link no block holds is a region without a box. The service reports no finish reason and no token counts.

No preset of the catalog names this engine: ``oxr-1.0`` runs the same pipeline without the vendor's image, in the
package ``linecaster-oxr`` (``oxr.recognition.v2``). The client stays for a preset of one's own that names a service
which runs already.
"""
from __future__ import annotations

import re
from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field

from linecaster.data import Annotator, Transcription

from linecaster_services import http
from linecaster_services.page import png, rgb, text_source


#: the extension prefix of what the picture links add
PREFIX = "oxr"
#: the link the service writes for a picture's crop
PICTURE_LINK = re.compile(r"!\[[^\]\n]*\]\((?:[^)\s]*/)?imgs/[^)\s]*\)")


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


class OxrRecognitionEngine:
    """linecaster engine for the recognition step: a whole page through OXR's all-in-one service (D-FINE layout,
    the OXR VLM per region and its reading order, the vendor's assembly), behind its HTTP API. The service runs in
    the vendor's image (``VendorServer`` starts it); the engine is its client, in the pipeline's process."""

    engine_id: ClassVar[str] = "oxr.recognition.v1"
    step = "recognition"
    capabilities: ClassVar[dict] = {"unit": "page", "produces": ["regions", "lines", "text", "markdown"]}
    route: ClassVar[str] = "/v1/parse/sync"

    class Options(BaseModel):
        model_config = ConfigDict(extra="forbid")

        endpoint: str = Field("http://127.0.0.1:8000", description="the API's base URL (the vendor image's port "
                                                                   "8000, on loopback)")
        output_formats: tuple[str, ...] = Field(("markdown", "json"), description="the formats asked for; the "
                                                                                  "page's text is the markdown")
        timeout: float = Field(1800.0, description="seconds a page's request may take")

    def __init__(self, endpoint: str = "http://127.0.0.1:8000", output_formats: tuple[str, ...] = ("markdown", "json"),
                 timeout: float = 1800.0, weights: dict | None = None):
        o = self.Options(endpoint=endpoint, output_formats=tuple(output_formats), timeout=timeout)
        self.options, self.weights = o, weights
        self.name = "SoMarkAI/OXR-1.0"
        self.revision: str | None = weights["revision"] if weights else None

    def load(self) -> None:
        """Checks that the API answers (``GET /docs``, served once both model services are ready)."""
        status = http.get(f"{self.options.endpoint.rstrip('/')}/docs")
        if status != 200:
            raise ConnectionError(f"OXR's API at {self.options.endpoint} does not answer /docs (status {status}): "
                                  "start it (VendorServer) or give its endpoint")

    def request(self, image) -> tuple[dict, dict]:
        """The form fields and files for one page (an RGB array)."""
        fields = {"api_key": "dummy", "output_formats": list(self.options.output_formats)}
        return fields, {"file": ("page.png", png(rgb(image)), "image/png")}

    def parse(self, body: dict, given: Transcription | None = None) -> Transcription:
        """The API's answer as the page's transcription, made anew for ``given`` (the one the engine was called with,
        whose source it keeps); a failed pipeline (``code`` not 0, or an ``error``) and an
        answer without Markdown are errors."""
        data = body.get("data") or {}
        if body.get("code") != 0 or data.get("error"):
            raise http.ServiceError(f"OXR parse failed: code={body.get('code')} message={body.get('message')!r} "
                                    f"error={data.get('error')!r}")
        outputs = ((data.get("result") or {}).get("outputs")) or {}
        raw = outputs.get("markdown")
        if not isinstance(raw, str):
            raise http.ServiceError(f"OXR answered without markdown: {sorted(outputs)}")
        o = self.options
        a = Annotator(kind="model", step=self.step, name=self.name, engine=self.engine_id, revision=self.revision,
                      backend=f"OXR all-in-one service ({o.endpoint})",
                      settings={"route": self.route, "output_formats": list(o.output_formats)})
        from linecaster.data import RawOutput
        from linecaster.engines.api import picture_placeholders

        t = Transcription(source=text_source(given), oxr__blocks_json=outputs.get("json"),
                          oxr__warnings=body.get("warnings") or [],
                          oxr__processing_ms=(data.get("metadata") or {}).get("processing_time_ms"))
        by = t.add_annotator(a)
        out = t.add_output(RawOutput(annotator=by, content=raw))
        boxes = picture_boxes(outputs.get("json"))
        return picture_placeholders(t, by, out, PICTURE_LINK, PREFIX, None, box_of=lambda m: boxes.get(m.group(0)))

    def __call__(self, image, transcription: Transcription, **params) -> Transcription:
        o = self.options
        fields, files = self.request(image)
        return self.parse(http.post_form(f"{o.endpoint.rstrip('/')}{self.route}", fields, files, o.timeout),
                          transcription)
