"""``tools/codemod_0_14.py``: commands and imports written for 0.13 in their 0.14 form."""
import importlib.util
from pathlib import Path

TOOL = Path(__file__).resolve().parents[1] / "tools" / "codemod_0_14.py"


def _tool():
    spec = importlib.util.spec_from_file_location("codemod_0_14", TOOL)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_commands_become_verbs_and_nouns():
    rewrite = _tool().rewrite
    for old, new in [
        ("uv run pipelines/transcribe_modular.py scans/ out/ --backend served --layout x",
         "linecaster transcribe scans/ out/ --layout x"),
        ("uv run --locked pipelines/transcribe_vlm.py IN OUT --backend=in-process", "linecaster transcribe IN OUT"),
        ("uv run pipelines/harvest.py urls.txt out/ --tasks 8", "linecaster harvest urls.txt out/ --tasks 8"),
        ("uv run pipelines/import_transcriptions.py IN OUT", "linecaster import IN OUT"),
        ("uv run recipes/some-recipe.py scans/ out/", "linecaster transcribe --recipe some-recipe scans/ out/"),
        ("uv run https://example.org/raw/v0.13.2/recipes/some-recipe.py IN OUT",
         "linecaster transcribe --recipe some-recipe IN OUT"),
        ("linecaster presets --kind recognition", "linecaster presets list --kind recognition"),
        ("linecaster presets list", "linecaster presets list"),
        ("linecaster sample write OUT", "linecaster sample write OUT"),
        ("linecaster export omnidocbench OUT", "linecaster ground-truth export omnidocbench OUT"),
        ("linecaster page scan.jpg out/", "linecaster transcribe --page scan.jpg out/"),
        ("pipeline: transcribe_page.v1", "pipeline: transcribe.v1"),
    ]:
        assert rewrite(old, python=False) == new


def test_templates_keep_the_name_the_code_uses():
    rewrite = _tool().rewrite
    assert (rewrite("from linecaster.templates import transcribe_vlm\n", python=True)
            == "from linecaster.templates import transcribe as transcribe_vlm\n")
    assert (rewrite("import linecaster.templates.transcribe_modular as t\n", python=True)
            == "import linecaster.templates.transcribe as t\n")


def test_what_needs_a_decision_is_reported_not_rewritten(tmp_path, capsys):
    tool = _tool()
    script = tmp_path / "run.sh"
    text = ("uv run launch.py some-recipe IN OUT\n"
            "uv run pipelines/score.py RUN --ground-truth TRUTH\n"
            "ENDPOINT=http://127.0.0.1:8100/v1\n")
    script.write_text(text)
    assert tool.main([str(tmp_path)]) == 0
    assert script.read_text() == text
    errors = capsys.readouterr().err.splitlines()
    assert [e.split(": ")[0] for e in errors] == [f"{script}:1", f"{script}:2", f"{script}:3"]
    assert "--recipe ID" in errors[0] and "linecaster score RUN TRUTH" in errors[1]
