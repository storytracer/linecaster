Gemma 4 12B (Google's quantization-aware 4-bit weights, w4a16) as a judge of judgment tasks: a small open model of
a family other than Qwen's, which fits a 20 GB GPU beside another server.

Settings that differ from the model card, and why:

- **Decoding**: temperature 0, top-p 1, no top-k, a fixed seed, sent with every request (a maintainer's decision:
  a judge's answer must not depend on sampling; the card's sampling settings are for chat).
- **The image budget**: 1,120 visual tokens per image (`--mm-processor-kwargs '{"max_soft_tokens": 1120}'`), the
  largest budget the card names, for small print (the card recommends higher budgets for documents and OCR).
- **The answer**: held by structured outputs to the task's numbered verdicts, a short reason first (the engine's
  `reasoning: short`); the answer's log-probabilities are kept.
