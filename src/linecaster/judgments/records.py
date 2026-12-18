"""The files of judgments: **items** (``linecaster.judgment-item/1``), the things a judgment task asks about, and
**verdicts** (``linecaster.verdict/1``), one annotator's answer about one item, a model's and a person's alike.

Both are JSON Lines, one object per line, and each line names its format (``schema``). Model and human verdicts are
one format, told apart by their annotator's ``kind`` (``model``, ``rule``, ``human``: the data model's annotator
kinds): agreement, estimates and every export read them the same way, and a person's verdict never overwrites a
model's.

An **item** holds what is shown, never who made it: its ``id`` (stable, given by whoever writes the items), its
``cluster`` (the title it belongs to: limits and resampling go by it), its ``page``, its ``images`` (``page``,
``crop``: paths or URLs, relative paths against the items file's folder), the target's ``box`` on the page image,
its ``texts`` (``text``; or ``a`` and ``b`` for a pair or a difference) and ``context`` (``before`` and ``after``:
the words around a difference). ``meta`` holds anything else (the sources of the two sides, a stratum, an earlier
verdict's note): it is carried and exported as hidden data and never shown in blind mode. An item's ``sha256`` is the
hash of what is shown (``item_sha256``: its texts, context, box and the images' bytes where they can be read), so
that a verdict names exactly what its annotator saw.

A **verdict** names the item and its hash, the task and its hash, the annotator (kind, name, preset and its hash,
revision, the linecaster that recorded it), the ``value`` (a value of the task's scheme, ``cannot_tell``, or none
where a model gave no usable answer) and, by kind:

* a model's: its ``confidence`` (the probability of the value), ``probabilities`` (value -> probability, the two
  orders averaged), ``consistent`` (both orders gave the same value), ``orders`` (per order shown: the order, the
  answer as written, the value it means read back through the scheme's mirror, the probabilities, the completion
  verbatim, the hash of the request and whether it came from the cache), its ``reason``;
* a person's: ``mode`` (``blind``: no other verdict shown; ``check``: the judge's verdict shown), ``shown_order``
  (``ab`` or ``ba``: the side shown first), ``note``, ``created``, ``lead_time_s``, ``based_on`` (the verdict shown,
  in check mode), and ``sample`` (the draw it belongs to, its set, stratum and inclusion probability), so that the
  estimate can weigh it.
"""
from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

ITEM_SCHEMA = "linecaster.judgment-item/1"
VERDICT_SCHEMA = "linecaster.verdict/1"
#: the answer every judgment takes besides its scheme's values: the annotator cannot decide from what is shown
CANNOT_TELL = "cannot_tell"
#: the annotator kinds a verdict may have (the data model's, ``linecaster.data.Annotator.kind``, but ``file``)
KINDS = ("model", "rule", "human")


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)


class Context(_Model):
    before: str = ""
    after: str = ""


class JudgmentItem(_Model):
    """One thing a judgment task asks about (``linecaster.judgment-item/1``)."""

    schema_: Literal["linecaster.judgment-item/1"] = Field(ITEM_SCHEMA, alias="schema")
    id: str = Field(min_length=1, description="stable and unique within the task's items")
    task: str = Field(description="the judgment task (its id)")
    cluster: str | None = Field(None, description="what the item belongs to (a title): limits and resampling")
    page: str | None = Field(None, description="the page's id")
    images: dict[Literal["page", "crop"], str] = Field(default_factory=dict,
                                                       description="page, crop: a path (relative to the items "
                                                                   "file's folder) or a URL")
    box: list[float] | None = Field(None, description="the target on the page image: x, y, width, height")
    texts: dict[Literal["text", "a", "b"], str] = Field(default_factory=dict,
                                                        description="text; or a and b (a pair, a difference)")
    context: Context | None = None
    meta: dict[str, Any] = Field(default_factory=dict, description="carried, never shown in blind mode")
    sha256: str | None = Field(None, description="the hash of what is shown (item_sha256)")


class AnnotatorRef(_Model):
    kind: Literal["model", "rule", "human"]
    name: str = Field(min_length=1, description="a model's name, a rule's, or a person's name or pseudonym")
    preset: str | None = None
    preset_sha256: str | None = None
    revision: str | None = None
    engine: str | None = None
    linecaster: str | None = None


class Sample(_Model):
    draw: str | None = Field(None, description="the draw record's manifest hash or folder")
    set: str | None = None
    stratum: str | None = None
    pi: float | None = Field(None, description="the inclusion probability")


