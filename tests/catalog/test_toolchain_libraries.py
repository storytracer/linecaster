"""Toolchains that hold shared libraries: the part kind ``deb`` (a publisher's Debian package, unpacked by
linecaster and never run), the ``lib`` folders on ``LD_LIBRARY_PATH``, the libraries ``check`` looks for, and the
condition under which a toolchain is applied (CUDA's compatibility libraries only where the machine's driver is
older). Without the network and without a GPU: the package is built for the test and served from memory, and the
CUDA driver's answers are given. The real installation runs only when asked for
(``LINECASTER_TEST_TOOLCHAIN_INSTALL=1``; the network, about 90 MB from NVIDIA's repository)."""
from __future__ import annotations

import hashlib
import io
import os
import tarfile
from pathlib import Path

import pytest

from linecaster.catalog import toolchains, yamlio
from linecaster.catalog.registry import Catalog, active, canonical_sha256, catalog
from linecaster.catalog.schema import PLATFORMS, PresetDoc, ToolchainDoc
from linecaster.catalog.toolchains import ToolchainError

SHIPPED = "cuda-compat-13.2"
URL = "https://example.org/repo/compat-libs_1.2-1_all.deb"


def _tar(files: dict[str, bytes], links: dict[str, str] | None = None) -> bytes:
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w:xz") as tar:
        for name, data in files.items():
            info = tarfile.TarInfo(f"./{name}")
            info.size, info.mode = len(data), 0o644
            tar.addfile(info, io.BytesIO(data))
        for name, target in (links or {}).items():
            info = tarfile.TarInfo(f"./{name}")
            info.type, info.linkname = tarfile.SYMTYPE, target
            tar.addfile(info)
    return out.getvalue()


def _deb(members: dict[str, bytes]) -> bytes:
    """A Debian package: an ``ar`` archive of ``members``."""
    out = b"!<arch>\n"
    for name, data in members.items():
        out += f"{name:<16}{0:<12}{0:<6}{0:<6}{'100644':<8}{len(data):<10}`\n".encode() + data + b"\n" * (len(data) % 2)
    return out


def _loadable() -> bytes:
    """A shared object that loads on this machine: the C library this process has mapped (an interpreter may have
    every extension module built in, so none of them is a file)."""
    for line in Path("/proc/self/maps").read_text().splitlines():
        path = line.split(maxsplit=5)[-1]
        if path.startswith("/") and Path(path).name.startswith(("libc.so", "libc-", "ld-musl")):
            return Path(path).read_bytes()
    raise RuntimeError("no C library among this process's mapped files")


def _package(library: bytes | None = None) -> bytes:
    folder = "usr/local/compat-1.2/lib"
    data = _tar({f"{folder}/libcompat.so.1.2.3": library or _loadable(), f"{folder}/libjit.so.1.2.3": b"not a library",
                 "usr/share/doc/compat-libs/copyright": b"the terms"},
                {f"{folder}/libcompat.so.1": "libcompat.so.1.2.3", f"{folder}/libjit.so.1": "libjit.so.1.2.3"})
    control = _tar({"control": b"Package: compat-libs\nVersion: 1.2-1\nArchitecture: all\n"})
    return _deb({"debian-binary": b"2.0\n", "control.tar.xz": control, "data.tar.xz": data})


def _entry(package: bytes, **changes) -> dict:
    pin = {"url": URL, "sha256": hashlib.sha256(package).hexdigest()}
    entry = {"schema": "linecaster.toolchain", "id": "compat-libs", "description": "Two libraries.",
             "platforms": list(PLATFORMS),
             "parts": {"compat": {"kind": "deb", "packages": {p: pin for p in PLATFORMS}}},
             "lib": ["compat/usr/local/compat-1.2/lib"],
             "libraries": [{"name": "libcompat.so.1", "load": True}, {"name": "libjit.so.1"}],
             "applies": {"cuda_driver_below": "13.2", "library": "libcompat.so.1"},
             "terms": "the publisher's license (in the package)", "download_mb": 1, "installed_mb": 1}
    return {**entry, **changes}


