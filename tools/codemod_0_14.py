"""Moves commands and imports written for linecaster 0.13 to their form in 0.14.

    python tools/codemod_0_14.py PATH [PATH ...]        # rewrites the files below (.py, .md, .yaml, .yml, .toml, .sh)
    python tools/codemod_0_14.py --dry-run PATH         # lists the files it would change

What it rewrites: the pipeline scripts and recipe scripts as the verbs of the command line (``uv run
pipelines/harvest.py`` -> ``linecaster harvest``, ``uv run recipes/ID.py`` -> ``linecaster transcribe --recipe
ID``), the renamed commands (``linecaster presets list``, ``sample write``, ``ground-truth export``, ``transcribe
--page``), ``--backend``, which is gone, the three transcribe templates and their pipeline ids.

What it only reports, as ``FILE:LINE: what to do``, because the new form needs a decision: ``launch.py``,
``pipelines/score.py``, the port constants and ``point_to_gpu``, and endpoints on the earlier fixed ports.

Code written for 0.12 goes through ``tools/codemod_0_13.py`` first.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import codemod_0_12 as base  # noqa: E402

SUFFIXES = base.SUFFIXES | {".sh"}

#: modules, old dotted path -> new one
MODULES: list[tuple[str, str]] = [
    ("linecaster.templates.transcribe_modular", "linecaster.templates.transcribe"),
    ("linecaster.templates.transcribe_vlm", "linecaster.templates.transcribe"),
    ("linecaster.templates.transcribe_page", "linecaster.templates.transcribe"),
]

#: a pipeline script's file name -> the verb that runs its template
VERBS = {"transcribe_modular": "transcribe", "transcribe_vlm": "transcribe", "transcribe_page": "transcribe",
         "transcribe": "transcribe", "harvest": "harvest", "convert": "convert", "bind": "bind",
         "import_transcriptions": "import"}

#: ``uv run [options] [anything/]``: a script run from a checkout or from its URL
_UV_RUN = r"uv run(?: --?[\w-]+(?:[= ](?!\S*\.py)\S+)?)*? (?:[^\s`'\"]*/)?"
_SCRIPT = re.compile(_UV_RUN + r"pipelines/(" + "|".join(sorted(VERBS, key=len, reverse=True)) + r")\.py\b")
_RECIPE = re.compile(_UV_RUN + r"recipes/([\w.-]+)\.py\b")
_BACKEND = re.compile(r"[ \t]*--backend[= ](?:in-process|served)\b")
_IDS = re.compile(r"\btranscribe_(?:modular|vlm|page)\.v1\b")
#: renamed commands: (pattern, replacement); a command that has its action already is left as it is
COMMANDS = [(re.compile(r"\blinecaster presets\b(?! list\b)"), "linecaster presets list"),
            (re.compile(r"\blinecaster sample\b(?! write\b)"), "linecaster sample write"),
            (re.compile(r"\blinecaster export\b"), "linecaster ground-truth export"),
            (re.compile(r"\blinecaster page\b"), "linecaster transcribe --page")]

#: what a person decides: (pattern, what to do)
REVIEW = [
    (re.compile(r"\blaunch\.py\b"),
     "launch.py is gone: a recipe is `linecaster transcribe IN OUT --recipe ID`, a page preset `--recognition ID`"),
    (re.compile(r"pipelines/score\.py\b"),
     "pipelines/score.py is `linecaster score RUN TRUTH --benchmark B` (with --on, --tasks or --workers)"),
    (re.compile(r"\b(?:ENGINE_PORT|VLM_PORT|CHAT_PORT|point_to_gpu)\b"),
     "fixed ports are gone: build the backend without an endpoint (the task's own server)"),
    (re.compile(r"(?:127\.0\.0\.1|localhost):(?:8000|8100)/v1"),
     "no server listens on a fixed port: drop the endpoint (the task's own server), or keep it for a server that "
     "runs already"),
    (re.compile(r"\b(?:recipe_scripts|script_dependencies|page_command)\b|execution\.run\.recipe\b"),
     "gone with the recipe scripts: a recipe is `--recipe ID`"),
    (re.compile(r"\s serve\s+--preset\b|\.py serve\b"),
     "a pipeline script's `serve` is `linecaster server start --preset NAME=ID ...`"),
]


def rewrite(text: str, python: bool) -> str:
    base.MODULES = MODULES
    if python:
        text = base._module_imports(text)
    text = base._modules(text)
    text = _SCRIPT.sub(lambda m: f"linecaster {VERBS[m.group(1)]}", text)
    text = _RECIPE.sub(lambda m: f"linecaster transcribe --recipe {m.group(1)}", text)
    text = _BACKEND.sub("", text)
    text = _IDS.sub("transcribe.v1", text)
    for pattern, new in COMMANDS:
        text = pattern.sub(new, text)
    return text


def review(text: str) -> list[tuple[int, str]]:
    """The lines a person decides: (line number, what to do)."""
    return [(n, what) for n, line in enumerate(text.split("\n"), 1) for pattern, what in REVIEW
            if pattern.search(line)]


def main(argv: list[str]) -> int:
    dry = "--dry-run" in argv
    paths = [a for a in argv if not a.startswith("--")]
    if not paths:
        print(__doc__)
        return 2
    base.SUFFIXES = SUFFIXES
    for p in base.files(paths):
        if p.name.startswith("codemod_0_"):
            continue
        try:
            old = p.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        new = rewrite(old, p.suffix == ".py")
        if new != old:
            print(p)
            if not dry:
                p.write_text(new, encoding="utf-8")
        for n, what in review(new):
            print(f"{p}:{n}: {what}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
