LiteParse with OCRia-nano, as `lit parse --format markdown` runs it with the `ocria-nano` backend: LiteParse 2.24.0
(its latest release) and the OCRia-nano model package 1.5.1, the release LiteParse 2.24.0 is built for (it checks
every file against its own checksums, and refuses 1.5.2).

**What shapes the text, from the makers:** LiteParse reads the page image's file itself; OCRia-nano's models find the
text lines, route each to a recognizer by script (Latin, CJK, right-to-left, other scripts) and read it, and LiteParse
orders the page, finds its tables and renders it as Markdown (its documented product; its default output is JSON).
No language hint (the router picks per line). Running heads and feet are left out, LiteParse's default. A systemic OCR
failure is the page's error, never a silent fall back to another backend.

**How it is served, linecaster's choice:** on the CPU, one OCR worker per task. The models are the catalog's pin of
`llamaindex/OCRia-nano` (`v1.5.1`), installed as LiteParse's `ocria-nano` package in its own model folder
(`~/.cache/liteparse/models`); installing it makes LiteParse fetch the ONNX Runtime the package names (1.31.1).

The page's Markdown is the raw output and the text. The board's run used LiteParse 2.22.0 with OCRia-nano 1.0.1.

Weights: the OCRia-nano Model License, based on Open RAIL-M (see the model's page).
