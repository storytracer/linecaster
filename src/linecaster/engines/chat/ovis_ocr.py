"""Adapter ``ovis-ocr``: OvisOCR2 and OvisOCR3 (presets ``ovisocr2``, ``ovisocr3``: the same request with the
checkpoint and the prompt of each card).

* message = the page image, then ``settings.prompt`` as a text part (OvisOCR2's starts with a newline,
  the server recipe's; OvisOCR3's is the repo's ``prompts/document_markdown.txt``, the same text without it);
* the image RGB-converted, downscaled with LANCZOS to at most ``settings.image.max_pixels`` (sides
  ``int(w * s)``, ``int(h * s)`` with ``s = sqrt(max / (w * h))``), never upscaled, then JPEG at
  ``settings.image.jpeg_quality`` (every image, also when it fits): ``encode_jpeg``, shared with Qwen3.5;
* ``settings.chat_template_kwargs`` with every request (thinking off);
* a no-repeat n-gram guard where the preset names one (``NoRepeatGuard``: ``ovisocr3``, linecaster's addition, not
  the card's).

The completion is stored verbatim as the raw output. Its text is the Markdown without the picture placeholders
the prompt asks for (``<img src="images/bbox_{left}_{top}_{right}_{bottom}.jpg" />``, the box scaled to 0-1000):
each becomes a picture region without lines (``linecaster.engines.blocks.picture_placeholders``), which ``place``
puts on the page image.
"""
from __future__ import annotations

import base64
import io
import math
import re
from typing import Any, ClassVar

from linecaster.data.transcription import Transcription
from linecaster.engines import blocks as B
from linecaster.engines.chat import ChatAdapter, NoRepeatGuard, data_url

#: the extension prefix of what ``parse`` adds
PREFIX = "ovis"
#: the grid of a placeholder's box
SCALE = 1000
#: a picture placeholder, as the prompt asks for it
PLACEHOLDER = re.compile(r"<img\s+src=[\"']images/bbox_(?P<x1>\d+)_(?P<y1>\d+)_(?P<x2>\d+)_(?P<y2>\d+)\.jpg[\"']\s*/?>")


def encode_jpeg(image: bytes, max_pixels: int, quality: int) -> tuple[str, tuple[int, int]]:
    """RGB, downscaled to ``max_pixels`` area if larger (LANCZOS), JPEG at
    ``quality``; base64 and the size."""
    from PIL import Image

    from linecaster.images.pixels import rgb_image

    img = rgb_image(image)
    w, h = img.size
    if w * h > max_pixels:
        scale = math.sqrt(max_pixels / (w * h))
        img = img.resize((int(w * scale), int(h * scale)), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=quality)
    return base64.b64encode(buf.getvalue()).decode(), img.size


class OvisOCRAdapter(NoRepeatGuard, ChatAdapter):
    adapter: ClassVar[str] = "ovis-ocr"

    @property
    def max_pixels(self) -> int:
        return int(self.config["image"]["max_pixels"])

    @property
    def jpeg_quality(self) -> int:
        return int(self.config["image"]["jpeg_quality"])

    @property
    def chat_template_kwargs(self) -> dict[str, Any]:
        return dict(self.config.get("chat_template_kwargs") or {})

    def request(self, image: bytes) -> dict:
        b64, _ = encode_jpeg(image, self.max_pixels, self.jpeg_quality)
        return {
            "model": self.served_name,
            "messages": [{"role": "user", "content": [data_url("image/jpeg", b64), {"type": "text", "text": self.prompt}]}],
            **self.sampling,
            "chat_template_kwargs": self.chat_template_kwargs,
            **self.guard_fields(),
        }

    def parse(self, body: dict, backend: str | None = None) -> Transcription:
        """The completion's lines without its picture placeholders, which become picture regions (boxes on the
        0-1000 grid until ``place``)."""
        return B.picture_placeholders(self.begin(body, backend), 0, 0, PLACEHOLDER, PREFIX, SCALE)

    def grounding(self, t: Transcription) -> dict | None:
        return getattr(t, f"{PREFIX}__grounding", None)

    def place(self, t: Transcription, width: int, height: int) -> Transcription:
        return B.place(t, PREFIX, width, height)

    def settings(self) -> dict[str, Any]:
        return {**super().settings(), "prompt": self.prompt, "chat_template_kwargs": self.chat_template_kwargs,
                "image": {"format": "jpeg", "quality": self.jpeg_quality, "max_pixels": self.max_pixels,
                          "resize": "down only, LANCZOS"}, **self.guard_settings()}
