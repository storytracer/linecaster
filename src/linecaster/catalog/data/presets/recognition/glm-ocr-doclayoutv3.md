GLM-OCR as its makers ship it for document parsing: their SDK (`glmocr` 0.1.5, PyPI), which the model card
recommends over the model alone. The SDK finds the page's regions and their order with PP-DocLayoutV3, has GLM-OCR
read each region with the prompt of its type (text, table, formula), and assembles the page. The preset `glm-ocr`
is the model alone on the whole page.

- **Everything is the SDK's own configuration** (`glmocr/config.yaml` of 0.1.5): sampling (temperature 0,
  top_p 1e-05, top_k 1, repetition_penalty 1.1, max_tokens 8192), each region sent as JPEG, the layout threshold
  and box merging, and the SDK's post-processing (formula numbers merged into their formula, text blocks merged
  across a divided word, bullet points formatted).
- **What the SDK leaves out of a page**, as it ships: running heads and feet, page numbers, footnotes, side notes
  and references are not read (`abandon`), and pictures and charts are kept as pictures without text (`skip`). So
  this preset gives no footnotes; a benchmark that scores them will count them as missing.
- **The layout model** is the catalog's pin of `PaddlePaddle/PP-DocLayoutV3_safetensors`, the files the SDK loads
  through transformers; the SDK would otherwise download the repository's newest revision.
- **The server**: GLM-OCR at its pinned revision behind linecaster's vLLM release, with the `glm-ocr` preset's flags,
  where the card names a nightly (linecaster's choice). The SDK is attached to it in self-hosted mode.
- **What the transcription holds**: the SDK's regions in its order, each with its label, a content role, its box
  on the page image and its content as lines; a table's HTML is also the region's table, a formula's LaTeX its
  formula. The raw output is the SDK's Markdown, verbatim.
- The engine's environment holds torch 2.14.0 for the layout model.
- The check against the SDK run by hand is in NOTES.md.