def _write(root: Path, name: str, kind: str, entry: dict) -> None:
    folder = root / kind
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{name}.yaml").write_text(f"# yaml-language-server: $schema=../../schemas/{kind[:-1]}.json\n"
                                         + yamlio.dump(entry), encoding="utf-8")
    (folder / f"{name}.md").write_text(f"# {name}\n\nProse.\n", encoding="utf-8")


class _Machine:
    """The CUDA driver's answers on a machine: the machine's own library, and the toolchain's."""

    def __init__(self, own=None, with_toolchain=None):
        self.own, self.with_toolchain, self.asked = own, with_toolchain, []

    def __call__(self, library="libcuda.so.1", env=None):
        self.asked.append((library, None if env is None else env.get("LD_LIBRARY_PATH")))
        return self.own if env is None else self.with_toolchain


@pytest.fixture
def compat(tmp_path, monkeypatch):
    """A catalog with the stand-in toolchain, an empty cache, the package served from memory, and a machine whose
    driver is older than the toolchain (CUDA 13.0) and takes it; yields the machine."""
    package = _package()
    _write(tmp_path / "catalog", "compat-libs", "toolchains", _entry(package))
    monkeypatch.setenv("LINECASTER_CACHE", str(tmp_path / "cache"))
    monkeypatch.setattr(toolchains, "_open", lambda url: io.BytesIO({URL: package}[url]))
    machine = _Machine({"init": 0, "version": (13, 0)}, {"init": 0, "version": (13, 2)})
    monkeypatch.setattr(toolchains, "cuda_driver", machine)
    with active(Catalog([tmp_path / "catalog"])):
        yield machine


# ---------------------------------------------------------------------------------------------- the entries

def test_the_shipped_cuda_libraries_are_nvidia_s_own_package_for_both_platforms():
    doc = catalog().toolchains[SHIPPED][1]
    packages = doc.parts["compat"].packages
    repository = "https://developer.download.nvidia.com/compute/cuda/repos/ubuntu2404"
    assert packages["linux-aarch64"].url == f"{repository}/sbsa/cuda-compat-13-2_595.112.13-1ubuntu1_arm64.deb"
    assert packages["linux-x86_64"].url == f"{repository}/x86_64/cuda-compat-13-2_595.112.13-1ubuntu1_amd64.deb"
    assert packages["linux-aarch64"].sha256 != packages["linux-x86_64"].sha256
    assert doc.lib == ["compat/usr/local/cuda-13.2/compat"] and not doc.bin and not doc.provides
    assert (doc.libraries[0].name, doc.libraries[0].load) == ("libcuda.so.1", True)
    assert doc.applies.cuda_driver_below == "13.2" and doc.applies.library == "libcuda.so.1"
    assert "NVIDIA Driver License Agreement" in doc.terms and "redistributes none" in doc.terms


def test_a_toolchain_of_libraries_is_declared_like_one_of_programs():
    package = _package()
    ToolchainDoc.model_validate(_entry(package))
    wrong = [({"lib": ["/usr/lib"]}, "lib: '/usr/lib' is not a folder of one of the parts"),
             ({"lib": ["compat/../../lib"]}, "is not a folder of one of the parts"),
             ({"lib": [], "applies": None}, "names its folders"),
             ({"libraries": [], "applies": None}, "names the programs"),
             ({"libraries": [{"name": "compat.dll"}]}, "libraries"),
             ({"libraries": [{"name": "libcompat.so.1"}, {"name": "libcompat.so.1"}]}, "a library twice"),
             ({"provides": [{"name": "tool"}]}, "programs need a bin folder"),
             ({"applies": {"cuda_driver_below": "13"}}, "cuda_driver_below"),
             ({"applies": {"cuda_driver_below": "13.2", "run": "nvidia-smi"}}, "Extra inputs"),
             ({"parts": {"compat": {"kind": "deb", "packages": {"linux-aarch64": {"url": URL, "sha256": "0" * 64}}}}},
              "not for the toolchain's platforms"),
             ({"parts": {"compat": {"kind": "deb", "packages": {
                 p: {"url": "https://example.org/x.rpm", "sha256": "0" * 64} for p in PLATFORMS}}}}, "no .deb"),
             ({"parts": {"compat": {"kind": "deb", "postinst": "ldconfig", "packages": {
                 p: {"url": URL, "sha256": "0" * 64} for p in PLATFORMS}}}}, "Extra inputs")]
    for changes, message in wrong:
        with pytest.raises(ValueError, match=message):
            ToolchainDoc.model_validate(_entry(package, **changes))


