"""Engines and pipelines described from their source, for the docs. Engines are read with ``ast``: nothing of
them is imported, so they need not be installed (their pins conflict; there is no environment with all of them).

Engines: the entry points in ``engines/*/pyproject.toml`` plus linecaster's own (``chat.v1`` and the rule-based
engines of ``linecaster.engines``), each class's docstring, ``step``, ``capabilities``, ``scripts`` and ``Options``
fields. Pipelines: the pipeline templates of ``linecaster.templates`` (imported; they import no engine), their
``PIPELINE`` id, docstring, ``SLOTS`` and the options ``options()`` adds.
"""
from __future__ import annotations

import ast
import inspect
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

def _checkout() -> Path | None:
    root = Path(__file__).resolve().parents[3]
    return root if (root / "pyproject.toml").is_file() and (root / "engines").is_dir() else None


#: the repository checkout this package lives in (``None`` when installed from a wheel, an archive or git)
REPO = _checkout()

#: the engine packages' engines as package data (``packaged_engines``), for an installation without the checkout
ENGINES = Path(__file__).resolve().parent / "engines.json"


@dataclass
class Option:
    name: str
    type: str
    default: str
    description: str


@dataclass
class Engine:
    id: str
    target: str                 # module:Class
    package: str
    source: Path
    doc: str
    step: str | None
    capabilities: dict = field(default_factory=dict)
    options: list[Option] = field(default_factory=list)
    scripts: list[str] = field(default_factory=list)            # rule-based engines: ISO 15924 codes, * for all
    adapters: dict[str, Path] = field(default_factory=dict)     # chat.v1: adapter name -> source


@dataclass
class Pipeline:
    id: str
    source: Path | None             # the script of the pipelines' environment, None without the checkout
    doc: str
    slots: dict[str, str]
    options: list[Option] = field(default_factory=list)
    template: Path | None = None       # the source file of its pipeline template (linecaster.templates.<name>)
    command: str = ""                  # the command that runs it (linecaster <verb>)


def _doc(node) -> str:
    return inspect.cleandoc(ast.get_docstring(node, clean=False) or "")


def _literal(node):
    try:
        return ast.literal_eval(node)
    except ValueError:
        return None


def _classes(root: Path) -> dict[str, tuple[Path, ast.ClassDef]]:
    out = {}
    for f in sorted(root.rglob("*.py")):
        for node in ast.parse(f.read_text(encoding="utf-8")).body:
            if isinstance(node, ast.ClassDef):
                out.setdefault(node.name, (f, node))
    return out


def _class_value(cls: ast.ClassDef, name: str):
    for node in cls.body:
        target = node.target if isinstance(node, ast.AnnAssign) else (node.targets[0] if isinstance(node, ast.Assign)
                                                                       else None)
        if isinstance(target, ast.Name) and target.id == name and node.value is not None:
            return _literal(node.value)
    return None


def _options(cls: ast.ClassDef, classes: dict | None = None) -> list[Option]:
    """The fields of the nested ``Options`` model: ``name: type = Field(default, description=...)``; with ``classes``
    (name -> (file, class)), also those it inherits: an ``Options(Base.Options)``, or a class without an ``Options`` of
    its own whose base is a known class, has its base's fields first."""
    classes = classes or {}
    opts = next((n for n in cls.body if isinstance(n, ast.ClassDef) and n.name == "Options"), None)
    inherited: list[Option] = []
    if opts is None:
        base = next((b.id for b in cls.bases if isinstance(b, ast.Name) and b.id in classes), None)
        return _options(classes[base][1], classes) if base else []
    for b in opts.bases:
        if isinstance(b, ast.Attribute) and b.attr == "Options" and isinstance(b.value, ast.Name) \
                and b.value.id in classes:
            inherited = _options(classes[b.value.id][1], classes)
    out = list(inherited)
    for node in opts.body if opts else []:
        if not (isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name)):
            continue
        value, default, desc = node.value, "", ""
        if isinstance(value, ast.Call) and getattr(value.func, "id", "") == "Field":
            if value.args:
                default = ast.unparse(value.args[0])
            for kw in value.keywords:
                if kw.arg == "description":
                    desc = " ".join(str(_literal(kw.value) or "").split())
                elif kw.arg == "default_factory":
                    default = f"{ast.unparse(kw.value)}()"
        elif value is not None:
            default = ast.unparse(value)
        out.append(Option(node.target.id, ast.unparse(node.annotation), default, desc))
    return out


