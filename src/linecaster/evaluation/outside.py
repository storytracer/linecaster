"""Scorers that are reference code: each runs as its authors wrote it, in the environment of the scorer package that
hosts it (``scorers/<name>/``, ``environments/linecaster-<name>.py``), never in the scoring process.

A scoring prepares what they compare once: the ``text`` slot's pairs (the two strings of every page, text and lane,
after the output strategy and the lane) as ``OUT/prepared/text.parquet``, and the ``page`` slot's export (the ground
truth and the run in a suite's own format, or the page's texts before any lane: ``EXPORTS``) as
``OUT/prepared/<export>/``. ``run_outside`` then starts
``linecaster scorers run`` in each package's environment (``run_here`` is what runs there) and reads back the rows it
wrote, one per page (and text and lane): the scorer's values, as the rows of a scorer that runs in the scoring process hold them. A suite that only
prints totals is not hosted: every scorer returns rows per page.

A scorer may require toolchains (``ScorerDoc.requires``; ``linecaster.catalog.toolchains``): both sides stop before
anything is computed where one is not installed and complete here, naming ``linecaster toolchains install``; the
scorer's process has their ``bin`` folders first on its ``PATH``, and the scorer is given them (``given``).

Import-light: pyarrow when the pairs are read or written.
"""
from __future__ import annotations

import gzip
import json
import subprocess
from pathlib import Path
from typing import Any

from linecaster.evaluation.api import ENTRY_POINTS, PageExport, TextPair, Toolchain

#: the folder of a scoring's prepared comparisons, in its scores folder
PREPARED = "prepared"
#: the folder of the rows the scorer packages wrote, in the scores folder
OUTSIDE = "outside"
#: the exports of the page slot: a scorer's ``settings.export`` -> the function that writes it
EXPORTS = {"omnidocbench": "linecaster.evaluation.omnidocbench:export",
           "texts": "linecaster.evaluation.outside:export_texts"}


def environment_of(package: str) -> str:
    """The environment of a scorer package: its name without ``linecaster-``."""
    return package.removeprefix("linecaster-")


def write_prepared(pages: list[dict], folder: str | Path) -> Path:
    """The pages' prepared text pairs (each summary's ``prepared``, ``linecaster.evaluation.run.score_pair``; taken
    out of the summaries) as ``folder/text.parquet``: ``page_id``, ``item_id``, ``text``, ``lane``, ``reference``,
    ``output``, ``conventions``."""
    import pyarrow as pa
    import pyarrow.parquet as pq

    rows = []
    for p in pages:
        for pair in p.pop("prepared", None) or ():
            rows.append({"page_id": p["page_id"], "item_id": p.get("item_id"), **pair})
    schema = pa.schema([("page_id", pa.string()), ("item_id", pa.string()), ("text", pa.string()),
                        ("lane", pa.string()), ("reference", pa.string()), ("output", pa.string()),
                        ("conventions", pa.list_(pa.string()))])
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    pq.write_table(pa.Table.from_pylist(rows, schema=schema), folder / "text.parquet", compression="zstd")
    return folder / "text.parquet"


def installed() -> dict[str, Any]:
    """The scorers of the scorer packages installed in this environment: name -> entry point."""
    from importlib.metadata import entry_points

    return {ep.name: ep for ep in entry_points(group=ENTRY_POINTS)}


def required(ids: list[str]) -> list[str]:
    """The toolchains the scorers ``ids`` require (``ScorerDoc.requires``), each once."""
    from linecaster.catalog.registry import catalog

    return list(dict.fromkeys(t["id"] for sid in ids for t in catalog().scorer(sid).content.get("requires") or []))


