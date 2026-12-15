Indra Tiny, the `tiny` model set of `indra-ocr` 1.3.1 (the package's latest release): `datalab-to/indra-tiny` at the
tag `v1`, which is where 1.3.1 takes the variant from. A CPU and browser variant for printed Latin-script text, with
orientation, layout, reading order and tables; no math, handwriting or other scripts.

**What shapes the text, from the makers:** the package's own image path and `indra_ocr.load(variant="tiny")`'s
defaults, written out: mode `auto`, `furniture` false (page headers and footers dropped from the Markdown), math off
(the variant's default), `dpi` 200 (PDFs only).

**How it is served, linecaster's choice:** one ONNX Runtime thread per task on the CPU, in the engine package
`linecaster-indra2`'s environment.

The page's Markdown is the raw output and the text. The board's run took the same variant from the tag `tiny-v1` of
`datalab-to/indra-ocr` with `indra-ocr` 1.3.0; 1.3.1 reads it from its own repository.

Weights: Apache-2.0, as its repository states.
