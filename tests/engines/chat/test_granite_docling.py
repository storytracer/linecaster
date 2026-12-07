"""The Granite Docling V2 spec: request and serve flags after the model card and the reference script, and the
DocLang answer read into regions, lines, tables and formulas."""
from __future__ import annotations

import base64
import io

import pytest
from PIL import Image

from linecaster.components.servers.serve import VLMServer
from linecaster.engines.chat import chat_model
from linecaster.engines.chat.granite_docling import EXTENSION, GRID

MODEL = "ibm-granite/granite-docling-v2-2b"


def loc(x1: int, y1: int, x2: int, y2: int) -> str:
    return "".join(f'<location value="{v}"/>' for v in (x1, y1, x2, y2))


#: a page as the model writes one (written for this test): a running head, a heading, text with an inline formula,
#: a list, a table with a header row and a merged cell, a display formula, two pictures, a footnote, a stamp
DOCLANG = (
    "<doclang>"
    f'<page_header><layer value="furniture"/>{loc(200, 20, 300, 30)}APPENDIX</page_header>'
    f'<heading level="2">{loc(100, 50, 400, 70)}On the Orphean Warbler</heading>'
    f"<text>{loc(50, 80, 460, 120)}It weighed <formula>\\frac{{3}}{{4}}</formula> of an ounce.</text>"
    f"<list><ldiv><marker>•</marker></ldiv>{loc(60, 130, 460, 140)}one egg<ldiv/>{loc(60, 142, 460, 152)}two nests</list>"
    f"<table>{loc(50, 160, 460, 220)}<ched/>Species<ched/>Seen<lcel/><nl/><fcel/>Warbler<fcel/>1<fcel/>2<nl/></table>"
    f"<formula>{loc(150, 230, 350, 250)}a^2+b^2=c^2</formula>"
    f'<picture><label value="natural_image"/>{loc(50, 260, 460, 400)}</picture>'
    f'<picture><label value="other"/><layer value="background"/>{loc(400, 10, 500, 40)}</picture>'
    f"<footnote>{loc(50, 410, 460, 430)}* Shot in May.</footnote>"
    f'<text><layer value="furniture"/>{loc(180, 480, 330, 500)}LIBRARY</text>'
    "</doclang>")


def image(w: int, h: int, fmt: str = "WEBP") -> bytes:
    buf = io.BytesIO()
    Image.new("L", (w, h), 200).save(buf, format=fmt)
    return buf.getvalue()


def completion(content, finish="stop"):
    return {"choices": [{"message": {"role": "assistant", "content": content}, "finish_reason": finish}],
            "usage": {"prompt_tokens": 3400, "completion_tokens": 300}}


@pytest.mark.parametrize("size, expected", [((3000, 4000), (1536, 2048)), ((800, 600), (800, 600))])
def test_request_is_image_then_prompt_png_downscaled_only(size, expected):
    b = chat_model(MODEL).request(image(*size))
    image_part, text_part = b["messages"][0]["content"]
    assert text_part == {"type": "text", "text": "<doclang>"}
    url = image_part["image_url"]["url"]
    assert url.startswith("data:image/png;base64,")
    im = Image.open(io.BytesIO(base64.b64decode(url.split(",", 1)[1])))
    assert im.format == "PNG" and im.mode == "RGB" and im.size == expected
    assert (b["temperature"], b["max_tokens"], b["skip_special_tokens"]) == (0.0, 16384, False)
    assert "mm_processor_kwargs" not in b                         # the 2B model has one route


def test_the_500m_preset_names_its_route_with_every_request():
    spec = chat_model("granite-docling-v2-500m")
    b = spec.request(image(800, 600))
    assert b["mm_processor_kwargs"] == {"fine_route": True} and spec.settings()["fine_route"] is True
    assert "--trust-request-mm-kwargs" in spec.vllm_args(0.8)
    assert "--trust-request-mm-kwargs" not in chat_model(MODEL).vllm_args(0.8)


def test_serve_args_and_server_match_the_card():
    spec = chat_model("granite-docling-v2-2b")
    args = spec.vllm_args(0.8)
    assert args[:2] == ["--revision", "1a542535d21bf6cc423f9b0fa96e94641b65217a"]
    assert args[args.index("--model-impl") + 1] == "transformers"
    assert args[args.index("--max-model-len") + 1] == "32768"
    assert args[args.index("--speculative-config") + 1] == '{"method": "mtp", "num_speculative_tokens": 3}'
    assert VLMServer(spec, port=8123).command()[:3] == ["vllm", "serve", MODEL]
    (packages,) = spec.server_packages()                           # the build that has the model, and its transformers
    assert "vllm==0.34.1rc1.dev394+g74fe4c1b3" in packages and "transformers==5.23.0" in packages
    assert spec.server_version == "0.34.0" and spec.server_env["VLLM_USE_DEEP_GEMM"] == "0"


