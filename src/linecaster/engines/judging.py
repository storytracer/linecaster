"""The judge: a vision-language model behind an OpenAI-compatible chat server (vLLM) that answers a judgment task
(``linecaster.catalog.judgment``) about each item (``linecaster.judgments.records``), as an annotator of kind
``model``. Engine ``tagging.judge.v1``; a judge is a preset of it (the model, its revision, the decoding), so that
switching judges is naming another preset.

* *The question* is generated from the task and its scheme's vocabulary, never paraphrased (``question``): what the
  images show, the texts and the context of the item, each verdict numbered with its definition, what counts and
  what does not, the task's rubric, and the answer asked for as one JSON object: a short reason first
  (``reasoning: short``, at most ``reason_chars`` characters) or none (``reasoning: none``), then the number of the
  verdict. ``cannot_tell`` is always among the answers.
* *Constrained output*: the reply is held to that JSON object by the server's structured outputs (vLLM
  ``structured_outputs.json``, a JSON Schema whose answer is an enum of the numbers): any reply parses, and only the
  scheme's answers can be given.
* *Probabilities*: the log-probabilities of the answer's token (``top_logprobs``) are read for every number and
  renormalized over them (vLLM reports them before the constraint masks them: the model's own preference); the mass
  of the numbers missing from the top ones is recorded as ``uncovered``. The verdict's ``confidence`` is the
  probability of its value.
* *Decoding*: every sampling parameter is sent explicitly (``temperature`` 0, ``top_p`` 1, ``top_k`` -1, ``seed``,
  ``max_tokens``), so the server's model defaults never apply.
* *Order* (a task with two sides): ``fixed`` asks A first, ``random`` one order per item (from the task's seed and
  the item's id), ``both`` asks both orders; each answer is read back through the scheme's ``mirror`` (in the order
  B, A the side shown first is B), the probabilities of the two orders are averaged, and two orders that give
  different values make the verdict ``cannot_tell`` (``consistent: false``), never a guess.
* *The cache*: every answer is kept under the hash of the request (model, messages with their images, sampling,
  structured output) and the model's revision, as ``<LINECASTER_CACHE or ~/.cache/linecaster>/judgments/
  <hash[:2]>/<hash>.json``; a rerun asks nothing it asked before. Without the cache a rerun is as deterministic as
  the server (vLLM at temperature 0 is not batch-invariant unless the server runs with ``VLLM_BATCH_INVARIANT=1``).
* *One item per request*: an item's answer depends only on the item, never on what else is in flight.

Import-light: the catalog (vocabularies, tasks) is read by the caller; requests use the standard library.
"""
from __future__ import annotations

import base64
import hashlib
import json
import math
import os
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, ClassVar, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from linecaster.engines.base import RuleEngine
from linecaster.engines.tagging import post_chat
from linecaster.errors import PipelineConfigError, ServerError

#: the answer every question takes besides the scheme's values
CANNOT_TELL = "cannot_tell"
#: the keys verdicts are numbered with (the answer is one token of these)
KEYS = "123456789abcdefghijklmnopqrstuvwxyz"
#: what the question calls each view
NOUNS = {"page": "the whole page", "crop": "a part of the page, enlarged"}
TARGET_NOUNS = {"page": "the page", "region": "the region inside the red box", "line": "the line inside the red box",
                "text": "the transcription", "pair": "the two outputs", "difference": "the place where the two "
                                                                                     "transcriptions differ"}


def answers(vocabulary) -> list[str]:
    """The values a judge chooses among, in the order they are numbered: the scheme's, then ``cannot_tell``."""
    return [*vocabulary.values, CANNOT_TELL]


def keyed(vocabulary) -> dict[str, str]:
    """Key (``1``, ``2`` ...) -> value."""
    vals = answers(vocabulary)
    if len(vals) > len(KEYS):
        raise PipelineConfigError(f"a judgment scheme has at most {len(KEYS) - 1} values, not {len(vals) - 1}")
    return {KEYS[i]: v for i, v in enumerate(vals)}


