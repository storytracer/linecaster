"""Installing and finding toolchains: programs linecaster does not hold and a machine may lack (a TeX installation,
ImageMagick), pinned by a catalog entry (``toolchains/<id>.yaml``, ``linecaster.catalog.schema.ToolchainDoc``) so
that every machine installs the same ones, without root, into linecaster's cache.

* ``path(id)``: the installed, complete toolchain: ``<cache>/toolchains/<id>/<the first 16 digits of its hash>/``
  (the cache: ``$LINECASTER_CACHE``, else ``$XDG_CACHE_HOME/linecaster``, else ``~/.cache/linecaster``), or
  ``None``. A changed pin is another hash and installs beside the old one.
* ``environment(id)``: what a process needs to use it: ``PATH`` with the toolchain's ``bin`` folders first.
* ``check(id)``: what is wrong with it, as sentences (empty: complete): every program the entry says it provides is
  in its ``bin`` folders and its version output matches, and its ``kpsewhich`` finds the probe's files.
* ``install(id)``: installs it, once (``linecaster toolchains install``); nothing installs one in passing.

**An entry is data, and nothing it says is run.** Its parts name installers this module implements
(``INSTALLERS``), and an installer runs exactly two things that are not linecaster's own code, each only after its
checksum was verified:

* ``conda``: the pinned **micromamba** program (SHA-256 in the entry), which unpacks the entry's explicit list of
  conda packages into one prefix. linecaster downloads every package itself and checks its SHA-256 from the entry
  before micromamba sees it; micromamba then runs offline on the local files and solves nothing. (micromamba does
  not check the ``#sha256`` an explicit list carries, so the check is not left to it.) Packages' link scripts are
  part of the packages, so they are covered by the same hashes.
* ``texlive``: TeX Live's own installer, **install-tl** and then **tlmgr**, from the installer archive (SHA-512 in
  the entry, as the repository publishes it), run by the ``perl`` of an earlier part against a local copy of the
  frozen repository that linecaster builds: the package database (``texlive.tlpdb``; SHA-512 in the entry, as the
  repository publishes it) and every package the scheme and the entry's list need, each downloaded by linecaster
  and checked against the SHA-512 the database holds for it. TeX Live's tools verify a repository themselves by
  the same per-package checksums, and its database by a GnuPG signature where ``gpg`` is installed and only by a
  checksum fetched beside it where it is not; pinning the database's hash in the entry makes that independent of
  ``gpg`` and of the mirror. The installer never reaches the network.

Files are fetched over https from the URLs of the entry only (a mirror list for TeX Live, tried in order), with
linecaster's User-Agent. An installation is written where it will stay (a conda prefix and TeX formats hold their
own path, so a finished folder cannot be renamed into place) and counts only once its manifest is written, which
happens last, after ``check`` passed; a folder without one is removed and installed again. A lock file keeps two
processes from installing one toolchain at once.

Import-light: the standard library and ``linecaster.errors``; the catalog, the network and subprocesses inside
functions."""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from collections.abc import Callable
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from linecaster.errors import LinecasterError

#: the User-Agent of every download (linecaster's, ``linecaster.net.http.USER_AGENT``)
USER_AGENT = "HF-Research/1.0"
#: the file whose presence says an installation is complete: what was installed, with the versions that resolved
MANIFEST = "manifest.json"
#: linecaster's platform names -> TeX Live's
TEXLIVE_PLATFORMS = {"linux-aarch64": "aarch64-linux", "linux-x86_64": "x86_64-linux"}
#: the programs' folders an installer starts from: a shell, ``tar`` and the like
SYSTEM_PATH = "/usr/bin:/bin"
#: seconds a download may stall, and how often one URL is tried
TIMEOUT, TRIES = 60, 2

Log = Callable[[str], None]


class ToolchainError(LinecasterError):
    """A toolchain is not installed, is incomplete, or could not be installed."""


def cache_dir() -> Path:
    """The folder of installed toolchains: ``toolchains`` in linecaster's cache (``$LINECASTER_CACHE``, else
    ``$XDG_CACHE_HOME/linecaster``, else ``~/.cache/linecaster``)."""
    base = os.environ.get("LINECASTER_CACHE")
    root = Path(base) if base else Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "linecaster"
    return root / "toolchains"


