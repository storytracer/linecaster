Unlimited-OCR-2 on vLLM. The model card names Transformers and the makers' SGLang build only; this preset follows
vLLM's own support for the model (its model code and tests at the release named below). Up to linecaster 0.16.5
the preset served the checkpoint with the makers' SGLang build; the maintainer moved it to vLLM, so that every
vision-language preset runs on one kind of server.

- Server: vLLM 0.35.0, not linecaster's release: vLLM has the model from 0.34.0 on, and 0.35.0 holds later fixes
  for it. The model's attention needs no flag: vLLM chooses FlashAttention and turns prefix caching off itself.
- Serve flags: `--max-model-len 16384 --trust-remote-code`, no prefix caching, no multimodal processor cache, one
  image per prompt, `--mm-processor-kwargs '{"crop_mode": true}'` (the crop view, the card's
  `crop_mode` for a single page).
- The image, then the text part `<PAGE><image>Multi page parsing.`: the card's prompt with the page marker and the
  image token written out, since vLLM refuses a request without one `<PAGE><image>` per page.
- max_tokens 8000, temperature 0.0, `skip_special_tokens` false, as the card.
- vLLM's page-count guard (`PageCountGuardLogitsProcessor`, registered at boot) with the card's
  `page_token_id`, `eos_token_id` and `max_page_tokens` per request.
- The card's no-repeat n-gram guard (`ngram_size` 35, `window_size` 128 per request, the card's values). vLLM
  0.35 ships none, so linecaster brings one as a custom logits processor of vLLM's interface
  (`linecaster.engines.chat.vllm_no_repeat_ngram`): the rule vLLM's own DeepSeek-OCR guard had up to 0.29, not the
  makers' SGLang code. The adapter's setup script writes it into a folder on the server's `PYTHONPATH` as the server
  starts; because of that script the server never runs from vLLM's image in a container (a Job in that image, or an
  environment uv builds). Without the guard a page of dot leaders loops until vLLM's repetition detection stops it.
- The completion (`<BLOCK>type[x1, y1, x2, y2]<FORK>text` blocks) is stored verbatim and read into the
  transcription by linecaster's HTML importer (`linecaster.engines.chat.unlimited_ocr.read_blocks`): the running
  head and foot, page numbers and footnotes by their labels, titles as headings, the text literally. A response
  without content is an error.
- Against the makers' SGLang build on the same pages, and how the answers vary from run to run: NOTES.md.
