"""The self-contained uv scripts (PEP 723: launch.py and those under pipelines/, tools/ and tests/) agree with each other:
the same kraken source everywhere, a lock next to every script, and wheels for both Linux
machines (aarch64 and x86_64) for every package with compiled wheels. uv's ``required-environments`` does not
work in script metadata, so this test stands in for it."""
import tomllib
from pathlib import Path

import pytest

from linecaster.execution.jobs import REPO as REPO_URL
from linecaster.execution.jobs import _name, dependencies, script_metadata

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = sorted(p for p in [*ROOT.glob("*.py"), *(q for d in ("environments", "tools", "tests") for q in (ROOT / d).rglob("*.py"))]
                 if p.read_text().startswith("# /// script"))
IDS = [p.relative_to(ROOT).as_posix() for p in SCRIPTS]


def lock_of(script: Path) -> dict:
    return tomllib.loads(script.with_name(script.name + ".lock").read_text())


ENVIRONMENTS = sorted((ROOT / "environments").glob("*.py"))


def test_there_are_scripts():
    assert {"environments/linecaster-pipeline.py", "environments/linecaster-kraken.py",
            "environments/linecaster-paddlex.py"} <= set(IDS)
    for gone in ("pipelines", "recipes", "launch.py"):           # the command line is `linecaster <verb>` now
        assert not (ROOT / gone).exists(), gone


def test_every_verb_runs_a_pipeline_template():
    """``linecaster <verb>`` runs a pipeline template by its id; a pipeline's id is its template's name plus
    ``.v<n>`` (``PIPELINE``), and every template has a verb. The docs have a page for each."""
    import re

    from linecaster import templates
    from linecaster.catalog import code
    from linecaster.cli import VERBS

    found = templates.templates()
    assert set(VERBS.values()) == set(found)
    assert all(re.fullmatch(rf"{t.__name__.rpartition('.')[2]}\.v\d+", pid) for pid, t in found.items())
    commands = {pl.command for pl in code.pipelines(ROOT).values()}
    assert commands == {f"linecaster {v}" for v in VERBS}


def test_an_environment_script_is_the_command_in_that_environment():
    """An environment's script holds no code of its own: it runs the ``linecaster`` command (``linecaster.cli.main``)
    with the environment's packages."""
    import ast

    for script in ENVIRONMENTS:
        tree = ast.parse(script.read_text(encoding="utf-8"))
        imports = [(n.module, [a.name for a in n.names]) for n in tree.body if isinstance(n, ast.ImportFrom)]
        assert imports == [("linecaster.cli", ["main"])], script.name
        assert not [n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.ClassDef, ast.Assign))], script.name


def test_every_recipe_runs_in_the_environments_of_its_presets():
    """A recipe needs no script of its own: its presets' engine packages each have an environment, and so do the
    scorer packages of a scoring recipe (one of linecaster's own scorers alone needs none)."""
    from linecaster.catalog import code
    from linecaster.catalog.registry import catalog
    from linecaster.execution.environments import script_of

    for rid, (_, recipe) in catalog().recipes.items():
        packages = code.recipe_packages(rid)
        assert packages or recipe.measures, rid
        assert all(script_of(p.removeprefix("linecaster-")) is not None for p in packages), rid
    assert code.recipe_packages("ocrd-pubtabnet-omnidocbench") == set()
    assert code.recipe_packages("omnidocbench-suite") == {"linecaster-omnidocbench"}


@pytest.mark.parametrize("script", ENVIRONMENTS, ids=[p.stem for p in ENVIRONMENTS])
def test_an_environments_lock_is_current(script):
    """Checked offline (linecaster's packages are path sources: nothing to fetch)."""
    import subprocess

    done = subprocess.run(["uv", "lock", "--script", str(script), "--check", "--offline"], capture_output=True,
                          text=True)
    assert done.returncode == 0, f"{script.name}: uv lock --script {script.relative_to(ROOT)}\n{done.stderr}"