def test_parse_reads_doclang_into_regions_lines_tables_and_formulas():
    pytest.importorskip("docling_core")                    # the docling extra
    spec = chat_model("granite-docling-v2-2b")
    t = spec.parse(completion(DOCLANG), backend="served x")
    assert t.outputs[0].content == DOCLANG                               # verbatim
    g = getattr(t, EXTENSION)
    assert (g["blocks"], g["missing"], g["truncated"], g["error"], g["coordinates"]) == (11, False, False, None, "0-512")
    roles = [t.role(r.id) for r in t.ordered_regions()]
    assert roles == ["header", "heading", "paragraph", "list_item", "list_item", "table", "formula", "picture",
                     "picture", "footnote", "footer"]
    by_role = {t.role(r.id): r for r in t.regions}
    assert by_role["heading"].box == [100.0, 50.0, 300.0, 20.0] and t.heading_level(by_role["heading"].id) == 1
    text = {t.role(t.region_of(ln)): t.text_of(ln) for ln in t.lines}
    assert text["paragraph"] == "It weighed $\\frac{3}{4}$ of an ounce."
    assert [t.text_of(ln) for ln in t.lines if t.role(t.region_of(ln)) == "list_item"] == ["• one egg", "two nests"]
    assert text["footnote"] == "* Shot in May." and text["header"] == "APPENDIX" and text["footer"] == "LIBRARY"
    # an inline formula is a Formula on its span, the display formula one of its region
    inline, display = sorted(t.formulas, key=lambda f: "[" not in f.target)
    line = next(ln for ln in t.lines if t.role(t.region_of(ln)) == "paragraph")
    assert inline.target == f"{line.id}[11:24]" and inline.latex == "\\frac{3}{4}"
    assert text["paragraph"][11:24] == "$\\frac{3}{4}$"
    assert display.target == by_role["formula"].id and display.latex == "a^2+b^2=c^2" == text["formula"]
    (table,) = t.tables
    assert (table.num_rows, table.num_cols, table.target) == (2, 3, by_role["table"].id)
    seen = next(c for c in table.cells if c.text == "Seen")
    assert seen.column_header and (seen.start_col, seen.end_col) == (1, 3)          # the merged header cell
    assert text["table"] == "Species Seen Warbler 1 2"
    # pictures: no lines, the model's class; the layer where it is not the label's
    classes = {c.target: c.value for c in t.classifications if c.scheme == "picture_class"}
    pictures = [r for r in t.regions if t.role(r.id) == "picture"]
    assert [classes[r.id] for r in pictures] == ["natural_image", "other"]
    assert [getattr(r, "granite_docling__layer", None) for r in pictures] == [None, "background"]
    assert getattr(by_role["footer"], "granite_docling__layer") == "furniture" and by_role["footer"].label == "text"
    assert not any(t.region_of(ln) in {r.id for r in pictures} for ln in t.lines)

    placed = spec.place(t, 1024, 2048)                                   # the 512 grid on a 1024 x 2048 page
    assert placed.regions[1].box == [200.0, 200.0, 600.0, 80.0] and getattr(placed, EXTENSION)["coordinates"] == "page"
    assert (placed.source.image_width, placed.source.image_height) == (1024, 2048)
    assert spec.place(placed, 1024, 2048).regions[1].box == [200.0, 200.0, 600.0, 80.0]      # once
    assert spec.grounding(t)["blocks"] == 11


def test_a_completion_cut_off_is_read_up_to_its_last_complete_element():
    pytest.importorskip("docling_core")
    spec = chat_model("granite-docling-v2-2b")
    cut = DOCLANG[:DOCLANG.index("<formula><location") + 40]             # stops inside the display formula
    t = spec.parse(completion(cut, finish="length"), backend="served x")
    g = getattr(t, EXTENSION)
    assert g["truncated"] and g["cut"] > 0 and g["error"] is None and g["blocks"] == 6
    assert [t.role(r.id) for r in t.regions][-1] == "table" and t.outputs[0].content == cut


def test_a_completion_that_is_not_doclang_stays_text():
    pytest.importorskip("docling_core")
    spec = chat_model("granite-docling-v2-2b")
    t = spec.parse(completion("no markup\nat all <text>"), backend="served x")
    g = getattr(t, EXTENSION)
    assert g["error"] and g["missing"] and g["coordinates"] is None and not t.regions
    assert t.text == "no markup\nat all <text>"
    assert spec.place(t, 100, 100) is t and GRID == 512
