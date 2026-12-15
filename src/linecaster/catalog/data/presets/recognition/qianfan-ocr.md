Qianfan-OCR, built from the model card and the checkpoint's config.

- The page image, then the card's prompt `Parse this document to Markdown.` (image before text).
- The image bytes as they are, no resize and no conversion, the media type sniffed from the magic bytes: the
  card documents no pixel bounds and the processor tiles and RGB-converts itself (max 12 tiles + a 448-px
  thumbnail). Lossless WebP decodes to the same pixels as the source image.
- Layout-as-Thought off (`enable_thinking` false per request; the card: disable it for homogeneous pages such
  as book pages).
- Sampling: temperature 0.0 (the card's `do_sample=False`), top_p 1.0, max_tokens 8192.
- Serve flags: `--max-model-len 16384`, one image per prompt, no multimodal processor cache, no prefix caching.
  Not `--trust-remote-code` (the repo ships no code) and not the card's `--hf-overrides` to InternVLChatModel
  (linecaster's choice: vLLM registers the model natively; the override would run the InternVL code path).
- **A no-repeat n-gram guard, which is linecaster's addition: the model card gives none.** vLLM's guard for OCR
  models (`vllm.model_executor.models.deepseek_ocr:NGramPerReqLogitsProcessor`, registered at boot, last on the
  command line) with `ngram_size` 35 and `window_size` 128 per request: a token is not allowed where it would
  complete a run of 35 tokens that already stands in the last 128 tokens of the answer. Why: on a page of dot
  leaders (an index, a table of contents) the model writes dots without end, vLLM's repetition detection then
  stops the request, and the rest of the page is lost; with the guard the model has to leave the run and reads
  on. Why these values: they are the ones the cards of DeepSeek-OCR and Unlimited-OCR give for the same guard on
  pages of this kind, the only published ones; no values of our own were tuned. What it can cost: a passage that
  truly repeats 35 tokens within 128 (a table with many identical cells in a row) cannot be written out in full.
- The completion is stored verbatim as the raw output, a `</think>` the model may leave included. The placeholders
  the model writes for pictures and charts (`![image](<box>…</box>)`) are read into picture and chart regions with
  their boxes and are not in the text. `--gpu-memory-utilization` is the
  deployment's choice.
