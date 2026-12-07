ocr-decision-0.8b (Daniel van Strien): a 0.8B decision model for page triage and OCR verification, a fine-tune of
OmniJev/OneJev1.6-0.8B (Qwen3.5-0.8B), Apache-2.0. It answers a yes/no or multiple-choice question about a page
image, and optionally a transcription of it, in one token; the answer letters' logits are the result, calibrated
by a temperature (`calibration.json`: 2.5 for yes/no). The presets `ocr-decision-0.8b` and `ocr-decision-0.8b-check`
ask it through an OpenAI-compatible server's log-probabilities; the card's own server is flide.

The upstream card is in `upstream/2d11e11b7a7d3c2f3de1f1cd8a025b7b8df6eed7/README.md`.
