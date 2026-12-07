# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = [
#     # the server, with nvImageCodec to decode page images on NVIDIA GPUs where the machine has one
#     "linecaster[nvimgcodec]",
#     # Falcon OCR, a page engine on TII's falcon-perception inference engine
#     "linecaster-falcon",
#     # falcon-perception compiles its model with torch.compile and FlexAttention and is developed on torch 2.11
#     # (its lock): 2.13 fails to compile it, so this environment keeps 2.11.0, with the torchvision built for it
#     # (tests/test_scripts.py TORCH, NOTES.md)
#     "torch==2.11.0",
#     "torchvision==0.26.0",
# ]
#
# [tool.uv.sources]
# linecaster = { path = "..", editable = true }
# linecaster-falcon = { path = "../engines/falcon", editable = true }
# ///
"""The environment of the engine package ``linecaster-falcon``: the ``linecaster`` command with its engines
installed. A task starts ``linecaster serve`` in it for the presets that need them (``uv run --script
environments/linecaster-falcon.py serve --socket-fd N --preset NAME=ID ...``)."""
from linecaster.cli import main

if __name__ == "__main__":
    main()
