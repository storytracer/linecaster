# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = [
#     # the server, with nvImageCodec to decode page images on NVIDIA GPUs where the machine has one
#     "linecaster[nvimgcodec]",
#     # PaddleX's layout, line, recognition, table and formula engines (it brings the OpenCV stub)
#     "linecaster-paddlex",
#     # PP-FormulaNet runs on PaddleX's transformers engine, which needs torch and, for its image processor,
#     # torchvision: the builds linecaster-kraken pins, so formulas read the same here as next to kraken
#     # (tests/test_scripts.py TORCH, NOTES.md)
#     "torch==2.14.0",
#     "torchvision==0.29.0",
# ]
#
# [tool.uv.sources]
# linecaster = { path = "..", editable = true }
# linecaster-paddlex = { path = "../engines/paddlex", editable = true }
# ///
"""The environment of the engine package ``linecaster-paddlex``: the ``linecaster`` command with its engines
installed. A task starts ``linecaster serve`` in it for the presets that need them (``uv run --script
environments/linecaster-paddlex.py serve --socket-fd N --preset NAME=ID ...``)."""
from linecaster.cli import main

if __name__ == "__main__":
    main()
