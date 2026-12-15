"""Adapters ``unlimited-ocr`` (baidu/Unlimited-OCR) and ``unlimited-ocr-2`` (baidu/Unlimited-OCR-2), both on vLLM
(presets of the same names), and ``unlimited-ocr-2-sglang``, the request of the makers' SGLang build, which no preset
of the catalog uses (it is what the SGLang server code is tested with).

**Unlimited-OCR**: the ``dots`` request (image at full resolution, passthrough, then the prompt), the card's
no-repeat n-gram guard per request (``settings.vllm_xargs``) and its logits processor at boot, last on the
command line (``settings.logits_processor``).

**Unlimited-OCR-2** (``unlimited-ocr-2``): the ``dots`` request, its text part the prompt with the page marker and
the image token written out (``<PAGE><image>Multi page parsing.``: vLLM refuses a request without one
``<PAGE><image>`` per page), and vLLM's page-count guard, registered at boot with its parameters per request
(``settings.vllm_xargs``). vLLM 0.35 ships no no-repeat n-gram guard (the one of its DeepSeek-OCR support went with
Model Runner V1), so the adapter brings one of the same rule (``linecaster.engines.chat.vllm_no_repeat_ngram``, a
custom logits processor of vLLM's interface): ``serve_setup`` writes it into a folder on the server's ``PYTHONPATH``
as the server starts, ``settings.logits_processors`` names it after the page-count guard, and the card's
``ngram_size`` and ``window_size`` go with every request.

**Unlimited-OCR-2 on SGLang** (``unlimited-ocr-2-sglang``): a ``serve`` block that starts Baidu's patched SGLang (its
wheel from the model repo at the pinned revision, installed first, ``server_packages``) without ``--revision``
(``revision_flag: false``; the serve block checks the default branch against the pin instead). Request: the image
(passthrough), then the prompt; ``**sampling``; ``images_config``; the card's n-gram guard as an SGLang custom logit
processor (``settings.custom_logit_processor``: ``DeepseekOCRNoRepeatNGramLogitProcessor.to_str()``, JSON of the
class's dill pickle by reference, so no SGLang import here) with ``settings.custom_params``.

Unlimited-OCR-2 answers with layout blocks, ``<BLOCK>label[x1, y1, x2, y2]<FORK>content`` after a ``<PAGE>`` marker,
stored verbatim as the raw output and read into the transcription by linecaster's HTML importer (``read_blocks``):
each block as an HTML block of its label (``title`` a heading, at the level it names, ``title<LEVEL2>``,
``sub_title`` a lower one, a ``table`` whose content is
HTML as written, anything else a paragraph with its lines), the running head and foot and footnotes by their labels
(``header``, ``footer``, ``footnote`` as DPUB-ARIA roles; ``page_number`` as the head or the foot by where its box
is), a block without text (an ``image``, a ``seal``) as nothing. The text is the model's, read literally; the boxes
(0 to 1000 on the page) are not placed.

A response without content is an error, not an empty page: ``content`` raises.
"""
from __future__ import annotations

import html
import re
from typing import Any, ClassVar

from linecaster.data import Transcription
from linecaster.errors import ServerError
from linecaster.engines.chat import text_lines
from linecaster.engines.chat.dots import PASSTHROUGH, DotsAdapter

#: one layout block: its label, its box (0 to 1000), its content up to the next block or page marker
#: (a title may name its level, ``title<LEVEL1>``)
BLOCK = re.compile(r"<BLOCK>(\w+)(?:<LEVEL(\d)>)?\[([^\]]*)\]<FORK>(.*?)(?=<BLOCK>|</?PAGE>|\Z)", re.S)
#: labels whose role HTML cannot tell, as the DPUB-ARIA roles the HTML importer reads
ROLES = {"header": "doc-pageheader", "footer": "doc-pagefooter", "footnote": "doc-footnote"}
#: labels read as headings
HEADINGS = {"title": "h1", "sub_title": "h2"}


def block_html(label: str, level: str | None, box: str, content: str) -> str:
    """One layout block as an HTML block (empty for a block without text); ``level``: the level a title names."""
    text = content.strip("\n")
    if not text.strip():
        return ""
    role = ROLES.get(label)
    if label == "page_number":                   # the running head's or foot's, by where the model put it
        ys = [int(v) for v in re.findall(r"\d+", box)[1::2]]
        role = "doc-pagefooter" if ys and sum(ys) / len(ys) > 500 else "doc-pageheader"
    attrs = f' data-label="{html.escape(label)}"' + (f' role="{role}"' if role else "")
    if label == "table" and text.lstrip().startswith("<"):
        inner = text
    else:
        lines = "<br/>".join(html.escape(x) for x in text.split("\n"))
        tag = f"h{min(max(int(level), 1), 6)}" if level and label in HEADINGS else HEADINGS.get(label, "p")
        inner = f"<{tag}>{lines}</{tag}>"
    return f"<div{attrs}>{inner}</div>"


