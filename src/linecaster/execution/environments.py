"""The environments engines run in: each engine package has one of its own, a uv script with a lock
(``environments/linecaster-<name>.py``; not ``<name>.py``, which Python would import in the library's place) that runs ``linecaster serve`` with the package installed. OCR libraries pin versions
that conflict, so no single environment holds them all; a task starts one server per environment its presets need.

An installation without the repository (``uv tool install git+...``) has no scripts and no locks. It has their
content instead, as package data (``pins/<name>.json``, written by ``linecaster catalog environments`` from each
script and its lock, and checked by ``tests/test_scripts.py``): ``found`` then gives the environment as a
generated script, with linecaster and its engine packages from the repository's archive at the commit the
installation came from and every other package at the lock's version.
"""
from __future__ import annotations

import json
from pathlib import Path

#: the environments' pins as package data: one JSON file per environment (``pins``)
PINS = Path(__file__).resolve().parent / "pins"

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


def is_script(path: str | Path | None) -> bool:
    """Whether the file at ``path`` is a uv script (it has inline metadata), which uv can run as an environment.
    The command line of an installation without the repository passes its own module as a run's script, which is
    none."""
    try:
        return path is not None and "# /// script" in Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return False


def own_module(path: str | Path | None) -> bool:
    """Whether ``path`` is a file of the linecaster package itself: the command line of an installation without
    the repository names its own module as a run's script, having no pipeline script."""
    return path is not None and Path(__file__).resolve().parents[1] in Path(path).resolve().parents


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


def written(text: str, alone: bool = False) -> Path:
    """The file of a generated environment script, in the user's cache under a name made from its text: the same
    environment is the same file on every run, so uv builds it once. ``alone``: in a folder that holds nothing
    else (what a Ray job uploads as its workers' code)."""
    import hashlib
    import os

    folder = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "linecaster" / "environments"
    name = f"linecaster-{hashlib.sha256(text.encode()).hexdigest()[:16]}"
    path = folder / name / "linecaster-environment.py" if alone else folder / f"{name}.py"
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.is_file():
        tmp = path.with_suffix(f".{os.getpid()}.tmp")
        tmp.write_text(text, encoding="utf-8")
        tmp.replace(path)
    return path


def names(repo: Path | None = None) -> list[str]:
    """The environments of the checkout ``repo`` (default: this one), by name."""
    if repo is None:
        from linecaster.catalog import code

        repo = code.REPO
    return sorted(p.stem.removeprefix("linecaster-") for p in (Path(repo) / "environments").glob("linecaster-*.py"))


def pins(name: str, repo: Path | None = None) -> dict | None:
    """What the environment ``name`` installs, from its script and lock in the checkout: ``requirements`` (the
    repository's own packages as its archive at a commit to fill in, ``linecaster.execution.jobs.ON_DISK``),
    ``constraints`` (the lock's versions), ``overrides`` and ``python`` (the script's ``requires-python``).
    ``None`` when there is no such script."""
    script = script_of(name, repo)
    if script is None:
        return None
    from linecaster.execution.jobs import ON_DISK, dependencies, script_metadata

    return {"python": script_metadata(script).get("requires-python"),
            **dependencies(ON_DISK, str(script), ray=True).as_dict()}


def write_pins(repo: Path | None = None, out: Path | None = None) -> list[Path]:
    """Writes every environment's pins as package data (``linecaster catalog environments``); files of
    environments that are gone are removed."""
    out = Path(out or PINS)
    out.mkdir(parents=True, exist_ok=True)
    kept = []
    for name in names(repo):
        path = out / f"{name}.json"
        path.write_text(json.dumps(pins(name, repo), indent=1) + "\n", encoding="utf-8")
        kept.append(path)
    for stale in set(out.glob("*.json")) - set(kept):
        stale.unlink()
    return kept


def installed_ref() -> str:
    """The commit this installation of linecaster came from: the commit of a git installation, or of the
    repository's archive (what a generated environment installs), as its installation record names it
    (``direct_url.json``); else the release's tag (``v<version>``)."""
    import re
    from importlib import metadata

    try:
        record = json.loads(metadata.distribution("linecaster").read_text("direct_url.json") or "{}")
    except (metadata.PackageNotFoundError, ValueError):
        record = {}
    commit = (record.get("vcs_info") or {}).get("commit_id")
    if not commit:
        m = re.search(r"/archive/([0-9a-f]{7,40})\.(?:tar\.gz|zip)", record.get("url") or "")
        commit = m.group(1) if m else None
    if commit:
        return commit
    from linecaster import __version__

    return f"v{__version__}"


def packaged_dependencies(name: str | None, ref: str | None = None, folder: Path | None = None, ray: bool = True):
    """What the environment ``name`` installs, from the package data, as ``linecaster.execution.jobs.Dependencies``
    with its ``python``: the repository's packages at ``ref`` (default ``installed_ref()``). ``ray=False``:
    linecaster without its ``ray`` extra (a Job does not use Ray; the constraints only bound what is installed).
    ``None`` when the package data has no such environment."""
    path = Path(folder or PINS) / f"{name}.json"
    if name is None or not path.is_file():
        return None
    from linecaster.execution.jobs import ON_DISK, Dependencies

    held = json.loads(path.read_text(encoding="utf-8"))
    ref = ref or installed_ref()
    requirements = [r.replace(ON_DISK, ref) for r in held["requirements"]]
    if not ray:
        import re

        requirements = [re.sub(r"^(linecaster)\[([^\]]*)\]", lambda m: m.group(1) + "".join(
            f"[{x}]" for x in [",".join(e for e in m.group(2).split(",") if e != "ray")] if x), r)
            for r in requirements]
    return Dependencies(requirements, held["constraints"], held["overrides"]), held.get("python")


def packaged_text(name: str | None, ref: str | None = None, folder: Path | None = None) -> str | None:
    """The environment ``name`` as a uv script made from the package data: the repository's packages at ``ref``
    (default ``installed_ref()``). ``None`` when the package data has no such environment."""
    held = packaged_dependencies(name, ref, folder)
    return None if held is None else held[0].script(BODY, held[1])


def found(name: str | None) -> Path | str | None:
    """The environment ``name`` where this linecaster runs: its script in the checkout, else its generated script's
    text (``packaged_text``); ``None`` when there is neither."""
    return script_of(name) or packaged_text(name)
