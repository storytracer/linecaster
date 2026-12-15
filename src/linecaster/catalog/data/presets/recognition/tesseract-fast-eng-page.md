Tesseract on the whole page with `eng` (English) from tessdata_fast: Tesseract as it runs when it is given a page
image and nothing else, with its own page segmentation. This is a rebuild of the setup the Internet Archive
documents for its OCR of scanned books ([archive.org/developers/ocr.html](https://archive.org/developers/ocr.html),
version 1.2 of 2023-02-23), not the Archive's code, which is not public.

What is documented by the Archive, or read from the files it publishes for an item it read with Tesseract:

- Stock Tesseract 5: 5.2.0 from August 2022, 5.3.0 from January 2023.
- The language is the item's, passed as `-l`; this preset says `eng`, which is also Tesseract's default.
- Tesseract's default binarization.
- No resolution is passed: its hOCR pages say `scan_res 70 70`, Tesseract's fallback for an image without one.
- The output is hOCR from Tesseract's stock renderer, with blocks, paragraphs, lines and words.

What is assumed here, because the Archive does not state it:

- **Page segmentation mode 3** (fully automatic, no orientation and script detection), Tesseract's default, and
  the default engine mode (the LSTM recognizer).
- **tessdata_fast**. Two hints: distributions ship tessdata_fast, and the one model file the Archive's page links,
  a Fraktur model, is a tessdata_fast file.
- **The Tesseract release**: tesserocr 2.12.0 bundles Tesseract 5.5.3, not the Archive's 5.2.0 or 5.3.0. All three
  are Tesseract 5 with the same LSTM recognizer and the same tessdata; the releases between them changed details of
  layout analysis and recognition, so a page's text can differ in single characters.

How close the rebuild comes to the Archive's own hOCR of the same pages was checked (NOTES.md).

What the engine does (`tesseract.recognition.page.v1`, package `linecaster-tesseract`):

- The page's pixels go to Tesseract as they are, without a resolution. No configuration variable is set, and
  linecaster does nothing to the image.
- Tesseract's hOCR of the page is the raw output, verbatim. The transcription is read from it by linecaster's hOCR
  reader: a region per block, its lines in Tesseract's reading order with their baselines, each line's words with
  their boxes and confidences. Paragraphs are in the raw output; the data model has no place for them.
- The Archive's "autonomous" mode for items without a usable language (script detection, then language
  detection, then a second pass) is not rebuilt: the language is the preset's.
- CPU only, one page at a time.
