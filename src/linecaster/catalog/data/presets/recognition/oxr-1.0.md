OXR-1.0's whole-page product as its makers ship it: their page pipeline (`somark-oxr`, github.com/SoMarkAI/OXR at
commit c1a1dcb3), which finds the page's regions with their D-FINE layout model, has the OXR model read each region
with the prompt of its type and set the reading order, and assembles the page as Markdown and JSON. The makers run
it as three services in one image (`docker/Dockerfile.allinone`); here the same code runs in the engine
(`oxr.recognition.v2`, package `linecaster-oxr`) and one vLLM server that linecaster starts, on any machine and
image, with no port fixed (each task reserves its own).

- **Everything that shapes the text is the makers' own, at the commit**: the layout model (`layout_analysis/last.pth`
  of the model pin, FP16 with a CUDA graph on the GPU, the service's own code) and the pipeline's thresholds for
  its boxes; the crops; the prompts and the sampling (temperature 0, top_p 1, repetition penalty 1.0, 8,192 tokens a
  region, 16 region requests of a page in flight); the second reading of a region that used all its tokens; the
  reading-order request and its fallback; the clean-up and the assembly. The request is the one their API makes of
  an upload without options: page headers and footers dropped, `output_formats` markdown and json.
- **The model's server** is vLLM at the release the makers' image is built on (0.25.1, with Transformers 5.13.1,
  which their plugin requires; not linecaster's vLLM release), with the model's own vLLM plugin installed from the
  model pin (`plugins/vllm` at the pinned revision) and the flags of the makers' entrypoint (`--trust-remote-code`,
  the model's chat template, `--dtype bfloat16`, `--max-model-len 16384`, the Triton attention backend,
  `--max-num-seqs 16`, `--gpu-memory-utilization 0.70`). A preset that installs into its server is built by uv, in
  an environment of its own.
- **What differs from the makers' image, and why**:
  - *how it is served* (linecaster's): the layout service runs in the engine's process, called by the makers'
    client over an in-process transport instead of port 8081; vLLM listens on a free port and serves the model under
    its Hugging Face id (the makers: port 8080, the name `oxr`); the pipeline is called directly, not through the
    API on port 8000. A run's `--gpu-memory-utilization` replaces the preset's share; vLLM's process takes more
    than its share while it reads, up to what the GPU has free (NOTES.md);
  - *no picture files*: the makers' pipeline writes each picture's crop under `outputs/` in the working folder and
    links it in the Markdown. The engine writes the same link and no file;
  - *two library versions*: the engine's environment has the makers' pins of OpenCV (4.11.0.86, the headless build)
    and of the libraries that carry the requests, but numpy 2 and a newer pydantic, which linecaster needs (the
    makers pin numpy 1.26.4 and pydantic 2.11.10); torch for the layout model is their 2.11.0;
  - *linecaster's rule for every vLLM it starts*: `VLLM_USE_FLASHINFER_SAMPLER=0` (sampling at temperature 0 does
    not use that sampler).
- **The page** goes in as RGB, a lossless PNG at its own size, named `page.png`.
- **Kept verbatim**: the pipeline's Markdown (the raw output), its blocks (JSON: type, box, content, format), the
  warnings and the pipeline's time (the extension fields `oxr__blocks_json`, `oxr__warnings`,
  `oxr__processing_ms`). A pipeline that fails is the page's error, with its own message. The pipeline reports no
  finish reason or token counts.
- The Markdown links the crops of the page's pictures as images. Each link is read into a picture region, with the
  box of the block that holds it, and is not in the text.
- The makers' layout code is not part of their installable package: the engine fetches it from the same commit when
  it loads and uses it only if its git tree id is the pinned one (the machine needs to reach github.com once).
- The check against the makers' image is in NOTES.md.

License: the OXR License (Apache-2.0 with additional terms that take precedence; see the model's page), for the
weights, the pipeline's code and the plugin alike. Not run on HF Jobs.
