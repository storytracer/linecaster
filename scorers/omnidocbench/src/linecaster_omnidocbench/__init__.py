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
* ``config``: the suite's end-to-end config, written by the scorer: the export's ground truth and predictions, and
  either (``cdm=False``) text edit distance, formula edit distance, table TEDS, TEDS structure-only and edit
  distance and reading-order edit distance, or (``cdm=True``) the display formulas' CDM alone; the matching's
  settings are those of the suite's own ``configs/end2end.yaml``;
* ``read_results`` and ``read_cdm_results``: the suite's per-sample and per-page result files as one row per page.

A scorer computes one of the two (the setting ``cdm``), never whichever the machine allows. CDM renders formulas
with a TeX installation, ImageMagick and Ghostscript, and where one of them is missing the suite scores every
formula 0 without saying so. The scorer with ``cdm=True`` therefore takes these programs from the toolchain its
catalog entry requires (``linecaster.evaluation.api.Toolchain``, given by whoever runs the scorer; installed by
``linecaster toolchains install``) and from nowhere else, not from ``PATH`` and not from the suite's variables, so
that every machine renders with the same programs; ``check_toolchain`` proves them before the suite runs.

The values of a row without CDM (each ``None`` where the page has nothing of the kind), for ``text``, ``formula``
and ``table`` (``<e>``) alike:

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
* ``order_edit_page``, ``order_edits``, ``order_length``, ``order_pages``: the reading order's edit distance (one
  sample per page);
* ``match_fallback``: the reason the suite's matching fell back on for the page (a timeout), else ``None``.

The values of a row with CDM:

* ``formula_cdm_n``, ``formula_cdm_sum``: the display formulas the suite scored by CDM, and their summed scores;
* ``formula_cdm_page``, ``formula_cdm_pages``: the page's mean over its formulas, and 1 where there is one (a page
  whose ground truth has a display formula and the suite no sample: 0, as the suite counts it);
* ``formula_cdm_zeros``: the formulas scored 0: a formula without a counterpart, one that could not be rendered
  (the suite does not tell the two apart) or one CDM failed on;
* ``formula_cdm_errors``: the formulas the suite's CDM raised an error on; it scores them 0;
* ``match_fallback``: as above.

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

from linecaster.evaluation.api import PageExport, Toolchain, Values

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
#: the suite's environment variables that are passed on: how many workers run, and whether CDM keeps its pictures
#: of every formula. Every other variable of its own (``OMNIDOCBENCH_*``, ``CDM_*``, ``FORMULA_*``: timeouts,
#: switches of the matching and of CDM, CDM's CJK font, the place of a TeX installation) changes what it computes
#: and is not passed on, so that a row depends on the scorer's settings only
KEPT = ("OMNIDOCBENCH_MATCH_WORKERS", "OMNIDOCBENCH_TEDS_WORKERS", "OMNIDOCBENCH_CDM_WORKERS", "CDM_SAVE_VIS")
_OWN = ("OMNIDOCBENCH_", "CDM_", "FORMULA_")
#: variables that would move uv's environment or Python's imports
_DROPPED = ("VIRTUAL_ENV", "UV_PROJECT_ENVIRONMENT", "PYTHONPATH", "PYTHONHOME")

#: the programs the suite's CDM starts: ``pdflatex`` (a formula as a PDF) and ``magick`` (ImageMagick 7's command;
#: the PDF as a PNG, at 200 dpi), which reads a PDF through Ghostscript (``gs``); the suite looks files up with
#: ``kpsewhich``
CDM_PROGRAMS = ("pdflatex", "kpsewhich", "magick", "gs")
#: the files of a TeX installation CDM's three document templates load (``latex2bbox_color.py``): the class, the
#: packages, and for formulas with CJK characters the package ``CJK`` with the font family ``gkai`` in UTF-8
CDM_TEX_FILES = ("article.cls", "geometry.sty", "booktabs.sty", "multirow.sty", "amsmath.sty", "amssymb.sty",
                 "upgreek.sty", "xcolor.sty", "CJK.sty", "c70gkai.fd")
