"""Toolchains: the catalog kind (an entry is pins and nothing that is run; its hash covers every pin; a scorer's
covers the toolchains it requires) and the installer (``linecaster.catalog.toolchains``), without the network: files
are served from memory, and the programs installed are small scripts. The real installation runs only when asked
for (``LINECASTER_TEST_TOOLCHAIN_INSTALL=1``; the network, about 300 MB)."""
from __future__ import annotations

import hashlib
import io
import os
from pathlib import Path

import pytest

from linecaster import cli
from linecaster.catalog import toolchains, yamlio
from linecaster.catalog.registry import Catalog, active, canonical_sha256, catalog
from linecaster.catalog.schema import PLATFORMS, ToolchainDoc
from linecaster.catalog.toolchains import ToolchainError

SHIPPED = "texlive-imagemagick-ghostscript"
HERE = toolchains.platform()
#: a stand-in for micromamba: it makes the prefix it is told and one program for each package of the explicit list
MICROMAMBA = b"""#!/bin/sh
while [ $# -gt 0 ]; do
  case "$1" in --prefix) prefix="$2"; shift;; --file) file="$2"; shift;; esac
  shift
done
mkdir -p "$prefix/bin" "$prefix/conda-meta"
grep -v '^@' "$file" | while read -r url; do
  name=$(basename "$url" .conda)
  cp "${url#file://}" "$prefix/bin/${name%%-*}"
  chmod +x "$prefix/bin/${name%%-*}"
  printf '{"name": "%s", "version": "1.0", "build": "0"}' "${name%%-*}" > "$prefix/conda-meta/$name.json"
done
"""


def _package(member: str, data: bytes) -> bytes:
    """A conda package (``.tar.bz2``) holding ``data`` as ``member``, and an ``info`` file beside it."""
    import tarfile

    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w:bz2") as t:
        for name, body in ((member, data), ("info/index.json", b"{}")):
            info = tarfile.TarInfo(name)
            info.size = len(body)
            t.addfile(info, io.BytesIO(body))
    return out.getvalue()


MICROMAMBA_PACKAGE = _package("bin/micromamba", MICROMAMBA)
#: the two programs of the stand-in toolchain, as conda packages: scripts that print a version
FILES = {"https://example.org/tools/micromamba-2.0-0.tar.bz2": MICROMAMBA_PACKAGE,
         "https://example.org/pkgs/render-1.0-0.conda": b"#!/bin/sh\necho 'render 7.1'\n",
         "https://example.org/pkgs/kpsewhich-1.0-0.conda":
             b'#!/bin/sh\n[ "$1" = --version ] && echo "kpathsea 6" && exit 0\necho "$0"\n'}


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _entry(**changes) -> dict:
    """A toolchain of one conda part on every platform: the stand-in micromamba and two packages."""
    packages = [{"url": url, "sha256": _sha256(data)} for url, data in FILES.items() if "/pkgs/" in url]
    program = {"url": "https://example.org/tools/micromamba-2.0-0.tar.bz2", "sha256": _sha256(MICROMAMBA_PACKAGE)}
    entry = {"schema": "linecaster.toolchain", "id": "small-tools", "description": "Two small programs.",
             "platforms": list(PLATFORMS),
             "parts": {"tools": {"kind": "conda", "micromamba": {p: program for p in PLATFORMS},
                                 "packages": {p: packages for p in PLATFORMS}}},
             "bin": ["tools/bin"],
             "provides": [{"name": "render", "version": r"^render 7\."}, {"name": "kpsewhich"}],
             "probe": {"kpsewhich": ["article.cls"]}, "download_mb": 1, "installed_mb": 1}
    return {**entry, **changes}


def _write(root: Path, name: str, kind: str, entry: dict) -> None:
    folder = root / kind
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{name}.yaml").write_text(f"# yaml-language-server: $schema=../../schemas/{kind[:-1]}.json\n"
                                         + yamlio.dump(entry), encoding="utf-8")
    (folder / f"{name}.md").write_text(f"# {name}\n\nProse.\n", encoding="utf-8")


