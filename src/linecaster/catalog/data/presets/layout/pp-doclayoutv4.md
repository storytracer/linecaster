PP-DocLayoutV4, the layout model of PaddleOCR-VL-1.8, on ONNX Runtime: the 25 classes of PP-DocLayoutV3, one
quadrilateral per region (the region's polygon; its box is the quadrilateral's bounds) and the reading order from
the same pass. PaddleX returns the boxes in reading order, so the list position is the reading order (furniture
included); a region the model itself gives no order, such as a running head, keeps the place PaddleX lists it at.

Post-processing as PaddleOCR-VL-1.8's pipeline configures it (PaddleX 3.8.0, `PaddleOCR-VL-1.8.yaml`), written out
here so the preset does not depend on code defaults: score threshold 0.3 for every class, PaddleX's layout NMS,
and per-class box merging (`large` for chart, display and inline formula, doc and paragraph title: classes 3, 5,
6, 15 and 17; `union` elsewhere), the settings of `pp-doclayoutv3`.

- Labels and the placing of `number` (a page number) as for `pp-doclayoutv3`; regions contained in another by more
  than `max_containment` (80 %) of their area are dropped.
- Not used: the model's page deformation estimate (roll, shear, perspective), which PaddleOCR-VL-1.8's pipeline can
  rectify a page with (off by default there too), and PaddleX's splitting of display formulas.
- `paddleocr-vl-1.8-doclayoutv4` runs this model inside PaddleX's own PaddleOCR-VL-1.8 pipeline; this preset is the
  model as a layout step of its own, for any recognizer.

- On a page without anything printed the model mostly returns one `text` region as large as the page
  (`pp-doclayoutv3` returns none). A line step finds no line in it.

Experimental: before line detection and a line recognizer on a 60-page sample only (the recipes
`kraken-ppocrv6-medium-doclayoutv4` and `tesseract-best-eng-doclayoutv4`, NOTES.md).
