Qwen3-VL 8B Instruct as a judge of judgment tasks: a small open model of the Qwen family, the second judge beside a
model of another family.

Settings that differ from the model card, and why:

- **Decoding**: temperature 0, top-p 1, no top-k, a fixed seed, sent with every request, and the server started
  with `--generation-config vllm` so the card's chat sampling (temperature 0.7, top-p 0.8, top-k 20, presence
  penalty 1.5) never applies (a maintainer's decision: a judge's answer must not depend on sampling).
- **The answer**: held by structured outputs to the task's numbered verdicts, a short reason first; the answer's
  log-probabilities are kept.

At 8B in BF16 the weights take most of a 20 GB GPU; an FP8 server (`--quantization fp8`) leaves room beside another.