@pytest.mark.parametrize("script", SCRIPTS, ids=IDS)
def test_every_script_has_a_lock(script):
    assert script.with_name(script.name + ".lock").exists(), f"uv lock --script {script.relative_to(ROOT)}"


def test_kraken_is_the_release_on_pypi():
    """kraken comes from PyPI at the release linecaster-kraken names: no package and no script gives it another
    source, and every lock that holds it holds that release."""
    project = tomllib.loads((ROOT / "engines/kraken/pyproject.toml").read_text())
    named = [d for d in project["project"]["dependencies"] if _name(d) == "kraken"]
    assert len(named) == 1 and named[0].startswith("kraken==")
    release = named[0].split("==", 1)[1]
    assert "kraken" not in project.get("tool", {}).get("uv", {}).get("sources", {})
    for p in SCRIPTS:
        assert "kraken" not in script_metadata(p).get("tool", {}).get("uv", {}).get("sources", {}), p.name
        lock = tomllib.loads(p.with_name(p.name + ".lock").read_text())
        for package in lock.get("package", []):
            if package["name"] == "kraken":
                assert package["version"] == release and "registry" in package["source"], p.name


def test_scripts_list_no_source_their_packages_bring():
    """A script lists only what it needs itself: kraken and the OpenCV stub come with the packages that
    need them (linecaster, linecaster-kraken, linecaster-paddlex declare their sources, which uv lock applies)."""
    for p in SCRIPTS:
        names = {_name(d) for d in script_metadata(p).get("dependencies", [])}
        assert not names & {"kraken", "opencv-contrib-python", "s3fs"}, p.name


def test_s3_comes_with_the_core():
    """``s3://`` needs no extra: the core installs datatrove's ``s3`` extra (s3fs), linecaster has no ``s3fs`` extra,
    and the lock of the pipelines' environment has s3fs."""
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    assert any(d.startswith("datatrove[io,s3]") for d in project["dependencies"])
    assert "s3fs" not in project["optional-dependencies"]
    for p in SCRIPTS:
        assert not any(_name(d) == "linecaster" and "s3fs" in d for d in script_metadata(p).get("dependencies", [])), p
    assert "s3fs" in {q["name"] for q in lock_of(ROOT / "environments/linecaster-pipeline.py")["package"]}


#: the torch each script's lock holds, and why. Only linecaster-kraken pins torch (2.14.0, kraken's upper bound), and
#: only environments with linecaster-kraken are bound by it; the others take what their own dependencies allow. A lock
#: whose torch changes fails here: a change of build is deliberate and recorded in NOTES.md
TORCH = {
    "tests/test_engines_catalog.py": ("2.14.0", "linecaster-kraken's pin"),
    "environments/linecaster-kraken.py": ("2.14.0", "linecaster-kraken's pin"),
    "environments/linecaster-paddlex.py": ("2.14.0", "its own: PP-FormulaNet's transformers engine needs torch; the build "
                                                     "kraken is pinned to, so formulas read the same in both"),
    "environments/linecaster-surya.py": ("2.14.0", "surya-ocr's (>=2.7,<3), not pinned; the version it was locked at"),
    "tests/test_page_engines_catalog.py": ("2.14.0", "surya-ocr's (>=2.7,<3), not pinned; the version it was locked at"),
    "tools/cuda_probe.py": ("2.14.0", "it probes the CUDA build of linecaster-kraken's torch on a Jobs host"),
    "environments/linecaster-glmocr.py": ("2.14.0", "its own: the GLM-OCR SDK's layout model runs on torch; the build "
                                          "the pipeline was checked on"),
    "tests/test_glmocr_engine_catalog.py": ("2.14.0", "the builds of environments/linecaster-glmocr.py"),
    "environments/linecaster-falcon.py": ("2.11.0", "its own: falcon-perception compiles its model on the torch it is "
                                                    "developed on (its lock), and not on 2.13"),
    "tests/test_falcon_engine_catalog.py": ("2.11.0", "the builds of environments/linecaster-falcon.py"),
    "environments/linecaster-oxr.py": ("2.11.0", "its own: OXR's layout model (D-FINE) runs on torch; the release its "
                                                 "makers run it on in their image"),
    "tests/test_oxr_engine_catalog.py": ("2.11.0", "the builds of environments/linecaster-oxr.py"),
}