def test_the_hash_covers_the_libraries_and_the_condition_and_older_entries_keep_theirs():
    package = _package()

    def sha(**changes) -> str:
        return canonical_sha256(ToolchainDoc.model_validate(_entry(package, **changes)).functional())

    assert sha() == sha(terms="other words", description="Other.", installed_mb=7)
    changed = [sha(applies={"cuda_driver_below": "13.5", "library": "libcompat.so.1"}), sha(applies=None),
               sha(libraries=[{"name": "libcompat.so.1"}, {"name": "libjit.so.1"}]),
               sha(lib=["compat/usr/local/compat-1.2/lib", "compat/usr/lib"])]
    assert len({sha(), *changed}) == len(changed) + 1
    # an entry that states none of the fields added for libraries has none of them in what is hashed
    programs = catalog().toolchain("texlive-imagemagick-ghostscript")
    assert not {"lib", "libraries", "applies"} & set(programs.content)
    # 0.20.1: micromamba pinned as its conda package (b071d1a9… before)
    assert programs.sha256 == "sha256:3b1fac5556434fa551ea649e2b005e9ae388165c874e7c8554bc9cb5367f9d64"


# -------------------------------------------------------------------------------------------- the installer

def test_a_debian_package_is_unpacked_as_it_lays_its_files_out_and_nothing_of_it_runs(compat, tmp_path):
    said: list[str] = []
    record = toolchains.install("compat-libs", said.append)
    here = toolchains.path("compat-libs")
    lib = here / "compat" / "usr" / "local" / "compat-1.2" / "lib"
    assert record["installed"] is True and record["lib"] == [str(lib)] and record["bin"] == []
    assert record["parts"]["compat"] == {"package": URL, "packages": {"compat-libs": "1.2-1"}}
    assert (lib / "libcompat.so.1").is_symlink() and (lib / "libcompat.so.1").resolve().name == "libcompat.so.1.2.3"
    assert (here / "compat" / "usr" / "share" / "doc" / "compat-libs" / "copyright").read_bytes() == b"the terms"
    assert any("you accept the terms" in line and "the publisher's license" in line for line in said)
    assert toolchains.check("compat-libs") == [] and toolchains.lib_folders("compat-libs") == [lib]
    # its libraries come first on the library path of whoever uses it; it has no programs, so PATH is left alone
    assert toolchains.environment("compat-libs", {"PATH": "/usr/bin", "LD_LIBRARY_PATH": "/opt/lib"}) == \
        {"LD_LIBRARY_PATH": f"{lib}:/opt/lib"}
    assert toolchains.environment("compat-libs", {}) == {"LD_LIBRARY_PATH": str(lib)}
    assert toolchains.install("compat-libs")["installed"] is False


def test_check_finds_a_library_that_is_missing_or_does_not_load(compat):
    toolchains.install("compat-libs")
    lib = toolchains.lib_folders("compat-libs")[0]
    (lib / "libjit.so.1.2.3").unlink()                                  # the link is left dangling
    assert toolchains.check("compat-libs") == ["libjit.so.1 is not in its lib folders"]
    (lib / "libcompat.so.1.2.3").write_bytes(b"not a library")
    problems = toolchains.check("compat-libs")
    assert len(problems) == 2 and problems[0].startswith("libcompat.so.1 does not load (")


