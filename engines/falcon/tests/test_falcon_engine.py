"""linecaster-falcon: the engine's conformance (``linecaster.testing.check_engine``, with the pinned weights, on a
GPU) and, without the model, its loop: pages handed to the library's engine, read at once and answered, a failed
step the error of every page in flight. Run in an environment with the package (the test command:
``uv run tests/test_falcon_engine_catalog.py engines/falcon/tests``)."""
import threading
from collections import deque
from types import SimpleNamespace

import numpy as np
import pytest

from linecaster.engines.api import weights_of
from linecaster.testing import check_engine, sample_page
from linecaster_falcon import FalconPagedEngine

PIN = "d259a7fb747f84ad0e699e74eeca90b35f318e9c"


@pytest.mark.gpu
@pytest.mark.network
def test_conformance_on_the_gpu():
    out = check_engine(FalconPagedEngine, options={"weights": weights_of("falcon-ocr", PIN), "n_pages": 256})
    a = out.annotators[0]
    assert out.outputs[0].content == out.text and a.revision == PIN
    assert a.measurements["finish_reason"] == "stop" and a.measurements["completion_tokens"] > 0
    assert a.settings["mode"] == "ocr_plain" and a.settings["max_image_size"] == 1024


class _Library:
    """A stand-in for the library's paged engine: every step moves the waiting sequences into the batch, then each
    running sequence gets one token (once ``together`` sequences run at once); a sequence is done after ``steps``
    tokens. It notes the largest batch."""

    def __init__(self, steps: int = 3, fail_at: int | None = None, together: int = 1):
        self.waiting, self.running, self.done = deque(), deque(), deque()
        self.paged_kv_cache = SimpleNamespace(free_batch_idx=[0], erase=lambda i: None)
        self._input_pos, self._rope_pos_t = {}, {}
        self._decode_run_lengths, self._prefill_batch_sizes, self._prefill_token_counts = [], [], []
        self.steps, self.fail_at, self.calls, self.largest, self.together = steps, fail_at, 0, 0, together

    @staticmethod
    def _make_ocr_prompt(category="plain"):
        return "<|image|>read\n<|OCR_PLAIN|>"

    def _stop_token_ids(self):
        return [1]

    def _decode_seq_text(self, seq):
        return f"page {seq.pil_image.size[0]}x{seq.pil_image.size[1]}\nline two"

    def generate(self, sequences, use_tqdm=False):
        self.done.extend(sequences)

    def run_one_step(self):
        self.calls += 1
        if self.fail_at is not None and self.calls >= self.fail_at:
            raise RuntimeError("out of memory")
        while self.waiting:
            seq = self.waiting.popleft()
            seq.batch_idx, seq.tokens = None, 0
            self.running.append(seq)
        self.largest = max(self.largest, len(self.running))
        if len(self.running) < self.together:               # the batch is not full yet: nothing is decoded
            return
        import torch

        for seq in list(self.running):
            seq.tokens += 1
            if seq.tokens >= self.steps:
                self.running.remove(seq)
                seq.input_ids = [0] * 7
                seq._output_ids = [torch.tensor(5)] * (self.steps - 1) + [torch.tensor(1)]     # ends on a stop token
                self.done.append(seq)


def _engine(library, monkeypatch, **options) -> FalconPagedEngine:
    pytest.importorskip("falcon_perception")
    engine = FalconPagedEngine(**options)
    monkeypatch.setattr(engine, "build", lambda: (setattr(engine, "version", "test"), library)[1])
    engine.load()
    return engine


def test_a_page_goes_through_the_library_s_loop(monkeypatch):
    library = _Library()
    engine = _engine(library, monkeypatch)
    try:
        out = engine(np.asarray(sample_page().convert("RGB")), None)
        assert out.text == "page 800x400\nline two" == out.outputs[0].content
        a = out.annotators[0]
        assert (a.engine, a.name, a.backend) == ("falcon-perception.recognition.v1", "tiiuae/Falcon-OCR",
                                                "falcon-perception test (paged engine, torch)")
        assert a.measurements["finish_reason"] == "stop" == out.outputs[0].finish_reason
        assert a.measurements["completion_tokens"] == 3 == out.outputs[0].completion_tokens
        assert a.settings["max_image_size"] == 1024 and "max_in_flight" not in a.settings
        assert not library._decode_run_lengths and not engine._pending
    finally:
        engine.close()


