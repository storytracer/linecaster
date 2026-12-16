"""Falcon OCR on a whole page, through TII's ``falcon-perception`` inference engine (Apache-2.0), in its end-to-end
mode: the full page with the prompt ``Extract the text content from this image.``, no layout detection. The model's
makers recommend this mode for most documents; it is what ``falcon-ocr-1.5`` runs.

The engine uses the library's own pieces and reimplements none of them: ``load_from_hf_export`` reads the weights
and the tokenizer from the catalog's pin (a folder; no code of the model repository runs), ``OCRInferenceEngine`` is
its paged engine for OCR (FlexAttention, ``torch.compile``, a paged KV cache, CUDA graphs for the decode loop), and
a page is one ``Sequence`` with the library's OCR prompt and stop tokens.

**Pages in flight.** The library's engine batches continuously: sequences join and leave a running batch between
steps. The engine here runs the library server's loop in a thread of its own (``run_one_step`` while anything
waits or runs, as ``falcon_perception.server``'s worker does), and a call hands its page to that loop and waits for
it. One call at a time is one page at a time; a server that calls the engine from several threads
(``max_in_flight``) gets the library's batching, one page per request still.

The page's text is the model's, verbatim (the transcription's raw output): the decoded tokens without the stop
tokens, as the library's ``generate_plain`` returns it. The sequence's tokens are the step's
``prompt_tokens`` and ``completion_tokens``; ``finish_reason`` is ``length`` when the page used all of
``max_new_tokens``, else ``stop``. A failed engine step is the error of every page in flight.

**A no-repeat n-gram guard** (``no_repeat_ngram_size``, ``no_repeat_window``; linecaster's addition, the library
has none): the semantics of vLLM's guard for OCR models (``NoRepeatNGramLogitsProcessor``), on the library's
greedy decoding. Before a decode step picks its token, a token is not allowed where it would complete a run of
``no_repeat_ngram_size`` tokens that already stands in the sequence's last ``no_repeat_window`` tokens
(``banned_tokens``). The guard wraps the engine's ``decode_step`` and the library's ``sample_token`` for this
engine's thread (``install_guard``); the prefill step (a page's first token) is not guarded. Without the options the
library decodes as it ships. The page's measurements count the steps where the guard banned a token
(``no_repeat_bans``).

The library is developed on one torch release (its lock) and compiles the model with it; the environment
(``environments/linecaster-falcon.py``) pins that release. On GPUs with little shared memory per multiprocessor
(the library names A40, L40 and RTX 3090/4090) FlexAttention's Triton kernel needs smaller blocks:
``flex_attn_safe``.
"""
from __future__ import annotations

import queue
import threading
from typing import ClassVar, Literal

import numpy as np
from pydantic import BaseModel, ConfigDict, Field

from linecaster.data import Annotator, RawOutput, Source, Transcription
from linecaster.engines.api import hf_snapshot

#: the model's Hugging Face id, the annotator's name
MODEL = "tiiuae/Falcon-OCR"
#: FlexAttention kernel options for GPUs with little shared memory (the library's ``--flex-attn-safe``)
SAFE_KERNEL = {"BLOCK_M": 64, "BLOCK_N": 64, "num_stages": 1}
#: seconds the loop waits for a page when nothing runs
IDLE_WAIT = 0.05


def banned_tokens(ids: list[int], ngram_size: int, window_size: int) -> set[int]:
    """The tokens that would complete a run of ``ngram_size`` tokens which already stands in the last
    ``window_size`` tokens of ``ids`` (the answer so far): vLLM's ``NoRepeatNGramLogitsProcessor``, exactly."""
    if len(ids) < ngram_size:
        return set()
    prefix = tuple(ids[-(ngram_size - 1):]) if ngram_size > 1 else ()
    start, end = max(0, len(ids) - window_size), len(ids) - ngram_size + 1
    return {ids[i + ngram_size - 1] for i in range(start, end) if tuple(ids[i:i + ngram_size - 1]) == prefix}


_GUARD = threading.local()


def guarded_sample_token(sample_token):
    """The library's ``sample_token`` with the guard of the decode step running in this thread (``install_guard``):
    each sequence's banned tokens get a logit of minus infinity before the token is picked."""
    def sample(logits_BV, *args, **kwargs):
        state = getattr(_GUARD, "state", None)
        if state is not None:
            import torch

            sequences, ngram_size, window_size = state
            changed = None
            for b, seq in enumerate(sequences):
                recent = getattr(seq, "_output_ids", [])[-window_size:]
                if len(recent) < ngram_size:
                    continue
                banned = banned_tokens([int(x) for x in torch.stack(recent).tolist()], ngram_size, window_size)
                if banned:
                    if changed is None:
                        changed = logits_BV.clone()
                    changed[b, sorted(banned)] = float("-inf")
                    seq.no_repeat_bans = getattr(seq, "no_repeat_bans", 0) + 1
            if changed is not None:
                logits_BV = changed
        return sample_token(logits_BV, *args, **kwargs)

    sample.guarded = True
    return sample