def test_a_package_with_another_checksum_or_that_is_no_package_is_refused(compat, monkeypatch):
    monkeypatch.setattr(toolchains, "_open", lambda url: io.BytesIO(_package(b"another library")))
    with pytest.raises(ToolchainError, match="compat-libs_1.2-1_all.deb: its sha256 is .* the pin is"):
        toolchains.install("compat-libs")
    assert toolchains.path("compat-libs") is None and not toolchains.folder("compat-libs").exists()
    root = catalog().dirs[0].root
    for package, message in ((b"<html>not found</html>", "is no Debian package"),
                             (_deb({"debian-binary": b"2.0\n", "control.tar.xz": _tar({"control": b""}),
                                    "data.tar.zst": b"zstd"}), r"its data archive is data.tar.zst")):
        _write(root, "compat-libs", "toolchains", _entry(package))
        monkeypatch.setattr(toolchains, "_open", lambda url, package=package: io.BytesIO(package))
        with active(Catalog([root])), pytest.raises(ToolchainError, match=message):
            toolchains.install("compat-libs")
        with active(Catalog([root])):
            assert toolchains.path("compat-libs") is None


def test_a_package_cannot_write_outside_its_folder(compat, monkeypatch, tmp_path):
    outside = _tar({"../../../../escaped": b"x"})
    package = _deb({"debian-binary": b"2.0\n", "control.tar.xz": _tar({"control": b"Package: p\nVersion: 1\n"}),
                    "data.tar.xz": outside})
    root = catalog().dirs[0].root
    _write(root, "compat-libs", "toolchains", _entry(package))
    monkeypatch.setattr(toolchains, "_open", lambda url: io.BytesIO(package))
    with active(Catalog([root])), pytest.raises(Exception, match="outside|escaped"):
        toolchains.install("compat-libs")
    assert not list(tmp_path.rglob("escaped"))


# ------------------------------------------------------------------------------------- where one is applied

def test_the_libraries_are_applied_only_where_the_machine_s_driver_is_older_and_takes_them(compat):
    # an older driver, and the toolchain is not installed: whoever requires it is stopped, with the command
    with pytest.raises(ToolchainError, match="install with: linecaster toolchains install compat-libs"):
        toolchains.applies("compat-libs")
    toolchains.install("compat-libs")
    lib = str(toolchains.lib_folders("compat-libs")[0])
    decided = toolchains.applies("compat-libs")
    assert decided["applied"] is True and decided["sha256"] == catalog().toolchain("compat-libs").sha256
    assert decided["reason"] == ("the NVIDIA driver library found on this machine supports CUDA 13.0, below 13.2; "
                                 "with the toolchain CUDA 13.2 initializes")
    # the machine was asked with its own environment, the toolchain with its libraries first
    assert compat.asked[-2:] == [("libcompat.so.1", None), ("libcompat.so.1", lib)] or \
        compat.asked[-1][1].split(os.pathsep)[0] == lib
    env, records = toolchains.use(["compat-libs"], {"LD_LIBRARY_PATH": "/opt/lib"})
    assert env == {"LD_LIBRARY_PATH": f"{lib}:/opt/lib"} and [r["applied"] for r in records] == [True]

    # the driver is older but CUDA does not initialize with the libraries (hardware they do not support)
    compat.with_toolchain = {"init": 804, "version": (13, 2)}
    env, records = toolchains.use(["compat-libs"], {})
    assert env == {} and records[0]["applied"] is False
    assert "CUDA does not initialize with the toolchain here (cuInit returned 804)" in records[0]["reason"]