def given(ids: list[str]) -> dict[str, Toolchain]:
    """The installed toolchains ``ids`` as a scorer is given them, after putting their ``bin`` folders first on this
    process's ``PATH``. Raises ``linecaster.catalog.toolchains.ToolchainError`` (naming ``linecaster toolchains
    install``) where one is not installed and complete."""
    import os

    from linecaster.catalog import toolchains
    from linecaster.catalog.registry import catalog

    toolchains.require(ids)
    out = {}
    for tid in reversed(ids):                                       # the first one named ends up first on the path
        os.environ.update(toolchains.environment(tid))
    for tid in ids:
        out[tid] = Toolchain(tid, catalog().toolchain(tid).sha256, str(toolchains.path(tid)),
                             tuple(str(b) for b in toolchains.bin_folders(tid)), toolchains.manifest(tid) or {})
    return out


def run_here(ids: list[str], prepared: str | Path, out: str | Path) -> int:
    """Runs the reference scorers ``ids`` in this environment (their package's) on a scoring's prepared comparisons
    and writes their rows to ``out`` (JSON Lines, gzipped); returns the number of rows. What ``linecaster scorers
    run`` does."""
    from linecaster.catalog.registry import catalog

    found = installed()
    prepared, out = Path(prepared), Path(out)
    rows: list[dict] = []
    pairs = None
    toolchains = given(required(ids))                               # before anything is computed
    for sid in ids:
        content = catalog().scorer(sid).content
        name = content["implementation"].get("scorer")
        if name not in found:
            raise ValueError(f"scorer {sid}: {name!r} is not installed here (installed: "
                             f"{', '.join(sorted(found)) or 'none'}); it runs in the environment of "
                             f"{content['implementation'].get('package')}")
        scorer = found[name].load()(**content["settings"])
        if content.get("requires"):
            scorer.toolchains = {t["id"]: toolchains[t["id"]] for t in content["requires"]}
        if content["slot"] == "text":
            if pairs is None:
                import pyarrow.parquet as pq

                pairs = pq.read_table(prepared / "text.parquet").to_pylist()
            for p in pairs:
                rows.append({"level": "page", "slot": "text", "scorer": sid, "page_id": p["page_id"],
                             "item_id": p["item_id"], "text": p["text"], "lane": p["lane"],
                             **scorer.score(TextPair(p["reference"], p["output"])),
                             "conventions": p.get("conventions") or []})
        elif content["slot"] == "page":
            folder = prepared / content["settings"]["export"]
            listing = json.loads((folder / "pages.json").read_text(encoding="utf-8"))
            work = out.parent / f"{sid}.work"
            work.mkdir(parents=True, exist_ok=True)
            export = PageExport(str(folder), tuple(p["page_id"] for p in listing), str(work))
            items = {p["page_id"]: p.get("item_id") for p in listing}
            for values in scorer.score(export):
                rows.append({"level": "page", "slot": "page", "scorer": sid, "item_id": items.get(values["page_id"]),
                             **values})
        else:
            raise ValueError(f"scorer {sid}: a scorer package fills the text or the page slot, not {content['slot']}")
    out.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(out, "wt", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    return len(rows)


def export_texts(folder, truth_rows: dict[str, dict], run_rows: dict[str, dict | None], transcription: str = "ocr_new",
                 truth_transcription: str = "ground_truth", tables: str = "data", strategy: str | None = None,
                 policy=None) -> dict:
    """The export ``texts``: each page's texts as rendered, before any lane, for a scorer that normalizes by itself
    and compares the output with several texts of the ground truth at once. ``folder/texts.parquet`` holds, per
    page, ``page_id``, ``full`` and ``body`` (the ground truth's texts of those names,
    ``linecaster.evaluation.render``) and ``output`` (the run's full text; empty for a page the run lacks or
    failed), each written by the output ``strategy`` (``None``: as read). Returns the counts."""
    import pyarrow as pa
    import pyarrow.parquet as pq

    from linecaster.catalog.registry import catalog
    from linecaster.data import Page
    from linecaster.data.policy import DEFAULT_POLICY
    from linecaster.data.upgrade import upgrade
    from linecaster.evaluation.render import text

    policy = policy if policy is not None else DEFAULT_POLICY
    written = catalog().strategy(strategy or "literal", use="output")
    rows, missing, failed = [], 0, 0
    for pid, row in truth_rows.items():
        gt = Page.model_validate(upgrade(row)["page"]).transcriptions[truth_transcription]
        out_row = run_rows.get(pid)
        t = None
        if out_row is not None and not out_row.get("errors"):
            t = Page.model_validate(upgrade(out_row)["page"]).transcriptions.get(transcription)
        missing += out_row is None
        failed += out_row is not None and bool(out_row.get("errors"))
        rows.append({"page_id": pid, "full": written.text(text(gt, "full", policy)),
                     "body": written.text(text(gt, "body", policy)),
                     "output": written.text(text(t, "full", policy)) if t is not None else ""})
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    schema = pa.schema([(name, pa.string()) for name in ("page_id", "full", "body", "output")])
    pq.write_table(pa.Table.from_pylist(rows, schema=schema), folder / "texts.parquet", compression="zstd")
    return {"pages": len(rows), "missing": missing, "failed": failed}


def write_export(kind: str, folder: str | Path, truth_rows: dict[str, dict], run_rows: dict[str, dict | None],
                 benchmark, transcription: str, policy) -> Path:
    """The page slot's export ``kind`` (``EXPORTS``) of the benchmark's pages into ``folder/<kind>``, with
    ``pages.json`` (the page and item ids in it)."""
    from linecaster.evaluation.api import load

    if kind not in EXPORTS:
        raise ValueError(f"unknown export {kind!r}; known: {', '.join(EXPORTS)}")
    target = Path(folder) / kind
    load(EXPORTS[kind])(target, truth_rows, run_rows, transcription, benchmark.dataset.transcription,
                        benchmark.elements.tables, None if benchmark.output == "literal" else benchmark.output,
                        policy)
    listing = [{"page_id": pid, "item_id": (row.get("page") or {}).get("item_id")} for pid, row in truth_rows.items()]
    (target / "pages.json").write_text(json.dumps(listing, ensure_ascii=False), encoding="utf-8")
    return target


def run_outside(packages: dict[str, list[str]], out: str | Path) -> list[dict]:
    """Runs each scorer package's scorers (``packages``: package -> scorer ids) on the prepared comparisons in
    ``out/prepared``, each package in its environment, and returns their rows. Where this process already is that
    environment, or the package is installed here and has no environment of its own, they run here."""
    import os

    from linecaster.cli import ENVIRONMENT, environment_command

    out = Path(out)
    if "://" in str(out):
        raise ValueError("scorers that are reference code need a local scores folder")
    from linecaster.catalog import toolchains

    toolchains.require(required([sid for ids in packages.values() for sid in ids]))    # before any environment starts
    rows: list[dict] = []
    for package, ids in packages.items():
        name = environment_of(package)
        target = out / OUTSIDE / f"{name}.jsonl.gz"
        args = ["scorers", "run", *(x for sid in ids for x in ("--scorer", sid)), "--prepared", str(out / PREPARED),
                "--out", str(target)]
        cmd = None if os.environ.get(ENVIRONMENT) == name else environment_command(name, args)
        if cmd is None:
            run_here(ids, out / PREPARED, target)
        else:
            env = {k: v for k, v in os.environ.items() if k != "VIRTUAL_ENV"}
            done = subprocess.run(cmd, env={**env, ENVIRONMENT: name}, capture_output=True, text=True)
            if done.returncode != 0:
                raise RuntimeError(f"the scorers of {package} ({', '.join(ids)}) failed in their environment:\n"
                                   f"{(done.stderr or done.stdout)[-4000:]}")
        with gzip.open(target, "rt", encoding="utf-8") as fh:
            rows += [json.loads(line) for line in fh if line.strip()]
    return rows


__all__ = ["EXPORTS", "OUTSIDE", "PREPARED", "environment_of", "given", "installed", "required", "run_here",
           "run_outside", "write_export", "write_prepared"]
