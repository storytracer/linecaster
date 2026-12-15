DeepSeek-OCR-2 in grounded document mode, following the model card and the uv-scripts recipe `deepseek-ocr2-vllm.py` (the
DeepSeek-OCR and DeepSeek-OCR-2 presets differ only in the checkpoint).

- The prompt `<|grounding|>Convert the document to markdown.` as a text part after the image (the card's raw
  `<image>\n<|grounding|>...` prompt becomes image + text; the chat template inserts the image token).
- No resolution mode is passed (no `mm_processor_kwargs`), so vLLM's default applies: Gundam (base 1024, tiles
  of 640, crop mode, up to 6 crops), the mode the card recommends for documents.
- Full resolution, no resize: RGB PNG/JPEG bytes as they are, anything else RGB PNG.
- Sampling: temperature 0.0, max_tokens 4096 (8192 context minus the image), `skip_special_tokens` false so the
  grounding tags survive.
- The card's n-gram repetition guard: `--logits_processors
  vllm.model_executor.models.deepseek_ocr:NGramPerReqLogitsProcessor` at boot (last on the command line: the
  flag takes a list) and `vllm_xargs` per request (the whitelist is `<td>`/`</td>` in v1's tokenizer; v2 uses
  v1's processor and whitelist, as the v2 vLLM recipe does; that the ids are the same tokens in v2's tokenizer
  is not verified).
- Serve flags: `--max-model-len 8192` (the native context), `--trust-remote-code`, no prefix caching, no
  multimodal processor cache, one image per prompt.
- vLLM 0.29.0, not linecaster's 0.30.0: from 0.30.0 on, vLLM's DeepEncoder attention kernel reads a constant
  Triton refuses ("Cannot access global variable LOG2E"), and the server does not start (2026-11-19; unchanged
  in 0.33.0). The recipe this preset follows names 0.29.0 for the same reason. Back to linecaster's version
  once a vLLM release loads the encoder.
- The completion is stored verbatim as the raw output, grounding markup included. Each block it marks is read into
  a region with the model's label, a content role and its box, placed on the page image; the block's content is the
  region's lines, a table's HTML also its table, an equation also its formula. A picture block has no lines. The
  text holds no markup. `--gpu-memory-utilization` is the deployment's choice.