def install_guard(engine, ngram_size: int, window_size: int) -> None:
    """The no-repeat guard on ``engine`` (the library's paged engine): its ``decode_step`` tells the library's
    ``sample_token`` (wrapped once, ``guarded_sample_token``) which sequences it decodes, in this thread."""
    import falcon_perception.paged_inference as paged

    if not getattr(paged.sample_token, "guarded", False):
        paged.sample_token = guarded_sample_token(paged.sample_token)
    decode = engine.decode_step

    def decode_step(sequences):
        _GUARD.state = (sequences, ngram_size, window_size)
        try:
            return decode(sequences)
        finally:
            _GUARD.state = None

    engine.decode_step = decode_step


class _Page:
    """A page in the engine's loop: its sequence, and what the loop answers the caller with."""

    def __init__(self, sequence):
        self.sequence = sequence
        self.done = threading.Event()
        self.error: BaseException | None = None


class FalconPagedEngine:
    """linecaster engine for the recognition step: a whole page through Falcon OCR on ``falcon-perception``'s paged
    inference engine (end-to-end mode, no layout), the model's text as a text-only transcription. The weights are
    ``weights`` (the catalog's pin of ``tiiuae/Falcon-OCR``)."""

    engine_id: ClassVar[str] = "falcon-perception.recognition.v1"
    step = "recognition"
    capabilities: ClassVar[dict] = {"unit": "page", "produces": ["lines", "text", "markdown"]}

    class Options(BaseModel):
        model_config = ConfigDict(extra="forbid")

        max_new_tokens: int = Field(8192, ge=1, description="the output tokens a page gets at most (the library's "
                                                             "default for OCR)")
        min_image_size: int = Field(64, ge=16, description="the page is scaled up so its longer side is at least "
                                                           "this many pixels (the library's default for OCR)")
        max_image_size: int = Field(1024, ge=64, description="the page is scaled down so its longer side is at most "
                                                             "this many pixels before the model's patches are cut "
                                                             "(the library's OCR default is 1536)")
        dtype: Literal["float32", "bfloat16"] = Field("float32", description="the weights' precision on the GPU (the "
                                                                              "library's default: float32)")
        compile: bool = Field(True, description="torch.compile the model (the library's default; the first page "
                                                "then takes longer)")
        cudagraph: bool = Field(True, description="capture CUDA graphs for the decode loop (the library's default)")
        flex_attn_safe: bool = Field(False, description="smaller FlexAttention kernel blocks, for GPUs with little "
                                                        "shared memory per multiprocessor (A40, L40, RTX 3090/4090)")
        n_pages: int = Field(1536, ge=128, description="pages of the KV cache, 128 tokens each (the library's "
                                                       "default for OCR): the memory the engine reserves for the "
                                                       "pages in flight")
        max_in_flight: int = Field(1, ge=1, description="pages the engine reads at once, in one continuous batch; "
                                                        "the server calls the engine from this many threads")
        device: str = Field("auto", description="auto (the GPU), or a torch device (cuda, cuda:1)")
        no_repeat_ngram_size: int | None = Field(None, ge=2, description="a no-repeat n-gram guard: no token that "
                                                                         "completes a run of this many tokens "
                                                                         "already in the window (vLLM's guard for "
                                                                         "OCR models); none: the library's decoding")
        no_repeat_window: int = Field(128, ge=2, description="the guard's window: the last tokens of the answer it "
                                                             "searches")

    def __init__(self, max_new_tokens: int = 8192, min_image_size: int = 64, max_image_size: int = 1024,
                 dtype: str = "float32", compile: bool = True, cudagraph: bool = True, flex_attn_safe: bool = False,
                 n_pages: int = 1536, max_in_flight: int = 1, device: str = "auto",
                 no_repeat_ngram_size: int | None = None, no_repeat_window: int = 128, weights: dict | None = None):
        o = self.Options(max_new_tokens=max_new_tokens, min_image_size=min_image_size, max_image_size=max_image_size,
                         dtype=dtype, compile=compile, cudagraph=cudagraph, flex_attn_safe=flex_attn_safe,
                         n_pages=n_pages, max_in_flight=max_in_flight, device=device,
                         no_repeat_ngram_size=no_repeat_ngram_size, no_repeat_window=no_repeat_window)
        if o.no_repeat_ngram_size is not None and o.no_repeat_ngram_size > o.no_repeat_window:
            raise ValueError("no_repeat_ngram_size must not be larger than no_repeat_window")
        self.options, self.weights = o, weights
        self.name = MODEL
        self.revision: str | None = weights["revision"] if weights else None
        self.max_in_flight = o.max_in_flight
        self.engine = None
        self.version: str | None = None
        self._inbox: queue.Queue = queue.Queue()
        self._pending: dict[int, _Page] = {}
        self._thread: threading.Thread | None = None
        self._ready = threading.Event()
        self._failed: BaseException | None = None
        self._stop = threading.Event()

    # ------------------------------------------------------------------ the engine's loop
    def load(self) -> None:
        """Starts the engine's thread, which loads the weights, compiles the model, reads one dummy page (the
        library server's warm-up) and then serves pages; returns once it is ready."""
        if self._thread is not None:
            return
        self._thread = threading.Thread(target=self._serve, name="falcon-engine", daemon=True)
        self._thread.start()
        self._ready.wait()
        if self._failed is not None:
            raise RuntimeError(f"falcon-perception's engine did not start: {type(self._failed).__name__}: "
                               f"{self._failed}") from self._failed

    def build(self):
        """The library's OCR engine on the pinned weights (in the engine's thread: it owns the GPU work)."""
        import falcon_perception
        import torch
        from falcon_perception import load_from_hf_export, setup_torch_config
        from falcon_perception.data import ImageProcessor
        from falcon_perception.paged_ocr_inference import OCRInferenceEngine

        o = self.options
        setup_torch_config()
        folder = str(hf_snapshot(self.weights)) if self.weights is not None else None
        model, tokenizer, args = load_from_hf_export(hf_local_dir=folder, hf_model_id=None if folder else MODEL)
        device = torch.device("cuda" if o.device == "auto" else o.device)
        model = model.to(device=device, dtype=getattr(torch, o.dtype))
        if o.compile:
            torch._inductor.config.triton.cudagraphs = False        # as the library's server sets it
            model.compile(mode="default")
        engine = OCRInferenceEngine(
            model, tokenizer, ImageProcessor(patch_size=16, merge_size=1),
            max_batch_size=max(2, o.max_in_flight), max_seq_length=args.max_seq_len, n_pages=o.n_pages,
            capture_cudagraph=o.cudagraph, kernel_options=dict(SAFE_KERNEL) if o.flex_attn_safe else None)
        engine.temperature, engine.top_k = 0.0, None
        if o.no_repeat_ngram_size is not None:
            install_guard(engine, o.no_repeat_ngram_size, o.no_repeat_window)
        self.version = falcon_perception.__version__
        return engine

    def sequence(self, image, max_new_tokens: int | None = None):
        """A page (a Pillow image) as the library's ``Sequence``: its OCR prompt, the page's sizes, its stop tokens."""
        from falcon_perception.paged_inference import SamplingParams, Sequence

        o, e = self.options, self.engine
        seq = Sequence(text=e._make_ocr_prompt("plain"), image=image, min_image_size=o.min_image_size,
                       max_image_size=o.max_image_size, task="ocr")
        seq.sampling_params = SamplingParams(max_new_tokens=max_new_tokens or o.max_new_tokens,
                                             stop_token_ids=e._stop_token_ids())
        return seq

    def _serve(self) -> None:
        import torch
        from PIL import Image

        try:
            with torch.inference_mode():
                self.engine = engine = self.build()
                # the library server's warm-up: one dummy page, so the first real page does not pay for compiling
                engine.generate([self.sequence(Image.new("RGB", (1024, 1024), (128, 128, 128)), max_new_tokens=32)],
                                use_tqdm=False)
                engine.done.clear()
        except BaseException as e:  # noqa: BLE001 - the caller of load() gets it
            self._failed = e
            self._ready.set()
            return
        self._ready.set()
        with torch.inference_mode():
            while not self._stop.is_set():
                self._admit(block=not (engine.running or engine.waiting))
                running, waiting = bool(engine.running), bool(engine.waiting)
                if not (running or waiting):
                    continue
                can_prefill = waiting and bool(engine.paged_kv_cache.free_batch_idx)
                if running or can_prefill:
                    try:
                        engine.run_one_step()
                    except Exception as e:  # noqa: BLE001 - every page in flight fails with it
                        self._fail_all(e)
                        continue
                self._harvest()
                if not running and not can_prefill:
                    self._stop.wait(0.005)

    def _admit(self, block: bool) -> None:
        """Move the pages callers handed over into the engine's waiting queue."""
        try:
            page = self._inbox.get(timeout=IDLE_WAIT) if block else self._inbox.get_nowait()
        except queue.Empty:
            return
        while True:
            self._pending[id(page.sequence)] = page
            self.engine.waiting.append(page.sequence)
            try:
                page = self._inbox.get_nowait()
            except queue.Empty:
                return

    def _harvest(self) -> None:
        engine = self.engine
        while engine.done:
            seq = engine.done.popleft()
            page = self._pending.pop(id(seq), None)
            if page is not None:
                page.done.set()
        if not (engine.running or engine.waiting):                  # the loop's own statistics, never read here
            engine._decode_run_lengths.clear()
            engine._prefill_batch_sizes.clear()
            engine._prefill_token_counts.clear()

    def _fail_all(self, error: BaseException) -> None:
        """A failed step: every page in flight gets the error, and the engine's batch is emptied (as the library
        server's ``_fail_all_pending`` does)."""
        engine = self.engine
        for seq in [*engine.waiting, *engine.running]:
            if seq.batch_idx is not None:
                try:
                    engine._input_pos[seq.batch_idx] = 0
                    engine._rope_pos_t[seq.batch_idx] = 0
                    engine.paged_kv_cache.erase(seq.batch_idx)
                except Exception:  # noqa: BLE001, S110 - best effort, as in the library
                    pass
        engine.waiting.clear()
        engine.running.clear()
        for page in list(self._pending.values()):
            page.error = error
            page.done.set()
        self._pending.clear()

    def close(self) -> None:
        self._stop.set()

    # ------------------------------------------------------------------ a page
    def read(self, image: np.ndarray):
        """The library's finished ``Sequence`` for the page image (an RGB array)."""
        from PIL import Image

        if self.engine is None or self._failed is not None:
            raise RuntimeError("falcon-perception's engine is not loaded")
        page = _Page(self.sequence(Image.fromarray(np.asarray(image, dtype=np.uint8)).convert("RGB")))
        self._inbox.put(page)
        page.done.wait()
        if page.error is not None:
            raise RuntimeError(f"falcon-perception's engine failed on a step: {type(page.error).__name__}: "
                               f"{page.error}") from page.error
        return page.sequence

    def __call__(self, image: np.ndarray, transcription: Transcription, **params) -> Transcription:
        seq = self.read(image)
        text = self.engine._decode_seq_text(seq)
        stops = set(seq.sampling_params.stop_token_ids or ())
        ids = seq.output_ids.tolist()
        stopped = bool(ids) and int(ids[-1]) in stops
        capped = not stopped and seq.output_length >= seq.sampling_params.max_new_tokens
        stats = seq.stats
        bans = getattr(seq, "no_repeat_bans", 0) if self.options.no_repeat_ngram_size is not None else None
        return self.transcription(text, int(seq.input_length), int(seq.output_length), "length" if capped else "stop",
                                  transcription, batch=(stats.decode_batch_sum / stats.decode_steps
                                                        if stats.decode_steps else None), bans=bans)

    def transcription(self, text: str, prompt_tokens: int | None, completion_tokens: int | None, finish: str,
                      given: Transcription | None = None, batch: float | None = None,
                      bans: int | None = None) -> Transcription:
        """A text-only transcription of the model's ``text``, made anew for ``given`` (the one the engine was called
        with, whose source it keeps): ``text`` verbatim as its raw output, one line per text line."""
        o = self.options
        source = given.source.model_copy(deep=True) if given is not None else Source()
        source.format = source.format or "text"
        extensions = {} if batch is None else {"falcon__decode_batch": round(float(batch), 2)}
        t = Transcription(source=source, **extensions)
        settings = o.model_dump(mode="json", exclude={"device", "max_in_flight", "n_pages"})
        measurements = {"prompt_tokens": prompt_tokens, "completion_tokens": completion_tokens,
                        "finish_reason": finish}
        if bans is not None:
            measurements["no_repeat_bans"] = bans
        a = t.add_annotator(Annotator(kind="model", step=self.step, name=self.name, engine=self.engine_id,
                                      revision=self.revision,
                                      backend=f"falcon-perception {self.version} (paged engine, torch)",
                                      settings={"mode": "ocr_plain", **settings}, measurements=measurements))
        out = t.add_output(RawOutput(annotator=a, content=text, finish_reason=finish, prompt_tokens=prompt_tokens,
                                     completion_tokens=completion_tokens))
        ids = []
        for i, line_text in enumerate(text.split("\n")):
            line = t.add_line(a, f"l{i}", output=out)
            t.read(a, line, line_text, output=out)
            ids.append(line.id)
        t.add_order(a, lines=ids)
        return t
