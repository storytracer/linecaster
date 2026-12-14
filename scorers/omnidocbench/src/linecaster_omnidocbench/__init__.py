"""OmniDocBench's end-to-end evaluation as a linecaster scorer (``linecaster.evaluation.api``, the ``page`` slot):
the suite's own code at a pinned commit, run as its authors wrote it, in its own environment, and its results read
back per page.

The suite needs a Python this package cannot run on, and it is no installable library (its package is named
``src``, and it writes ``./result`` and ``./logs`` where it is started), so nothing of it is imported or copied:

* ``checkout``: the suite's repository at the pinned commit, fetched once into linecaster's cache
  (``<cache>/scorers/omnidocbench/<commit>``) and checked on every use (``HEAD`` is the commit, no tracked file is
  changed);
* ``command``: the suite's own entry point (``pdf_validation.py --config``), started by uv in the suite's own
  project environment (its ``pyproject.toml``, the Python the scorer's settings name), with the scorer's work
  folder as the working directory;
* ``config``: the suite's end-to-end config, written by the scorer: the export's ground truth and predictions, text
  edit distance, formula edit distance (and CDM where its toolchain is installed), table TEDS, TEDS structure-only
  and edit distance, reading-order edit distance; the matching's settings are those of the suite's own
  ``configs/end2end.yaml``;
* ``read_results``: the suite's per-sample and per-page result files as one row per page.

The values of a row (each ``None`` where the page has nothing of the kind), for ``text``, ``formula`` and ``table``
(``<e>``) alike:

* ``<e>_n``, ``<e>_edit_sum``: the samples (matched elements) the suite scored by edit distance, and their summed
  normalized edit distances;
* ``<e>_edits``, ``<e>_length``: their summed edit distances and their summed lengths (the longer of the two
  sides);
* ``<e>_edit_page``, ``<e>_pages``: the page's edit distance as the suite's own per-page file reports it (edits
  over lengths), and 1 where there is one.

And further:

* ``table_teds_n``, ``table_teds_sum``, ``table_teds_structure_sum``: the table pairs and their summed TEDS and
  TEDS structure-only; ``table_teds_page``, ``table_teds_structure_page``, ``table_teds_pages``: the page's mean
  over its table pairs, and 1 where there is one (a page whose ground truth has a table and the suite no sample: 0,
  as the suite counts it);
* ``teds_timeouts``, ``teds_errors``: the table pairs the suite's TEDS timed out or failed on; it scores them 0;
* ``formula_cdm_n``, ``formula_cdm_sum``, ``formula_cdm_page``, ``formula_cdm_pages``: the same for CDM, where it
  ran; ``formula_metric``: ``cdm`` where CDM ran beside the edit distance, else ``edit``;
* ``order_edit_page``, ``order_edits``, ``order_length``, ``order_pages``: the reading order's edit distance (one
  sample per page);
* ``match_fallback``: the reason the suite's matching fell back on for the page (a timeout), else ``None``.

Import-light: the standard library and ``linecaster.evaluation.api``."""
from __future__ import annotations

import json
import math
import os
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any, ClassVar

from linecaster.evaluation.api import PageExport, Values

__version__ = "0.1.0"

#: the User-Agent of the fetch (linecaster's, ``linecaster.net.http.USER_AGENT``)
USER_AGENT = "HF-Research/1.0"
#: the suite's elements (the keys of its config's ``metrics`` and of its result files) -> the prefix of their values
ELEMENTS = {"text_block": "text", "display_formula": "formula", "table": "table", "reading_order": "order"}
#: the ground truth's categories whose pages the suite counts with 0 where it has no sample of them
#: (``End2EndDataset._collect_gt_pages_by_element``)
COUNTED = {"table": "table", "equation_isolated": "display_formula"}
#: the matching's settings, as the suite's own ``configs/end2end.yaml`` has them at the pinned commit
MATCHING = {"match_method": "quick_match", "quick_match_truncated_timeout_sec": 300, "match_timeout_sec": 420,
            "timeout_fallback_max_chunk_span": 10, "timeout_fallback_order_penalty": 0.10}
