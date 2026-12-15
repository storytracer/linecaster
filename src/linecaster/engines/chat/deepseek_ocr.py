"""Adapter ``deepseek-ocr``: DeepSeek-OCR and DeepSeek-OCR-2 in grounded document mode (presets
``deepseek-ocr``, ``deepseek-ocr-2``, which differ only in the checkpoint).

* the ``dots`` request (image at full resolution, passthrough; then the prompt as a text part, the chat
  template inserting the image token), with the card's n-gram repetition guard: ``settings.vllm_xargs`` per
  request and ``settings.logits_processor`` registered at boot, last on the command line;
* no resolution mode is passed (no ``mm_processor_kwargs``), so vLLM's default applies: Gundam;
* ``skip_special_tokens`` false (in the preset's sampling), so the grounding tags survive in the completion.

The completion is stored verbatim as the raw output, grounding markup included: ``<|ref|>label<|/ref|><|det|>[[x0,
y0, x1, y1]]<|/det|>`` before each block, the box on a 0-999 grid. ``ground`` reads it into one region per block
(``linecaster.engines.blocks``), so no markup is in the text:

* **Labels** (``LABELS``): ``text`` a paragraph, ``title`` and ``sub_title`` headings (their level the ``#`` they
  start with), ``image`` a picture, ``figure_title`` and the other captions captions, ``table`` a table (its HTML
  read into a ``Table``), ``equation`` a formula (also a ``Formula``, without its ``\\[`` and ``\\]``); a label not
  listed is kept, classified ``other`` and counted.
* **Boxes**: a block with several boxes (a paragraph that runs over two columns) is one region over all of them, the
  boxes as written in ``deepseek__boxes``. ``place`` scales the 0-999 grid to the page image.
* **Faults**: text before the first block is lines without a region; markup that is not a block's (a cut-off
  ``<|det|>``) is taken out of the text and listed (``malformed``).

``strip_grounding`` gives the completion without its markup as one text.
"""
from __future__ import annotations

import re
from typing import Any, ClassVar

from linecaster.data.transcription import Transcription
from linecaster.engines import blocks as B
from linecaster.engines.chat.dots import DotsAdapter

#: the extension prefix of what ``ground`` adds
PREFIX = "deepseek"
#: the grid of the boxes the model writes (0-999), as ``linecaster.engines.blocks`` counts it
SCALE = 999
#: the model's labels -> content roles (``linecaster.data.policy.ROLES``); other labels: ``other``
LABELS = {"text": "paragraph", "title": "heading", "sub_title": "heading", "image": "picture",
          "figure_title": "caption", "image_caption": "caption", "table_caption": "caption", "table": "table",
          "equation": "formula", "formula": "formula", "header": "header", "footer": "footer",
          "page_number": "page_number", "footnote": "footnote", "table_footnote": "footnote",
          "image_footnote": "footnote", "list": "list_item", "reference": "reference", "code": "code"}
#: a block's first line: the label and its boxes
BLOCK_RE = re.compile(r"^\s*<\|ref\|>(?P<label>[^<]*)<\|/ref\|><\|det\|>\[(?P<boxes>.*)\]<\|/det\|>[ \t]?(?P<rest>.*)$")
_BOX = re.compile(r"\[\s*(\d+(?:\.\d+)?)\s*,\s*(\d+(?:\.\d+)?)\s*,\s*(\d+(?:\.\d+)?)\s*,\s*(\d+(?:\.\d+)?)\s*\]")
#: what is left of grounding markup in a line that is no block's first: whole spans, then single delimiters
_MARKUP = re.compile(r"<\|ref\|>.*?<\|/ref\|>|<\|det\|>.*?<\|/det\|>|<\|det\|>\[.*$|<\s*[|｜][^|｜]{0,40}[|｜]\s*>")

# the grounding markup: ref spans, det spans, stray delimiters, any other <|...|> markup
REF_SPAN_RE = re.compile(r"<\|ref\|>.*?<\|/ref\|>", re.DOTALL)
DET_SPAN_RE = re.compile(r"<\|det\|>.*?<\|/det\|>", re.DOTALL)
REF_RE = re.compile(r"<\|/?ref\|>")
RESIDUAL_MARKUP_RE = re.compile(r"<\s*[|｜][^|｜]{0,40}[|｜]\s*>")


def strip_grounding(raw: str) -> str:
    """The text without grounding: stripped, ref spans (with their labels), det spans and stray
    delimiters removed, runs of blank lines collapsed, stripped; surviving ``<|...|>`` markup raises."""
    text = REF_SPAN_RE.sub("", raw.strip())
    text = DET_SPAN_RE.sub("", text)
    text = REF_RE.sub("", text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if residue := RESIDUAL_MARKUP_RE.findall(text):
        raise ValueError(f"unhandled grounding markup survived strip: {residue[:5]}")
    return text


def ground(t: Transcription, annotator: int, output: int) -> Transcription:
    """``t`` with what its raw output ``output`` (a grounded completion) holds (module docstring), by ``annotator``,
    boxes on the 0-999 grid."""
    found: list[B.Block] = [B.Block("", None, None)]           # text before the first block
    malformed: list[str] = []
    for text in t.outputs[output].content.split("\n"):
        m = BLOCK_RE.match(text)
        boxes = [[float(v) for v in b] for b in _BOX.findall(m.group("boxes"))] if m else []
        boxes = [b for b in boxes if all(v <= SCALE for v in b) and b[0] <= b[2] and b[1] <= b[3]]
        if boxes:
            label = m.group("label").strip()
            box = [min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes),
                   max(b[3] for b in boxes)]
            fields = {"deepseek__boxes": boxes} if len(boxes) > 1 else {}
            found.append(B.Block(label, LABELS.get(label), box, [m.group("rest")] if m.group("rest").strip() else [],
                                 fields=fields))
            continue
        if _MARKUP.search(text):
            malformed.append(text)
            text = _MARKUP.sub("", text)
            if not text.strip():
                continue
        found[-1].lines.append(text)
    for b in found:
        content = "\n".join(B.trim(b.lines)).strip()
        if b.role == "table" and "<table" in content:
            b.table = content
        elif b.role == "formula" and content:
            b.formula = content.removeprefix("\\[").removesuffix("\\]").removeprefix("$$").removesuffix("$$").strip()
        elif b.role == "picture":
            b.description = ("description", content, "markdown")
    if not B.trim(found[0].lines):
        found.pop(0)
    return B.add_blocks(t, annotator, output, found, PREFIX, SCALE, malformed)


class DeepSeekOCRAdapter(DotsAdapter):
    adapter: ClassVar[str] = "deepseek-ocr"

    def parse(self, body: dict, backend: str | None = None) -> Transcription:
        """The grounded transcription (``ground``), boxes on the 0-999 grid until ``place``."""
        return ground(self.begin(body, backend), 0, 0)

    def grounding(self, t: Transcription) -> dict | None:
        return getattr(t, f"{PREFIX}__grounding", None)

    def place(self, t: Transcription, width: int, height: int) -> Transcription:
        return B.place(t, PREFIX, width, height)

    def settings(self) -> dict[str, Any]:
        return {**super().settings(), "resolution": "vLLM default (Gundam)",
                "logits_processor": self.logits_processor, "vllm_xargs": dict(self.config["vllm_xargs"])}