def test_pages_handed_over_together_are_read_in_one_batch(monkeypatch):
    library = _Library(steps=3, together=4)                # no page is done before all four are in the batch
    engine = _engine(library, monkeypatch, max_in_flight=4)
    image = np.asarray(sample_page().convert("RGB"))
    results, errors = [], []

    def read():
        try:
            results.append(engine(image, None).text)
        except Exception as e:  # noqa: BLE001
            errors.append(e)

    try:
        threads = [threading.Thread(target=read) for _ in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(30)
        assert not errors and len(results) == 4 and len(set(results)) == 1
        assert library.largest == 4 == engine.max_in_flight               # the library batched them
    finally:
        engine.close()


def test_a_failed_step_is_the_error_of_every_page_in_flight_and_the_engine_reads_on(monkeypatch):
    library = _Library(steps=3, fail_at=2)
    engine = _engine(library, monkeypatch)
    image = np.asarray(sample_page().convert("RGB"))
    try:
        with pytest.raises(RuntimeError, match="failed on a step: RuntimeError: out of memory"):
            engine(image, None)
        assert not library.waiting and not library.running and not engine._pending
        library.fail_at = None
        assert engine(image, None).text.startswith("page 800x400")          # the next page is read
    finally:
        engine.close()


def test_a_page_that_used_all_its_tokens_is_cut_off():
    engine = FalconPagedEngine(max_new_tokens=5)
    engine.version = "test"
    t = engine.transcription("a\nb", 100, 5, "length")
    assert t.outputs[0].finish_reason == "length" and t.text == "a\nb" and len(t.lines) == 2
    assert t.annotators[0].measurements == {"prompt_tokens": 100, "completion_tokens": 5, "finish_reason": "length"}
    with pytest.raises(RuntimeError, match="not loaded"):
        engine.read(np.zeros((4, 4, 3), dtype=np.uint8))


# ---------------------------------------------------------------------------- the no-repeat guard
from linecaster_falcon.recognizer import banned_tokens, install_guard  # noqa: E402


def test_banned_tokens_are_vllms_no_repeat_ngram_rule():
    # "A B C A B" with n=3: the prefix (A, B) stood before, followed by C, so C may not come again
    assert banned_tokens([1, 2, 3, 1, 2], 3, 128) == {3}
    assert banned_tokens([1, 2, 3, 1, 4], 3, 128) == set()
    assert banned_tokens([1, 2], 3, 128) == set()
    # the window: the earlier run is out of reach of a window of 4
    assert banned_tokens([1, 2, 3, 9, 9, 9, 1, 2], 3, 4) == set()
    assert banned_tokens([1, 2, 3, 9, 9, 9, 1, 2], 3, 8) == {3}


def test_a_written_loop_cannot_go_round_again():
    # a map's labels read again and again (each character a token here): once a whole round of the loop stands in
    # the window, the guard bans the character that would carry the loop on, and only that one
    unit = [ord(c) for c in "Fort Santiago\n\nFort de la Marcade\n\n"]
    answer = unit * 3
    n = 35
    expected = answer[len(answer) - len(unit)]                     # what came after the same 34 characters before
    assert banned_tokens(answer[:-1], n, 128) == {answer[-1]}
    assert banned_tokens(answer, n, 128) == {expected}
    assert banned_tokens(answer, n, 20) == set()                    # a window shorter than the loop sees no run


def test_the_guard_bans_on_the_engines_decode_step():
    torch = pytest.importorskip("torch")
    paged = pytest.importorskip("falcon_perception.paged_inference")

    class Engine:
        def decode_step(self, sequences):
            logits = torch.zeros(len(sequences), 8)
            logits[:, 3] = 5.0                           # the model wants token 3 for every sequence
            token, _, _ = paged.sample_token(logits, temperature=0.0)
            return token.squeeze(-1).tolist()

    looping = SimpleNamespace(_output_ids=[torch.tensor(t) for t in [1, 2, 3, 1, 2]])
    fresh = SimpleNamespace(_output_ids=[torch.tensor(t) for t in [5, 6, 7, 1, 2]])
    engine = Engine()
    assert engine.decode_step([looping, fresh]) == [3, 3]          # unguarded: the loop goes on
    install_guard(engine, 3, 128)
    assert engine.decode_step([looping, fresh]) == [0, 3]          # guarded: the loop's next token is banned
    assert looping.no_repeat_bans == 1 and not hasattr(fresh, "no_repeat_bans")
    assert Engine().decode_step([looping]) == [3]                   # another engine, without the guard: unchanged


def test_the_guard_needs_a_window_at_least_its_ngram():
    with pytest.raises(ValueError, match="no_repeat_window"):
        FalconPagedEngine(no_repeat_ngram_size=200, no_repeat_window=128)
    assert FalconPagedEngine(no_repeat_ngram_size=35).options.no_repeat_window == 128
