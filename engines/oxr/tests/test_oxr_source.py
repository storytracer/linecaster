"""linecaster-oxr: the makers' layout service code, fetched from the repository's archive at the pinned commit and
checked by its git tree id. Without the network the archive is one made here; with it (``network``) the real one.
Run in an environment with the package (``uv run tests/test_oxr_engine_catalog.py engines/oxr/tests``)."""
import io
import tarfile
import tomllib
from pathlib import Path

import pytest

from linecaster_oxr import source

#: git's ids: of the empty tree, and of a tree with ``a.py`` ("x = 1\n") and ``sub/b.txt`` ("two\n"), both 100644
EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"
FILES = {"a.py": b"x = 1\n", "sub/b.txt": b"two\n"}
FILES_TREE = "bc266afc9bc9f04b2befcc7e03ffb92258d56e3d"


def _write(folder: Path, files: dict) -> Path:
    for name, body in files.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_bytes(body)
        (folder / name).chmod(0o644)
    return folder


def _archive(files: dict, top: str = "OXR-commit") -> bytes:
    """A repository archive as the host serves it: one top folder, the layout package among other files."""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        everything = {f"{source.LAYOUT_PATH}/{name}": body for name, body in files.items()}
        everything |= {"README.md": b"readme\n", "oxr/__init__.py": b"",
                       "services/layout_analyze/Dockerfile": b"FROM x\n"}
        for name, body in everything.items():
            info = tarfile.TarInfo(f"{top}/{name}")
            info.size, info.mode = len(body), 0o644
            tar.addfile(info, io.BytesIO(body))
    return buf.getvalue()


class _Opener:
    def __init__(self, data: bytes):
        self.data, self.urls = data, []

    def __call__(self, url, timeout=None):
        self.urls.append(url)
        return io.BytesIO(self.data)


def test_the_tree_id_is_git_s(tmp_path):
    (tmp_path / "empty").mkdir()
    assert source.git_tree(tmp_path / "empty") == EMPTY_TREE
    folder = _write(tmp_path / "files", FILES)
    assert source.git_tree(folder) == FILES_TREE
    (folder / "__pycache__").mkdir()                              # Python's own: not part of the id
    (folder / "__pycache__" / "a.cpython-312.pyc").write_bytes(b"\0")
    assert source.git_tree(folder) == FILES_TREE
    (folder / "a.py").chmod(0o755)                                # a mode is part of it
    assert source.git_tree(folder) != FILES_TREE
    (folder / "a.py").chmod(0o644)
    (folder / "sub" / "b.txt").write_bytes(b"three\n")            # and every file's content, at any depth
    assert source.git_tree(folder) != FILES_TREE


def test_only_the_layout_package_is_kept_and_a_checked_copy_is_not_fetched_again(tmp_path, monkeypatch):
    monkeypatch.setattr(source, "LAYOUT_TREE", FILES_TREE)
    opener = _Opener(_archive(FILES))
    folder = source.layout_code(tmp_path, opener)
    assert opener.urls == [source.ARCHIVE] and folder == tmp_path / f"oxr-{source.COMMIT[:12]}"
    assert sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file()) == [
        "dfine_la/a.py", "dfine_la/sub/b.txt"]
    assert sorted(p.name for p in tmp_path.iterdir()) == sorted([folder.name, f".{folder.name}.lock"])  # and its lock
    assert source.layout_code(tmp_path, opener) == folder and len(opener.urls) == 1


def test_a_changed_copy_is_fetched_again(tmp_path, monkeypatch):
    monkeypatch.setattr(source, "LAYOUT_TREE", FILES_TREE)
    opener = _Opener(_archive(FILES))
    folder = source.layout_code(tmp_path, opener)
    (folder / "dfine_la" / "a.py").write_bytes(b"x = 2\n")
    (folder / "dfine_la" / "added.py").write_bytes(b"")
    assert source.layout_code(tmp_path, opener) == folder and len(opener.urls) == 2
    assert (folder / "dfine_la" / "a.py").read_bytes() == b"x = 1\n" and not (folder / "dfine_la" / "added.py").exists()


def test_an_archive_with_other_code_is_refused_and_not_kept(tmp_path, monkeypatch):
    monkeypatch.setattr(source, "LAYOUT_TREE", FILES_TREE)
    with pytest.raises(RuntimeError, match="git tree id .* not used"):
        source.layout_code(tmp_path, _Opener(_archive(FILES | {"a.py": b"x = 2\n"})))
    with pytest.raises(RuntimeError, match="git tree id None"):
        source.layout_code(tmp_path, _Opener(_archive({})))
    assert [p.name for p in tmp_path.iterdir()] == [f".oxr-{source.COMMIT[:12]}.lock"]   # only the lock


def test_the_cache_is_linecaster_s(tmp_path, monkeypatch):
    monkeypatch.setenv("LINECASTER_CACHE", str(tmp_path / "own"))
    assert source.cache() == tmp_path / "own" / "sources"
    monkeypatch.delenv("LINECASTER_CACHE")
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "xdg"))
    assert source.cache() == tmp_path / "xdg" / "linecaster" / "sources"


def test_the_package_installs_the_pipeline_from_the_same_commit():
    project = tomllib.loads((Path(__file__).parents[1] / "pyproject.toml").read_text())
    assert project["tool"]["uv"]["sources"]["somark-oxr"] == {"url": source.ARCHIVE}
    assert source.ARCHIVE == f"https://github.com/SoMarkAI/OXR/archive/{source.COMMIT}.tar.gz"


@pytest.mark.network
def test_the_commit_s_layout_code_has_the_pinned_tree_id(tmp_path):
    folder = source.layout_code(tmp_path)
    assert source.git_tree(folder / "dfine_la") == source.LAYOUT_TREE
    assert (folder / "dfine_la" / "api.py").is_file() and (folder / "dfine_la" / "runtime.py").is_file()
