"""Adapter ``qianfan-ocr``: baidu/Qianfan-OCR (preset ``qianfan-ocr``).

* message = the page image, then ``settings.prompt`` (image before text, the card's order);
* the image bytes sent as they are, no resize and no conversion, with the media type sniffed from the
  magic bytes (JPEG, PNG, TIFF, WebP; anything else is an error): the processor
  tiles and RGB-converts itself;
* ``settings.chat_template_kwargs`` with every request (Layout-as-Thought off);
* a no-repeat n-gram guard where the preset names one (``NoRepeatGuard``: linecaster's addition, not the card's).

The completion is stored verbatim as the raw output. Its text is the Markdown without the placeholders the model
writes for pictures and charts (``![image](<box>[[<COORD_x1>, <COORD_y1>, <COORD_x2>, <COORD_y2>]]</box>)``, the box
on a 0-1000 grid): each becomes a picture or chart region without lines
(``linecaster.engines.blocks.picture_placeholders``), which ``place`` puts on the page image.
"""
from __future__ import annotations

import base64
import re
from typing import Any, ClassVar

from linecaster.data.transcription import Transcription
from linecaster.engines import blocks as B
from linecaster.engines.chat import ChatAdapter, NoRepeatGuard

#: the extension prefix of what ``parse`` adds
PREFIX = "qianfan"
#: the grid of a placeholder's box
SCALE = 1000
#: a picture or chart placeholder, as the model writes it
PLACEHOLDER = re.compile(r"!\[(?P<label>[^\]\n]*)\]\(<box>\[\[<COORD_(?P<x1>\d+)>,\s*<COORD_(?P<y1>\d+)>,\s*"
                         r"<COORD_(?P<x2>\d+)>,\s*<COORD_(?P<y2>\d+)>\]\]</box>\)")
#: a placeholder's label -> content role; other labels: ``picture``
LABELS = {"image": "picture", "chart": "chart"}

#: magic bytes -> media type (WebP checked separately)
MAGIC = (
    (b"\xff\xd8\xff", "image/jpeg"),
    (b"\x89PNG\r\n\x1a\n", "image/png"),
    (b"II*\x00", "image/tiff"),
    (b"MM\x00*", "image/tiff"),
)


def sniff_mime(raw: bytes) -> str:
    """The media type of an encoded image from its magic bytes."""
    for prefix, mime in MAGIC:
        if raw.startswith(prefix):
            return mime
    if raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        return "image/webp"
    raise ValueError(f"unrecognized image magic bytes: {raw[:8]!r}")


class QianfanOCRAdapter(NoRepeatGuard, ChatAdapter):
    adapter: ClassVar[str] = "qianfan-ocr"

    @property
    def chat_template_kwargs(self) -> dict[str, Any]:
        return dict(self.config.get("chat_template_kwargs") or {})

    def request(self, image: bytes) -> dict:
        from linecaster.images import drop_damaged_png_chunks

        image = drop_damaged_png_chunks(image)            # the server's decoder refuses a damaged PNG chunk too
        url = f"data:{sniff_mime(image)};base64," + base64.b64encode(image).decode()
        return {
            "model": self.served_name,
            "messages": [{"role": "user", "content": [
                {"type": "image_url", "image_url": {"url": url}},
                {"type": "text", "text": self.prompt},
            ]}],
            **self.sampling,
            "chat_template_kwargs": self.chat_template_kwargs,
            **self.guard_fields(),
        }

    def parse(self, body: dict, backend: str | None = None) -> Transcription:
        """The completion's lines without its picture and chart placeholders, which become regions (boxes on the
        0-1000 grid until ``place``)."""
        return B.picture_placeholders(self.begin(body, backend), 0, 0, PLACEHOLDER, PREFIX, SCALE, LABELS)

    def grounding(self, t: Transcription) -> dict | None:
        return getattr(t, f"{PREFIX}__grounding", None)

    def place(self, t: Transcription, width: int, height: int) -> Transcription:
        return B.place(t, PREFIX, width, height)

    def settings(self) -> dict[str, Any]:
        return {**super().settings(), "prompt": self.prompt, "chat_template_kwargs": self.chat_template_kwargs,
                "image": {"resize": None, "bytes": "as received, media type sniffed"}, **self.guard_settings()}
