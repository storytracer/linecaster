# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = [
#     # the server, with nvImageCodec to decode page images on NVIDIA GPUs where the machine has one
#     "linecaster[nvimgcodec]",
#     # Surya OCR, a page engine that attaches to a vLLM server
#     "linecaster-surya",
# ]
#
# [tool.uv]
# # surya-ocr 0.23.0 declares pillow<11, and linecaster needs Pillow>=11: the override wins (NOTES.md: Four more page
# # readers). torch is surya-ocr's (>=2.7,<3), not pinned: no kraken here
# override-dependencies = [
#     "pillow==12.3.0",
# ]
#
# [tool.uv.sources]
# linecaster = { path = "..", editable = true }
# linecaster-surya = { path = "../engines/surya", editable = true }
# ///
"""The environment of the engine package ``linecaster-surya``: the ``linecaster`` command with its engines
installed. A task starts ``linecaster serve`` in it for the presets that need them (``uv run --script
environments/linecaster-surya.py serve --socket-fd N --preset NAME=ID ...``)."""
from linecaster.cli import main

if __name__ == "__main__":
    main()
