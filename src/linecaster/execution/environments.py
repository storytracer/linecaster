"""The environments engines run in: each engine package has one of its own, a uv script with a lock
(``environments/linecaster-<name>.py``; not ``<name>.py``, which Python would import in the library's place) that runs ``linecaster serve`` with the package installed. OCR libraries pin versions
that conflict, so no single environment holds them all; a task starts one server per environment its presets need.
"""
from __future__ import annotations

from pathlib import Path

#: the module prefix of an engine package's engines (``linecaster_kraken:KrakenRecognitionEngine``)
PREFIX = "linecaster_"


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
