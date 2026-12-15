OvisOCR3, following its model card: the OvisOCR2 preset with the model, its pinned revision and the prompt file of the
OvisOCR3 card; every other value identical.

- The page image, then the card's Markdown OCR prompt as a text part. The prompt is `prompts/document_markdown.txt`
  from the model repo at the pinned revision: OvisOCR2's text without the leading newline. The OvisOCR3 card runs
  vLLM 0.22.1 with `gdn_prefill_backend="triton"`; the preset leaves vLLM's default backend (linecaster's
  choice), and vLLM may pick another default GDN prefill backend on other GPUs (Qwen3.5 base), so compare outputs at
  CER level.
- RGB, downscaled with LANCZOS to at most 8,294,400 px (2880 x 2880, the processor's `max_pixels`) and never
  upscaled, then JPEG quality 95 (every image, also when it fits).
- Sampling: temperature 0.0, max_tokens 16384, thinking off per request.
- Serve flags: `--max-model-len 32768`, no prefix caching, no multimodal processor cache, one image per prompt,
  `--mm-processor-kwargs` with the processor's pixel bounds; no `--trust-remote-code`.
- **A no-repeat n-gram guard, which is linecaster's addition: the model card gives none.** vLLM's guard for OCR
  models (`vllm.model_executor.models.deepseek_ocr:NGramPerReqLogitsProcessor`, registered at boot, last on the
  command line) with `ngram_size` 35 and `window_size` 128 per request: a token is not allowed where it would
  complete a run of 35 tokens that already stands in the last 128 tokens of the answer. Why: on a page of dot
  leaders (an index, a table of contents) the model writes dots without end, vLLM's repetition detection then
  stops the request, and the rest of the page is lost; with the guard the model has to leave the run and reads
  on. Why these values: they are the ones the cards of DeepSeek-OCR and Unlimited-OCR give for the same guard on
  pages of this kind, the only published ones; no values of our own were tuned. What it can cost: a passage that
  truly repeats 35 tokens within 128 (a table with many identical cells in a row) cannot be written out in full.
- The completion is stored verbatim as the raw output. The picture placeholders the prompt asks for
  (`<img src="images/bbox_...">`) are read into picture regions with their boxes and are not in the text. The card's
  `clean_truncated_repeats` trimmer is not applied (linecaster's choice: the output stays as the model wrote it).
  `--gpu-memory-utilization` is the deployment's choice.