def test_only_linecaster_kraken_pins_torch():
    """No pyproject but linecaster-kraken's names torch (the core never depends on it, nor does another engine)."""
    for pyproject in sorted([ROOT / "pyproject.toml", *ROOT.glob("engines/*/pyproject.toml"),
                             *ROOT.glob("stubs/*/pyproject.toml")]):
        project = tomllib.loads(pyproject.read_text())["project"]
        reqs = [*project.get("dependencies", []), *(r for rs in project.get("optional-dependencies", {}).values()
                                                     for r in rs)]
        torch = [r for r in reqs if _name(r) == "torch"]
        rel = pyproject.relative_to(ROOT).as_posix()
        assert torch == (["torch==2.14.0"] if rel == "engines/kraken/pyproject.toml" else []), rel


@pytest.mark.parametrize("script", SCRIPTS, ids=IDS)
def test_torch_per_environment(script):
    """A lock has torch only as ``TORCH`` says; one with linecaster-kraken has its 2.14.0, and one without says why
    it has torch at all."""
    rel = script.relative_to(ROOT).as_posix()
    names = {p["name"]: p.get("version") for p in lock_of(script)["package"]}
    assert names.get("torch") == TORCH.get(rel, (None,))[0], f"{rel}: torch {names.get('torch')}; update TORCH"
    if "linecaster-kraken" in names:
        assert TORCH[rel] == ("2.14.0", "linecaster-kraken's pin"), rel
    elif rel in TORCH:
        assert "kraken's pin" not in TORCH[rel][1], rel


#: packages allowed to build from source on one machine, and why that cannot move numerics
SOURCE_BUILDS = {
    # kraken's CoreML format (the blla .mlmodel); no Linux aarch64 wheel; not on the recognition path
    "coremltools": "aarch64",
    # a dependency of ocrd, which dinglehopper depends on; no Linux aarch64 wheel; the scorers never import it
    "cysignals": "aarch64",
}


@pytest.mark.parametrize("script", SCRIPTS, ids=IDS)
def test_wheels_for_both_machines(script):
    """Every package with platform wheels has a Linux wheel for aarch64 and for x86_64 (a source build on
    one machine would make its numerics differ), unless the lock installs it on one platform only."""
    lock = lock_of(script)

    def platform_only(d: dict) -> bool:
        return "platform_machine" in d.get("marker", "") or "sys_platform" in d.get("marker", "")

    only_some = {d["name"] for q in lock["package"] for d in q.get("dependencies", []) if platform_only(d)}
    # what such a package brings in turn is for its platform too (mlx's mlx-metal, on macOS): everything no path
    # without a platform marker reaches from a package that is installed everywhere
    needs = {q["name"]: [d["name"] for d in q.get("dependencies", []) if not platform_only(d)] for q in lock["package"]}
    everywhere, todo = set(), [r["name"] for r in lock["manifest"]["requirements"]]       # from what the script asks for
    while todo:
        n = todo.pop()
        if n not in everywhere:
            everywhere.add(n)
            todo += [m for m in needs.get(n, []) if m not in only_some]
    missing = []
    for p in lock["package"]:
        wheels = [w["url"].rsplit("/", 1)[-1] for w in p.get("wheels", [])]
        if (not wheels or any(w.endswith("-none-any.whl") for w in wheels) or p["name"] in only_some
                or p["name"] not in everywhere):
            continue
        missing += [f"{p['name']} {p.get('version')}: {arch}" for arch in ("aarch64", "x86_64")
                    if not any("linux" in w and arch in w for w in wheels) and SOURCE_BUILDS.get(p["name"]) != arch]
    assert missing == []


