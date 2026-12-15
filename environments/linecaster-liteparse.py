# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = [
#     # the server, with nvImageCodec to decode page images on NVIDIA GPUs where the machine has one
#     "linecaster[nvimgcodec]",
#     # LiteParse with OCRia-nano, a page engine on the CPU
#     "linecaster-liteparse",
# ]
#
# [tool.uv.sources]
# linecaster = { path = "..", editable = true }
# linecaster-liteparse = { path = "../engines/liteparse", editable = true }
# ///
"""The environment of the engine package ``linecaster-liteparse``: the ``linecaster`` command with its engines
installed. A task starts ``linecaster serve`` in it for the presets that need them (``uv run --script
environments/linecaster-liteparse.py serve --socket-fd N --preset NAME=ID ...``)."""
from linecaster.cli import main

if __name__ == "__main__":
    main()
