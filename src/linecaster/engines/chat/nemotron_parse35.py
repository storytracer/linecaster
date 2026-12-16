"""Adapter ``nemotron-parse``: NVIDIA's Nemotron Parse generation contract (preset ``nemotron-3.5-parse``).

* message = ``settings.prompt`` (the control-token prompt) as a text part FIRST, then the page image (the
  vendor client's order);
* the image RGB-converted at its original size, PNG (the server-side processor fits it itself, so a
  client-side resize would resample twice);
* the architecture is not in vLLM's registry: NVIDIA serves it through a vLLM general plugin shipped in the
  model repo. ``serve_setup`` installs it into the vLLM image's own Python before ``vllm serve``: the files
  ``options.plugin_patterns`` from the model repo at the pinned revision, NVIDIA's inference constraints without
  their own ``nemotron-parse`` line, and a check that vLLM is still the preset's version. Since it installs into
  the server (``setup_installs``), the server is built by uv in an environment of its own wherever it runs, a
  Job's image included: NVIDIA's constraints (torch 2.11.0) do not fit an image's own torch.

The completion is stored verbatim as the raw output: a stream of blocks, each ``<x_..><y_..>content<x_..><y_..>
<class_..>`` with the corners of its box as fractions of the page. ``ground`` reads it into one region per block
(``linecaster.engines.blocks``), so no markup is in the text:

* **Labels** (``LABELS``): the class is the region's label; ``Title`` and ``Section-header`` are headings,
  ``Page-header`` and ``Page-footer`` page furniture, ``TOC`` entries of a table of contents; a class not listed is
  kept, classified ``other`` and counted.
* **Tables** come as LaTeX ``tabular``: read into the region's ``Table`` (``tabular_table``: rows at ``\\\\``,
  cells at ``&``, ``\\multicolumn`` and ``\\multirow`` as spans), the lines stay as the model wrote them. A
  ``Formula`` block's content is also the region's ``Formula``.
* **Pictures and charts**: the text the model read inside a picture is the picture region's lines; a chart's
  content (its type, axes and the data read off it) is generated, a ``Description`` of kind ``data``.
* **Boxes** are kept as written in ``nemotron__box`` and counted on a 0-1000 grid until ``place``.
* **Faults**: text outside a block is lines without a region, coordinate and class tokens in it taken out and
  listed (``malformed``): a block cut off at ``max_tokens`` ends that way.

``to_markdown`` renders a completion with the vendor's ``nemotron_parse.postprocessing.render_markdown`` from the
model repo, then ``strip_underscore_emphasis``; ``parse`` does not call it, because it imports code from the model
repo.
"""
from __future__ import annotations

import re
from typing import Any, ClassVar

from linecaster.data.transcription import Cell, Table, Transcription
from linecaster.engines import blocks as B
from linecaster.engines.chat import ChatAdapter, data_url, png_bytes

#: the extension prefix of what ``ground`` adds
PREFIX = "nemotron"
#: the grid the boxes are counted on until ``place`` (the model writes fractions of the page)
SCALE = 1000
#: the model's classes -> content roles (``linecaster.data.policy.ROLES``); other classes: ``other``
LABELS = {"Text": "paragraph", "Title": "title", "Section-header": "heading", "List-item": "list_item",
          "Page-header": "header", "Page-footer": "footer", "Caption": "caption", "Footnote": "footnote",
          "Picture": "picture", "Table": "table", "Formula": "formula", "TOC": "toc_entry", "Chart": "chart",
          "Bibliography": "reference", "Code": "code"}
#: one block: its top-left corner, its content, its bottom-right corner and its class
#: (the content holds no coordinate or class token: a corner the model left without its block is no block's start)
BLOCK_RE = re.compile(r"<x_(?P<x1>[\d.]+)><y_(?P<y1>[\d.]+)>(?P<content>(?:(?!<[xy]_[\d.]*>|<class_).)*?)"
                      r"<x_(?P<x2>[\d.]+)><y_(?P<y2>[\d.]+)><class_(?P<label>[^<>]+)>", re.DOTALL)
