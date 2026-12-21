# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = [
#     # the server, with nvImageCodec to decode page images on NVIDIA GPUs where the machine has one
#     "linecaster[nvimgcodec]",
#     # OXR's page pipeline, its makers' code, which attaches to a vLLM server
#     "linecaster-oxr",
#     # the pipeline's layout model (D-FINE) runs on torch: 2.11.0, the release its makers name for it and run it on
#     # in their image, with the torchvision built for it (tests/test_scripts.py TORCH, NOTES.md)
#     "torch==2.11.0",
#     "torchvision==0.26.0",
#     # the server decodes the page (WebP, PNG and others by Pillow): linecaster's shared Pillow pin, the one the
#     # preset's pages were read with when it was checked against the makers' image (NOTES.md)
#     "pillow==12.3.0",
# ]
#
# [tool.uv.sources]
# linecaster = { path = "..", editable = true }
# linecaster-oxr = { path = "../engines/oxr", editable = true }
# ///
"""The environment of the engine package ``linecaster-oxr``: the ``linecaster`` command with its engines
installed. A task starts ``linecaster serve`` in it for the presets that need them (``uv run --script
environments/linecaster-oxr.py serve --socket-fd N --preset NAME=ID ...``)."""
from linecaster.cli import main

if __name__ == "__main__":
    main()
