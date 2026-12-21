"""linecaster-oxr: the makers' pipeline in the engine's process. Without a GPU the two models are stand-ins (a
layout application that answers with fixed boxes, a server that answers each region request by its prompt), and
everything between them is the makers' code: the layout client and its in-process transport, the crops, the
requests, the assembly. The engine's call on the real models needs a vLLM server with the checkpoint and a GPU:
NOTES.md has the check against the makers' image. Run in an environment with the package
(``uv run tests/test_oxr_engine_catalog.py engines/oxr/tests``)."""
import base64
import io
import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import numpy as np
import pytest
from PIL import Image

from linecaster.data import Source, Transcription
from linecaster.testing import sample_page
from linecaster_oxr import OxrRecognitionEngine, source
from linecaster_oxr.pipeline import FILE_NAME, picture_boxes, picture_link, png

pytest.importorskip("oxr")

PIN = "c708407f9d2b4df658f2543d9132b62bb7221df4"
WEIGHTS = {"model": "oxr-1.0", "revision": PIN, "source": {"type": "huggingface", "ref": "SoMarkAI/OXR-1.0"}}
MARKDOWN = ("# THE BIRDS\n\nA paragraph\nin two lines.\n\n![](outputs/page/imgs/0_2.png)\n\n"
            "<table><tr><td>4</td></tr></table>")
BLOCKS = {"pages": [{"page_num": 0, "page_size": {"w": 800, "h": 400}, "blocks": [
    {"idx": 0, "type": "Title", "bbox": [10, 10, 790, 40], "content": "# THE BIRDS", "format": "markdown"},
    {"idx": 1, "type": "Text", "bbox": [10, 50, 790, 120], "content": "A paragraph\nin two lines.", "format": "text"},
    {"idx": 2, "type": "Picture", "bbox": [10, 130, 400, 300], "content": "![](outputs/page/imgs/0_2.png)",
     "format": "markdown"},
    {"idx": 3, "type": "Table", "bbox": [10, 310, 790, 390], "content": "<table><tr><td>4</td></tr></table>",
     "format": "html"}]}]}
#: the layout stand-in's answer for the sample page (800 x 400), in the layout model's classes: a page header (5), a
#: title (7), a text (3) and a picture (6), and a text below the pipeline's score threshold
LAYOUT = {"labels": [[5, 7, 3, 6, 3]],
          "boxes": [[[300, 2, 500, 18], [40, 30, 760, 80], [40, 100, 760, 220], [40, 240, 400, 380],
                     [500, 300, 700, 380]]],
          "scores": [[0.9, 0.95, 0.9, 0.8, 0.2]]}


@pytest.fixture
def pipeline_settings():
    """The makers' settings, a singleton of their package, as they were before the test."""
    from oxr.config.settings import settings

    before = settings.model_dump()
    yield settings
    for section in ("layout_analyze_model", "oxr_model", "pipeline"):
        for name, value in before[section].items():
            setattr(getattr(settings, section), name, value)


class _Model(ThreadingHTTPServer):
    """A stand-in for the vLLM server: ``/v1/models`` names what it serves, ``/v1/chat/completions`` answers with
    the size of the region's image and keeps every request."""

    def __init__(self, served: str = "SoMarkAI/OXR-1.0"):
        self.served, self.requests = served, []

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def _answer(self, body: dict):
                data = json.dumps(body).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                self._answer({"object": "list", "data": [{"id": self.server.served, "object": "model"}]})

            def do_POST(self):
                request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                self.server.requests.append(request)
                image, text = request["messages"][0]["content"]
                data = base64.b64decode(image["image_url"]["url"].removeprefix("data:image/png;base64,"))
                width, height = Image.open(io.BytesIO(data)).size
                self._answer({"id": "x", "object": "chat.completion", "created": 0, "model": request["model"],
                              "choices": [{"index": 0, "finish_reason": "stop",
                                           "message": {"role": "assistant", "content": f"region {width}x{height}"}}],
                              "usage": {"prompt_tokens": 9, "completion_tokens": 3, "total_tokens": 12}})

        super().__init__(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.serve_forever, daemon=True).start()

    @property
    def endpoint(self) -> str:
        return f"http://127.0.0.1:{self.server_address[1]}/v1"


def _layout_app(seen: list):
    """A stand-in for the makers' layout service: its route and its answer's shape, fixed boxes."""
    from fastapi import FastAPI, File, UploadFile

    app = FastAPI()

    @app.post("/inference")
    async def inference(images: list[UploadFile] = File(...)):
        for image in images:
            seen.append((image.filename, Image.open(io.BytesIO(await image.read())).size))
        return {"status": "success", "params": {}, "data": LAYOUT}

    return app