#: the programs the suite's CDM needs (its ``pyproject.toml``: TeX Live, ImageMagick 7, Ghostscript)
CDM_TOOLS = ("pdflatex", "kpsewhich", "magick", "gs")
#: the suite's environment variables that are passed on: how many workers run, and where its TeX installation is.
#: Every other variable of its own (``OMNIDOCBENCH_*``, ``CDM_*``, ``FORMULA_*``: timeouts, switches of the
#: matching and of CDM) changes what it computes and is not passed on, so that a row depends on the scorer's
#: settings only
KEPT = ("OMNIDOCBENCH_MATCH_WORKERS", "OMNIDOCBENCH_TEDS_WORKERS", "OMNIDOCBENCH_CDM_WORKERS")
TEX = ("CDM_TEXLIVE_ROOT", "OMNIDOCBENCH_TEXLIVE_ROOT", "CDM_TEXLIVE_BIN", "OMNIDOCBENCH_TEXLIVE_BIN",
       "CDM_PDFLATEX", "OMNIDOCBENCH_PDFLATEX", "CDM_KPSEWHICH", "OMNIDOCBENCH_KPSEWHICH")
_OWN = ("OMNIDOCBENCH_", "CDM_", "FORMULA_")
#: variables that would move uv's environment or Python's imports
_DROPPED = ("VIRTUAL_ENV", "UV_PROJECT_ENVIRONMENT", "PYTHONPATH", "PYTHONHOME")


def cache_dir() -> Path:
    """linecaster's cache folder: ``$LINECASTER_CACHE``, else ``$XDG_CACHE_HOME/linecaster``, else
    ``~/.cache/linecaster``."""
    base = os.environ.get("LINECASTER_CACHE")
    if base:
        return Path(base)
    return Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "linecaster"


def _git(folder: Path, *args: str) -> str:
    done = subprocess.run(["git", "-c", f"http.userAgent={USER_AGENT}", *args], cwd=folder, capture_output=True,
                          text=True, check=False)
    if done.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed in {folder}:\n{done.stderr[-2000:]}")
    return done.stdout.strip()


def checkout(repository: str, commit: str) -> Path:
    """The suite's repository at ``commit`` (a full commit hash, never a branch) as a folder of linecaster's cache,
    fetched when it is not there; raises where its ``HEAD`` is not the commit or a tracked file is changed."""
    if len(commit) != 40 or any(c not in "0123456789abcdef" for c in commit):
        raise ValueError(f"the suite is pinned by a full commit hash, not {commit!r}")
    folder = cache_dir() / "scorers" / "omnidocbench" / commit
    if not (folder / ".git").exists():
        folder.parent.mkdir(parents=True, exist_ok=True)
        fresh = folder.with_name(f"{commit}.{os.getpid()}.tmp")
        shutil.rmtree(fresh, ignore_errors=True)
        fresh.mkdir()
        try:
            _git(fresh, "init", "--quiet")
            _git(fresh, "fetch", "--quiet", "--depth", "1", repository, commit)
            _git(fresh, "checkout", "--quiet", "--detach", "FETCH_HEAD")
            try:
                fresh.rename(folder)
            except OSError:                                         # another run fetched it meanwhile
                if not (folder / ".git").exists():
                    raise
        finally:
            shutil.rmtree(fresh, ignore_errors=True)
    head = _git(folder, "rev-parse", "HEAD")
    if head != commit:
        raise RuntimeError(f"{folder}: HEAD is {head}, not the pinned commit {commit}")
    changed = _git(folder, "status", "--porcelain", "--untracked-files=no")
    if changed:
        raise RuntimeError(f"{folder}: files of the pinned commit are changed:\n{changed}")
    return folder


def cdm_available() -> bool:
    """Whether the programs the suite's CDM needs are installed: ``CDM_TOOLS`` on ``PATH``, the two of TeX also
    where one of the suite's variables (``TEX``) says where they are."""
    tex = any(os.environ.get(name) for name in TEX)
    return all(shutil.which(tool) or (tex and tool in ("pdflatex", "kpsewhich")) for tool in CDM_TOOLS)