#: asks the suite, in its own environment, which TeX installation its CDM uses and where it finds ``CDM_TEX_FILES``
PROBE = ("import json, sys\n"
         "from src.metrics.cdm.modules import texlive_env as t\n"
         "found = {'runtime': t.describe_tex_runtime(), 'path': t.build_tex_env().get('PATH', ''),\n"
         "         'files': {name: t._kpsewhich_lookup(name) for name in sys.argv[1:]}}\n"
         "print('linecaster-probe ' + json.dumps(found))\n")
#: a document as CDM's templates write one, with every package of theirs and a CJK character: what ``check_toolchain``
#: renders
CHECK_DOCUMENT = r"""\documentclass[12pt]{article}
\usepackage[landscape]{geometry}
\usepackage{geometry}
\geometry{a4paper,scale=0.98}
\pagestyle{empty}
\usepackage{booktabs}
\usepackage{multirow}
\usepackage{amsmath}
\usepackage{upgreek}
\usepackage{CJK}
\usepackage{amssymb}
\usepackage{xcolor}
\begin{document}
\begin{CJK}{UTF8}{gkai}
\begin{displaymath}
\textcolor[RGB]{0,0,5}{E} = \frac{1}{2} m v^{2} + \upalpha \mathbb{R} \text{速度}
\end{displaymath}
\end{CJK}
\end{document}
"""


class ToolchainError(RuntimeError):
    """The toolchain of the suite's CDM is missing or incomplete."""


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
        import tempfile

        # a folder of its own for every process and thread that fetches, beside the cache's (one rename apart)
        fresh = Path(tempfile.mkdtemp(prefix=f"{commit}.", suffix=".tmp", dir=folder.parent))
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


def config(truth: str | Path, predictions: str | Path, teds_timeout_sec: float, cdm: bool) -> dict:
    """The suite's end-to-end config for a ground-truth JSON and a folder of predictions: with ``cdm`` the display
    formulas' CDM and nothing else (the suite still matches every page), without it every other score."""
    if cdm:
        metrics: dict = {"display_formula": {"metric": ["CDM"]}}
    else:
        metrics = {
            "text_block": {"metric": ["Edit_dist"]},
            "display_formula": {"metric": ["Edit_dist"]},
            "table": {"metric": ["TEDS", "Edit_dist"], "teds_timeout_sec": teds_timeout_sec},
            "reading_order": {"metric": ["Edit_dist"]},
        }
    return {"end2end_eval": {
        "metrics": metrics,
        "dataset": {"dataset_name": "end2end_dataset", "ground_truth": {"data_path": str(truth)},
                    "prediction": {"data_path": str(predictions)}, **MATCHING},
    }}


def save_name(predictions: str | Path, match_method: str = MATCHING["match_method"]) -> str:
    """The prefix of the suite's result files (its ``build_save_name``): the prediction folder's name and the
    matching method."""
    return os.path.basename(str(predictions)) + "_" + match_method


def _in_suite(suite: str | Path, python: str, exclude_newer: str | None = None) -> list[str]:
    cmd = ["uv", "run", "--project", str(suite), "--python", python]
    return [*cmd, "--exclude-newer", exclude_newer] if exclude_newer else cmd


def command(suite: str | Path, config_path: str | Path, python: str, exclude_newer: str | None = None) -> list[str]:
    """The command that runs the suite's own entry point in its own project environment."""
    return [*_in_suite(suite, python, exclude_newer), "python", str(Path(suite) / "pdf_validation.py"), "--config",
            str(config_path)]


def environment() -> dict[str, str]:
    """The environment the suite runs in: this process's, without the variables that would move uv's environment or
    Python's imports and without the suite's own variables that change what it computes (``KEPT`` stay)."""
    return {k: v for k, v in os.environ.items() if k not in _DROPPED and (not k.startswith(_OWN) or k in KEPT)}


# ------------------------------------------------------------------------------------------ CDM's toolchain