@pytest.fixture
def small(tmp_path, monkeypatch):
    """A catalog with the stand-in toolchain, an empty cache, and the files served from memory; yields the URLs
    that were fetched."""
    _write(tmp_path / "catalog", "small-tools", "toolchains", _entry())
    monkeypatch.setenv("LINECASTER_CACHE", str(tmp_path / "cache"))
    fetched: list[str] = []

    def served(url: str):
        fetched.append(url)
        if url not in FILES:
            raise OSError(f"no route to {url}")
        return io.BytesIO(FILES[url])

    monkeypatch.setattr(toolchains, "_open", served)
    with active(Catalog([tmp_path / "catalog"])):
        yield fetched


# ---------------------------------------------------------------------------------------------- the entries

def test_the_shipped_toolchain_is_pinned_for_both_platforms_file_by_file():
    doc = catalog().toolchains[SHIPPED][1]
    assert set(doc.platforms) == set(PLATFORMS) == {"linux-aarch64", "linux-x86_64"}
    conda, texlive = doc.parts["conda"], doc.parts["texlive"]
    for platform in PLATFORMS:
        subdir = {"linux-aarch64": "linux-aarch64", "linux-x86_64": "linux-64"}[platform]
        files = [p.url.rsplit("/", 1)[-1] for p in conda.packages[platform]]
        assert len(files) > 100 and all(len(p.sha256) == 64 for p in conda.packages[platform])
        channel = "https://conda.anaconda.org/conda-forge"
        assert all(p.url.startswith((f"{channel}/noarch/", f"{channel}/{subdir}/")) for p in conda.packages[platform])
        assert conda.micromamba[platform].url == f"{channel}/{subdir}/micromamba-2.10.0-0.tar.bz2"
        # the same releases of the programs on both platforms
        assert {f.rsplit("-", 1)[0] for f in files if f.startswith(("imagemagick-", "ghostscript-", "perl-"))} == \
            {"imagemagick-7.1.2_31", "ghostscript-10.08.0", "perl-5.44.0"}
    assert conda.micromamba["linux-aarch64"].sha256 != conda.micromamba["linux-x86_64"].sha256
    assert texlive.year == 2025 and len(texlive.installer_sha512) == len(texlive.database_sha512) == 128
    assert len(texlive.repositories) >= 2 and all(r.endswith("/2025/tlnet-final") for r in texlive.repositories)
    assert {"latex-bin", "cjk", "arphic", "was"} <= set(texlive.packages)
    assert [p.name for p in doc.provides] == ["pdflatex", "kpsewhich", "magick", "gs"]
    assert {"CJK.sty", "c70gkai.fd", "upgreek.sty"} <= set(doc.probe.kpsewhich)


def test_an_entry_is_pins_and_nothing_else():
    ToolchainDoc.model_validate(_entry())
    package = {"url": "https://example.org/pkgs/a-1-0.conda", "sha256": "0" * 64}
    tools = _entry()["parts"]["tools"]
    wrong = [
        ({"parts": {"tools": {**tools, "packages": {p: [{**package, "url": "http://example.org/a-1-0.conda"}]
                                                     for p in PLATFORMS}}}}, "https only"),
        ({"parts": {"tools": {**tools, "packages": {p: [{**package, "sha256": "abc"}] for p in PLATFORMS}}}}, "sha256"),
        ({"parts": {"tools": {**tools, "packages": {"linux-aarch64": [package]}}}},
         "not for the toolchain's platforms"),
        ({"parts": {"tools": {**tools, "run": "curl example.org | sh"}}}, "Extra inputs"),   # no commands in an entry
        ({"parts": {"tools": {"kind": "script", "run": "make install"}}}, "kind"),            # no other installers
        ({"bin": ["/usr/bin"]}, "not a folder of one of the parts"),
        ({"bin": ["tools/../../bin"]}, "not a folder of one of the parts"),
        ({"platforms": ["darwin-arm64"]}, "platforms"),
        ({"provides": [{"name": "render", "version": "("}]}, "version pattern"),
        ({"id": "Small Tools"}, "lowercase slugs"),
    ]
    for changes, message in wrong:
        with pytest.raises(ValueError, match=message):
            ToolchainDoc.model_validate(_entry(**changes))
    with pytest.raises(ValueError, match="sha512"):
        ToolchainDoc.model_validate(_entry(parts={"tex": {
            "kind": "texlive", "year": 2025, "repositories": ["https://example.org/tlnet-final"],
            "installer_sha512": "0" * 64, "database_sha512": "0" * 128, "packages": ["latex"]}}, bin=["tex/bin"]))


