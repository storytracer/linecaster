PaddleOCR-VL-1.8 as its makers read a page: PaddleX's two-stage pipeline `PaddleOCR-VL-1.8` (PaddleX 3.8.0;
`paddleocr`'s `PaddleOCRVL(pipeline_version="v1.8")` is the same pipeline), following the uv-scripts recipe
`paddleocr-vl-1.8.py`. PP-DocLayoutV4 finds the regions and their order, PaddleX filters and merges them and crops
each one, the VLM reads every crop with the prompt of its region type, and PaddleX assembles the page's Markdown
(headings, HTML tables, LaTeX formulas, image placeholders). The engine (`paddlex.recognition.paddleocr-vl.v1`,
package `linecaster-paddlex`) calls PaddleX's pipeline and reimplements none of it.

- The VLM: `VendorServer` serves the model pin with vLLM (linecaster's release, which is the recipe's), with the
  recipe's flags: `--trust-remote-code --max-model-len 16384 --max-num-batched-tokens 16384`, no prefix caching, no
  multimodal processor cache, one image per prompt, `--gpu-memory-utilization 0.7` (the recipe's default, which
  leaves memory for the layout model on a 24 GB GPU). The pipeline asks it as PaddleX's `vllm-server` backend does:
  one request per region, temperature 0, at most 4,096 tokens, the crop as JPEG.
- The layout model: the catalog's pin of PP-DocLayoutV4's ONNX package on ONNX Runtime, with the pipeline's own
  settings (threshold 0.3, layout NMS, the per-class box merging). The recipe runs the same model in its Paddle
  format on Paddle Inference; the two engines' boxes can differ in their last digits.
- Kept in the Markdown: footnotes and side notes (`keep_labels`: `footnote`, `aside_text`), which PaddleX leaves
  out by default, as the recipe was run with `--keep-labels footnote aside_text`. Page numbers, running heads and
  running feet (`number`, `header`, `footer`, `header_image`, `footer_image`) stay out of the Markdown; the VLM
  reads them, and they are in the blocks.
- Off, as in PaddleX's configuration and the recipe: rectifying a page by its estimated deformation
  (`use_layout_deform`), chart and seal recognition (charts and seals stay images).
- The text is the Markdown without what PaddleX adds for display: a centred block
  (`<div style="text-align: center;">`) is its content, and a picture's `<img>` placeholder is a picture region with
  the box its crop is named after.
- Kept: the page's Markdown (the raw output) and PaddleX's parsed blocks with label, box, content and
  order (the extension field `paddleocr_vl__blocks`); the requests of the page, their completion tokens and how many
  stopped at the token cap (`paddleocr_vl__requests`, `paddleocr_vl__capped_regions`; finish reason `length` when
  one did).
- One page goes through the pipeline at a time, its regions together. The recipe hands PaddleX 64 pages at once;
  a page's result does not depend on that.

`pp-doclayoutv4` is the layout model as a step of its own. There is no preset of the VLM alone on a whole page: the
card gives the VLM alone for single elements, and on whole pages it read far worse than the pipeline (NOTES.md).

Experimental. Read on a GPU of an aarch64 machine only (NOTES.md); not run on HF Jobs.
