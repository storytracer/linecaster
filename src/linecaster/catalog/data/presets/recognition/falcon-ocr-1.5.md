Falcon OCR v1.5 on the whole page, end to end, on the inference engine its makers publish
(`falcon-perception`, Apache-2.0, at the commit that released v1.5): the full page with the prompt `Extract the text
content from this image.`, no layout detection. The v1.5 card recommends this mode for most documents and the
layout mode only for very dense pages. The engine (`falcon-perception.recognition.v1`, package `linecaster-falcon`)
runs behind `linecaster serve` like every engine package; there is no vendor image and no service of its own, so it
runs on aarch64 and x86_64 alike. `falcon-ocr` is the earlier weights on the layout route, in the vendor's image.

- The weights are the model pin's, loaded from the pinned snapshot by the library; no code of the model repository
  runs.
- The page is scaled so its longer side is at most 1,024 px (and at least 64) before the model's patches are cut.
  The library's own default for OCR is 1,536 px; at 1,024 px the text is the one the vendor's service (its Docker
  image, direct route) gives for the same pages, so this is the service's setting as far as its output shows.
- At most 8,192 output tokens a page (the library's default, and the service's cap); a page that used them all is
  recorded as cut off (finish reason `length`). Greedy decoding.
- The library's defaults otherwise: float32 weights, `torch.compile`, CUDA graphs for the decode loop.
- **A no-repeat n-gram guard, which is linecaster's addition: neither the card nor the library gives one.** The rule
  of vLLM's guard for OCR models, on the library's greedy decoding (`no_repeat_ngram_size` 35, `no_repeat_window`
  128): a token is not allowed where it would complete a run of 35 tokens that already stands in the last 128
  tokens of the answer. Why: without it the model goes round a loop until its 8,192 tokens are used (a map's labels
  or a table's row again and again, 10,000 to 30,000 characters); on a sample of book pages 30 of 4,000 pages
  ended so, and they held more than half of the row's errors. Why these values: the ones the cards of DeepSeek-OCR
  and Unlimited-OCR give for the same guard, as the `ovisocr3` and `qianfan-ocr` presets use them; none were tuned
  here. What it can cost: a passage that truly repeats 35 tokens within 128 cannot be written out in full. The
  page's measurements count the steps where the guard banned a token (`no_repeat_bans`).
- **Serving, linecaster's choice:** a KV cache of 256 pages of 128 tokens (5.5 GiB), not the library's 1,536
  (33 GiB, allocated at start-up, more than a 24 GB GPU has). A page needs at most 64 (the model's 8,192 tokens), so
  256 holds four pages at full length; the text is the same as with 1,536 (NOTES.md). With `max_in_flight` above 4,
  raise it (`--set recognition.n_pages=...`).
- One page at a time (`max_in_flight` 1): a page's text then depends only on the page. The library's engine can
  batch the pages in flight (`--set recognition.max_in_flight=16`), which reads a long run several times faster;
  a few pages in a hundred then differ in single characters from the one-at-a-time reading (NOTES.md).
- On GPUs with little shared memory per multiprocessor (the library names A40, L40 and RTX 3090/4090)
  FlexAttention's kernel needs smaller blocks: `--set recognition.flex_attn_safe=true`.
- The environment pins torch 2.11.0, the release the library is developed on; it does not compile on 2.13.

Apache-2.0 (the weights and the library; the library's NOTICE asks for its citation). Experimental. Read on the
GPUs of an aarch64 and an x86_64 machine (Blackwell and Ada; NOTES.md); not run on HF Jobs.