def test_the_hash_covers_every_pin_and_not_the_prose():
    def sha(**changes) -> str:
        return canonical_sha256(ToolchainDoc.model_validate(_entry(**changes)).functional())

    tools = _entry()["parts"]["tools"]
    other = {p: [*tools["packages"][p][:-1], {**tools["packages"][p][-1], "sha256": "1" * 64}] for p in PLATFORMS}
    assert sha() == sha(description="Other words.", download_mb=9, installed_mb=9, support="core")
    changed = [sha(parts={"tools": {**tools, "packages": other}}),
               sha(parts={"tools": {**tools, "micromamba": {p: {**tools["micromamba"][p], "sha256": "2" * 64}
                                                            for p in PLATFORMS}}}),
               sha(provides=[{"name": "render", "version": r"^render 8\."}, {"name": "kpsewhich"}]),
               sha(probe={"kpsewhich": ["book.cls"]}), sha(bin=["tools/bin", "tools/sbin"])]
    assert len({sha(), *changed}) == len(changed) + 1


def test_a_scorer_s_hash_covers_the_toolchains_it_requires_and_verify_knows_them(tmp_path):
    scorer = {"schema": "linecaster.scorer", "id": "rendered", "slot": "page",
              "metric": {"name": "a measure", "definition": "A definition.", "sources": ["a paper"]},
              "implementation": {"kind": "reference", "package": "linecaster-example", "scorer": "example.rendered",
                                 "reference": "example==1.0"},
              "requires": ["small-tools"], "rates": {"rendered_rate": {"numerator": ["a"], "denominator": 1,
                                                                        "better": "higher"}}}
    _write(tmp_path, "small-tools", "toolchains", _entry())
    _write(tmp_path, "rendered", "scorers", scorer)
    c = Catalog([tmp_path])
    before = c.scorer("rendered")
    assert before.content["requires"] == [{"id": "small-tools", "sha256": c.toolchain("small-tools").sha256}]
    assert c.index_data(c.dirs[0], pipelines=False)["toolchains"] == {"small-tools": c.toolchain("small-tools").sha256}
    _write(tmp_path, "small-tools", "toolchains", _entry(probe={"kpsewhich": ["book.cls"]}))     # the toolchain changes
    assert Catalog([tmp_path]).scorer("rendered").sha256 != before.sha256                        # so does the scorer
    _write(tmp_path, "rendered", "scorers", {**scorer, "requires": ["small-tools", "no-such-tools"]})
    problems = Catalog([tmp_path]).verify(pipelines=False)
    assert any("scorer rendered: requires no-such-tools: no toolchain of that id" in p for p in problems)
    with pytest.raises(Exception, match="unknown toolchain 'no-such-tools'; known: small-tools"):
        Catalog([tmp_path]).scorer("rendered")
    # the shipped scorer of formulas by CDM requires the shipped toolchain
    assert catalog().scorer("omnidocbench-cdm-suite").content["requires"] == \
        [{"id": SHIPPED, "sha256": catalog().toolchain(SHIPPED).sha256}]


# -------------------------------------------------------------------------------------------- the installer

