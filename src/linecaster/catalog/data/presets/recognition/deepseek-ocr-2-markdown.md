DeepSeek-OCR-2 in its document mode without grounding: the prompt `Convert the document to markdown.` (the
model card's document prompt without the `<|grounding|>` tag), otherwise identical to `deepseek-ocr-2` (checkpoint,
resolution mode, sampling, repetition guard, serve flags, vLLM 0.29.0).

- The completion is the page as Markdown with no grounding markup, so there are no regions, labels or boxes:
  running heads and page numbers are unlabelled text, as in other plain presets.
- What the prompt changes, on 160 pages of a public-domain book collection (pages chosen for footnotes, plus
  ordinary pages): with grounding, the model often stops before a page's footnote block and leaves it out
  (about 0.36 of footnote words written on those pages); without grounding it writes them (about 0.96).
- Tables come out as LaTeX `array` environments in display math, not HTML, so they are read as formulas, not as
  tables: table scores are near zero for this preset. Use `deepseek-ocr-2` for tables.
- The completion is stored verbatim. `--gpu-memory-utilization` is the deployment's choice.