class Order(_Model):
    order: Literal["ab", "ba"]
    answer: str | None = None
    value: str | None = None
    probabilities: dict[str, float] | None = None
    content: str = ""
    reason: str | None = None
    request_sha256: str | None = None
    cached: bool = False
    finish_reason: str | None = None


class Verdict(_Model):
    """One annotator's answer about one item (``linecaster.verdict/1``)."""

    schema_: Literal["linecaster.verdict/1"] = Field(VERDICT_SCHEMA, alias="schema")
    item: str
    item_sha256: str | None = None
    task: str
    task_sha256: str | None = None
    annotator: AnnotatorRef
    value: str | None = Field(None, description="a value of the scheme, cannot_tell, or none (no usable answer)")
    confidence: float | None = None
    probabilities: dict[str, float] | None = None
    consistent: bool | None = None
    reason: str | None = None
    orders: list[Order] = Field(default_factory=list)
    mode: Literal["blind", "check"] | None = None
    shown_order: Literal["ab", "ba"] | None = None
    note: str | None = None
    created: str | None = None
    lead_time_s: float | None = None
    based_on: str | None = Field(None, description="the annotator name of the verdict shown (check mode)")
    sample: Sample | None = None


def _canonical(data: Any) -> bytes:
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def _file_sha256(path: Path) -> str | None:
    try:
        return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return None


def resolve_path(ref: str, base: Path) -> Path | None:
    """An item's image reference as a local path (relative to ``base``); a URL is ``None``."""
    if "://" in ref:
        return None
    p = Path(ref)
    return p if p.is_absolute() else base / p


def item_sha256(item: JudgmentItem, base: Path | None = None) -> str:
    """``sha256:<hex>`` of what an item shows: its task, texts, context, box and its images (their bytes where they
    are local files, else their reference)."""
    images = {}
    for kind, ref in sorted(item.images.items()):
        path = resolve_path(ref, base or Path("."))
        images[kind] = (_file_sha256(path) if path is not None else None) or ref
    shown = {"task": item.task, "texts": item.texts, "box": item.box, "images": images,
             "context": item.context.model_dump() if item.context else None}
    return "sha256:" + hashlib.sha256(_canonical(shown)).hexdigest()


def _lines(path: str | Path) -> Iterator[dict]:
    with open(path, encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            if line.strip():
                try:
                    yield json.loads(line)
                except ValueError as e:
                    raise ValueError(f"{path}:{n}: no JSON: {e}") from None


def read_items(path: str | Path) -> list[JudgmentItem]:
    """The items of a JSON Lines file, each with its hash (computed where the line has none)."""
    base = Path(path).resolve().parent
    out = []
    seen = set()
    for d in _lines(path):
        if d.get("schema") != ITEM_SCHEMA:
            raise ValueError(f"{path}: a line of format {d.get('schema')!r}, not {ITEM_SCHEMA}")
        it = JudgmentItem.model_validate(d)
        if (it.task, it.id) in seen:
            raise ValueError(f"{path}: item {it.id} of task {it.task} twice")
        seen.add((it.task, it.id))
        if it.sha256 is None:
            it.sha256 = item_sha256(it, base)
        out.append(it)
    return out


def read_verdicts(paths: Iterable[str | Path]) -> list[Verdict]:
    """The verdicts of JSON Lines files, in order."""
    out = []
    for path in paths:
        for d in _lines(path):
            if d.get("schema") != VERDICT_SCHEMA:
                raise ValueError(f"{path}: a line of format {d.get('schema')!r}, not {VERDICT_SCHEMA}")
            out.append(Verdict.model_validate(d))
    return out


def write_lines(path: str | Path, records: Iterable[BaseModel]) -> int:
    """Records as JSON Lines (written whole, then moved into place); returns their number."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    n = 0
    with open(tmp, "w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r.model_dump(mode="json", by_alias=True, exclude_none=True), ensure_ascii=False)
                    + "\n")
            n += 1
    tmp.replace(path)
    return n


def by_annotator(verdicts: Iterable[Verdict], task: str | None = None) -> dict[str, dict[str, Verdict]]:
    """Annotator name -> item -> its latest verdict (of ``task``, where given)."""
    out: dict[str, dict[str, Verdict]] = {}
    for v in verdicts:
        if task is None or v.task == task:
            out.setdefault(v.annotator.name, {})[v.item] = v
    return out