def order_of(task, item_id: str) -> str:
    """The order an item's sides are shown in for ``random`` (and to people under ``random`` and ``both``): ``ab``
    or ``ba``, from the task's seed and the item's id."""
    if not task.sided or task.order == "fixed":
        return "ab"
    h = hashlib.sha256(f"{task.seed}\t{item_id}".encode()).digest()
    return "ab" if h[0] % 2 == 0 else "ba"


def shown(item, order: str) -> dict[str, Any]:
    """An item's texts and context as shown in ``order``: in ``ba`` the side shown as A is the item's B."""
    texts = dict(item.texts)
    if order == "ba":
        texts = {**texts, "a": item.texts.get("b", ""), "b": item.texts.get("a", "")}
    return {"texts": texts, "context": item.context}


def _quote(text: str) -> str:
    return f"«{text}»" if text.strip() else "(nothing: no words here)"


def question(task, vocabulary, item, order: str, reasoning: str, reason_chars: int) -> str:
    """The question about ``item`` in ``order`` (``ab``, ``ba``), generated from the task and its vocabulary."""
    views = [v for v in task.views if v in ("page", "crop") and v in item.images]
    seen = []
    for k, v in enumerate(views):
        which = ("The first image" if k == 0 else "The second image") if len(views) > 1 else "The image"
        box = " with a red box around the target" if item.box and v == "page" and task.target in ("region", "line") \
            else ""
        seen.append(f"{which} shows {NOUNS[v]}{box}.")
    s = shown(item, order)
    a, b = task.sides.a, task.sides.b
    lines = [" ".join(seen), ""] if seen else []
    if "texts" in task.views:
        if task.target == "text":
            lines += [f"The transcription: {_quote(s['texts'].get('text', ''))}", ""]
        else:
            what = "read here" if task.target == "difference" else "read"
            lines += [f"{a[0].upper() + a[1:]} {what}: {_quote(s['texts'].get('a', ''))}",
                      f"{b[0].upper() + b[1:]} {what}: {_quote(s['texts'].get('b', ''))}", ""]
    if "context" in task.views and s["context"] is not None:
        ctx = s["context"]
        lines += [f"The words around the place, with {a}'s and {b}'s words in [[{a[-1]} | {b[-1]}]]:",
                  f"«{ctx.before} [[{s['texts'].get('a', '')} | {s['texts'].get('b', '')}]] {ctx.after}»".replace(
                      "«  ", "«").replace("  »", "»"), ""]
    lines += [f"Decide which one of these verdicts holds for {TARGET_NOUNS[task.target]}, by their definitions:", ""]
    for key, value in keyed(vocabulary).items():
        if value == CANNOT_TELL:
            lines.append(f"{key}. {CANNOT_TELL}: what is shown does not let you decide.")
            continue
        t = vocabulary.values[value]
        lines.append(f"{key}. {value}: {t.definition}")
        if t.counts:
            lines += ["   Counts:", *[f"   - {x}" for x in t.counts]]
        if t.does_not_count:
            lines += ["   Does not count:", *[f"   - {x}" for x in t.does_not_count]]
    if task.rubric:
        lines += ["", "Rules:", *[f"- {r}" for r in task.rubric]]
    nums = ", ".join(keyed(vocabulary))
    if reasoning == "short":
        lines += ["", "Reply with one JSON object and nothing else, the reason first and the answer last:",
                  f'{{"reason": "<what you see that decides it, at most {reason_chars} characters>", '
                  f'"answer": "<the number of the verdict: one of {nums}>"}}']
    else:
        lines += ["", "Reply with one JSON object and nothing else:",
                  f'{{"answer": "<the number of the verdict: one of {nums}>"}}']
    return "\n".join(lines)