def test_environments_feed_the_jobs_helper():
    """A Job installs linecaster and an environment's packages from the archive at the commit, and the sources the
    packages declare themselves from the script's lock: the OpenCV stub. linecaster's own requirement keeps the
    script's extras but ``ray``, which a Job leaves out."""
    repo = "https://github.com/storytracer/linecaster/archive/abc123.tar.gz"
    d = dependencies("abc123", ROOT / "environments/linecaster-pipeline.py")
    assert d.requirements[0] == f"linecaster[nvimgcodec,rapidfuzz,docling] @ {repo}"    # an archive, no git (the vLLM image has none)
    assert not any(" @ ." in r or "path" in r for r in d.requirements)
    assert not any(_name(r) in ("lightning", "torch", "kraken", "linecaster-kraken", "paddlex")   # no engine here
                   for r in d.requirements + d.constraints)
    paddlex = dependencies("abc123", ROOT / "environments/linecaster-paddlex.py").requirements
    assert f"opencv-contrib-python @ {repo}#subdirectory=stubs/opencv-contrib-python" in paddlex
    # without the script's other packages: linecaster alone
    assert dependencies("abc123", ROOT / "environments/linecaster-pipeline.py", engines=False).requirements == [
        f"linecaster[nvimgcodec,rapidfuzz,docling] @ {repo}"]


@pytest.mark.parametrize("script", ENVIRONMENTS, ids=[p.stem for p in ENVIRONMENTS])
def test_jobs_resolve_the_locks_versions(script):
    """A Job of every environment is pinned to its lock: each package the lock takes from an index and the
    requirements reach is a constraint at the lock's version, nothing else is, and the script's overrides come
    along (Surya's pillow, without which its lock does not resolve)."""
    lock = lock_of(script)
    registry = {p["name"]: p["version"] for p in lock["package"] if "registry" in p.get("source", {})}
    d = dependencies("abc123", script)
    pins = dict(c.split("==", 1) for c in d.constraints)
    assert pins and all(registry[n] == v for n, v in pins.items())
    assert not pins.keys() & {_name(r) for r in d.requirements if " @ " in r}   # a requirement with a URL is no pin
    assert d.overrides == script_metadata(script).get("tool", {}).get("uv", {}).get("override-dependencies", [])
    torch = TORCH.get(script.relative_to(ROOT).as_posix(), (None,))[0]    # the lock's torch
    assert torch is None or pins.get("torch") == torch or f"torch=={torch}" in d.requirements
    if script.name == "linecaster-surya.py":
        assert d.overrides == ["pillow==12.3.0"] and pins["pillow"] == "12.3.0"


def test_serve_command_for_a_pipeline():
    from linecaster.serving import serve_command

    cmd = serve_command([{"name": "layout", "spec": "x:Y"}], 8101, script="environments/linecaster-paddlex.py")
    assert cmd[:6] == ["uv", "run", "--quiet", "--script", "environments/linecaster-paddlex.py", "serve"]
    assert cmd[6:10] == ["--port", "8101", "--max-queue", "16"]


def test_every_engine_package_has_its_environment():
    """An engine package that hosts models has ``environments/linecaster-<name>.py``: linecaster and the package,
    nothing of another engine; every engine of the package is found there (``environment_of``). The file is not
    named after the library: Python would import it in the library's place."""
    from linecaster.catalog import code
    from linecaster.execution.environments import environment_of, script_of

    packages = {p.parent.name for p in ROOT.glob("engines/*/pyproject.toml")} - {"mediawiki"}   # an importer: in-process
    scorers = {p.parent.name for p in ROOT.glob("scorers/*/pyproject.toml")}       # each with an environment too
    assert {p.name for p in (ROOT / "environments").glob("*.py")} == {
        f"linecaster-{n}.py" for n in packages | scorers | {"pipeline"}}
    for name in sorted(scorers):
        deps = {_name(d) for d in script_metadata(script_of(name)).get("dependencies", [])}
        assert deps == {"linecaster", f"linecaster-{name}"}, name
    for name in sorted(packages):
        script = script_of(name)
        deps = {_name(d) for d in script_metadata(script).get("dependencies", [])}
        assert {"linecaster", f"linecaster-{name}"} <= deps, name
        assert not {d for d in deps if d.startswith("linecaster-")} - {f"linecaster-{name}"}, name
    hosted = {e.target: e.package for e in code.engines().values() if e.package.removeprefix("linecaster-") in packages}
    assert hosted and all(environment_of(target) == package.removeprefix("linecaster-")
                          for target, package in hosted.items())
    assert environment_of("linecaster.engines:RatiosHierarchyEngine") is None and script_of(None) is None


