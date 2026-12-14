"""Word recall and over-extraction as linecaster scorers (``linecaster.evaluation.api``, the ``page`` slot): the
per-page scoring code of a public repository at a pinned commit, run as its authors wrote it. Which repository and
which commit is the catalog entries' to say (their settings); this package names neither.

The scoring code is no installable package (its modules import each other by bare name), so nothing of it is copied
or declared as a dependency:

* ``checkout``: the repository at the pinned commit, fetched once into linecaster's cache
  (``<cache>/scorers/wordrecall/<commit>``) and checked on every use (``HEAD`` is the commit, no tracked file is
  changed);
* ``load``: its modules ``scorer`` and ``normalizers``, imported from the checkout's ``scoring`` folder into this
  process (one commit per process);
* the scorers read the export ``texts`` (``texts.parquet``: each page's ``full`` and ``body`` text of the ground
  truth and the run's ``output``, as rendered, before any lane) and call the code's own ``score_page(full, output,
  body_text=body)`` for every page. The code normalizes all three texts by itself and cuts words at whitespace.

The values of a row, one per page, are the code's own of the same names:

* ``WordRecall``: ``recall_matched`` (the words of the ground truth's body text found in the output, as
  multisets), ``recall_reference`` (the body text's words, those with a U+FFFD left out) and ``recall`` (the page's
  own rate, rounded as the code rounds it; ``None`` for a body without words);
* ``WordOverExtraction``: ``over_extraction_extra`` (the output's words that are not in the ground truth's full
  text; a ground-truth word with a U+FFFD takes one output word of its shape), ``over_extraction_output`` (the
  output's words) and ``over_extraction`` (the page's own rate; 0 for an output without words).

A page the run lacks has an empty output: none of its words is found, and it adds nothing to the output's words.

Import-light: the standard library and ``linecaster.evaluation.api``; pyarrow and the scoring code when a scorer
scores."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from types import ModuleType
from typing import ClassVar, NamedTuple

from linecaster.evaluation.api import PageExport, Values

__version__ = "0.1.0"

#: the User-Agent of the fetch (linecaster's, ``linecaster.net.http.USER_AGENT``)
USER_AGENT = "HF-Research/1.0"
#: the folder of the scoring code in its repository, and its modules by the names they import each other by
FOLDER, MODULES = "scoring", ("scorer", "normalizers")


class Code(NamedTuple):
    """The scoring code of a checkout: its modules ``scorer`` and ``normalizers``."""

    scorer: ModuleType
    normalizers: ModuleType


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
    """The repository at ``commit`` (a full commit hash, never a branch or a tag) as a folder of linecaster's
    cache, fetched when it is not there; raises where its ``HEAD`` is not the commit or a tracked file is changed."""
    if not isinstance(commit, str) or len(commit) != 40 or any(c not in "0123456789abcdef" for c in commit):
        raise ValueError(f"the scoring code is pinned by a full commit hash, not {commit!r}")
    folder = cache_dir() / "scorers" / "wordrecall" / commit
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


def load(folder: str | Path) -> Code:
    """The scoring code of the checkout ``folder``, imported from its ``scoring`` folder. Its modules import each
    other by bare name, so they are this process's modules ``scorer`` and ``normalizers`` from then on: a process
    loads one checkout, and a module of either name from anywhere else is an error."""
    from importlib import import_module

    source = (Path(folder) / FOLDER).resolve()

    def ours(module: ModuleType) -> bool:
        return Path(getattr(module, "__file__", None) or "").resolve().parent == source

    foreign = [name for name in MODULES if name in sys.modules and not ours(sys.modules[name])]
    if foreign:
        raise RuntimeError(f"the modules {', '.join(foreign)} are loaded from elsewhere "
                           f"({getattr(sys.modules[foreign[0]], '__file__', None)}), not from {source}: the scoring "
                           f"code is imported by these names, one checkout per process")
    sys.path.insert(0, str(source))
    try:
        code = Code(*(import_module(name) for name in MODULES))
    finally:
        sys.path.remove(str(source))
    if not all(ours(module) for module in code):
        raise RuntimeError(f"the scoring code was not imported from {source}")
    return code


def read_texts(folder: str | Path, pages: tuple[str, ...]) -> list[dict]:
    """The export's texts of ``pages``, in their order: ``page_id``, ``full``, ``body``, ``output``."""
    import pyarrow.parquet as pq

    path = Path(folder) / "texts.parquet"
    texts = {row["page_id"]: row for row in pq.read_table(path).to_pylist()}
    lacking = [page_id for page_id in pages if page_id not in texts]
    if lacking:
        raise ValueError(f"{path}: the export lacks the texts of {len(lacking)} pages: {lacking[:5]}")
    return [texts[page_id] for page_id in pages]


class _PageScorer:
    """The scoring code's ``score_page`` on every page of an export of texts; a subclass names the values it keeps.

    Args:
        repository: the repository of the scoring code (a URL git fetches from).
        commit: the commit of it that is run, a full hash.
        export: the export it reads (the catalog entry's setting; the scoring writes it).
    """

    slot: ClassVar[str] = "page"
    #: the values of the code's page row that a row keeps: the two counts and the page's own rate
    values: ClassVar[tuple[str, str, str]]

    def __init__(self, *, repository: str, commit: str, export: str):
        if not isinstance(commit, str) or len(commit) != 40 or any(c not in "0123456789abcdef" for c in commit):
            raise ValueError(f"the scoring code is pinned by a full commit hash, not {commit!r}")
        self.repository, self.commit, self.export = repository, commit, export

    def score(self, export: PageExport) -> list[Values]:
        from importlib.metadata import version

        texts = read_texts(export.folder, tuple(export.pages))
        code = load(checkout(self.repository, self.commit))
        started = time.monotonic()
        rows: list[Values] = []
        for page in texts:
            scored = code.scorer.score_page(page["full"] or "", page["output"] or "", body_text=page["body"] or "")
            rows.append({"page_id": page["page_id"], **{name: scored[name] for name in self.values}})
        work = Path(export.work)
        work.mkdir(parents=True, exist_ok=True)
        record = {"repository": self.repository, "commit": self.commit,
                  "scorer_version": code.scorer.SCORER_VERSION, "norm_version": code.normalizers.NORM_VERSION,
                  "jiwer": version("jiwer"), "rapidfuzz": version("rapidfuzz"),
                  "python": ".".join(str(n) for n in sys.version_info[:3]), "values": list(self.values),
                  "pages": len(rows), "seconds": round(time.monotonic() - started, 3), "adapter": __version__}
        (work / "run.json").write_text(json.dumps(record, indent=2), encoding="utf-8")
        return rows


class WordRecall(_PageScorer):
    """Word recall by the scoring code: per page ``recall_matched``, ``recall_reference`` and the page's own
    ``recall`` (module docstring); the ground truth's body text against the output."""

    values = ("recall_matched", "recall_reference", "recall")


class WordOverExtraction(_PageScorer):
    """Over-extraction by the scoring code: per page ``over_extraction_extra``, ``over_extraction_output`` and the
    page's own ``over_extraction`` (module docstring); the output against the ground truth's full text."""

    values = ("over_extraction_extra", "over_extraction_output", "over_extraction")


__all__ = ["Code", "WordOverExtraction", "WordRecall", "cache_dir", "checkout", "load", "read_texts"]
