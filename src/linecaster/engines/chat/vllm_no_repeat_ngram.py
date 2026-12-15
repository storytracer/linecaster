"""A no-repeat n-gram guard for a vLLM server, as a custom logits processor of vLLM's Model Runner V2 interface
(``vllm.v1.worker.gpu.sample.logits_processor.LogitsProcessor``, vLLM 0.35).

The rule is the one vLLM itself shipped for DeepSeek-OCR up to 0.29 (``NoRepeatNGramLogitsProcessor`` in
``vllm/model_executor/models/deepseek_ocr.py``) and the OCR models' cards ask for: a token is banned when it would
complete an n-gram of ``ngram_size`` tokens that already stands in the last ``window_size`` tokens of the output,
except the tokens of ``whitelist_token_ids``. A request turns it on with ``vllm_xargs``: ``ngram_size`` (required),
``window_size`` (default 100), ``whitelist_token_ids``.

This file is not imported by linecaster: a preset's adapter writes it into a folder on the server's ``PYTHONPATH``
as the server starts (``no_repeat_setup``), and vLLM loads it by name (``--logits_processors
linecaster_vllm_no_repeat_ngram:NoRepeatNGramLogitsProcessor``). It imports vLLM only; ``banned`` is plain Python,
so it is tested without vLLM. Speculative decoding is not supported (one logits row per request is assumed).
"""
from __future__ import annotations

try:
    from vllm.v1.worker.gpu.sample.logits_processor import LogitsProcessor
except ImportError:                                           # read or tested without vLLM
    LogitsProcessor = object

#: the module name the server imports this file under
MODULE = "linecaster_vllm_no_repeat_ngram"


def banned(output_ids: list[int], ngram_size: int, window_size: int) -> set[int]:
    """The tokens that would complete an n-gram already in the last ``window_size`` tokens of ``output_ids``."""
    n = ngram_size
    if n < 1 or len(output_ids) < n:
        return set()
    prefix = output_ids[len(output_ids) - (n - 1):] if n > 1 else []
    start = max(0, len(output_ids) - window_size)
    found = set()
    for i in range(start, len(output_ids) - n + 1):
        if output_ids[i:i + n - 1] == prefix:
            found.add(output_ids[i + n - 1])
    return found


def _positive(name: str, value) -> None:
    if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
        raise ValueError(f"`{name}` has to be a strictly positive integer, got {value}.")


class NoRepeatNGramLogitsProcessor(LogitsProcessor):
    """Bans, per request that asks for it, the tokens ``banned`` finds in the request's output so far."""

    def __init__(self, vllm_config, req_states):
        if getattr(vllm_config, "speculative_config", None) is not None:
            raise ValueError("The no-repeat n-gram guard does not support speculative decoding")
        self.req_states = req_states
        self.params: dict[int, tuple[int, int, frozenset[int]]] = {}

    @classmethod
    def validate_params(cls, sampling_params) -> None:
        args = sampling_params.extra_args or {}
        if args.get("ngram_size") is None:
            return
        _positive("ngram_size", args["ngram_size"])
        _positive("window_size", args.get("window_size", 100))
        allowed = args.get("whitelist_token_ids")
        if allowed is not None and not (isinstance(allowed, (list, tuple))
                                        and all(isinstance(t, int) and not isinstance(t, bool) for t in allowed)):
            raise ValueError(f"`whitelist_token_ids` has to be a sequence of integers, got {allowed}.")

    def add_request(self, req_idx: int, sampling_params) -> bool:
        self.validate_params(sampling_params)
        args = sampling_params.extra_args or {}
        if args.get("ngram_size") is None:
            self.params.pop(req_idx, None)
            return False
        self.params[req_idx] = (args["ngram_size"], args.get("window_size", 100),
                                frozenset(args.get("whitelist_token_ids") or ()))
        return True

    def apply(self, logits, ctx):
        if not self.params:
            return logits
        slots = ctx.expanded_idx_mapping.tolist()
        lengths = None
        for row, slot in enumerate(slots):
            params = self.params.get(slot)
            if params is None:
                continue
            if lengths is None:
                lengths = (ctx.pos + 1).tolist()              # the tokens visible to the token sampled in each row
            n, window, allowed = params
            prompt = int(self.req_states.prompt_len.np[slot])
            end = int(lengths[row])
            start = max(prompt, end - max(window, n))
            if end - start < n:
                continue
            output = self.req_states.all_token_ids.gpu[slot, start:end].tolist()
            tokens = banned(output, n, window) - allowed
            if tokens:
                logits[row, sorted(tokens)] = float("-inf")
        return logits
