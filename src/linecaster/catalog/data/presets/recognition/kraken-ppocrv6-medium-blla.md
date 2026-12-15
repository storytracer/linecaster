kraken on the whole page, as the card of its PP-OCRv6 medium recognizer runs it:

    kraken -i image.png output.txt segment -bl ocr -m medium.safetensors

kraken's baseline segmenter with its default model (BLLA) finds the page's lines and their order, and the
recognizer reads them, both through kraken's own code. No layout model, no line assignment and no table or formula
step of linecaster takes part; the recipe `kraken-ppocrv6-medium-doclayoutv4` is the same recognizer behind
linecaster's choice of layout and line models.

- **kraken**: the release 7.3 from PyPI, unpatched. The card asks for 7.1.0 or later.
- **The segmentation model** is the one kraken bundles as its default from 7.2 on (the retrained BLLA base model),
  pinned in the catalog like every model (`kraken-blla`, from its mirror; the file equals the one kraken 7.3
  bundles). kraken 7.1 bundled an older model, so the card's command gives other lines there.
- **The settings are the command line's defaults**: batch size 1, 32-bit floats, text direction horizontal-lr, and
  the line's characters in display order (`kraken ocr` without options does not reorder right-to-left text). With
  a larger batch a few very short lines read differently (NOTES.md), which is why this preset keeps 1 where the
  recognizer's own preset has 8.
- **What differs from the card's command**: the models run on a GPU where the machine has one (the command line
  uses the CPU unless told otherwise; its text was the same on both), and the page image comes from linecaster's
  reader as RGB pixels instead of a file kraken opens.
- **What the transcription holds**: kraken's lines in kraken's order, each with its baseline, its polygon and its
  reading (text, confidence, words by kraken's rule). No regions: `kraken ocr` writes every line whatever region the
  segmenter put it in; a line notes that region's type. The raw output is the text the command writes: the lines
  joined by newlines.
- **What linecaster adds** is what it adds for any page model, and only when a run asks for it: paragraphs, the
  document and the item texts are made by the rule-based steps from these lines. Nothing changes the lines, their
  order or their text.
- The check against the card's own command is in NOTES.md.
