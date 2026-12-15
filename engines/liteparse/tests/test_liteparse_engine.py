"""linecaster-liteparse: the engine's conformance (with the pinned models) and its settings. Run in an environment
with the package (``uv run tests/test_cpu_page_engines_catalog.py engines/liteparse/tests``)."""
import pytest

from linecaster.engines.api import weights_of
from linecaster.testing import check_engine
from linecaster_liteparse import LiteParseEngine


@pytest.mark.network
def test_conformance():
    out = check_engine(LiteParseEngine, options={"weights": weights_of("ocria-nano")})
    assert "species" in out.text and out.outputs[0].content == out.text
    assert "ocria-nano 1.5.1" in out.annotators[0].backend


def test_the_settings_are_liteparse_s_but_the_backend_the_output_and_the_workers():
    s = LiteParseEngine().settings()
    assert s == {"ocr_enabled": True, "ocr_backend": "ocria-nano", "output_format": "markdown",
                 "keep_headers_footers": False, "ocr_failure_fatal": True, "num_workers": 1, "quiet": True}
    with pytest.raises(ValueError, match="not 'ocria-nano'"):
        LiteParseEngine(weights=weights_of("indra-tiny"))


def test_the_markdown_is_the_text_verbatim():
    t = LiteParseEngine().transcription("# A\n\nline two")
    assert t.text == "# A\n\nline two" and t.outputs[0].format == "markdown" and len(t.lines) == 3