_TOKEN = re.compile(r"<(?:x|y)_[\d.]*>?|<class_[^<>]*>?")
_TABULAR = re.compile(r"\\begin\{tabular\}(?:\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\})?(?P<body>.*?)\\end\{tabular\}", re.DOTALL)
_RULE = re.compile(r"\\(?:hline|toprule|midrule|bottomrule)\b|\\(?:cline|cmidrule)(?:\([^)]*\))?\{[^{}]*\}")
_MULTI = re.compile(r"^\\multi(?P<what>column|row)\{(?P<n>\d+)\}\{[^{}]*\}\{(?P<text>.*)\}$", re.DOTALL)
_CELL_SEP = re.compile(r"(?<!\\)&")
_ROW_SEP = re.compile(r"\\\\(?:\[[^\]]*\])?")


def tabular_table(latex: str) -> Table | None:
    """The first LaTeX ``tabular`` in ``latex`` as a table: rows at ``\\\\``, cells at ``&``, rules left out,
    ``\\multicolumn{n}`` and ``\\multirow{n}`` as column and row spans (a cell goes to the first column its row
    leaves free), ``\\mbox{}`` empty, escaped ``& % $ # _`` as the characters. None without a ``tabular`` or a
    cell."""
    m = _TABULAR.search(latex)
    if m is None:
        return None
    taken: set[tuple[int, int]] = set()
    cells: list[Cell] = []
    rows = [r for r in (_RULE.sub("", row).strip() for row in _ROW_SEP.split(m.group("body"))) if r]
    for r, row in enumerate(rows):
        c = 0
        for part in _CELL_SEP.split(row):
            text, rs, cs = part.strip(), 1, 1
            while (mm := _MULTI.match(text)) is not None:      # a multirow inside a multicolumn, or the reverse
                if mm.group("what") == "column":
                    cs = max(1, int(mm.group("n")))
                else:
                    rs = max(1, int(mm.group("n")))
                text = mm.group("text").strip()
            while (r, c) in taken:
                c += 1
            taken.update((r + i, c + j) for i in range(rs) for j in range(cs))
            text = re.sub(r"\\([&%$#_])", r"\1", text.replace("\\mbox{}", ""))
            cells.append(Cell(start_row=r, end_row=r + rs, start_col=c, end_col=c + cs, text=" ".join(text.split())))
            c += cs
    if not cells:
        return None
    return Table(annotator=0, target="", num_rows=max(x.end_row for x in cells),
                 num_cols=max(x.end_col for x in cells), cells=cells)


def ground(t: Transcription, annotator: int, output: int) -> Transcription:
    """``t`` with what its raw output ``output`` (a block stream) holds (module docstring), by ``annotator``, boxes on
    the 0-1000 grid."""
    raw = t.outputs[output].content
    found: list[B.Block] = []
    malformed: list[str] = []

    def outside(text: str) -> None:
        if tokens := _TOKEN.findall(text):
            malformed.extend(tokens)
            text = _TOKEN.sub("", text)
        if text.strip():
            found.append(B.Block("", None, None, text.split("\n")))

    end = 0
    for m in BLOCK_RE.finditer(raw):
        outside(raw[end:m.start()])
        end = m.end()
        label, content = m.group("label"), m.group("content")
        try:
            written = [float(m.group(k)) for k in ("x1", "y1", "x2", "y2")]
        except ValueError:
            written = []
        if len(written) != 4 or not all(0 <= v <= 1 for v in written) or written[0] > written[2] \
                or written[1] > written[3]:
            malformed.append(m.group(0)[:200])
            outside(_TOKEN.sub("", content))
            continue
        b = B.Block(label, LABELS.get(label), [v * SCALE for v in written], content.split("\n"),
                    fields={"nemotron__box": written})
        if b.role == "table":
            b.table = tabular_table(content)
        elif b.role == "formula" and content.strip():
            b.formula = content.strip()
        elif b.role == "chart":
            b.description = ("data", content.strip(), "markdown")
        found.append(b)
    outside(raw[end:])
    return B.add_blocks(t, annotator, output, found, PREFIX, SCALE, malformed)


