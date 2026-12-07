PaddleOCR-VL-1.8's VLM alone on the whole page (task mode `ocr`): the request and the server of `paddleocr-vl-1.6`
with the 1.8 weights. The card's element-level example is the same for both models (the prompt `OCR:`, at most
1280·28·28 pixels), so the settings are those of the uv-scripts recipe `paddleocr-vl-1.6.py`, which has no 1.8
counterpart for the VLM alone.

This is not how the model's makers read a page: the card reads pages with the two-stage pipeline (PP-DocLayoutV4,
then the VLM on each region) and gives the VLM alone for single elements. The pipeline is the preset
`paddleocr-vl-1.8-doclayoutv4`.

- The page image, then the text part `OCR:`.
- RGB, resized client-side by the recipe's `smart_resize`: both sides rounded to multiples of 28, the area
  brought into [28·28·130, 28·28·1280] px (floor when shrinking, ceil when growing; aspect kept), LANCZOS,
  PNG; an image already on that grid is sent unresized (still re-encoded as PNG).
- Temperature 0.0, max_tokens 4096.
- Serve flags: `--max-model-len 8192 --trust-remote-code --enforce-eager --max-num-batched-tokens 16384`, no
  prefix caching, no multimodal processor cache, one image per prompt.
- The completion is stored verbatim.

Experimental. Read on a GPU of an aarch64 machine only (NOTES.md). On whole pages the VLM alone loses much against
the pipeline; some completions end in a loop or at the token cap.