def platform() -> str:
    """This machine's platform as toolchains name them (``linux-aarch64``, ``linux-x86_64``)."""
    import platform as _platform

    machine = {"arm64": "aarch64", "amd64": "x86_64"}.get(_platform.machine().lower(), _platform.machine().lower())
    return f"{'linux' if sys.platform.startswith('linux') else sys.platform}-{machine}"


def _resolved(toolchain: str):
    from linecaster.catalog.registry import catalog

    return catalog().toolchain(toolchain)


def folder(toolchain: str) -> Path:
    """Where the toolchain is or would be installed, complete or not."""
    return cache_dir() / toolchain / _resolved(toolchain).sha256.removeprefix("sha256:")[:16]


def manifest(toolchain: str) -> dict | None:
    """The manifest of the installed toolchain (``install``'s result), or ``None`` where it is not installed."""
    file = folder(toolchain) / MANIFEST
    if not file.is_file():
        return None
    data = json.loads(file.read_text(encoding="utf-8"))
    return data if data.get("sha256") == _resolved(toolchain).sha256 else None


def path(toolchain: str) -> Path | None:
    """The installed toolchain's folder, or ``None`` where it is not installed (completely: its manifest is
    there)."""
    return folder(toolchain) if manifest(toolchain) is not None else None


def _bin(content: dict, root: Path) -> list[Path]:
    name = TEXLIVE_PLATFORMS.get(platform(), "unknown")
    return [root / b.replace("{texlive_platform}", name) for b in content["bin"]]


def bin_folders(toolchain: str) -> list[Path]:
    """The installed toolchain's folders of programs, first on the path first."""
    return _bin(_resolved(toolchain).content, _installed(toolchain))


def _installed(toolchain: str) -> Path:
    root = path(toolchain)
    if root is None:
        raise ToolchainError(f"the toolchain {toolchain} is not installed here: linecaster toolchains install "
                             f"{toolchain}")
    return root


def environment(toolchain: str, base: dict[str, str] | None = None) -> dict[str, str]:
    """The variables a process needs to use the installed toolchain: ``PATH``, its ``bin`` folders first and then
    ``base``'s (this process's by default)."""
    base = os.environ if base is None else base
    folders = [str(b) for b in bin_folders(toolchain)]
    rest = [p for p in base.get("PATH", "").split(os.pathsep) if p and p not in folders]
    return {"PATH": os.pathsep.join(folders + rest)}


def _output(cmd: list[str], env: dict[str, str]) -> str:
    try:
        done = subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=60, env=env, check=False)
    except (OSError, subprocess.SubprocessError) as e:
        return f"{type(e).__name__}: {e}"
    return done.stdout + done.stderr


def _problems(content: dict, root: Path) -> list[str]:
    """What is wrong with the toolchain in ``root``: programs missing from its ``bin`` folders, version outputs
    that do not match, files its ``kpsewhich`` does not find."""
    folders = _bin(content, root)
    own = os.pathsep.join(str(b) for b in folders)
    env = {"PATH": own + os.pathsep + SYSTEM_PATH, "HOME": str(root), "LC_ALL": "C"}
    problems, found = [], {}
    for program in content["provides"]:
        name = program["name"]
        found[name] = shutil.which(name, path=own)
        if found[name] is None:
            problems.append(f"{name} is not in its bin folders")
        elif program.get("version"):
            said = _output([found[name], *program.get("version_args", ["--version"])], env)
            if not re.search(program["version"], said):
                first = (said.strip().splitlines() or ["nothing"])[0]
                problems.append(f"{name} is not the version pinned (its output does not match "
                                f"{program['version']!r}: {first})")
    files = (content.get("probe") or {}).get("kpsewhich") or []
    if files:
        kpsewhich = found.get("kpsewhich") or shutil.which("kpsewhich", path=own)
        if kpsewhich is None:
            problems.append("kpsewhich is not in its bin folders, so no file of its TeX installation is found")
        else:
            for name in files:
                answer = _output([kpsewhich, name], env).strip().splitlines()
                if not (answer and os.path.isfile(answer[0])):
                    problems.append(f"its TeX installation lacks {name} (kpsewhich finds none)")
    return problems