def response_schema(keys: list[str], reasoning: str, reason_chars: int) -> dict:
    """The JSON Schema the reply is held to."""
    props: dict[str, Any] = {}
    if reasoning == "short":
        props["reason"] = {"type": "string", "maxLength": reason_chars}
    props["answer"] = {"type": "string", "enum": keys}
    return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}


def answer_probabilities(choice: dict, keys: list[str], answer: str | None) -> tuple[dict[str, float] | None, float | None]:
    """The probabilities of the keys at the answer's token, renormalized over the keys, and the mass of the keys not
    among the top log-probabilities (``uncovered``); ``None`` where the server gave no log-probabilities."""
    content = ((choice.get("logprobs") or {}).get("content")) or []
    if not content or answer is None:
        return None, None
    # the answer's token: the last token that is the key, followed only by the JSON's closing characters
    at = None
    for k in range(len(content) - 1, -1, -1):
        tok = (content[k].get("token") or "").strip().strip('"')
        if tok == answer:
            at = content[k]
            break
        if tok.strip('"}\n\t ') and not tok.startswith("<"):
            break
    if at is None:
        return None, None
    best: dict[str, float] = {}
    for alt in at.get("top_logprobs") or []:
        tok = (alt.get("token") or "").strip().strip('"')
        if tok in keys and alt.get("logprob") is not None:
            best[tok] = max(best.get(tok, -math.inf), float(alt["logprob"]))
    if not best:
        return None, None
    covered = sum(math.exp(v) for v in best.values())
    probs = {k: math.exp(best[k]) / covered if k in best else 0.0 for k in keys}
    return probs, max(0.0, 1.0 - covered)


def cache_root() -> Path:
    """The judge's cache folder: ``$LINECASTER_CACHE/judgments``, else ``~/.cache/linecaster/judgments``."""
    base = os.environ.get("LINECASTER_CACHE")
    return (Path(base) if base else Path.home() / ".cache" / "linecaster") / "judgments"


