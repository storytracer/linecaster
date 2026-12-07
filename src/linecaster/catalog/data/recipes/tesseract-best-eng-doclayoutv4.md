The recipe `kraken-ppocrv6-medium-doclayoutv4` with Tesseract as its recognizer: PP-DocLayoutV4 finds the regions
and their reading order, PP-OCRv6 medium detection finds the lines on the whole page, and Tesseract reads each
line with the English model of tessdata_best (`tesseract-best-eng`: LSTM, one line per call); tables, formulas, the
rule-based steps and the item texts are the same.

- English only: the recognizer's language is fixed by its preset. Another language is another preset in the
  `recognition` slot (`--recognition tesseract-best-<lang>`), which makes the run a variation of the recipe.
- Tesseract runs on the CPU. The layout, line, table and formula models run on a GPU where there is one and on
  the CPU otherwise.
- This is not Tesseract's own page reading (its page segmentation with tessdata_fast, as distributions ship it):
  the lines are PP-OCRv6's and the regions PP-DocLayoutV4's.

Experimental: read on a 60-page sample of historical book scans only (NOTES.md).
