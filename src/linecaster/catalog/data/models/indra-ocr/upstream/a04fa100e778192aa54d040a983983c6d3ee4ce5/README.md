---
license: other
license_name: datalab-openrail-m
license_link: LICENSE
library_name: onnxruntime
pipeline_tag: image-to-text
tags:
  - ocr
  - onnx
  - cpu
---
# Indra OCR 1.2.0

CPU OCR for PDFs and images, with script-specific readers, layout, tables and inline LaTeX.
Use with `indra-ocr==1.2.0`. Math recognition is on by default; `load(math=False)` skips it.
Code: https://github.com/datalab-to/indra . Code is Apache-2.0; model terms are in LICENSE.
The model license is free for research, personal use, and qualifying startups below the $5M threshold; see the complete terms.

Full OmniParseBench (omni-parse-bench 1.7.0, 2,937 pages, 16,288 tests): 78.9 with math enabled, 71.6 with it disabled.
Disabling the math reader does not filter math-labelled tests. Handwriting, complex tables and degraded scans remain difficult.
