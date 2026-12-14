# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = [
#     # the command that runs a scorer package's scorers on a scoring's prepared comparisons
#     "linecaster",
#     # OmniDocBench's end-to-end evaluation, which the package runs in the suite's own environment
#     "linecaster-omnidocbench",
# ]
#
# [tool.uv.sources]
# linecaster = { path = "..", editable = true }
# linecaster-omnidocbench = { path = "../scorers/omnidocbench", editable = true }
# ///
"""The environment of the scorer package ``linecaster-omnidocbench``: the ``linecaster`` command with its scorer
installed. A scoring starts ``linecaster scorers run`` in it for the scorers that are the package's (``uv run
--script environments/linecaster-omnidocbench.py scorers run --scorer ID ... --prepared DIR --out FILE``)."""
from linecaster.cli import main

if __name__ == "__main__":
    main()