def _first_line(cmd: list[str], env: dict[str, str] | None = None) -> str:
    try:
        done = subprocess.run(cmd, capture_output=True, text=True, timeout=30, env=env, check=False)
    except (OSError, subprocess.SubprocessError) as e:
        return f"unavailable ({type(e).__name__})"
    lines = [line.strip() for line in (done.stdout + done.stderr).splitlines() if line.strip()]
    return lines[0] if lines else f"exit code {done.returncode}"


def _refuse(missing: list[str]) -> None:
    if missing:
        raise ToolchainError("the suite's CDM cannot run, and a scorer with cdm: true computes nothing else:\n- "
                             + "\n- ".join(missing))


def cdm_programs(toolchains: dict[str, Toolchain] | None) -> dict[str, str]:
    """CDM's programs (``CDM_PROGRAMS``) in the toolchains the scorer was given: name -> path. They are looked up in
    the toolchains' ``bin`` folders only. Raises ``ToolchainError`` where the scorer was given none or one of the
    programs is in none of them."""
    if not toolchains:
        raise ToolchainError("the scorer with cdm: true was given no toolchain: its catalog entry requires one "
                             "(requires), which linecaster toolchains install ID installs and a scoring hands over")
    folders = os.pathsep.join(b for t in toolchains.values() for b in t.bin)
    found = {program: shutil.which(program, path=folders) for program in CDM_PROGRAMS}
    _refuse([f"{program} is in none of the toolchains {', '.join(toolchains)}" for program, where in found.items()
             if where is None])
    return found


def cdm_environment(programs: dict[str, str], toolchains: dict[str, Toolchain]) -> dict[str, str]:
    """The environment the suite's CDM runs in: ``environment()`` with the toolchains' ``bin`` folders first on
    ``PATH`` (where the suite finds ``magick``, and ImageMagick ``gs``) and the suite's own variables for the place
    of TeX set to the toolchain's ``pdflatex`` and ``kpsewhich``, which the suite then prefers to every other."""
    env = environment()
    folders = [b for t in toolchains.values() for b in t.bin]
    rest = [p for p in env.get("PATH", "").split(os.pathsep) if p and p not in folders]
    return {**env, "PATH": os.pathsep.join(folders + rest), "CDM_PDFLATEX": programs["pdflatex"],
            "CDM_KPSEWHICH": programs["kpsewhich"], "CDM_TEXLIVE_BIN": os.path.dirname(programs["pdflatex"])}