def png_full(image: bytes) -> str:
    """RGB at the original size, base64 PNG."""
    from linecaster.images.pixels import rgb_image

    img = rgb_image(image)
    return png_bytes(img)


_UNDERSCORE_EMPHASIS = re.compile(r"(?<![\w_])_(?=\S)([^_\n]+?)(?<=\S)_(?![\w_])")


def strip_underscore_emphasis(text: str) -> str:
    """Unwrap Markdown ``_italic_`` spans, keeping the text: text scorers often strip ``*`` emphasis but
    not ``_``, which this model uses for every italic span."""
    return _UNDERSCORE_EMPHASIS.sub(r"\1", text)


_render = None


def to_markdown(raw: str, revision: str | None = None, preset: str = "nemotron-3.5-parse") -> str:
    """The page text of a completion: stripped, rendered by the vendor's
    ``nemotron_parse.postprocessing.render_markdown`` (default options; downloaded from the model repo
    at ``revision``, default the preset's, and imported), stripped, ``_italic_`` delimiters unwrapped."""
    global _render
    if _render is None:
        import sys

        from huggingface_hub import snapshot_download

        from linecaster.engines.chat import chat_model

        spec = chat_model(preset)
        root = snapshot_download(spec.model, revision=revision or spec.revision,
                                 allow_patterns=["nemotron_parse/*", "nemotron_parse/**"])
        sys.path.insert(0, root)
        from nemotron_parse.postprocessing import render_markdown

        _render = render_markdown
    return strip_underscore_emphasis(_render(raw.strip()).strip())


class NemotronParseAdapter(ChatAdapter):
    adapter: ClassVar[str] = "nemotron-parse"
    #: ``serve_setup`` installs packages into the server: its server is built by uv, never an image's
    setup_installs: ClassVar[bool] = True

    def request(self, image: bytes) -> dict:
        return {
            "model": self.served_name,
            "messages": [{"role": "user", "content": [{"type": "text", "text": self.prompt},
                                                      data_url("image/png", png_full(image))]}],
            **self.sampling,
        }

    def parse(self, body: dict, backend: str | None = None) -> Transcription:
        """The transcription of the block stream (``ground``), boxes on the 0-1000 grid until ``place``."""
        return ground(self.begin(body, backend), 0, 0)

    def grounding(self, t: Transcription) -> dict | None:
        return getattr(t, f"{PREFIX}__grounding", None)

    def place(self, t: Transcription, width: int, height: int) -> Transcription:
        return B.place(t, PREFIX, width, height)

    def serve_setup(self) -> str:
        """The plugin's installation, into the Python that runs ``$VLLM`` (read from its shebang)."""
        patterns = repr(list(self.options["plugin_patterns"]))
        return "\n".join([
            'PY=$(head -n1 "$(command -v "$VLLM")" | sed "s/^#! *//")',
            'case "$PY" in *" "*) PY=$(command -v "${PY##* }");; esac',
            f'"$PY" -c "from huggingface_hub import snapshot_download; snapshot_download('
            f"'{self.model}', revision='{self.revision}', local_dir='/tmp/np', allow_patterns={patterns})\"",
            "grep -v '^nemotron-parse==' /tmp/np/reference/parse_3_5/inference.constraints.txt > /tmp/np-constraints.txt",
            'uv pip install --system --python "$PY" --constraint /tmp/np-constraints.txt /tmp/np',
            f'"$PY" -c "import vllm; assert vllm.__version__ == \'{self.vllm_version}\', vllm.__version__"',
        ])

    def settings(self) -> dict[str, Any]:
        return {**super().settings(), "prompt": self.prompt, "order": "text, then image",
                "image": {"format": "png", "resize": None},
                "plugin": f"nemotron-parse from {self.model}@{self.revision}, NVIDIA's inference constraints"}