def config(truth: str | Path, predictions: str | Path, teds_timeout_sec: float, cdm: bool) -> dict:
    """The suite's end-to-end config for a ground-truth JSON and a folder of predictions."""
    formula = ["Edit_dist", "CDM"] if cdm else ["Edit_dist"]
    return {"end2end_eval": {
        "metrics": {
            "text_block": {"metric": ["Edit_dist"]},
            "display_formula": {"metric": formula},
            "table": {"metric": ["TEDS", "Edit_dist"], "teds_timeout_sec": teds_timeout_sec},
            "reading_order": {"metric": ["Edit_dist"]},
        },
        "dataset": {"dataset_name": "end2end_dataset", "ground_truth": {"data_path": str(truth)},
                    "prediction": {"data_path": str(predictions)}, **MATCHING},
    }}


def save_name(predictions: str | Path, match_method: str = MATCHING["match_method"]) -> str:
    """The prefix of the suite's result files (its ``build_save_name``): the prediction folder's name and the
    matching method."""
    return os.path.basename(str(predictions)) + "_" + match_method


def command(suite: str | Path, config_path: str | Path, python: str, exclude_newer: str | None = None) -> list[str]:
    """The command that runs the suite's own entry point in its own project environment."""
    cmd = ["uv", "run", "--project", str(suite), "--python", python]
    if exclude_newer:
        cmd += ["--exclude-newer", exclude_newer]
    return [*cmd, "python", str(Path(suite) / "pdf_validation.py"), "--config", str(config_path)]


def environment() -> dict[str, str]:
    """The environment the suite runs in: this process's, without the variables that would move uv's environment or
    Python's imports and without the suite's own variables that change what it computes (``KEPT`` and ``TEX``
    stay)."""
    return {k: v for k, v in os.environ.items()
            if k not in _DROPPED and (not k.startswith(_OWN) or k in KEPT or k in TEX)}


def page_name(img_id: Any) -> str:
    """The page (the ground truth's image name) of a sample's ``img_id``, by the suite's own rule: the id itself
    where it ends in ``.jpg`` or ``.png``, else the id without its last ``_<n>`` (formula samples)."""
    name = str(img_id or "")
    return name if name.endswith((".jpg", ".png")) else "_".join(name.split("_")[:-1])


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float) or not math.isfinite(value):
        return None
    return value


def _load(path: Path, default: Any = None) -> Any:
    if not path.exists():
        if default is None:
            raise FileNotFoundError(f"the suite wrote no {path.name} (see suite.log beside its result folder)")
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def _mean(scores: list[float]) -> float:
    return sum(scores) / len(scores)