def check_toolchain(suite: str | Path, work: str | Path, python: str, exclude_newer: str | None,
                    programs: dict[str, str], env: dict[str, str]) -> dict:
    """Proves that the suite's CDM renders a formula with the toolchain's programs (``cdm_programs``, in the
    environment ``cdm_environment``), or raises ``ToolchainError`` naming what is wrong: the suite itself, asked in
    its own environment (``PROBE``), resolves the toolchain's ``pdflatex`` and ``kpsewhich`` and no others, and
    finds every file its templates load (``CDM_TEX_FILES``); ``magick`` and ``gs`` are the toolchain's on the
    ``PATH`` the suite starts them from; and a document as CDM writes one (``CHECK_DOCUMENT``) is rendered the way
    CDM does it, by ``pdflatex`` and then ``magick -density 200 -quality 100 <pdf>[0] <png>``, in
    ``work/toolchain``. Returns the programs with their versions."""
    probe = subprocess.run([*_in_suite(suite, python, exclude_newer), "python", "-c", PROBE, *CDM_TEX_FILES],
                           cwd=work, env=env, capture_output=True, text=True, check=False)
    line = next((x for x in probe.stdout.splitlines() if x.startswith("linecaster-probe ")), None)
    if probe.returncode != 0 or line is None:
        raise RuntimeError(f"the suite did not say which TeX installation it uses:\n{probe.stderr[-2000:]}")
    found = json.loads(line.removeprefix("linecaster-probe "))
    runtime, path = found["runtime"], found["path"]
    missing = [f"the suite resolves {runtime.get(program)!r} as {program}, not the toolchain's {programs[program]}"
               for program in ("pdflatex", "kpsewhich")
               if os.path.realpath(runtime.get(program) or "") != os.path.realpath(programs[program])]
    missing += [f"the suite would start {shutil.which(program, path=path)} as {program}, not the toolchain's "
                f"{programs[program]}" for program in ("magick", "gs")
                if os.path.realpath(shutil.which(program, path=path) or "") != os.path.realpath(programs[program])]
    if not missing:
        missing += [f"{name} is not in the toolchain's TeX installation (kpsewhich finds none)"
                    for name, where in found["files"].items() if not os.path.isfile(where)]
    _refuse(missing)
    folder = Path(work) / "toolchain"
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    (folder / "check.tex").write_text(CHECK_DOCUMENT, encoding="utf-8")
    tex_env = {**env, "PATH": path}
    latex = subprocess.run([programs["pdflatex"], "-interaction=nonstopmode", "-halt-on-error", "check.tex"],
                           cwd=folder, env=tex_env, capture_output=True, text=True, errors="replace", check=False)
    if latex.returncode != 0 or not (folder / "check.pdf").is_file():
        errors = [x for x in latex.stdout.splitlines() if x.startswith("!")]
        said = " ".join(errors[:3]) or latex.stdout[-300:]
        _refuse([f"pdflatex could not write a formula with CJK text as CDM does ({folder / 'check.log'}): {said}"])
    magick = subprocess.run([programs["magick"], "-density", "200", "-quality", "100", "check.pdf[0]", "check.png"],
                            cwd=folder, env=tex_env, capture_output=True, text=True, errors="replace", check=False)
    if magick.returncode != 0 or not (folder / "check.png").is_file() or not (folder / "check.png").stat().st_size:
        said = (magick.stderr or magick.stdout).strip()[-500:]
        _refuse([f"magick could not turn a PDF into a PNG (its policy may forbid PDF, or Ghostscript fails): {said}"])
    return {**programs, "pdflatex_version": runtime.get("pdflatex_version"),
            "magick_version": _first_line([programs["magick"], "-version"], tex_env),
            "gs_version": _first_line([programs["gs"], "--version"], tex_env)}


# ------------------------------------------------------------------------------------- reading the results back

def page_name(img_id: Any) -> str:
    """The page (the ground truth's image name) of a sample's ``img_id``, by the suite's own rule: the id itself
    where it ends in ``.jpg`` or ``.png``, else the id without its last ``_<n>``."""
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


def _samples(result: Path, save: str, element: str) -> dict[str, list[dict]]:
    """The suite's samples of ``element`` by page (``<save>_<element>_result.json``, grouped by ``img_id``)."""
    grouped: dict[str, list[dict]] = {}
    for sample in _load(result / f"{save}_{element}_result.json"):
        grouped.setdefault(page_name(sample.get("img_id")), []).append(sample)
    return grouped


def _counted(truth: list[dict] | None) -> dict[str, set[str]]:
    """The pages the ground truth has a table, and a display formula, on (``COUNTED``; ignored elements apart)."""
    counted: dict[str, set[str]] = {element: set() for element in COUNTED.values()}
    for entry in truth or []:
        name = os.path.basename((entry.get("page_info") or {}).get("image_path") or "")
        for det in entry.get("layout_dets") or []:
            if name and not det.get("ignore", False) and det.get("category_type") in COUNTED:
                counted[COUNTED[det["category_type"]]].add(name)
    return counted


def _fallbacks(aggregate: dict) -> dict[str, str]:
    """Page -> the reason the suite's matching fell back on for it (``match_debug``)."""
    fallbacks: dict[str, str] = {}
    for reason, names in ((aggregate.get("match_debug") or {}).get("text_match_fallback_pages") or {}).items():
        for name in names:
            fallbacks.setdefault(name, reason)
    return fallbacks


def _cases(aggregate: dict, element: str, metric: str, kind: str) -> list[str]:
    """The pages of the samples the suite lists under ``<element>.metric_debug.<metric>.<kind>_cases``."""
    debug = ((aggregate.get(element) or {}).get("metric_debug") or {}).get(metric) or {}
    return [page_name(c.get("img_id")) for c in debug.get(f"{kind}_cases") or []]