def engines(repo: Path | None = REPO) -> dict[str, Engine]:
    """The engines the checkout ``repo`` holds, by id, read from their source; none without a checkout."""
    found = {}
    if repo is None:
        return found
    core = repo / "src" / "linecaster" / "engines" / "chat"
    if core.exists():
        classes = _classes(core)
        f, cls = classes["ChatAdapter"]
        e = Engine("chat.v1", "linecaster.engines.chat:ChatAdapter", "linecaster", f, _doc(cls), "recognition",
                   options=_options(cls))
        for name, (src, c) in sorted(classes.items()):
            adapter = _class_value(c, "adapter")
            if isinstance(adapter, str):
                e.adapters[adapter] = src
        found[e.id] = e
    builtin = repo / "src" / "linecaster" / "engines"
    core_classes = _classes(builtin) if builtin.exists() else {}
    for name, (f, cls) in sorted(core_classes.items()):
        eid = _class_value(cls, "engine_id")
        if isinstance(eid, str):
            found[eid] = Engine(eid, f"linecaster.engines:{name}", "linecaster", f, _doc(cls),
                                _class_value(cls, "step"), _class_value(cls, "capabilities") or {},
                                _options(cls, core_classes), scripts=list(_class_value(cls, "scripts") or []))
    for pyproject in sorted(repo.glob("engines/*/pyproject.toml")):
        meta = tomllib.loads(pyproject.read_text(encoding="utf-8"))
        classes = _classes(pyproject.parent / "src")
        for eid, target in meta["project"].get("entry-points", {}).get("linecaster.engines", {}).items():
            f, cls = classes[target.partition(":")[2]]
            found[eid] = Engine(eid, target, meta["project"]["name"], f, _doc(cls), _class_value(cls, "step"),
                                _class_value(cls, "capabilities") or {}, _options(cls, {**core_classes, **classes}))
    return found


def packaged_engines(repo: Path | None = REPO) -> dict[str, dict]:
    """What an installation without the checkout has to know about the engine packages' engines, none of which is
    installed where a pipeline is built: per engine id its class (``target``, ``module:Class``, whose module names
    the package's environment), its ``package`` and its ``capabilities``. From the checkout ``repo``; linecaster's
    own engines are not listed (they are importable)."""
    return {eid: {"target": e.target, "package": e.package, "capabilities": e.capabilities}
            for eid, e in sorted(engines(repo).items()) if e.package != "linecaster"}