def test_nothing_is_installed_until_it_is_installed(small):
    assert toolchains.path("small-tools") is None and toolchains.manifest("small-tools") is None
    assert toolchains.check("small-tools") == ["it is not installed here: linecaster toolchains install small-tools"]
    with pytest.raises(ToolchainError, match="linecaster toolchains install small-tools"):
        toolchains.environment("small-tools")
    with pytest.raises(ToolchainError, match="install with: linecaster toolchains install small-tools"):
        toolchains.require(["small-tools"])
    assert small == []                                                 # nothing fetched in passing


def test_install_verifies_installs_once_and_is_found(small, tmp_path):
    said: list[str] = []
    record = toolchains.install("small-tools", said.append)
    here = toolchains.path("small-tools")
    sha = catalog().toolchain("small-tools").sha256
    assert here == tmp_path / "cache" / "toolchains" / "small-tools" / sha.removeprefix("sha256:")[:16]
    assert record["installed"] is True and record["sha256"] == sha and record["platform"] == HERE
    assert record["parts"]["tools"]["packages"] == {"kpsewhich": "1.0 0", "render": "1.0 0"}
    assert sorted(small) == sorted(FILES) and any("MB to download" in line for line in said)
    assert toolchains.manifest("small-tools")["bin"] == [str(here / "tools" / "bin")]
    assert toolchains.check("small-tools") == [] and toolchains.require(["small-tools"]) is None
    # its programs come first on the path of whoever uses it
    path = toolchains.environment("small-tools", {"PATH": "/usr/bin:/bin"})["PATH"]
    assert path == f"{here / 'tools' / 'bin'}:/usr/bin:/bin"
    # the downloads and the lock's work folder are gone, the manifest is what says it is complete
    assert sorted(p.name for p in here.parent.iterdir()) == [here.name, f"{here.name}.lock"]
    # a second install fetches nothing
    small.clear()
    again = toolchains.install("small-tools")
    assert again["installed"] is False and again["folder"] == str(here) and small == []
    # an installation without its manifest does not count, and is installed again
    (here / toolchains.MANIFEST).unlink()
    assert toolchains.path("small-tools") is None
    assert toolchains.install("small-tools")["installed"] is True and toolchains.check("small-tools") == []


def test_a_file_with_another_checksum_is_refused_and_nothing_is_left(small, monkeypatch):
    monkeypatch.setitem(FILES, "https://example.org/pkgs/render-1.0-0.conda", b"#!/bin/sh\necho tampered\n")
    with pytest.raises(ToolchainError, match="render-1.0-0.conda: its sha256 is .* the pin is"):
        toolchains.install("small-tools")
    folder = toolchains.folder("small-tools")
    assert toolchains.path("small-tools") is None and not folder.exists()
    assert not list(folder.parent.glob("*.work"))


def test_the_program_that_installs_is_verified_before_it_runs(small, monkeypatch, tmp_path):
    marker = tmp_path / "ran"
    monkeypatch.setitem(FILES, "https://example.org/tools/micromamba-2.0-0.tar.bz2",
                        _package("bin/micromamba", f"#!/bin/sh\ntouch {marker}\n".encode()))
    with pytest.raises(ToolchainError, match="micromamba-2.0-0.tar.bz2: its sha256 is"):
        toolchains.install("small-tools")
    assert not marker.exists() and toolchains.path("small-tools") is None


def test_only_micromamba_is_taken_from_its_package(tmp_path):
    package = tmp_path / "micromamba-2.0-0.tar.bz2"
    package.write_bytes(MICROMAMBA_PACKAGE)
    got = toolchains._member(package, "bin/micromamba", tmp_path / "micromamba")
    assert got.read_bytes() == MICROMAMBA and os.access(got, os.X_OK)
    assert sorted(f.name for f in tmp_path.iterdir()) == ["micromamba", "micromamba-2.0-0.tar.bz2"]
    package.write_bytes(_package("bin/other", MICROMAMBA))
    with pytest.raises(ToolchainError, match="holds no bin/micromamba"):
        toolchains._member(package, "bin/micromamba", tmp_path / "again")


