# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = [
#     # the server
#     "linecaster",
#     # the clients of vendors' page pipelines behind their own HTTP APIs (Falcon-OCR, OXR)
#     "linecaster-services",
# ]
#
# [tool.uv.sources]
# linecaster = { path = "..", editable = true }
# linecaster-services = { path = "../engines/services", editable = true }
# ///
"""The environment of the engine package ``linecaster-services``: the ``linecaster`` command with its engines
installed. A task starts ``linecaster serve`` in it for the presets that need them (``uv run --script
environments/linecaster-services.py serve --socket-fd N --preset NAME=ID ...``)."""
from linecaster.cli import main

if __name__ == "__main__":
    main()