@pytest.mark.parametrize(("own", "reason"), [
    ({"init": 0, "version": (13, 2)}, "supports CUDA 13.2, which is not below 13.2: its own libraries are used"),
    ({"init": 0, "version": (14, 0)}, "supports CUDA 14.0, which is not below 13.2"),
    (None, "this machine has no NVIDIA driver (libcompat.so.1 does not load)"),
])
def test_on_a_newer_driver_or_without_one_the_libraries_are_neither_applied_nor_needed(compat, own, reason):
    compat.own = own
    env, records = toolchains.use(["compat-libs"], {"LD_LIBRARY_PATH": "/opt/lib"})        # not installed: no matter
    assert env == {} and records[0]["applied"] is False and reason in records[0]["reason"]
    assert toolchains.path("compat-libs") is None and len(compat.asked) == 1               # the toolchain's own: never
    toolchains.install("compat-libs")                                   # installed: still not applied
    assert toolchains.use(["compat-libs"], {})[0] == {}


def test_a_toolchain_without_a_condition_is_applied_wherever_it_is_required(compat):
    root = catalog().dirs[0].root
    _write(root, "compat-libs", "toolchains", _entry(_package(), applies=None))
    compat.own = None                                                   # no driver: nobody asks
    with active(Catalog([root])):
        with pytest.raises(ToolchainError, match="linecaster toolchains install compat-libs"):
            toolchains.use(["compat-libs"], {})
        toolchains.install("compat-libs")
        env, records = toolchains.use(["compat-libs"], {})
        assert list(env) == ["LD_LIBRARY_PATH"] and records[0]["applied"] is True and compat.asked == []


def test_the_cuda_driver_is_asked_in_a_process_of_its_own(monkeypatch):
    monkeypatch.undo()
    assert toolchains.cuda_driver("libno-such-driver.so.1") is None
    found = toolchains.cuda_driver()                                    # this machine's, if it has one
    assert found is None or (isinstance(found["init"], int) and len(found["version"]) == 2)


# ------------------------------------------------------------------------------------- presets require them

def test_a_preset_s_hash_covers_the_toolchains_it_requires_and_verify_knows_them():
    c = catalog()
    preset = c.resolve("granite-docling-v2-2b")
    assert preset.content["requires"] == [{"id": SHIPPED, "sha256": c.toolchain(SHIPPED).sha256}]
    doc = c.presets["granite-docling-v2-2b"][1]
    assert doc.requires == [SHIPPED]
    without = canonical_sha256({k: v for k, v in preset.content.items() if k != "requires"})
    assert without != preset.sha256
    # a preset that states no requirement has none in what is hashed
    assert "requires" not in c.resolve("lightonocr-2-1b").content
    assert PresetDoc.model_fields["requires"].default_factory() == []
    other = doc.model_copy(update={"requires": [SHIPPED, "no-such-tools"]})
    with pytest.raises(Exception, match="unknown toolchain 'no-such-tools'"):
        c.functional(other)


# ---------------------------------------------------------------------------------------- the real install

@pytest.mark.network
@pytest.mark.slow
@pytest.mark.skipif(os.environ.get("LINECASTER_TEST_TOOLCHAIN_INSTALL") != "1",
                    reason="installs the shipped toolchains (the network; this one about 90 MB from NVIDIA's "
                           "repository): LINECASTER_TEST_TOOLCHAIN_INSTALL=1")
def test_the_shipped_cuda_libraries_install_into_an_empty_cache_and_are_complete(tmp_path, monkeypatch):
    monkeypatch.setenv("LINECASTER_CACHE", str(tmp_path / "cache"))
    record = toolchains.install(SHIPPED, print)
    assert record["installed"] is True and toolchains.check(SHIPPED) == []
    assert record["parts"]["compat"]["packages"] == {"cuda-compat-13-2": "595.112.13-1ubuntu1"}
    lib = toolchains.lib_folders(SHIPPED)[0]
    assert (lib / "libcuda.so.1").resolve().name == "libcuda.so.595.112.13"
    assert toolchains.environment(SHIPPED, {})["LD_LIBRARY_PATH"] == str(lib)
    decided = toolchains.applies(SHIPPED)                               # whichever it is here, it is said
    assert isinstance(decided["applied"], bool) and decided["reason"]
