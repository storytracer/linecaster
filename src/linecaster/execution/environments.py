"""The environments engines run in: each engine package has one of its own, a uv script with a lock
(``environments/linecaster-<name>.py``; not ``<name>.py``, which Python would import in the library's place) that runs ``linecaster serve`` with the package installed. OCR libraries pin versions
that conflict, so no single environment holds them all; a task starts one server per environment its presets need.
"""
from __future__ import annotations

from pathlib import Path

#: the module prefix of an engine package's engines (``linecaster_kraken:KrakenRecognitionEngine``)
PREFIX = "linecaster_"


#: what an environment's script runs: the ``linecaster`` command, with the environment's packages
BODY = "from linecaster.cli import main\n\nif __name__ == \"__main__\":\n    main()\n"


def environment_of(spec: str | None) -> str | None:
    """The environment of the engine ``spec`` (``module:Class``): its engine package's name (``kraken`` for
    ``linecaster_kraken:...``); ``None`` for an engine that is in no engine package (linecaster's own, a test's)."""
    module = (spec or "").split(":")[0].split(".")[0]
    return module.removeprefix(PREFIX) if module.startswith(PREFIX) else None


def script_of(name: str | None, repo: Path | None = None) -> Path | None:
    """The script of the environment ``name`` in the checkout ``repo`` (default: this one), ``None`` when there is
    none (no such environment, or linecaster is installed without its repository)."""
    if name is None:
        return None
    if repo is None:
        from linecaster.catalog import code

        repo = code.REPO
    script = Path(repo) / "environments" / f"linecaster-{name}.py" if repo is not None else None
    return script if script is not None and script.is_file() else None


def script_text(name: str, commit: str, repo: Path | None = None) -> str | None:
    """The environment ``name`` as a uv script that needs no checkout: linecaster and the engine package from the
    repository's archive at ``commit``, every other package at the version the environment's lock holds, its
    overrides carried along (``linecaster.execution.jobs.dependencies``). For a machine that has no checkout, such
    as an HF Job; ``None`` when there is no such environment here."""
    script = script_of(name, repo)
    if script is None:
        return None
    from linecaster.execution.jobs import dependencies

    return dependencies(commit, str(script)).script(BODY)


def written(text: str) -> Path:
    """The file of a generated environment script, in the user's cache under a name made from its text: the same
    environment is the same file on every run, so uv builds it once."""
    import hashlib
    import os

    folder = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "linecaster" / "environments"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"linecaster-{hashlib.sha256(text.encode()).hexdigest()[:16]}.py"
    if not path.is_file():
        tmp = path.with_suffix(f".{os.getpid()}.tmp")
        tmp.write_text(text, encoding="utf-8")
        tmp.replace(path)
    return path
