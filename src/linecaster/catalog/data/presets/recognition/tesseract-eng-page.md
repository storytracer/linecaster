Tesseract on the whole page as tesserocr runs it by default: `PyTessBaseAPI()` of tesserocr 2.13.0, its latest
release, with the wheel's bundled Tesseract 5.5.4 (and Leptonica 1.87.0), given the page image and nothing else.

- **tesserocr's defaults**, as its source states them (`PyTessBaseAPI`): language `eng`, page segmentation mode 3
  (`PSM.AUTO`: fully automatic, no orientation and script detection), the default engine mode (`OEM.DEFAULT`), no
  configuration files and no variables.
- **The language data** is the one tesserocr's README points to, the tessdata repository itself
  (`tesseract-ocr/tessdata`, neither tessdata_fast nor tessdata_best), at its latest commit, pinned in the catalog
  (`tessdata`). The wheels bring no language data of their own.
- **The page** goes to Tesseract as tesserocr's README hands it over: the image file opened with PIL and given to
  `SetImage`, so the wheel's own Leptonica decodes it. linecaster passes no resolution and does nothing to the
  image: a file that states none (WebP) is read at Tesseract's fallback of 70 dpi, one that states its dpi at that.
- **What the transcription holds**: Tesseract's hOCR of the page is the raw output, verbatim; its blocks, lines in
  Tesseract's reading order, baselines, words, boxes and confidences are read from it. Paragraphs stay in the raw
  output; the data model has no place for them.
- CPU only, one page at a time.