def write_engines(repo: Path | None = REPO, out: Path | None = None) -> Path:
    """Writes ``packaged_engines`` as package data (``linecaster catalog environments``)."""
    import json

    out = Path(out or ENGINES)
    out.write_text(json.dumps(packaged_engines(repo), indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return out


def package_engines() -> dict[str, dict]:
    """The engine packages' engines where this linecaster runs (as ``packaged_engines``): from the checkout, else
    from the package data."""
    if REPO is not None:
        return packaged_engines(REPO)
    import json

    return json.loads(ENGINES.read_text(encoding="utf-8")) if ENGINES.is_file() else {}


def _arguments(fn: ast.FunctionDef) -> list[Option]:
    """The options ``fn(ap)`` adds: every ``*.add_argument("--flag", ..., help=...)``."""
    out = []
    for node in ast.walk(fn):
        if not (isinstance(node, ast.Call) and getattr(node.func, "attr", "") == "add_argument" and node.args):
            continue
        flag = _literal(node.args[0])
        if not (isinstance(flag, str) and flag.startswith("--")):
            continue
        kw = {k.arg: k.value for k in node.keywords}
        typ = ""
        if "choices" in kw:
            typ = " \\| ".join(str(c) for c in (_literal(kw["choices"]) or []))
        elif "type" in kw:
            typ = ast.unparse(kw["type"])
        elif "action" in kw and _literal(kw["action"]) in ("store_true", "store_false"):
            typ = "flag"
        default = ast.unparse(kw["default"]) if "default" in kw else ""
        help_ = " ".join(str(_literal(kw["help"]) or "").split()) if "help" in kw else ""
        out.append(Option(flag, typ, default, help_))
    return out


def command_of(template) -> str:
    """The command that runs the pipeline template ``template`` (a module of ``linecaster.templates``):
    ``linecaster <verb>``."""
    from linecaster.cli import VERBS

    pid = getattr(template, "PIPELINE", None)
    verb = next((v for v, p in VERBS.items() if p == pid), template.__name__.rpartition(".")[2])
    return f"linecaster {verb}"


def script_of(template=None, repo: Path | None = REPO) -> Path | None:
    """The script of the environment pipelines run in (``environments/linecaster-pipeline.py``) in the checkout
    ``repo``: what a run records and what a Job's packages are read from; ``None`` without a checkout. Every
    pipeline template runs there, so ``template`` does not matter."""
    if repo is None:
        return None
    script = Path(repo) / "environments" / "linecaster-pipeline.py"
    return script if script.is_file() else None


def pipelines(repo: Path | None = REPO) -> dict[str, Pipeline]:
    """The pipeline templates of ``linecaster.templates`` by pipeline id (imported: they import no engine), each with
    its pipeline script in the checkout ``repo`` (``source``; ``None`` without one), its docstring, slots and the
    options ``options()`` adds (read from its source with ``ast``)."""
    from linecaster.templates import templates

    found = {}
    for pid, template in templates().items():
        fn = ast.parse(inspect.getsource(template.options)).body[0]
        found[pid] = Pipeline(pid, script_of(template, repo), inspect.cleandoc(template.__doc__ or ""),
                              dict(getattr(template, "SLOTS", None) or {}), _arguments(fn),
                              Path(inspect.getsourcefile(template)), command_of(template))
    return found


def recipe_packages(recipe_id: str, c=None, repo: Path | None = REPO) -> set[str]:
    """The engine packages the presets of the recipe ``recipe_id`` need: recipe -> presets ->
    engines -> the packages that provide them (``engines``); linecaster's own engines need none. For a scoring
    recipe: the scorer packages that host its reference scorers (linecaster's own scorers need none)."""
    from linecaster.catalog.registry import catalog

    c = catalog() if c is None else c
    content = c.resolve_recipe(recipe_id).content
    if "measures" in content:
        return {imp["package"] for imp in (c.scorer(s["id"]).content["implementation"]
                                           for s in content["measures"].values()) if "package" in imp}
    found = engines(repo)
    packages = set()
    for ref in content["presets"].values():
        engine = found.get(c.preset(ref["ref"].split("@")[0]).engine)
        if engine is not None and engine.package != "linecaster":
            packages.add(engine.package)
    return packages


def install_hint(engine: str, repo: Path | None = REPO) -> str:
    """What runs an engine that is not installed here, for an error message: the engine package that provides it
    (``engines/*/pyproject.toml``) and its environment; ``""`` when the repository does not say (an installed
    linecaster without its checkout, or an unknown engine)."""
    if repo is None or not (repo / "engines").is_dir():
        return ""
    found = engines(repo).get(engine)
    if found is None or found.package == "linecaster":
        return ""
    folder = found.source.relative_to(repo / "engines").parts[0]
    return (f"`{engine}` is in the engine package `{found.package}` (engines/{folder}, not on PyPI): a pipeline "
            f"runs it behind a server in the package's own environment (`linecaster transcribe ...` starts one; "
            f"environments/linecaster-{folder}.py), and code that loads it itself needs the package installed")