def _page_mean(scores: list[float], counted: bool) -> float | None:
    """The suite's page mean of a score that is no edit distance: over the page's samples, and 0 for a page the
    ground truth has the element on without a sample."""
    return sum(scores) / len(scores) if scores else (0.0 if counted else None)


def read_results(result: str | Path, save: str, pages: dict[str, str], truth: list[dict] | None = None) -> list[Values]:
    """The result files of a run without CDM in ``result`` (prefix ``save``) as one row per page, in the order of
    ``pages`` (page id -> the page's image name in the ground truth); the values are the module docstring's.
    ``truth`` (the ground-truth JSON's pages) names the pages the suite counts with 0 where it has no table sample
    of them.

    Read per sample from ``<save>_<element>_result.json`` (grouped by ``img_id``, ``page_name``), per page from
    ``<save>_<element>_per_page_edit.json``, and the timeouts and fallbacks from ``<save>_metric_result.json``."""
    result = Path(result)
    samples = {element: _samples(result, save, element) for element in ELEMENTS}
    per_page = {element: _load(result / f"{save}_{element}_per_page_edit.json", {}) for element in ELEMENTS}
    aggregate = _load(result / f"{save}_metric_result.json")
    timeouts, errors = _cases(aggregate, "table", "TEDS", "timeout"), _cases(aggregate, "table", "TEDS", "error")
    fallbacks, counted = _fallbacks(aggregate), _counted(truth)["table"]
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
        row["table_teds_page"] = _page_mean([m["TEDS"] for m in tables], name in counted)
        row["table_teds_structure_page"] = _page_mean([m["TEDS_structure_only"] for m in tables], name in counted)
        row["table_teds_pages"] = None if row["table_teds_page"] is None else 1
        row["teds_timeouts"] = timeouts.count(name) if tables else None
        row["teds_errors"] = errors.count(name) if tables else None
        row["match_fallback"] = fallbacks.get(name)
        rows.append(row)
    return rows


def read_cdm_results(result: str | Path, save: str, pages: dict[str, str],
                     truth: list[dict] | None = None) -> list[Values]:
    """The result files of a run with CDM in ``result`` (prefix ``save``) as one row per page, in the order of
    ``pages``; the values are the module docstring's. ``truth`` names the pages the suite counts with 0 where it
    has no formula sample of them.

    Read per sample from ``<save>_display_formula_result.json`` (``metric.CDM``, grouped by ``img_id``), and the
    errors and fallbacks from ``<save>_metric_result.json``."""
    result = Path(result)
    samples = _samples(result, save, "display_formula")
    aggregate = _load(result / f"{save}_metric_result.json")
    errors = _cases(aggregate, "display_formula", "CDM", "exception")
    fallbacks, counted = _fallbacks(aggregate), _counted(truth)["display_formula"]
    rows: list[Values] = []
    for page_id, name in pages.items():
        scores = [s["metric"]["CDM"] for s in samples.get(name, []) if "CDM" in (s.get("metric") or {})]
        mean = _page_mean(scores, name in counted)
        rows.append({"page_id": page_id,
                     "formula_cdm_n": len(scores) or None,
                     "formula_cdm_sum": sum(scores) if scores else None,
                     "formula_cdm_page": mean,
                     "formula_cdm_pages": None if mean is None else 1,
                     "formula_cdm_zeros": sum(1 for x in scores if x == 0) if scores else None,
                     "formula_cdm_errors": errors.count(name) if scores else None,
                     "match_fallback": fallbacks.get(name)})
    return rows


#: the packages of a toolchain's manifest whose versions a run records
RECORDED = ("imagemagick", "ghostscript", "pdftex", "latex", "amsmath", "cjk", "arphic")


def _versions(manifest: dict) -> dict[str, str]:
    """The versions of ``RECORDED`` in a toolchain's manifest (its parts' packages)."""
    return {name: part["packages"][name] for part in (manifest.get("parts") or {}).values()
            for name in RECORDED if name in (part.get("packages") or {})}


