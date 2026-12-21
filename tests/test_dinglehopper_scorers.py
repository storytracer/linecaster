# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = [
#     "linecaster",
#     # the scorer package whose catalog entries the test loads, with dinglehopper at its pins
#     "linecaster-dinglehopper",
#     "pytest>=8",
# ]
#
# [tool.uv.sources]
# linecaster = { path = "..", editable = true }
# linecaster-dinglehopper = { path = "../scorers/dinglehopper", editable = true }
# ///
"""The scorer package ``linecaster-dinglehopper`` in the catalog: every scorer entry that names the package names
one of its scorers, which fills the entry's slot and is built from the entry's settings. Skipped in the core
environment; with the package: ``uv run tests/test_dinglehopper_scorers.py``, which runs the package's own tests
(``scorers/dinglehopper/tests``) too, or the tests it is given."""
from pathlib import Path

import pytest

pytest.importorskip("linecaster_dinglehopper")

from linecaster.catalog.registry import catalog  # noqa: E402
from linecaster.evaluation.outside import environment_of, installed  # noqa: E402

PACKAGE = "linecaster-dinglehopper"
SCORERS = {"ocrd-cer-dinglehopper": "dinglehopper.cer", "ocrd-wer-dinglehopper": "dinglehopper.wer"}


def entries() -> dict[str, dict]:
    found = {sid: catalog().scorer(sid).content for sid in catalog().scorers}
    return {sid: c for sid, c in found.items() if c["implementation"].get("package") == PACKAGE}


def test_the_entries_name_the_packages_scorers():
    assert {sid: c["implementation"]["scorer"] for sid, c in entries().items()} == SCORERS
    assert set(SCORERS.values()) == {name for name, ep in installed().items()
                                     if ep.value.startswith("linecaster_dinglehopper:")}


def test_the_entries_name_the_release_the_package_pins():
    from importlib.metadata import requires, version

    for sid, content in entries().items():
        assert content["implementation"]["reference"] == f"dinglehopper=={version('dinglehopper')}", sid
        assert content["implementation"]["reference"] in [r.replace(" ", "") for r in requires(PACKAGE)], sid


@pytest.mark.parametrize("sid", sorted(SCORERS))
def test_a_scorer_is_built_from_its_entry(sid):
    content = entries()[sid]
    scorer = installed()[content["implementation"]["scorer"]].load()(**content["settings"])
    assert scorer.slot == content["slot"] == "text"


def test_the_package_has_its_environment():
    from linecaster.execution.environments import script_of

    assert environment_of(PACKAGE) == "dinglehopper"
    assert script_of("dinglehopper") == Path(__file__).resolve().parents[1] / "environments/linecaster-dinglehopper.py"


if __name__ == "__main__":     # with arguments: those tests instead
    import sys

    own = [__file__, str(Path(__file__).resolve().parents[1] / "scorers/dinglehopper/tests")]
    raise SystemExit(pytest.main([*(sys.argv[1:] or own), "-q", "-p", "no:cacheprovider"]))