@pytest.fixture
def served(pipeline_settings, tmp_path, monkeypatch):
    """An engine on the two stand-ins, in an empty working folder: ``(engine, model server, layout requests)``."""
    monkeypatch.chdir(tmp_path)
    model, seen = _Model(), []
    engine = OxrRecognitionEngine(endpoint=model.endpoint, weights=WEIGHTS)
    engine.version = "test"
    engine.start(app=_layout_app(seen))
    try:
        yield engine, model, seen
    finally:
        engine.close()
        model.shutdown()
        model.server_close()


def test_a_page_goes_through_the_makers_pipeline(served, tmp_path):
    engine, model, seen = served
    engine.served()                                                       # the server names the pin's id
    page = np.asarray(sample_page().convert("RGB"))
    t = engine(page, Transcription(source=Source(kind="produced")))
    # the layout request: the makers' client, in this process, one PNG of the page at its own size
    assert seen == [("page-0.png", (800, 400))]
    # the model's requests: the reading order of the page (16 tokens for three blocks; the stand-in's answer is no
    # order, so the pipeline asks its two times and then orders the blocks itself), and one per region it keeps
    # (the header and the box below the threshold are dropped, the picture is not read)
    regions = [r for r in model.requests
               if r["messages"][0]["content"][1]["text"] == "Recognize the content of the image."]
    order = [r for r in model.requests if r not in regions]
    assert len(regions) == 2 and len(order) == 2 and {r["max_tokens"] for r in order} == {16}
    for r in regions:
        assert (r["model"], r["temperature"], r["top_p"], r["max_tokens"], r["repetition_penalty"]) == (
            "SoMarkAI/OXR-1.0", 0.0, 1.0, 8192, 1.0)
        assert [part["type"] for part in r["messages"][0]["content"]] == ["image_url", "text"]
    # the makers' assembly, verbatim; the picture's link is in the Markdown and not in the text
    assert t.outputs[0].content == "# region 720x50\n\nregion 720x120\n\n![](outputs/page/imgs/0_3.png)\n"
    assert t.text == "# region 720x50\n\nregion 720x120\n"
    blocks = t.oxr__blocks_json["pages"][0]
    assert blocks["page_size"] == {"w": 800, "h": 400}
    assert [(b["type"], b["bbox"]) for b in blocks["blocks"]] == [
        ("Title", [40, 30, 760, 80]), ("Text", [40, 100, 760, 220]), ("Picture", [40, 240, 400, 380])]
    picture = next(r for r in t.regions if t.role(r.id) == "picture")
    assert picture.box == [40.0, 240.0, 360.0, 140.0]                     # x, y, width, height
    assert t.oxr__warnings == [] and isinstance(t.oxr__processing_ms, int)
    assert list(tmp_path.iterdir()) == []                                 # nothing written to the working folder


def test_a_server_that_serves_another_name_stops_the_load(pipeline_settings):
    model = _Model(served="oxr")
    try:
        with pytest.raises(ConnectionError, match=r"serves \['oxr'\], not 'SoMarkAI/OXR-1.0'"):
            OxrRecognitionEngine(endpoint=model.endpoint, weights=WEIGHTS).served()
    finally:
        model.shutdown()
        model.server_close()
    with pytest.raises(ConnectionError, match="no vLLM server answers"):
        OxrRecognitionEngine(endpoint="http://127.0.0.1:9/v1").served()


def test_a_region_the_model_cannot_read_is_the_page_s_error(served):
    engine, model, _ = served
    model.shutdown()
    model.server_close()                                                  # the model's server is gone
    with pytest.raises(Exception, match="(?i)connect|failed|error"):
        engine(np.asarray(sample_page().convert("RGB")), None)


def test_only_where_the_models_are_differs_from_the_makers_settings(pipeline_settings):
    from oxr.config.settings import Settings

    engine = OxrRecognitionEngine(endpoint="http://127.0.0.1:8123/v1/", weights=WEIGHTS)
    engine.configure()
    ours, makers = pipeline_settings.model_dump(), Settings().model_dump()
    assert ours["oxr_model"].pop("url") == "http://127.0.0.1:8123/v1" and makers["oxr_model"].pop("url") is None
    assert ours["oxr_model"].pop("model_name") == "SoMarkAI/OXR-1.0" == engine.served_name
    assert makers["oxr_model"].pop("model_name") == "oxr"
    assert ours["layout_analyze_model"].pop("url").startswith("http://")
    assert makers["layout_analyze_model"].pop("url") is None
    assert ours == makers
    assert (makers["oxr_model"]["max_tokens"], makers["oxr_model"]["max_concurrency"]) == (8192, 16)


