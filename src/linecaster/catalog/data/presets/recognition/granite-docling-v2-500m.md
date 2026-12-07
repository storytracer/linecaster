Granite Docling V2 500M, with the request and the server of `granite-docling-v2-2b` (the card's are the same but
for the route below; the uv-scripts recipe `granite-docling-v2-saturate.py` covers the 2B model only).

**The route is fixed, which is not how the model's makers run it.** The 500M model reads a tile with 64 tokens or,
on dense pages, 256 (`fine_route`). The card's client chooses per page with the model's density router: one pass
of the model's vision encoder in the client, before the request. linecaster's pipeline holds no model, so this
preset sends every page on the fine route (`fine_route: true`, 256 tokens a tile; `--trust-request-mm-kwargs` lets
the request say so). Without it every page would take the 64-token route. `--set` cannot change a setting of a
chat preset that is not sampling; a preset of its own would name the other route.

- The page image, then the text part `<doclang>` (the whole page; the card's task prompts are not used).
- RGB, scaled down (Pillow's `thumbnail`, LANCZOS; never up) so its longest side is at most 2,048 px, PNG. The
  card renders pages at 144 DPI; the reference script caps a scan at 2,048 px because larger ones make the
  processor cut many more tiles, on which the model left out text.
- Sampling as the card's: temperature 0.0, max_tokens 16384, `skip_special_tokens` false (DocLang's tags and
  location values are special tokens; vLLM's default strips them).
- The server: no vLLM release has the model yet. The preset installs the build the reference script pins
  (`0.34.1rc1.dev394+g74fe4c1b3`, from that commit's wheel index, for aarch64 and x86_64) with
  `transformers==5.23.0` (the card's pin) into a uv-built environment of vLLM 0.34.0, so its server is always
  built by uv, never an image's. `VLLM_USE_DEEP_GEMM=0`, as the reference script sets it.
- Serve flags as the card's: `--model-impl transformers --max-model-len 32768 --max-num-batched-tokens 16384`, one
  image per prompt, speculative decoding with the model's own MTP heads (3 tokens a step; the card: the output is
  the same as without them).
- The answer is DocLang (an XML markup of blocks with their boxes). The completion is stored verbatim; the adapter
  reads it with docling-core (the `docling` extra, which the pipeline environment has) into regions with their
  roles and boxes, lines, tables with their cells, formulas, and pictures with the class the model gave. A block's
  box is scaled from DocLang's 512 grid to the page image.
- A completion cut off inside an element (at `max_tokens`, or by repetition detection) is read up to its last
  complete elements and counted (`granite_docling__doclang`: `truncated`); one that cannot be read at all stays
  text.
- vLLM's repetition detection is on, as for every chat preset; not checked on DocLang completions, whose tables of
  empty cells repeat short patterns.

Experimental: not measured on ground truth; the fixed route makes it slower than the routed model and may read
sparse pages differently. Not run on HF Jobs.