def test_an_environment_goes_to_a_job_as_a_script_of_its_own(tmp_path, monkeypatch):
    """A Job has no checkout: the engine package's environment is a generated uv script, linecaster and the package
    from the commit's archive, the other packages at the lock's versions; a task writes it to the cache once and
    starts its server from there."""
    from linecaster.execution.environments import script_text, written
    from linecaster.serving import serve_command

    text = script_text("kraken", "abc123")
    repo = "https://github.com/storytracer/linecaster/archive/abc123.tar.gz"
    assert text.startswith("# /// script\n") and text.rstrip().endswith("main()")
    assert f'"linecaster[nvimgcodec] @ {repo}"' in text and f'"linecaster-kraken @ {repo}#subdirectory=engines/kraken"' in text
    assert '"torch==2.14.0"' in text and "path =" not in text
    assert "pillow==12.3.0" in script_text("surya", "abc123").split("override-dependencies")[1]
    assert script_text("no-such-engine", "abc123") is None
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    path = written(text)
    assert path == written(text) and path.read_text() == text and path.parent == tmp_path / "linecaster" / "environments"
    cmd = serve_command([{"name": "recognition", "preset": "kraken-ppocrv6-medium"}], script=text, socket_fd=7)
    assert cmd[:8] == ["env", "-u", "VIRTUAL_ENV", "uv", "run", "--quiet", "--script", str(path)]
    assert cmd[8:] == ["serve", "--socket-fd", "7", "--max-queue", "16", "--preset", "recognition=kraken-ppocrv6-medium"]


def test_the_packaged_pins_are_current(tmp_path):
    """The package data an installation without the repository builds its environments from is what the scripts
    and their locks hold now (``linecaster catalog environments`` writes it)."""
    from linecaster.execution import environments

    fresh = {p.name: p.read_text() for p in environments.write_pins(out=tmp_path)}
    held = {p.name: p.read_text() for p in environments.PINS.glob("*.json")}
    assert fresh == held, "run: linecaster catalog environments"


