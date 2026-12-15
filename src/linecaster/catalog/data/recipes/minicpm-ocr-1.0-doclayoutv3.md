MiniCPM-OCR 1.0 with the layout step its makers' SDK (`minicpm-ocr` 1.0.1) runs before it: PP-DocLayoutV3 finds the
page's regions, and MiniCPM-OCR reads each one with the prompt of its type (the preset `minicpm-ocr-1.0`).

- **The layout step** is the preset `pp-doclayoutv3`: the same model and the SDK's settings (`layout` in
  `minicpmvocr.yaml`: threshold 0.3, NMS on, PaddleX's box merging per class), run on ONNX Runtime where the SDK
  runs PaddleX's Paddle build. Not reproduced, as the region preset's card says: the SDK's filtering of overlapping
  boxes and its merging of aligned text blocks into one crop.
- **The reading** is the preset `minicpm-ocr-1.0` as it is: the SDK's prompts, token caps, image slicing and
  sampling per region type, every region read but pictures.
- **Serving**: the region preset's own flags, unchanged. They fit a 24 GB GPU (an L4): on a 20 GB Ada GPU at
  linecaster's default share of GPU memory (0.8) the server loads the model in about 3 GiB, keeps about 8 GiB for the
  KV cache, and serves six requests of the full context at once, the layout model beside it (NOTES.md).

A page's regions are read in the layout step's reading order; the transcription holds the regions, their lines and
their tables and formulas as the region preset reads them.
