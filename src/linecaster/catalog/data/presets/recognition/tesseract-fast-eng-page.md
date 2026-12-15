Tesseract on the whole page with `eng` from tessdata_fast: page segmentation mode 3, the default engine mode,
no resolution passed, nothing else set, through tesserocr 2.13.0 (Tesseract 5.5.4). The preset `tesseract-eng-page`
runs the same setup with the standard tessdata, tesserocr's default; this one differs from it only in its language
data and is kept for runs that named it (legacy).

- The page goes to Tesseract as tesserocr's README hands it over (the file opened with PIL, `SetImage`), with no
  resolution of linecaster's, and nothing is done to it.
- Tesseract's hOCR of the page is the raw output; blocks, lines, words, boxes and confidences are read from it.
- CPU only, one page at a time.