def read_results(result: str | Path, save: str, pages: dict[str, str], truth: list[dict] | None = None,
                 cdm: bool = False) -> list[Values]:
    """The suite's result files in ``result`` (prefix ``save``) as one row per page, in the order of ``pages``
    (page id -> the page's image name in the ground truth); the values are the module docstring's. ``truth`` (the
    ground-truth JSON's pages) names the pages the suite counts with 0 where it has no table or formula sample of
    them; ``cdm``: whether CDM ran.

    Read per sample from ``<save>_<element>_result.json`` (grouped by ``img_id``, ``page_name``), per page from
    ``<save>_<element>_per_page_edit.json``, and the timeouts and fallbacks from ``<save>_metric_result.json``."""
    result = Path(result)
    samples: dict[str, dict[str, list[dict]]] = {}
    per_page: dict[str, dict[str, Any]] = {}
    for element in ELEMENTS:
        grouped: dict[str, list[dict]] = {}
        for sample in _load(result / f"{save}_{element}_result.json"):
            grouped.setdefault(page_name(sample.get("img_id")), []).append(sample)
        samples[element] = grouped
        per_page[element] = _load(result / f"{save}_{element}_per_page_edit.json", {})
    aggregate = _load(result / f"{save}_metric_result.json")
    debug = ((aggregate.get("table") or {}).get("metric_debug") or {}).get("TEDS") or {}
    cases = {kind: [page_name(c.get("img_id")) for c in debug.get(f"{kind}_cases") or []]
             for kind in ("timeout", "error")}
    fallbacks: dict[str, str] = {}
    for reason, names in ((aggregate.get("match_debug") or {}).get("text_match_fallback_pages") or {}).items():
        for name in names:
            fallbacks.setdefault(name, reason)
    counted: dict[str, set[str]] = {element: set() for element in COUNTED.values()}
    for entry in truth or []:
        name = os.path.basename((entry.get("page_info") or {}).get("image_path") or "")
        for det in entry.get("layout_dets") or []:
            if name and not det.get("ignore", False) and det.get("category_type") in COUNTED:
                counted[COUNTED[det["category_type"]]].add(name)

    def mean_per_page(row: Values, key: str, scores: list[float], name: str, element: str) -> None:
        """The suite's page mean of a score that is no edit distance: over the page's samples, and 0 for a page
        the ground truth has the element on without a sample."""
        value = _mean(scores) if scores else (0.0 if name in counted[element] else None)
        row[f"{key}_page"] = value
        row[f"{key if key != 'table_teds_structure' else 'table_teds'}_pages"] = None if value is None else 1

    rows: list[Values] = []
    for page_id, name in pages.items():
        row: Values = {"page_id": page_id}
        for element, prefix in ELEMENTS.items():
            scored = [s for s in samples[element].get(name, []) if "Edit_dist" in (s.get("metric") or {})]
            page_value = _number(per_page[element].get(name))
            if element != "reading_order":
                row[f"{prefix}_n"] = len(scored) or None
                row[f"{prefix}_edit_sum"] = sum(s["metric"]["Edit_dist"] for s in scored) if scored else None
            row[f"{prefix}_edits"] = sum(s["Edit_num"] for s in scored) if scored else None
            row[f"{prefix}_length"] = sum(s["upper_len"] for s in scored) if scored else None
            row[f"{prefix}_edit_page"] = page_value
            row[f"{prefix}_pages"] = None if page_value is None else 1
        tables = [s["metric"] for s in samples["table"].get(name, []) if "TEDS" in (s.get("metric") or {})]
        row["table_teds_n"] = len(tables) or None
        row["table_teds_sum"] = sum(m["TEDS"] for m in tables) if tables else None
        row["table_teds_structure_sum"] = sum(m["TEDS_structure_only"] for m in tables) if tables else None
        mean_per_page(row, "table_teds", [m["TEDS"] for m in tables], name, "table")
        mean_per_page(row, "table_teds_structure", [m["TEDS_structure_only"] for m in tables], name, "table")
        row["teds_timeouts"] = cases["timeout"].count(name) if tables else None
        row["teds_errors"] = cases["error"].count(name) if tables else None
        scores = [s["metric"]["CDM"] for s in samples["display_formula"].get(name, [])
                  if "CDM" in (s.get("metric") or {})] if cdm else []
        row["formula_cdm_n"] = len(scores) or None
        row["formula_cdm_sum"] = sum(scores) if scores else None
        if cdm:
            mean_per_page(row, "formula_cdm", scores, name, "display_formula")
        else:
            row["formula_cdm_page"] = row["formula_cdm_pages"] = None
        row["formula_metric"] = "cdm" if cdm else "edit"
        row["match_fallback"] = fallbacks.get(name)
        rows.append(row)
    return rows


