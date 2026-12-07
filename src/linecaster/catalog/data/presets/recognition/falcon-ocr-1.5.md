Falcon OCR v1.5 on the whole page, end to end: the vendor's pipeline service in the vendor's image, on its direct
route (`skip_layout` true), one page per request to `POST /falconocr/parse`. The v1.5 card recommends this route for
most documents and the layout route only for very dense pages; `falcon-ocr` is the earlier weights on the layout
route. The engine (`falcon.recognition.v1`, package `linecaster-services`) is the service's client.

- The service: `VendorServer` starts the image's own single-GPU entrypoint (`/app/entrypoint_single.sh`: vLLM with
  the model on port 8000, the pipeline on 5002, both on GPU 0 of the container) and waits until both answer
  `/health`. The weights are the image's own (`/models/Falcon-OCR`): this image ships the v1.5 `model.safetensors`
  (the model pin's sha256), and the image digest fixes what runs. Nothing is copied over the image's files.
- The request: the page as RGB, scaled down (LANCZOS) so its longest side is at most 2,048 px, JPEG quality 95, as a
  data URI (linecaster's choice of payload), with `skip_layout` true.
- Kept verbatim: `markdown_result` (the raw output, the text) and `json_result` (the extension field
  `falcon__regions_json`).
- The service reports no finish reason, only its output tokens (the step's `completion_tokens`). The image gives a
  page of this route at most 8,192 output tokens (`token_cap`, the image's value): a page that used them all is
  recorded as cut off (finish reason `length`).
- A failed request inside the pipeline comes back as an answer without text that names the failure; the engine makes
  it the page's error, so a rerun reads the page again.
- The image has Python 3.10 and no uv: on HF Jobs the pipeline cannot run inside it as it is (not tried).

Apache-2.0. Not run on HF Jobs.