def read_blocks(raw: str, t: Transcription, annotator: int) -> bool:
    """``raw`` (Unlimited-OCR-2's layout blocks) read into ``t`` by ``annotator``: True, or False when it holds no
    layout block (``t`` untouched)."""
    blocks = [block_html(*m.groups()) for m in BLOCK.finditer(raw)]
    if not blocks:
        return False
    from lxml import html as H

    from linecaster.formats.html import HtmlConverter

    root = H.fromstring(f"<html><body>{''.join(blocks)}</body></html>")
    HtmlConverter().read(root, t, annotator, annotator)
    return True


class UnlimitedOCRAdapter(DotsAdapter):
    adapter: ClassVar[str] = "unlimited-ocr"

    def content(self, body: dict) -> tuple[str, str | None]:
        choice = (body.get("choices") or [None])[0]
        if not choice or choice.get("message", {}).get("content") is None:
            raise ServerError(f"no content in response: {str(body)[:200]}")
        return choice["message"]["content"], choice.get("finish_reason")

    def settings(self) -> dict[str, Any]:
        return {**super().settings(), "vllm_xargs": dict(self.config["vllm_xargs"]),
                "logits_processor": self.logits_processor}


class UnlimitedOCR2SGLangAdapter(UnlimitedOCRAdapter):
    adapter: ClassVar[str] = "unlimited-ocr-2-sglang"

    @property
    def images_config(self) -> dict[str, Any]:
        return dict(self.config["images_config"])

    @property
    def custom_params(self) -> dict[str, Any]:
        return dict(self.config["custom_params"])

    @property
    def custom_logit_processor(self) -> str:
        return self.config["custom_logit_processor"]

    def request_extra(self) -> dict[str, Any]:
        return {"images_config": self.images_config, "custom_logit_processor": self.custom_logit_processor,
                "custom_params": self.custom_params}

    def parse(self, body: dict, backend: str | None = None) -> Transcription:
        """The completion's layout blocks read by linecaster's HTML importer (``read_blocks``); a completion without
        any one line per text line, as the other adapters read theirs."""
        t = self.begin(body, backend)
        if not read_blocks(t.outputs[0].content, t, 0):
            text_lines(t, 0, 0)
        return t

    def settings(self) -> dict[str, Any]:
        return {"sampling": dict(self.sampling), "serve_args": list(self.serve_args), "server": self.server,
                "server_env": dict(self.server_env), "server_packages": self.server_packages(),
                "sglang_version": f"{self.server_version} ({self.job_image})", "prompt": self.prompt,
                "images_config": self.images_config, "custom_params": self.custom_params,
                "custom_logit_processor": "DeepseekOCRNoRepeatNGramLogitProcessor", "image": dict(PASSTHROUGH)}


def no_repeat_setup() -> str:
    """The shell lines that make the no-repeat n-gram guard importable by the server they start: its source written
    into a new folder, which is put first on ``PYTHONPATH``."""
    from pathlib import Path

    from linecaster.engines.chat import vllm_no_repeat_ngram as guard

    source = Path(guard.__file__).read_text(encoding="utf-8")
    if "LINECASTER_GUARD_EOF" in source:
        raise RuntimeError("the guard's source holds the here-document's own delimiter")
    return "\n".join([
        'GUARD_DIR=$(mktemp -d)',
        f"cat > \"$GUARD_DIR/{guard.MODULE}.py\" <<'LINECASTER_GUARD_EOF'",
        source.rstrip("\n"),
        "LINECASTER_GUARD_EOF",
        'export PYTHONPATH="$GUARD_DIR${PYTHONPATH:+:$PYTHONPATH}"',
    ])


class UnlimitedOCR2Adapter(UnlimitedOCRAdapter):
    adapter: ClassVar[str] = "unlimited-ocr-2"

    @property
    def logits_processors(self) -> list[str]:
        return [str(x) for x in self.config["logits_processors"]]

    @property
    def logits_processor(self) -> str | None:
        return None                               # several: ``vllm_args`` writes them itself

    def vllm_args(self, gpu_memory_utilization: float | None = None, extra: list[str] | None = None) -> list[str]:
        """The preset's flags and overrides, then ``--logits_processors`` with every processor, last (the flag takes
        a list, so nothing may follow it)."""
        return super().vllm_args(gpu_memory_utilization, extra) + ["--logits_processors", *self.logits_processors]

    def serve_setup(self) -> str:
        return no_repeat_setup()

    def settings(self) -> dict[str, Any]:
        s = super().settings()
        s.pop("logits_processor", None)
        return {**s, "logits_processors": self.logits_processors}

    def parse(self, body: dict, backend: str | None = None) -> Transcription:
        """The completion's layout blocks read by linecaster's HTML importer (``read_blocks``); a completion without
        any one line per text line."""
        t = self.begin(body, backend)
        if not read_blocks(t.outputs[0].content, t, 0):
            text_lines(t, 0, 0)
        return t