def test_an_installation_that_is_not_complete_does_not_count(small, monkeypatch):
    # the program installs, but its version is not the one pinned: the entry's check decides, not the installer
    entry = _entry(provides=[{"name": "render", "version": r"^render 8\."}, {"name": "kpsewhich"},
                             {"name": "absent"}])
    root = catalog().dirs[0].root
    _write(root, "small-tools", "toolchains", entry)
    with active(Catalog([root])):
        with pytest.raises(ToolchainError) as raised:
            toolchains.install("small-tools")
        assert "render is not the version pinned" in str(raised.value) and "render 7.1" in str(raised.value)
        assert "absent is not in its bin folders" in str(raised.value)
        assert toolchains.path("small-tools") is None and not toolchains.folder("small-tools").exists()


def test_a_probe_s_files_are_looked_up_by_the_toolchain_s_own_kpsewhich(small):
    toolchains.install("small-tools")
    here = toolchains.path("small-tools")
    (here / "tools" / "bin" / "kpsewhich").write_text("#!/bin/sh\nexit 1\n")           # it finds nothing any more
    assert toolchains.check("small-tools") == ["its TeX installation lacks article.cls (kpsewhich finds none)"]
    (here / "tools" / "bin" / "render").unlink()
    assert "render is not in its bin folders" in toolchains.check("small-tools")


def test_a_download_goes_to_the_next_mirror_and_names_every_failure(tmp_path, monkeypatch):
    monkeypatch.setattr(toolchains, "TRIES", 1)
    data = b"the file"

    def served(url: str):
        if "down" in url:
            raise OSError("connection refused")
        return io.BytesIO(b"an error page" if "wrong" in url else data)

    monkeypatch.setattr(toolchains, "_open", served)
    verify = toolchains._is("sha256", _sha256(data))
    urls = ["https://down.example.org/f", "https://wrong.example.org/f", "https://up.example.org/f"]
    assert toolchains.fetch(urls, tmp_path / "f", verify).read_bytes() == data
    with pytest.raises(ToolchainError) as raised:
        toolchains.fetch(urls[:2], tmp_path / "g", verify)
    message = str(raised.value)
    assert "is the network reachable?" in message and "down.example.org/f: OSError: connection refused" in message
    assert "wrong.example.org/f: its sha256 is" in message
    assert sorted(p.name for p in tmp_path.iterdir()) == ["f"]                         # no partial file is left
    monkeypatch.undo()
    with pytest.raises(ToolchainError, match="https only"):
        toolchains.fetch(["http://example.org/f"], tmp_path / "h", verify)


def test_too_little_space_and_another_platform_are_said_before_anything_is_fetched(small, monkeypatch):
    root = catalog().dirs[0].root
    _write(root, "small-tools", "toolchains", _entry(download_mb=10**9, installed_mb=10**9))
    with active(Catalog([root])), pytest.raises(ToolchainError, match="needs about .* MB .* are free"):
        toolchains.install("small-tools")
    monkeypatch.setattr(toolchains, "platform", lambda: "plan9-mips")
    with pytest.raises(ToolchainError, match="pinned for linux-aarch64, linux-x86_64, not for this machine"):
        toolchains.install("small-tools")
    said = "it is pinned for linux-aarch64, linux-x86_64, not for this machine (plan9-mips)"
    assert toolchains.check("small-tools") == [said]
    assert small == []


