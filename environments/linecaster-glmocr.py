# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = [
#     # the server, with nvImageCodec to decode page images on NVIDIA GPUs where the machine has one
#     "linecaster[nvimgcodec]",
#     # GLM-OCR's document-parsing pipeline, the makers' SDK, which attaches to a vLLM server
#     "linecaster-glmocr",
#     # the SDK's layout model runs on torch (>=2.10): the CUDA 13 build the other environments hold, on which the
#     # pipeline was checked against the SDK run by hand (tests/test_scripts.py TORCH, NOTES.md)
#     "torch==2.14.0",
#     "torchvision==0.29.0",
# ]
#
# [tool.uv.sources]
# linecaster = { path = "..", editable = true }
# linecaster-glmocr = { path = "../engines/glmocr", editable = true }
# ///
"""The environment of the engine package ``linecaster-glmocr``: the ``linecaster`` command with its engines
installed. A task starts ``linecaster serve`` in it for the presets that need them (``uv run --script
environments/linecaster-glmocr.py serve --socket-fd N --preset NAME=ID ...``)."""
from linecaster.cli import main

if __name__ == "__main__":
    main()