def test_the_request_is_the_route_s_without_options():
    from oxr.server.routes import DEFAULT_ELEMENT_FORMATS

    o = OxrRecognitionEngine().request_options()
    assert (o.output_formats, o.keep_header_footer, o.model_options, o.warnings) == (
        ["markdown", "json"], False, {}, [])
    assert o.element_formats == DEFAULT_ELEMENT_FORMATS
    assert OxrRecognitionEngine(output_formats=["markdown"]).request_options().output_formats == ["markdown"]
    for formats in (["json"], ["markdown", "zip"], []):
        with pytest.raises(ValueError, match="output_formats"):
            OxrRecognitionEngine(output_formats=formats)
    with pytest.raises(ValueError, match="device"):
        OxrRecognitionEngine(device="cuda:1")


def test_the_picture_link_is_the_makers_and_no_file_is_written(tmp_path, monkeypatch, pipeline_settings):
    from oxr.pipeline.models import Block, BlockType, ContentFormat
    from oxr.pipeline.postprocess.picture_postprocess import postprocess_picture

    crop = np.zeros((20, 30, 3), dtype=np.uint8)

    def block():
        return Block(idx=13, type=BlockType.PICTURE, bbox=[1, 2, 31, 22], content="", format=ContentFormat.TEXT)

    (tmp_path / "makers").mkdir()
    (tmp_path / "ours").mkdir()
    monkeypatch.chdir(tmp_path / "makers")
    theirs = postprocess_picture(block(), crop, FILE_NAME, 0)
    assert os.path.isfile("outputs/page/imgs/0_13.png")                   # the file the makers' step writes
    monkeypatch.chdir(tmp_path / "ours")
    ours = picture_link(block(), crop, FILE_NAME, 0)
    assert (ours.content, ours.format) == (theirs.content, theirs.format) == ("![](outputs/page/imgs/0_13.png)",
                                                                             ContentFormat.MARKDOWN)
    assert list((tmp_path / "ours").iterdir()) == []
    for name, page in (("a/b/scan.0001.tif", 3), ("page", 0)):
        assert picture_link(block(), crop, name, page).content == postprocess_picture(block(), crop, name, page).content


def test_the_answer_becomes_the_page_s_transcription():
    engine = OxrRecognitionEngine(endpoint="http://127.0.0.1:8123/v1", weights=WEIGHTS)
    engine.version = "0.1.0"
    given = Transcription(source=Source(kind="produced"))
    t = engine.transcription({"markdown": MARKDOWN, "json": BLOCKS}, given, warnings=["w"], processing_ms=1234)
    assert t is not given and (t.source.kind, t.source.format) == ("produced", "text")
    assert t.outputs[0].content == MARKDOWN                                       # verbatim
    assert "outputs/page" not in t.text and "THE BIRDS" in t.text and "<table>" in t.text
    pictures = [r for r in t.regions if t.role(r.id) == "picture"]
    assert [r.box for r in pictures] == [[10.0, 130.0, 390.0, 170.0]]                # x, y, width, height
    assert not [ln for ln in t.lines if ln.region == pictures[0].id]
    assert (t.oxr__blocks_json, t.oxr__warnings, t.oxr__processing_ms) == (BLOCKS, ["w"], 1234)
    a = t.annotators[0]
    assert (a.engine, a.name, a.revision, a.step) == ("oxr.recognition.v2", "SoMarkAI/OXR-1.0", PIN, "recognition")
    assert a.backend == "somark-oxr 0.1.0 (vLLM http://127.0.0.1:8123/v1)"
    assert a.settings == {"pipeline": f"github.com/SoMarkAI/OXR@{source.COMMIT}",
                          "output_formats": ["markdown", "json"], "layout": "layout_analysis/last.pth",
                          "layout_device": "cuda"}
    with pytest.raises(ValueError, match="without markdown"):
        engine.transcription({"json": BLOCKS})
    assert picture_boxes(BLOCKS) == {"![](outputs/page/imgs/0_2.png)": [10.0, 130.0, 400.0, 300.0]}
    assert picture_boxes(None) == {} and picture_boxes({"pages": [{"blocks": [{"content": 3}]}]}) == {}


def test_the_page_is_sent_lossless_at_its_own_size():
    page = np.asarray(sample_page().convert("RGB"))
    data = png(page)
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    assert np.array_equal(np.asarray(Image.open(io.BytesIO(data)).convert("RGB")), page)


def test_an_engine_that_is_not_loaded_says_so():
    with pytest.raises(RuntimeError, match="not loaded"):
        OxrRecognitionEngine().read(np.zeros((4, 4, 3), dtype=np.uint8))
