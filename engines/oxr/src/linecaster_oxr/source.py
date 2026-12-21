"""The makers' layout service (``dfine_la``, the D-FINE layout model's code) at the commit the engine is pinned to.

The makers' repository holds it beside the installable package (``services/layout_analyze/dfine_la``; their
``pyproject.toml`` packages only ``oxr``), and their image puts that folder on ``PYTHONPATH``. No installer can
install it, and it is not copied into linecaster (the OXR License's terms would come with it). So it is fetched: the
repository's archive at ``COMMIT`` (the URL the package ``somark-oxr`` is installed from), of which only the files
under ``LAYOUT_PATH`` are kept, in linecaster's cache, once per machine.

What is imported is checked every time the engine loads, against the commit itself: the folder's git tree id
(``git_tree``) must be ``LAYOUT_TREE``, the id git gives that folder at the commit
(``git rev-parse <COMMIT>:services/layout_analyze/dfine_la``). A file added, removed or changed gives another id.
"""
from __future__ import annotations

import fcntl
import hashlib
import os
import shutil
import tarfile
import tempfile
import urllib.request
from pathlib import Path, PurePosixPath

#: the makers' repository and the commit everything of theirs comes from
REPOSITORY = "https://github.com/SoMarkAI/OXR"
COMMIT = "c1a1dcb312ee9f691404f127785510453c0d9350"
#: the repository's archive at the commit: what ``somark-oxr`` is installed from (``pyproject.toml``)
ARCHIVE = f"{REPOSITORY}/archive/{COMMIT}.tar.gz"
#: the layout service's package in the repository, and its git tree id at the commit
LAYOUT_PATH = "services/layout_analyze/dfine_la"
LAYOUT_TREE = "ff116106b0912a3104e565d50e32a4249c887fca"
#: seconds the download may take
TIMEOUT = 300


def cache() -> Path:
    """Where fetched sources are kept: ``sources`` in linecaster's cache (``$LINECASTER_CACHE``, else
    ``$XDG_CACHE_HOME/linecaster``, else ``~/.cache/linecaster``)."""
    base = os.environ.get("LINECASTER_CACHE")
    root = Path(base) if base else Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "linecaster"
    return root / "sources"


def _object(kind: bytes, body: bytes) -> bytes:
    return hashlib.sha1(kind + b" %d\0" % len(body) + body).digest()


def _tree(folder: Path) -> bytes:
    entries = []
    for path in folder.iterdir():
        if path.name == "__pycache__":               # Python's own, written when the code is imported; git has none
            continue
        if path.is_symlink() or not (path.is_dir() or path.is_file()):
            raise ValueError(f"{path}: neither a file nor a folder")
        if path.is_dir():
            entries.append((path.name + "/", b"40000", path.name, _tree(path)))
        else:
            mode = b"100755" if path.stat().st_mode & 0o100 else b"100644"
            entries.append((path.name, mode, path.name, _object(b"blob", path.read_bytes())))
    body = b"".join(mode + b" " + name.encode() + b"\0" + sha for _, mode, name, sha in sorted(entries))
    return _object(b"tree", body)


def git_tree(folder: str | Path) -> str:
    """The git tree id of ``folder`` as it is on disk: what ``git rev-parse <commit>:<path>`` prints for a folder
    whose files, names and modes are these (``__pycache__`` left out)."""
    return _tree(Path(folder)).hex()


def _extract(stream, into: Path) -> None:
    """The files under ``LAYOUT_PATH`` of the archive ``stream`` into ``into/dfine_la``; nothing else is written."""
    name = PurePosixPath(LAYOUT_PATH).name
    with tarfile.open(fileobj=stream, mode="r|gz") as tar:
        for member in tar:
            parts = PurePosixPath(member.name).parts[1:]         # without the archive's top folder
            if not member.isfile() or not parts:
                continue
            inside = PurePosixPath(*parts)
            if not inside.is_relative_to(LAYOUT_PATH):
                continue
            rel = inside.relative_to(LAYOUT_PATH)
            if ".." in rel.parts:
                raise ValueError(f"{member.name}: not a path inside the archive")
            target = into / name / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(tar.extractfile(member).read())
            target.chmod(0o755 if member.mode & 0o100 else 0o644)


def layout_code(root: str | Path | None = None, opener=urllib.request.urlopen) -> Path:
    """The folder to put on ``sys.path`` for ``import dfine_la``: the makers' layout service at ``COMMIT``, from
    the cache (``root``, default ``cache()``) or fetched, its git tree id checked either way.

    A folder whose id is not ``LAYOUT_TREE`` is fetched again; a fetched one whose id is not is a ``RuntimeError``
    and is not kept. Tasks that start at once each fetch it and the first to finish puts it in place.

    Args:
        root: where fetched sources are kept; default ``cache()``.
        opener: opens the archive's URL (``urllib.request.urlopen``); for tests.
    """
    root = Path(root) if root is not None else cache()
    folder = root / f"oxr-{COMMIT[:12]}"
    package = folder / PurePosixPath(LAYOUT_PATH).name

    def checked() -> bool:
        return package.is_dir() and git_tree(package) == LAYOUT_TREE

    if checked():
        return folder
    root.mkdir(parents=True, exist_ok=True)
    # one task of a machine fetches; the others wait and find it in place (never removed under a task that loads it)
    with open(root / f".{folder.name}.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if checked():
            return folder
        _fetch(folder, package, root, opener)
    return folder


def _fetch(folder: Path, package: Path, root: Path, opener) -> None:
    tmp = Path(tempfile.mkdtemp(dir=root, prefix=f".{folder.name}-"))
    try:
        with opener(ARCHIVE, timeout=TIMEOUT) as response:
            _extract(response, tmp)
        fetched = tmp / package.name
        found = git_tree(fetched) if fetched.is_dir() else None
        if found != LAYOUT_TREE:
            raise RuntimeError(f"{ARCHIVE}: {LAYOUT_PATH} has the git tree id {found}, not {LAYOUT_TREE} of the "
                               f"commit {COMMIT[:12]}: not used")
        shutil.rmtree(folder, ignore_errors=True)                # a copy that failed its check
        tmp.rename(folder)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
