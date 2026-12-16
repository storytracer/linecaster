Nemotron 3.5 Parse, its text settings from its model card (`docs/serving.md`, "Generation contract", and the card's
`vllm serve` block).

**What shapes the text, as the card gives it:**

- The control-token prompt `</s><s><predict_bbox><predict_classes><output_markdown><predict_text_in_pic>` as a
  text part FIRST, then the page image (the vendor client's order).
- RGB at the original size, PNG (the server-side processor fits it to 2048 x 1664; a client-side resize would
  resample twice).
- Decoding: temperature 0.0, top_k 1, repetition_penalty 1.1, max_tokens 8744, `skip_special_tokens` false (the
  reply's coordinate and class tokens are kept).
- The architecture (RadioMBartPrefixForCausalLM) is served through NVIDIA's vLLM general plugin shipped in the model
  repo; the adapter's `serve_setup` installs it into the server's Python before `vllm serve` (the package source
  and NVIDIA's inference constraints from the model repo at the pinned revision, the constraints' own
  `nemotron-parse` line dropped; the install stops if the server is not the preset's vLLM release). The plugin's
  one-token MTP speculative decoding stays on, as the card serves it.
- `--max-model-len 16384`, `--trust-remote-code`, `--dtype bfloat16`, one image per prompt.

**How it is served, linecaster's choice:** linecaster's vLLM release, in an environment uv builds for this preset
wherever it runs, a Job's vLLM image included (NVIDIA's constraints pin torch 2.11.0, which an image's own torch and
its uv overrides do not allow); `--distributed-executor-backend uni`,
`--max-num-seqs 192`, `--max-num-batched-tokens 16384` and no prefix caching from the card's block; and **vLLM's
default attention backend**, not the card's `--attention-config '{"flash_attn_version": 3}'`. FlashAttention 3 is a
Hopper kernel, and the card's block names it for the H100 it was measured on; without it the preset runs on Ada GPUs
(L4) as well. The plugin's patch of FlashAttention 3's scheduler then has nothing to act on. The comparison with the
card's Hopper setup is in NOTES.md.

**What the transcription holds:** the completion (coordinate tokens, `<class_*>` tokens and Markdown text) is
stored verbatim as the raw output. Each block is read into a region with the model's class as its label, a content
role and its box, placed on the page image; the block's content is the region's lines, and the text holds no tokens.
A table comes as a LaTeX `tabular`, which is also read into the region's table. The text the model reads inside a
picture is the picture region's lines; what it reads off a chart is a description of the chart region, not text.
`linecaster.engines.chat.nemotron_parse35.to_markdown` renders a completion as the vendor's `render_markdown` from
the model repo does.