class OmniDocBenchEnd2End:
    """OmniDocBench's end-to-end evaluation of an export (``linecaster.evaluation.omnidocbench.export``): one row
    per page (module docstring).

    Args:
        repository: the suite's repository (a URL git fetches from).
        commit: the commit of it that is run, a full hash.
        cdm: which of the suite's scores this scorer computes, ``True`` or ``False`` and nothing else: ``False``
            the scores of text, tables, the reading order and formulas by edit distance, without ever looking for
            a toolchain; ``True`` the display formulas' CDM alone, with the TeX installation, ImageMagick 7 and
            Ghostscript of the toolchain the scorer is given (``toolchains``), and an error without it.
        python: the Python the suite runs on (its ``requires-python``), as uv names it.
        exclude_newer: uv's ``--exclude-newer`` for the suite's environment (a date or timestamp): the suite pins
            only the packages it names, and this keeps what they depend on from moving; ``None``: the newest.
        teds_timeout_sec: the seconds the suite gives one table pair's TEDS before it scores the pair 0; 0 or
            less: no limit. Without meaning for CDM.
        export: the export it reads (the catalog entry's setting; the scoring writes it).
    """

    slot: ClassVar[str] = "page"
    #: the installed toolchains the scorer's catalog entry requires, set by whoever runs the scorer
    #: (``linecaster.evaluation.api``); CDM takes its programs from them alone
    toolchains: dict[str, Toolchain] | None = None

    def __init__(self, *, repository: str, commit: str, cdm: bool, python: str = "3.10",
                 exclude_newer: str | None = None, teds_timeout_sec: float = 120, export: str = "omnidocbench"):
        if not isinstance(cdm, bool):
            # a wrong value of a setting (``auto``, a string from YAML), so a ValueError as for every setting
            raise ValueError(  # noqa: TRY004
                f"cdm is true or false, not {cdm!r}: a scorer computes CDM or it does not, on every machine alike")
        self.repository, self.commit, self.cdm, self.python = repository, commit, cdm, str(python)
        self.exclude_newer = str(exclude_newer) if exclude_newer else None
        self.teds_timeout_sec, self.export = teds_timeout_sec, export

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
        programs = cdm_programs(self.toolchains) if self.cdm else {}                # before anything is fetched
        env = cdm_environment(programs, self.toolchains or {}) if self.cdm else environment()
        suite = checkout(self.repository, self.commit)
        work.mkdir(parents=True, exist_ok=True)
        for stale in ("result", "logs", "toolchain"):
            shutil.rmtree(work / stale, ignore_errors=True)
        proved = check_toolchain(suite, work, self.python, self.exclude_newer, programs, env) if self.cdm else None
        config_path = work / "config.yaml"                          # JSON, which YAML's loaders read
        config_path.write_text(json.dumps(config(truth_path, predictions, self.teds_timeout_sec, self.cdm),
                                          indent=2), encoding="utf-8")
        cmd = command(suite, config_path, self.python, self.exclude_newer)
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
                  "exclude_newer": self.exclude_newer, "cdm": self.cdm, "pages": len(pages),
                  "seconds": round(seconds, 3), "adapter": __version__}
        if self.cdm:
            record["toolchains"] = [{"id": t.id, "sha256": t.sha256, "folder": t.folder,
                                     "platform": t.manifest.get("platform"), "installed": t.manifest.get("date"),
                                     "versions": _versions(t.manifest)}
                                    for t in (self.toolchains or {}).values()]
            record["programs"] = proved
        else:
            record["teds_timeout_sec"] = self.teds_timeout_sec
        (work / "run.json").write_text(json.dumps(record, indent=2), encoding="utf-8")
        read = read_cdm_results if self.cdm else read_results
        return read(work / "result", save_name(predictions), pages, truth)


__all__ = ["CDM_PROGRAMS", "CDM_TEX_FILES", "ELEMENTS", "KEPT", "MATCHING", "OmniDocBenchEnd2End", "ToolchainError",
           "cache_dir", "cdm_environment", "cdm_programs", "check_toolchain", "checkout", "command", "config",
           "environment", "page_name", "read_cdm_results", "read_results", "save_name"]