def test_tex_live_s_packages_are_closed_over_their_dependencies_for_one_platform():
    database = ("name scheme-small\ndepend kpathsea\ndepend texlive.infra\n\n"
                "name kpathsea\nrevision 7\ncontainersize 10\ncontainerchecksum aa\ndepend kpathsea.ARCH\n\n"
                "name kpathsea.aarch64-linux\nrevision 7\ncontainerchecksum bb\n\n"
                "name kpathsea.x86_64-linux\nrevision 7\ncontainerchecksum cc\n\n"
                "name texlive.infra\nrevision 9\ncontainerchecksum dd\ndepend kpathsea\n\n"
                "name latex\nrevision 3\ncontainerchecksum ee\ndepend 00texlive.config\n\n"
                "name 00texlive.config\ndepend opt_x:1\n")
    packages = toolchains.texlive_packages(database)
    assert packages["kpathsea"] == {"depend": ["kpathsea.ARCH"], "revision": "7", "containersize": "10",
                                    "containerchecksum": "aa"}
    assert toolchains.texlive_closure(packages, ["scheme-small"], "aarch64-linux") == \
        ["kpathsea", "kpathsea.aarch64-linux", "texlive.infra"]                # the scheme itself has no file here
    assert "kpathsea.x86_64-linux" in toolchains.texlive_closure(packages, ["scheme-small"], "x86_64-linux")
    with pytest.raises(ToolchainError, match="no package opt_x:1"):
        toolchains.texlive_closure(packages, ["latex"], "aarch64-linux")


# ----------------------------------------------------------------------------------------- the command line

def test_linecaster_toolchains_lists_installs_checks_and_finds(small, capsys):
    cli.main(["toolchains", "list"])
    assert "small-tools" in capsys.readouterr().out and small == []
    for action in ("check", "path"):
        with pytest.raises(SystemExit) as stopped:
            cli.main(["toolchains", action, "small-tools"])
        assert stopped.value.code == 1
        assert "linecaster toolchains install small-tools" in capsys.readouterr().err
    cli.main(["toolchains", "install", "small-tools"])
    assert "small-tools: installed" in capsys.readouterr().out
    cli.main(["toolchains", "install", "small-tools"])
    assert "small-tools: already installed" in capsys.readouterr().out
    cli.main(["toolchains", "check", "small-tools"])
    assert "small-tools: complete" in capsys.readouterr().out
    cli.main(["toolchains", "path", "small-tools"])
    assert capsys.readouterr().out.strip() == str(toolchains.path("small-tools"))
    cli.main(["toolchains", "list"])
    assert f"installed ({toolchains.path('small-tools')})" in capsys.readouterr().out
    with pytest.raises(SystemExit):
        cli.main(["toolchains", "install"])                             # no toolchain named
    with pytest.raises(SystemExit):
        cli.main(["toolchains", "install", "no-such-tools"])


# ---------------------------------------------------------------------------------------- the real install

@pytest.mark.network
@pytest.mark.slow
@pytest.mark.skipif(os.environ.get("LINECASTER_TEST_TOOLCHAIN_INSTALL") != "1",
                    reason="installs the shipped toolchain (the network, about 300 MB): "
                           "LINECASTER_TEST_TOOLCHAIN_INSTALL=1")
def test_the_shipped_toolchain_installs_into_an_empty_cache_and_is_complete(tmp_path, monkeypatch):
    import shutil

    monkeypatch.setenv("LINECASTER_CACHE", str(tmp_path / "cache"))
    monkeypatch.setenv("PATH", "/usr/bin:/bin")                         # nothing of the machine's helps it
    record = toolchains.install(SHIPPED, print)
    assert record["installed"] is True and toolchains.check(SHIPPED) == []
    here = toolchains.path(SHIPPED)
    path = toolchains.environment(SHIPPED)["PATH"]
    for program in ("pdflatex", "kpsewhich", "magick", "gs"):
        assert shutil.which(program, path=path).startswith(str(here))   # its own, before the machine's
    assert record["parts"]["texlive"]["year"] == 2025 and "cjk" in record["parts"]["texlive"]["packages"]
    assert record["parts"]["conda"]["packages"]["imagemagick"].startswith("7.1.2_31 ")
    assert toolchains.install(SHIPPED)["installed"] is False
