# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = [
#     # the command that runs a scorer package's scorers on a scoring's prepared comparisons
#     "linecaster",
#     # word recall and over-extraction by a scoring code the package runs from a checkout at a pinned commit
#     "linecaster-wordrecall",
# ]
#
# [tool.uv.sources]
# linecaster = { path = "..", editable = true }
# linecaster-wordrecall = { path = "../scorers/wordrecall", editable = true }
# ///
"""The environment of the scorer package ``linecaster-wordrecall``: the ``linecaster`` command with its scorers
installed. A scoring starts ``linecaster scorers run`` in it for the scorers that are the package's (``uv run
--script environments/linecaster-wordrecall.py scorers run --scorer ID ... --prepared DIR --out FILE``)."""
from linecaster.cli import main

if __name__ == "__main__":
    main()