def check(toolchain: str) -> list[str]:
    """What is wrong with the toolchain here, as sentences; empty where it is installed and complete."""
    resolved = _resolved(toolchain)
    if platform() not in resolved.content["platforms"]:
        return [f"it is pinned for {', '.join(resolved.content['platforms'])}, not for this machine ({platform()})"]
    root = path(toolchain)
    if root is None:
        return [f"it is not installed here: linecaster toolchains install {toolchain}"]
    return _problems(resolved.content, root)


def require(toolchains: list[str]) -> None:
    """Raises ``ToolchainError`` unless every one of ``toolchains`` is installed and complete here; the message
    names the command that installs each."""
    broken = {t: problems for t in toolchains if (problems := check(t))}
    if broken:
        lines = [f"- {t}: {'; '.join(problems)}" for t, problems in broken.items()]
        raise ToolchainError("toolchains this needs are not complete on this machine:\n" + "\n".join(lines)
                             + "\ninstall with: " + " && ".join(f"linecaster toolchains install {t}" for t in broken))


# ---------------------------------------------------------------------------------------------- downloading

def _digest(file: Path, algorithm: str) -> str:
    h = hashlib.new(algorithm)
    with open(file, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _open(url: str):
    """The response of a GET (replaced in tests)."""
    from urllib.request import Request, urlopen

    if not url.startswith("https://"):
        raise ToolchainError(f"a toolchain is fetched over https only: {url}")
    return urlopen(Request(url, headers={"User-Agent": USER_AGENT}), timeout=TIMEOUT)


def fetch(urls: list[str], target: Path, verify: Callable[[Path], str | None]) -> Path:
    """Downloads the first of ``urls`` whose content ``verify`` accepts (it returns ``None``, or what is wrong) to
    ``target``; each is tried ``TRIES`` times. A file that fails is deleted, never left under ``target``'s name.
    Raises ``ToolchainError`` naming what every URL failed with."""
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(target.name + ".part")
    failures = []
    for url in urls:
        for attempt in range(TRIES):
            try:
                with _open(url) as response, open(part, "wb") as out:
                    shutil.copyfileobj(response, out, 1 << 20)
                wrong = verify(part)
                if wrong is None:
                    os.replace(part, target)
                    return target
                failures.append(f"{url}: {wrong}")
                break                                               # the same bytes again would be as wrong
            except ToolchainError:
                raise
            except Exception as e:  # noqa: BLE001 - every failure of a download is reported, with its URL
                failures.append(f"{url}: {type(e).__name__}: {e}")
                time.sleep(1 + attempt)
            finally:
                part.unlink(missing_ok=True)
    raise ToolchainError("could not download a pinned file (is the network reachable?):\n- " + "\n- ".join(failures))


def _is(algorithm: str, digest: str) -> Callable[[Path], str | None]:
    def verify(file: Path) -> str | None:
        got = _digest(file, algorithm)
        return None if got == digest else f"its {algorithm} is {got}, the pin is {digest}"

    return verify


def _fetch_all(jobs: list[tuple[list[str], Path, Callable]], log: Log, what: str) -> None:
    from concurrent.futures import ThreadPoolExecutor

    log(f"downloading {len(jobs)} {what}")
    with ThreadPoolExecutor(max_workers=8) as pool:
        for _ in pool.map(lambda job: fetch(*job), jobs):
            pass


def _run(cmd: list[str], env: dict[str, str], cwd: Path, log_file: Path, what: str) -> None:
    with open(log_file, "ab") as out:
        done = subprocess.run(cmd, env=env, cwd=cwd, stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                              check=False)
    if done.returncode != 0:
        tail = log_file.read_text(encoding="utf-8", errors="replace")[-3000:]
        raise ToolchainError(f"{what} failed (exit code {done.returncode}):\n{tail}")


# ------------------------------------------------------------------------------------------- the installers

def _conda(part: dict, prefix: Path, work: Path, platform_: str, programs: str, log: Log) -> dict:
    """The explicit list of conda packages unpacked into ``prefix`` by the pinned micromamba (module docstring).
    Returns the packages installed: name -> version and build."""
    micromamba = fetch([part["micromamba"][platform_]["url"]], work / "micromamba",
                       _is("sha256", part["micromamba"][platform_]["sha256"]))
    micromamba.chmod(0o755)
    packages = part["packages"][platform_]
    files = [work / "packages" / p["url"].rsplit("/", 1)[-1] for p in packages]
    _fetch_all([([p["url"]], f, _is("sha256", p["sha256"])) for p, f in zip(packages, files)], log, "conda packages")
    explicit = work / "explicit.txt"
    explicit.write_text("@EXPLICIT\n" + "".join(f"{f.as_uri()}\n" for f in files), encoding="utf-8")
    (work / "home").mkdir(exist_ok=True)
    env = {"PATH": SYSTEM_PATH, "HOME": str(work / "home"), "MAMBA_ROOT_PREFIX": str(work / "root"),
           "CONDA_PKGS_DIRS": str(work / "pkgs"), "LC_ALL": "C"}
    log(f"unpacking them into {prefix}")
    _run([str(micromamba), "create", "--yes", "--quiet", "--no-rc", "--offline", "--prefix", str(prefix), "--file",
          str(explicit)], env, work, work / "install.log", "micromamba")
    installed = {}
    for meta in sorted((prefix / "conda-meta").glob("*.json")):
        record = json.loads(meta.read_text(encoding="utf-8"))
        installed[record["name"]] = f"{record['version']} {record['build']}"
    return {"micromamba": part["micromamba"][platform_]["url"], "packages": installed}


def texlive_packages(database: str) -> dict[str, dict]:
    """TeX Live's package database (``texlive.tlpdb``) as name -> ``depend`` (a list), ``revision``,
    ``containerchecksum`` and ``containersize`` (packages that are only settings have neither)."""
    out: dict[str, dict] = {}
    for block in database.split("\n\n"):
        lines = block.strip().split("\n")
        if not lines[0].startswith("name "):
            continue
        entry: dict[str, Any] = {"depend": []}
        for line in lines[1:]:
            key, _, value = line.partition(" ")
            if key == "depend":
                entry["depend"].append(value)
            elif key in ("revision", "containerchecksum", "containersize", "catalogue-version"):
                entry[key] = value
        out[lines[0].split(" ", 1)[1]] = entry
    return out


def texlive_closure(packages: dict[str, dict], names: list[str], texlive_platform: str) -> list[str]:
    """``names`` and everything they depend on, for one platform (a dependency ``x.ARCH`` is that platform's
    programs); only packages that have a file. Raises where the database lacks one."""
    found, todo, seen = [], list(names), set()
    while todo:
        name = todo.pop().replace(".ARCH", f".{texlive_platform}")
        if name in seen:
            continue
        seen.add(name)
        if name not in packages:
            raise ToolchainError(f"the TeX Live repository has no package {name}")
        todo += packages[name]["depend"]
        if "containerchecksum" in packages[name]:
            found.append(name)
    return sorted(found)


def _texlive(part: dict, root: Path, work: Path, platform_: str, programs: str, log: Log) -> dict:
    """TeX Live's scheme and packages installed into ``root`` by its own installer from a local, verified copy of
    the frozen repository (module docstring). Returns the packages installed: name -> revision."""
    import lzma
    import tarfile

    arch = TEXLIVE_PLATFORMS[platform_]
    perl = shutil.which("perl", path=programs)
    if perl is None:
        raise ToolchainError("TeX Live's installer needs perl: a part before this one has to bring it")
    repositories = [r.rstrip("/") for r in part["repositories"]]
    repository = work / "tlnet"
    database = repository / part["database"]

    def unpacked(file: Path) -> str | None:
        try:
            data = lzma.decompress(file.read_bytes())
        except lzma.LZMAError as e:
            return f"not an xz file ({e})"
        got = hashlib.sha512(data).hexdigest()
        if got != part["database_sha512"]:
            return f"the sha512 of the database in it is {got}, the pin is {part['database_sha512']}"
        database.parent.mkdir(parents=True, exist_ok=True)
        database.write_bytes(data)                                  # with its checksum file, as a repository has it
        database.with_name(database.name + ".sha512").write_text(f"{got}  {database.name}\n", encoding="utf-8")
        return None

    log(f"TeX Live {part['year']}: the package database of the frozen repository")
    fetch([f"{r}/{part['database']}.xz" for r in repositories], work / "database.xz", unpacked)
    packages = texlive_packages(database.read_text(encoding="utf-8"))
    needed = texlive_closure(packages, [part["scheme"], *part["packages"]], arch)
    megabytes = sum(int(packages[n].get("containersize", 0)) for n in needed) / 1e6
    _fetch_all([([f"{r}/archive/{n}.tar.xz" for r in repositories], repository / "archive" / f"{n}.tar.xz",
                 _is("sha512", packages[n]["containerchecksum"])) for n in needed], log,
               f"TeX Live packages ({megabytes:.0f} MB)")
    archive = fetch([f"{r}/{part['installer']}" for r in repositories], work / "installer.tar.gz",
                    _is("sha512", part["installer_sha512"]))
    with tarfile.open(archive) as tar:
        tar.extractall(work / "installer", filter="data")
    scripts = sorted((work / "installer").glob("*/install-tl"))
    if len(scripts) != 1:
        raise ToolchainError(f"the installer archive holds {len(scripts)} install-tl scripts, not one")
    profile = work / "texlive.profile"
    profile.write_text("".join(f"{line}\n" for line in (
        f"selected_scheme {part['scheme']}", f"TEXDIR {root}", f"TEXMFLOCAL {root}/texmf-local",
        f"TEXMFSYSCONFIG {root}/texmf-config", f"TEXMFSYSVAR {root}/texmf-var", f"TEXMFCONFIG {root}/texmf-config",
        f"TEXMFVAR {root}/texmf-var", f"TEXMFHOME {root}/texmf-home", f"binary_{arch} 1", "instopt_portable 1",
        "instopt_adjustpath 0", "instopt_adjustrepo 0", "tlpdbopt_install_docfiles 0", "tlpdbopt_install_srcfiles 0",
        "tlpdbopt_autobackup 0")), encoding="utf-8")
    (work / "home").mkdir(exist_ok=True)
    env = {"PATH": programs, "HOME": str(work / "home"), "LC_ALL": "C", "TEXLIVE_INSTALL_NO_WELCOME": "1",
           "TEXLIVE_INSTALL_ENV_NOCHECK": "1"}
    log(f"installing {part['scheme']} into {root}")
    # the local copy is verified already, file by file; TeX Live's own check of a signature would depend on whether
    # the machine has gpg, and the copy holds no signature
    _run([perl, str(scripts[0]), "-profile", str(profile), "-repository", str(repository), "-no-interaction",
          "-no-verify-downloads"], env, work, work / "install.log", "TeX Live's installer (install-tl)")
    own = root / "bin" / arch
    env["PATH"] = f"{own}{os.pathsep}{programs}"
    log(f"installing {len(part['packages'])} packages and what they depend on")
    _run([perl, str(own / "tlmgr"), "--repository", str(repository), "--verify-repo=none", "install",
          *part["packages"]], env, work,
         work / "install.log", "TeX Live's package manager (tlmgr install)")
    _run([perl, str(own / "tlmgr"), "option", "repository", repositories[0]], env, work, work / "install.log",
         "TeX Live's package manager (tlmgr option)")
    local = texlive_packages((root / "tlpkg" / "texlive.tlpdb").read_text(encoding="utf-8"))
    return {"repository": repositories[0], "year": part["year"],
            "packages": {name: f"r{entry['revision']}" for name, entry in sorted(local.items())
                         if "revision" in entry and not name.startswith("00texlive")}}


#: a part's ``kind`` -> its installer: ``(part, folder, work, platform, programs' path, log) -> what it installed``
INSTALLERS: dict[str, Callable[[dict, Path, Path, str, str, Log], dict]] = {"conda": _conda, "texlive": _texlive}


@contextmanager
def _locked(file: Path, log: Log):
    import fcntl

    file.parent.mkdir(parents=True, exist_ok=True)
    with open(file, "w") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            log(f"another process is installing it; waiting ({file})")
            fcntl.flock(handle, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


def _size(root: Path) -> int:
    return sum(f.lstat().st_size for f in root.rglob("*") if f.is_file() and not f.is_symlink())


def install(toolchain: str, log: Log = lambda line: None) -> dict:
    """Installs the toolchain here unless it is installed and complete, and returns its manifest (``installed``:
    whether this call installed it): the entry's id and hash, the platform, the folder, the ``bin`` folders, each
    part's resolved versions, the size and the seconds it took. Raises ``ToolchainError`` where it cannot be
    installed (no pin for this platform, too little space, a download that fails on every mirror or has another
    checksum, an installer that fails, an installation that does not pass ``check``); nothing half installed is
    left looking complete."""
    resolved = _resolved(toolchain)
    content, target = resolved.content, folder(toolchain)
    if platform() not in content["platforms"]:
        raise ToolchainError(f"the toolchain {toolchain} is pinned for {', '.join(content['platforms'])}, not for "
                             f"this machine ({platform()})")
    with _locked(target.parent / f"{target.name}.lock", log):
        if path(toolchain) is not None and not _problems(content, target):
            return {**(manifest(toolchain) or {}), "installed": False}
        from linecaster.catalog.registry import catalog

        doc = catalog().toolchains[toolchain][1]
        need = (doc.download_mb + doc.installed_mb) * 1.2
        free = shutil.disk_usage(target.parent).free / 1e6
        log(f"{toolchain}: about {doc.download_mb} MB to download, {doc.installed_mb} MB installed, in {target}")
        if free < need:
            raise ToolchainError(f"the toolchain {toolchain} needs about {need:,.0f} MB in {target.parent} while it "
                                 f"is installed ({doc.installed_mb:,} MB afterwards); {free:,.0f} MB are free")
        work = target.with_name(f"{target.name}.work")
        for stale in (target, work):
            shutil.rmtree(stale, ignore_errors=True)
        started = time.monotonic()
        try:
            target.mkdir(parents=True)
            parts, programs = {}, SYSTEM_PATH
            for name, part in content["parts"].items():
                (work / name).mkdir(parents=True)
                parts[name] = INSTALLERS[part["kind"]](part, target / name, work / name, platform(), programs, log)
                programs = os.pathsep.join([*(str(b) for b in _bin(content, target) if b.is_dir()), SYSTEM_PATH])
            problems = _problems(content, target)
            if problems:
                raise ToolchainError(f"the toolchain {toolchain} was installed but is not complete: "
                                     + "; ".join(problems))
            record = {"id": toolchain, "sha256": resolved.sha256, "platform": platform(), "folder": str(target),
                      "bin": [str(b) for b in _bin(content, target)], "parts": parts,
                      "megabytes": round(_size(target) / 1e6), "seconds": round(time.monotonic() - started, 1),
                      "date": time.strftime("%Y-%m-%d")}
            temporary = target / f"{MANIFEST}.part"
            temporary.write_text(json.dumps(record, indent=1, ensure_ascii=False), encoding="utf-8")
            os.replace(temporary, target / MANIFEST)
        except BaseException:
            shutil.rmtree(target, ignore_errors=True)
            raise
        finally:
            shutil.rmtree(work, ignore_errors=True)
        log(f"{toolchain}: installed, {record['megabytes']:,} MB in {record['seconds']:.0f} s")
        return {**record, "installed": True}


__all__ = ["INSTALLERS", "MANIFEST", "ToolchainError", "bin_folders", "cache_dir", "check", "environment", "fetch",
           "folder", "install", "manifest", "path", "platform", "require", "texlive_closure", "texlive_packages"]