def request_sha256(body: dict, revision: str | None) -> str:
    blob = json.dumps({"body": body, "revision": revision}, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(blob.encode()).hexdigest()


def image_part(path: Path, longest: int) -> dict:
    """An image as an ``image_url`` part: a JPEG or PNG within ``longest`` as its bytes, anything else (or larger)
    as PNG at most ``longest`` on its longer side."""
    data = path.read_bytes()
    from PIL import Image
    import io

    img = Image.open(io.BytesIO(data))
    fmt = (img.format or "").upper()
    if fmt in ("JPEG", "PNG") and max(img.size) <= longest:
        mime = "image/jpeg" if fmt == "JPEG" else "image/png"
        return {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{base64.b64encode(data).decode()}"}}
    img = img.convert("RGB")
    s = min(1.0, longest / max(img.size))
    if s < 1:
        img = img.resize((max(1, round(img.width * s)), max(1, round(img.height * s))), Image.LANCZOS)
    from linecaster.engines.chat import png_bytes

    return {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{png_bytes(img)}"}}


class ChatJudgeEngine(RuleEngine):
    """Answers a judgment task about each item by a vision-language model behind an OpenAI-compatible chat server
    (vLLM), item by item.

    The question is generated from the task and its vocabulary, the reply held to the scheme's answers, the answer's
    probabilities kept, a task with two sides asked in its order (both orders: inconsistent answers are
    ``cannot_tell``), every answer cached under the hash of its request. The design is in the module's docstring
    (``linecaster.engines.judging``). It runs over items (``linecaster judgments run``), not in a pipeline.

    Args:
        **options: the engine's options, the fields of its ``Options`` model; a preset's ``options`` construct it."""

    engine_id: ClassVar[str] = "tagging.judge.v1"
    step = "tagging"
    capabilities: ClassVar[dict] = {"unit": "page", "produces": ["tags"]}
    scripts: ClassVar[tuple[str, ...]] = ("*",)

    class Options(BaseModel):
        model_config = ConfigDict(extra="forbid")

        model: str | None = Field(None, description="the name the server hosts the model under (default: the "
                                                    "preset's Hugging Face id)")
        revision: str | None = Field(None, description="the model's revision, where no preset gives it (recorded, "
                                                       "and part of the cache key)")
        url: str = Field("http://127.0.0.1:8000/v1", description="the OpenAI-compatible server's base URL "
                                                                 "(operational: not recorded)")
        api_key_env: str | None = Field(None, description="the environment variable with the server's API key "
                                                          "(never recorded)")
        reasoning: Literal["short", "none"] = Field("short", description="a short reason before the answer (short) "
                                                                         "or the answer alone (none)")
        reason_chars: int = Field(300, ge=20, description="the reason's length at most, in characters")
        max_tokens: int = Field(256, ge=8, description="the cap of the reply")
        temperature: float = Field(0.0, ge=0, description="sampling temperature; 0 takes the most likely token")
        top_p: float = Field(1.0, gt=0, le=1, description="nucleus sampling; 1 keeps every token")
        top_k: int = Field(-1, description="-1: no limit")
        seed: int = Field(0, description="the sampling seed sent with every request")
        top_logprobs: int = Field(20, ge=0, le=20, description="log-probabilities read at the answer (0: none)")
        image_longest: int = Field(1600, ge=64, description="an image's longer side at most, in pixels")
        cache: bool = Field(True, description="answers cached under the hash of the request and read from there")
        cache_dir: str | None = Field(None, description="the cache's folder (operational)")
        concurrency: int = Field(4, ge=1, description="items in flight at once (operational)")
        timeout: float = Field(300.0, gt=0, description="a request's timeout in seconds (operational)")
        retries: int = Field(2, ge=0, description="a failed request is sent again this many times (operational)")
        weights: dict | None = Field(None, description="the model's pin (a preset's model: its source and revision); "
                                                       "its revision is taken where none is given")

        @model_validator(mode="after")
        def _from_pin(self):
            pin = self.weights or {}
            if self.revision is None and pin.get("revision"):
                self.revision = pin["revision"]
            return self

    #: options that say where and how it runs, not what it answers: left out of the annotator's settings
    OPERATIONAL: ClassVar[tuple[str, ...]] = ("url", "api_key_env", "cache", "cache_dir", "concurrency", "timeout",
                                              "retries", "weights")

    def __call__(self, image, t, page: str | None = None, **options):
        raise PipelineConfigError(f"{self.engine_id} judges items of a judgment task (linecaster judgments run), "
                                  "not pages in a pipeline")

    def settings(self) -> dict:
        """What the annotator records: every option that changes an answer."""
        return self.options.model_dump(mode="json", exclude=set(self.OPERATIONAL))

    def body(self, task, vocabulary, item, order: str, base: Path) -> dict:
        o = self.options
        keys = list(keyed(vocabulary))
        content = []
        for v in task.views:
            if v in ("page", "crop") and v in item.images:
                ref = item.images[v]
                path = Path(ref) if Path(ref).is_absolute() else base / ref
                if "://" in ref:
                    content.append({"type": "image_url", "image_url": {"url": ref}})
                else:
                    content.append(image_part(path, o.image_longest))
        content.append({"type": "text", "text": question(task, vocabulary, item, order, o.reasoning,
                                                         o.reason_chars)})
        body = {"model": o.model, "messages": [{"role": "user", "content": content}],
                "temperature": o.temperature, "top_p": o.top_p, "top_k": o.top_k, "seed": o.seed,
                "max_tokens": o.max_tokens, "presence_penalty": 0.0, "frequency_penalty": 0.0,
                "repetition_penalty": 1.0,
                "structured_outputs": {"json": response_schema(keys, o.reasoning, o.reason_chars)}}
        if o.top_logprobs:
            body.update(logprobs=True, top_logprobs=o.top_logprobs)
        return body

    def ask(self, body: dict) -> tuple[dict, bool, str]:
        """The server's answer to ``body`` (from the cache where it is there), whether it came from the cache, and
        the request's hash."""
        o = self.options
        key = request_sha256(body, o.revision)
        path = (Path(o.cache_dir) if o.cache_dir else cache_root()) / key[:2] / f"{key}.json"
        if o.cache and path.exists():
            try:
                return json.loads(path.read_text(encoding="utf-8")), True, key
            except ValueError:
                pass
        response = post_chat(self.engine_id, o.url, o.api_key_env, body, o.timeout, o.retries)
        choices = response.get("choices") or []
        if not choices:
            raise ServerError(f"{self.engine_id}: no choices in the answer of {o.model}: {json.dumps(response)[:300]}")
        kept = {"choice": choices[0], "usage": response.get("usage") or {}, "model": o.model, "revision": o.revision}
        if o.cache:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(f".{uuid.uuid4().hex[:8]}.tmp")
            tmp.write_text(json.dumps(kept, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp, path)
        return kept, False, key

    def judge_one(self, task, vocabulary, item, base: Path) -> dict:
        """One item's verdict (``linecaster.judgments.records.Verdict``'s fields but the annotator and hashes)."""
        kmap = keyed(vocabulary)
        keys = list(kmap)
        orders = ["ab", "ba"] if task.sided and task.order == "both" else [order_of(task, item.id)]
        got = []
        for order in orders:
            body = self.body(task, vocabulary, item, order, base)
            kept, cached, key = self.ask(body)
            choice = kept["choice"]
            text = (choice.get("message") or {}).get("content") or ""
            answer = reason = None
            try:
                data = json.loads(text[text.find("{"):text.rfind("}") + 1])
                answer = str(data.get("answer")).strip() if data.get("answer") is not None else None
                reason = data.get("reason")
            except ValueError:
                pass
            value = kmap.get(answer) if answer else None
            probs, uncovered = answer_probabilities(choice, keys, answer) if value else (None, None)
            by_value = None
            if probs is not None:
                by_value = {}
                for k, p in probs.items():
                    v = kmap[k]
                    v = vocabulary.mirrored(v) if order == "ba" else v
                    by_value[v] = by_value.get(v, 0.0) + p
                if uncovered:
                    by_value["uncovered"] = uncovered
            if value is not None and order == "ba":
                value = vocabulary.mirrored(value)
            got.append({"order": order, "answer": answer, "value": value, "probabilities": by_value,
                        "content": text, "reason": reason, "request_sha256": "sha256:" + key, "cached": cached,
                        "finish_reason": choice.get("finish_reason")})
        values = [g["value"] for g in got]
        consistent = len(set(values)) == 1 if len(got) > 1 else None
        value = values[0] if (consistent is None or consistent) else CANNOT_TELL
        probs = None
        if all(g["probabilities"] for g in got):
            probs = {}
            for g in got:
                for v, p in g["probabilities"].items():
                    probs[v] = probs.get(v, 0.0) + p / len(got)
            probs = {v: round(p, 6) for v, p in probs.items()}
        confidence = probs.get(value) if probs and value is not None else None
        return {"value": value, "confidence": confidence, "probabilities": probs, "consistent": consistent,
                "reason": got[0]["reason"], "orders": got}

    def judge(self, task, vocabulary, items, base: Path, progress=None) -> list[dict]:
        """Every item's verdict, in the items' order (``concurrency`` items in flight)."""
        def one(it):
            out = self.judge_one(task, vocabulary, it, base)
            if progress is not None:
                progress(it, out)
            return out

        if self.options.concurrency > 1 and len(items) > 1:
            with ThreadPoolExecutor(max_workers=self.options.concurrency) as pool:
                return list(pool.map(one, items))
        return [one(it) for it in items]