def test_an_installation_without_the_repository_builds_its_environments(tmp_path, monkeypatch):
    """Without a checkout an environment is a script generated from the package data: the repository's packages
    from its archive at the commit the installation came from, every other package at the lock's version, Ray
    kept for the pipelines."""
    import json
    from importlib import metadata

    from linecaster import cli
    from linecaster.execution import environments

    class Installed:
        def __init__(self, record):
            self.record = record

        def read_text(self, name):
            return json.dumps(self.record) if name == "direct_url.json" and self.record is not None else None

    def installed(record):
        monkeypatch.setattr(metadata, "distribution", lambda name: Installed(record))

    installed({"url": "https://example.org/linecaster", "vcs_info": {"vcs": "git", "commit_id": "a" * 40}})
    assert environments.installed_ref() == "a" * 40                              # installed from git
    installed({"url": f"https://example.org/linecaster/archive/{'b' * 40}.tar.gz", "archive_info": {}})
    assert environments.installed_ref() == "b" * 40                              # inside a generated environment
    from linecaster.execution import provenance

    provenance.commit.cache_clear()
    assert provenance.commit() == {"commit": "b" * 40}                           # which a run record names
    provenance.commit.cache_clear()
    installed(None)
    from linecaster import __version__

    assert environments.installed_ref() == f"v{__version__}"                     # a release: its tag

    installed({"url": "https://example.org/linecaster", "vcs_info": {"vcs": "git", "commit_id": "a" * 40}})
    monkeypatch.setattr(environments, "script_of", lambda name, repo=None: None)   # no checkout
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    text = environments.found("pipeline")
    assert f'"linecaster[ray,nvimgcodec,rapidfuzz,docling] @ {REPO_URL}/archive/{"a" * 40}.tar.gz"' in text
    assert 'requires-python = ">=3.12,<3.13"' in text and "constraint-dependencies" in text
    assert "{commit}" not in text and text.endswith(environments.BODY)
    assert f"archive/{'a' * 40}.tar.gz#subdirectory=engines/kraken" in environments.found("kraken")
    assert environments.found("no-such") is None and environments.found(None) is None
    job = environments.packaged_dependencies("pipeline", "c" * 40, ray=False)[0]     # what its Jobs install
    assert job.requirements[0] == f'linecaster[nvimgcodec,rapidfuzz,docling] @ {REPO_URL}/archive/{"c" * 40}.tar.gz'
    assert job.constraints and environments.packaged_dependencies("no-such") is None
    cmd = cli.environment_command("pipeline", ["transcribe", "IN", "OUT"])
    assert cmd[:4] == ["uv", "run", "--quiet", "--script"] and cmd[5:] == ["transcribe", "IN", "OUT"]
    assert Path(cmd[4]).read_text() == text and str(tmp_path) in cmd[4]
    assert cli.environment_command("no-such", []) is None


def test_the_packaged_engines_are_current(tmp_path):
    """The package data an installation without the repository knows the engine packages' engines by is what
    their sources say now (``linecaster catalog environments`` writes it)."""
    from linecaster.catalog import code

    assert code.write_engines(out=tmp_path / "engines.json").read_text() == code.ENGINES.read_text(), \
        "run: linecaster catalog environments"


def test_an_installation_without_the_repository_knows_the_engine_packages(monkeypatch):
    """Without a checkout no engine package's source is at hand, and none is installed where a pipeline is built:
    the package data names each engine's class, so a preset finds its package's environment and a recipe's
    pipeline is the one the checkout builds (the index's hash)."""
    from linecaster.catalog import code
    from linecaster.catalog.registry import Catalog, engine_spec
    from linecaster.core import model
    from linecaster.execution import environments, wiring

    here = Catalog().recipe_pipeline("kraken-ppocrv6-medium-doclayoutv3")["pipeline_sha256"]
    monkeypatch.setattr(code, "REPO", None)
    model._engine_produces.cache_clear()
    try:
        spec = engine_spec("kraken-ppocrv6-medium", installed=False, served=True)[0]
        assert spec == "linecaster_kraken:KrakenRecognitionEngine" and environments.environment_of(spec) == "kraken"
        assert environments.script_of("kraken") is None and "linecaster-kraken @ " in environments.found("kraken")
        assert Catalog().recipe_pipeline("kraken-ppocrv6-medium-doclayoutv3")["pipeline_sha256"] == here
        assert code.engines(None) == {} and code.install_hint("kraken.recognition.v1", None) == ""
    finally:
        model._engine_produces.cache_clear()
    # the command line passes its own module as the run's script there: no uv script, so no environment
    assert not environments.is_script(wiring.__file__) and not environments.is_script(None)
    assert environments.is_script(ROOT / "environments" / "linecaster-pipeline.py")


def test_the_command_s_help_names_every_verb(capsys):
    """The verbs are dispatched before the parser of the other commands, so its help names them itself."""
    from linecaster import cli

    with pytest.raises(SystemExit):
        cli.main(["--help"])
    out = capsys.readouterr().out
    assert all(verb in out for verb in cli.VERBS) and "server start" in out and "linecaster ray" in out
