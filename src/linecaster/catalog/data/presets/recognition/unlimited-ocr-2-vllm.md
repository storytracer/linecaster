Unlimited-OCR-2 on vLLM, beside the preset `unlimited-ocr-2`, which serves the same checkpoint with its makers'
SGLang build. The model card names Transformers and SGLang only; this preset follows vLLM's own support for the
model (its model code and tests at the release named below).

- Server: vLLM 0.35.0, not linecaster's release: vLLM has the model from 0.34.0 on, and 0.35.0 holds later fixes
  for it. The model's attention needs no flag: vLLM chooses FlashAttention and turns prefix caching off itself.
- Serve flags: `--max-model-len 16384 --trust-remote-code`, no prefix caching, no multimodal processor cache, one
  image per prompt, `--mm-processor-kwargs '{"crop_mode": true}'` (the crop view, as the SGLang preset's
  `images_config`).
- The image, then the text part `<PAGE><image>Multi page parsing.`: the card's prompt with the page marker and the
  image token written out, since vLLM refuses a request without one `<PAGE><image>` per page.
- max_tokens 8000, temperature 0.0, `skip_special_tokens` false, as the SGLang preset.
- vLLM's page-count guard (`PageCountGuardLogitsProcessor`, registered at boot) with the SGLang preset's
  `page_token_id`, `eos_token_id` and `max_page_tokens` per request.
- The card's no-repeat n-gram guard (`ngram_size` 35, `window_size` 128 per request, as the SGLang preset). vLLM
  0.35 ships none, so linecaster brings one as a custom logits processor of vLLM's interface
  (`linecaster.engines.chat.vllm_no_repeat_ngram`): the rule vLLM's own DeepSeek-OCR guard had up to 0.29, not the
  makers' SGLang code. The adapter's setup script writes it into a folder on the server's `PYTHONPATH` as the server
  starts; because of that script the server never runs from vLLM's image in a container (a Job in that image, or an
  environment uv builds). Without the guard a page of dot leaders loops until vLLM's repetition detection stops it.
- The completion (`<BLOCK>type[x1, y1, x2, y2]<FORK>text` blocks) is stored verbatim and read as the SGLang
  preset's. A response without content is an error.
- Whether the two servers give the same text page for page is for an evaluation to say; linecaster's own trial is
  in NOTES.md.
