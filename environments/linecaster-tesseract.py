# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = [
#     # the server, with nvImageCodec to decode page images on NVIDIA GPUs where the machine has one
#     "linecaster[nvimgcodec]",
#     # Tesseract's line recognizer
#     "linecaster-tesseract",
# ]
#
# [tool.uv.sources]
# linecaster = { path = "..", editable = true }
# linecaster-tesseract = { path = "../engines/tesseract", editable = true }
# ///
"""The environment of the engine package ``linecaster-tesseract``: the ``linecaster`` command with its engines
installed. A task starts ``linecaster serve`` in it for the presets that need them (``uv run --script
environments/linecaster-tesseract.py serve --socket-fd N --preset NAME=ID ...``)."""
from linecaster.cli import main

if __name__ == "__main__":
    main()
