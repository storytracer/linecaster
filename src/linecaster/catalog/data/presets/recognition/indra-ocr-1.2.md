Indra OCR 1.2, the default model set of `indra-ocr` 1.3.1 (the package's latest release): `datalab-to/indra-ocr` at
the tag `v1.2.0`. The preset `indra-ocr` stays on 1.1.

**What shapes the text, from the makers:** the package's own image path and `indra_ocr.load(variant="default")`'s
defaults, written out: mode `auto` (an image is OCR'd), `furniture` false (page headers and footers dropped from
the Markdown), math on (the variant's default), `dpi` 200 (PDFs only). The package decodes the page image's file
itself, in grayscale; its orientation, deskew, detection, recognition, layout and reading order run as it ships them.

**How it is served, linecaster's choice:** one ONNX Runtime thread per task on the CPU (the package's own workers are
single-threaded, one per core), in the engine package `linecaster-indra2`'s environment.

The page's Markdown is the raw output and the text. The board's run used `indra-ocr` 1.3.0 with the same model set.

Weights: modified Open RAIL-M (see the model's page).
