"""A judge over a judgment task's items: the task and its vocabulary from the catalog, the judge from a preset
(``tagging.judge.v1``), every verdict as a ``linecaster.verdict/1`` record of an annotator of kind ``model``."""
from __future__ import annotations

import datetime as dt
from pathlib import Path

from linecaster.errors import PipelineConfigError
from linecaster.judgments.records import AnnotatorRef, JudgmentItem, Verdict


def task_entry(task_id: str):
    """The judgment task, its hash and its scheme's vocabulary, from the catalog."""
    from linecaster.catalog.registry import catalog
    from linecaster.errors import CatalogError

    c = catalog()
    try:
        r = c.judgment(task_id)
        doc = c.judgments[task_id][1]
        return doc, r.sha256, c.vocabulary(doc.scheme)
    except CatalogError as e:
        raise PipelineConfigError(str(e)) from None


def judge_from_preset(preset: str, **overrides):
    """The judge engine of a preset (``tagging.judge.v1``) with ``overrides`` (operational options such as ``url``),
    and its annotator."""
    from linecaster.catalog.registry import catalog
    from linecaster.engines.judging import ChatJudgeEngine
    from linecaster.errors import CatalogError
    from linecaster.data.transcription import producer

    c = catalog()
    try:
        r = c.resolve(preset)
    except CatalogError as e:
        raise PipelineConfigError(str(e)) from None
    if r.engine != ChatJudgeEngine.engine_id:
        raise PipelineConfigError(f"{preset} is no judge preset ({ChatJudgeEngine.engine_id}), its engine is {r.engine}")
    options = dict(r.content.get("options") or {})
    pin = r.content.get("model") or {}
    if pin:
        options.setdefault("model", c.model(pin["id"]).source.ref)
        options.setdefault("revision", pin.get("revision"))
    options.update({k: v for k, v in overrides.items() if v is not None})
    engine = ChatJudgeEngine(**options)
    who = AnnotatorRef(kind="model", name=engine.options.model or preset, preset=r.ref, preset_sha256=r.sha256,
                       revision=engine.options.revision, engine=ChatJudgeEngine.engine_id, linecaster=producer())
    return engine, who


def run(items: list[JudgmentItem], base: Path, task_id: str, preset: str, progress=None, **overrides) -> list[Verdict]:
    """The judge of ``preset`` over ``items`` of task ``task_id`` (items of other tasks are a configuration
    error)."""
    task, task_sha, vocabulary = task_entry(task_id)
    other = sorted({it.task for it in items} - {task_id})
    if other:
        raise PipelineConfigError(f"the items name other tasks than {task_id}: {other}")
    engine, who = judge_from_preset(preset, **overrides)
    out = engine.judge(task, vocabulary, items, base, progress)
    now = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    return [Verdict(item=it.id, item_sha256=it.sha256, task=task_id, task_sha256=task_sha, annotator=who,
                    created=now, **v) for it, v in zip(items, out)]