class OmniDocBenchEnd2End:
    """OmniDocBench's end-to-end evaluation of an export (``linecaster.evaluation.omnidocbench.export``): one row
    per page (module docstring).

    Args:
        repository: the suite's repository (a URL git fetches from).
        commit: the commit of it that is run, a full hash.
        python: the Python the suite runs on (its ``requires-python``), as uv names it.
        exclude_newer: uv's ``--exclude-newer`` for the suite's environment (a date or timestamp): the suite pins
            only the packages it names, and this keeps what they depend on from moving; ``None``: the newest.
        teds_timeout_sec: the seconds the suite gives one table pair's TEDS before it scores the pair 0; 0 or
            less: no limit.
        cdm: whether formulas are also scored by CDM, which needs a TeX installation: ``auto`` (where
            ``CDM_TOOLS`` are installed), ``True`` (an error where they are not) or ``False``.
        export: the export it reads (the catalog entry's setting; the scoring writes it).
    """

    slot: ClassVar[str] = "page"

    def __init__(self, *, repository: str, commit: str, python: str = "3.10", exclude_newer: str | None = None,
                 teds_timeout_sec: float = 120, cdm: bool | str = "auto", export: str = "omnidocbench"):
        if cdm not in ("auto", True, False):
            raise ValueError(f"cdm is auto, true or false, not {cdm!r}")
        self.repository, self.commit, self.python = repository, commit, str(python)
        self.exclude_newer = str(exclude_newer) if exclude_newer else None
        self.teds_timeout_sec, self.cdm, self.export = teds_timeout_sec, cdm, export

    def score(self, export: PageExport) -> list[Values]:
        folder, work = Path(export.folder).resolve(), Path(export.work).resolve()
        truth_path, predictions = folder / "truth.json", folder / "predictions"
        truth = json.loads(truth_path.read_text(encoding="utf-8"))
        names = {os.path.basename((entry.get("page_info") or {}).get("image_path") or "") for entry in truth}
        pages = {page_id: f"{page_id}.png" for page_id in export.pages}
        lacking = [p for p, name in pages.items() if name not in names or not (predictions / f"{p}.md").exists()]
        if lacking:
            raise ValueError(f"{folder}: the export lacks the ground truth (image_path <page id>.png) or the "
                             f"prediction (predictions/<page id>.md) of {len(lacking)} pages: {lacking[:5]}")
        cdm = cdm_available() if self.cdm == "auto" else bool(self.cdm)
        if cdm and not cdm_available():
            raise RuntimeError(f"CDM needs {', '.join(CDM_TOOLS)} (a TeX installation, ImageMagick 7, Ghostscript)")
        suite = checkout(self.repository, self.commit)
        work.mkdir(parents=True, exist_ok=True)
        for stale in ("result", "logs"):
            shutil.rmtree(work / stale, ignore_errors=True)
        config_path = work / "config.yaml"                          # JSON, which YAML's loaders read
        config_path.write_text(json.dumps(config(truth_path, predictions, self.teds_timeout_sec, cdm), indent=2),
                               encoding="utf-8")
        cmd = command(suite, config_path, self.python, self.exclude_newer)
        env = environment()
        started = time.monotonic()
        with open(work / "suite.log", "w", encoding="utf-8") as log:
            done = subprocess.run(cmd, cwd=work, env=env, stdout=log, stderr=subprocess.STDOUT, check=False)
        seconds = time.monotonic() - started
        if done.returncode != 0:
            tail = (work / "suite.log").read_text(encoding="utf-8", errors="replace")[-4000:]
            raise RuntimeError(f"the suite failed ({' '.join(cmd)}, in {work}):\n{tail}")
        frozen = subprocess.run(["uv", "pip", "freeze", "--exclude-editable", "--python",
                                 str(suite / ".venv" / "bin" / "python")], env=env, capture_output=True, text=True,
                                check=False)
        if frozen.returncode == 0:
            (work / "environment.txt").write_text(frozen.stdout, encoding="utf-8")
        record = {"repository": self.repository, "commit": self.commit, "command": cmd, "python": self.python,
                  "exclude_newer": self.exclude_newer, "teds_timeout_sec": self.teds_timeout_sec,
                  "formula_metric": "cdm" if cdm else "edit", "pages": len(pages), "seconds": round(seconds, 3),
                  "adapter": __version__}
        (work / "run.json").write_text(json.dumps(record, indent=2), encoding="utf-8")
        return read_results(work / "result", save_name(predictions), pages, truth, cdm)


__all__ = ["CDM_TOOLS", "ELEMENTS", "KEPT", "MATCHING", "TEX", "OmniDocBenchEnd2End", "cache_dir", "cdm_available",
           "checkout", "command", "config", "environment", "page_name", "read_results", "save_name"]
