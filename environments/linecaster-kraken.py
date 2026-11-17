# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = [
#     # the server, with nvImageCodec to decode page images on NVIDIA GPUs where the machine has one
#     "linecaster[nvimgcodec]",
#     # kraken's line recognizer (it brings the kraken fork and torch 2.14)
#     "linecaster-kraken",
# ]
#
# [tool.uv.sources]
# linecaster = { path = "..", editable = true }
# linecaster-kraken = { path = "../engines/kraken", editable = true }
# ///
"""The environment of the engine package ``linecaster-kraken``: the ``linecaster`` command with its engines
installed. A task starts ``linecaster serve`` in it for the presets that need them (``uv run --script
environments/linecaster-kraken.py serve --socket-fd N --preset NAME=ID ...``)."""
from linecaster.cli import main

if __name__ == "__main__":
    main()
