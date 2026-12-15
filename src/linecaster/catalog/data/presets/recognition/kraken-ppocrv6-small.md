kraken's PP-OCRv6 small recognizer through kraken's own code (`RecognitionTaskModel`), on every line of the
page in the line step's order.

- `batch_size` 8; one page per request, batching only within the page. From kraken 7.3 on the recognizer masks
  a batch's padding, so a line reads the same whatever lines share its batch (kraken's fix of the batch-size
  dependence).
- `precision` 32-true: 32-bit floats, which is what kraken runs at inference whatever is asked for (its forward
  pass does not enter the precision's autocast context), and what the card's command line runs by default. Up to
  linecaster 0.16.5 the preset said `auto` and ran in bf16-mixed on CUDA through a patched kraken; it is upstream
  kraken now (7.3 from PyPI), by the maintainer's decision.
- `text_direction` horizontal-lr; right-to-left material wants horizontal-rl.
- The card says tiny and small trade accuracy for speed and memory.
