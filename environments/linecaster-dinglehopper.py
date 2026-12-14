# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = [
#     # the command that runs a scorer package's scorers on a scoring's prepared comparisons
#     "linecaster",
#     # dinglehopper's character and word error rates
#     "linecaster-dinglehopper",
# ]
#
# [tool.uv.sources]
# linecaster = { path = "..", editable = true }
# linecaster-dinglehopper = { path = "../scorers/dinglehopper", editable = true }
# ///
"""The environment of the scorer package ``linecaster-dinglehopper``: the ``linecaster`` command with its scorers
installed. A scoring starts ``linecaster scorers run`` in it for the scorers that are the package's (``uv run
--script environments/linecaster-dinglehopper.py scorers run --scorer ID ... --prepared DIR --out FILE``)."""
from linecaster.cli import main

if __name__ == "__main__":
    main()
