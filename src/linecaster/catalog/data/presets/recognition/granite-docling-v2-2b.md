Granite Docling V2 2B, following the model card and the uv-scripts recipe `granite-docling-v2-saturate.py`.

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
- vLLM's repetition detection is on, as for every chat preset; not checked on DocLang completions with tables of
  empty cells, which repeat short patterns.
- The build's precompiled FlashAttention kernels do not run on every GPU. They are compiled for one GPU generation
  (`sm_80`) with CUDA 13.2; on a GPU of another generation the NVIDIA driver compiles their PTX (version 9.2)
  itself, and a driver from before CUDA 13.2 refuses it: the server stops as it starts ("the provided PTX was
  compiled with an unsupported toolchain"; seen on a GB10 with driver 580, which is CUDA 13.0's). The preset
  therefore requires the toolchain [`cuda-compat-13.2`](../../toolchains/cuda-compat-13.2.md), NVIDIA's CUDA 13.2
  compatibility libraries, which its server gets first on its library path where the machine's driver is older
  than CUDA 13.2. On such a machine install it once, without root (about 90 MB from NVIDIA's repository, under
  NVIDIA's license):

      linecaster toolchains install cuda-compat-13.2

  A run on such a machine stops before the server is built or started where the toolchain is missing, and names
  this command. On a machine whose driver supports CUDA 13.2 or later the toolchain is not applied and need not be
  installed; the run's log and record say which it was. A server in a container (`--server-env docker`) has its
  image's libraries and gets none. The other way to read the pages on an older driver is a server started by hand
  with `--attention-backend FLASHINFER` (kernels compiled on the machine), named with `--recognition-endpoint`.

Experimental. Read on a GPU of an aarch64 machine only, on a server started by hand (NOTES.md); not run on HF
Jobs.
