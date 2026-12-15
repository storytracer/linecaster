"""linecaster-tesseract: the engine's conformance (``linecaster.testing.check_engine``) and its own helpers. Run in
an environment with the package (README: the test command)."""
import numpy as np
import pytest

from linecaster.engines.api import weights_of
from linecaster.testing import check_engine
from linecaster_tesseract import TesseractPageEngine, TesseractRecognitionEngine
from linecaster_tesseract import models as tess
from linecaster_tesseract.recognizer import crop_line


@pytest.mark.network
def test_conformance():
    out = check_engine(TesseractRecognitionEngine, options={"weights": weights_of("tessdata-best"), "lang": "eng"})
    assert [ln.reading.text for ln in out.lines][0].startswith("The species")
    assert all(w.confidence is not None for ln in out.lines for w in ln.reading.words)


def test_the_data_is_the_catalog_pin():
    td = tess.tessdata("fast")
    assert td.model == "tessdata-fast" and td.commit == weights_of("tessdata-fast")["revision"]
    assert td.repo == "tesseract-ocr/tessdata_fast" and "eng.traineddata" in td.files
    with pytest.raises(ValueError, match="comes from a GitHub repository"):
        tess.Tessdata.of({**weights_of("tessdata-fast"), "source": {"kind": "hf", "ref": "x/y"}})


def test_strict_data_accepts_only_pinned_languages(tmp_path, monkeypatch):
    monkeypatch.setenv("LINECASTER_CACHE", str(tmp_path))
    with pytest.raises(ValueError, match="is not pinned"):
        tess.tessdata_dir("klingon", "best", download=False, strict=True)
    with pytest.raises(FileNotFoundError):                   # not in this (empty) cache, and no download
        tess.tessdata_dir("eng", "best", download=False)


def test_a_line_crop_is_white_outside_the_polygon():
    image = np.zeros((50, 100), dtype=np.uint8)
    crop, dx, dy = crop_line(image, [[10, 10], [60, 10], [60, 20], [10, 20]], pad=2)
    assert (dx, dy) == (8, 8) and crop.shape == (14, 54) and crop[0, 0] == 255 and crop[5, 5] == 0


# each script preset's options (the catalog's tesseract-best-<script>) on the script sample it reads
# (linecaster.testing.scripts), with the largest share of its characters it may get wrong on the drawn page (NOTES.md
# has the measurement)
SCRIPT_PRESETS = [("script/Fraktur", False, "fraktur", 0.05), ("script/Greek", False, "greek", 0.05),
                  ("script/Cyrillic", False, "cyrillic", 0.1), ("script/Arabic", False, "arabic", 0.4),
                  ("script/Hebrew", False, "hebrew", 0.3), ("script/Devanagari", False, "devanagari", 0.05),
                  ("script/Thai", True, "thai", 0.1), ("script/Hangul", True, "korean", 0.2),
                  ("script/HanT_vert", True, "chinese", 0.15), ("script/Japanese_vert", True, "japanese", 0.1),
                  ("script/HanS", True, "zh-hans", 0.15), ("script/HanT", True, "zh-hant", 0.4),
                  ("script/Japanese", True, "ja", 0.1)]
# horizontal Chinese and Japanese (the script samples set them vertically)
HORIZONTAL = {"zh-hans": ("zh-Hans", "Hani", ("天地玄黄，宇宙洪荒。", "日月盈昃，辰宿列张。"), "寒来暑往，秋收冬藏。"),
              "zh-hant": ("zh-Hant", "Hani", ("天地玄黃，宇宙洪荒。", "日月盈昃，辰宿列張。"), "寒來暑往，秋收冬藏。"),
              "ja": ("ja", "Jpan", ("東京は晴れです。", "今日はいい天気ですね。"), "カタカナとひらがな")}


def _distance(a: str, b: str) -> int:
    row = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        prev, row[0] = row[0], i
        for j, cb in enumerate(b, 1):
            prev, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, prev + (ca != cb))
    return row[-1]


@pytest.mark.network
@pytest.mark.parametrize("lang, spaces, sample, most", SCRIPT_PRESETS)
def test_a_script_model_reads_its_script_in_its_direction(lang, spaces, sample, most):
    from linecaster.data import Annotator, Transcription
    from linecaster.testing.scripts import ScriptSample, script_image, script_page

    if sample in HORIZONTAL:
        language, script, first, second = HORIZONTAL[sample]
        sample = ScriptSample(sample, language, script, "horizontal-lr", (first, (second,)))
    try:
        image = np.asarray(script_image(sample))
    except LookupError as e:
        pytest.skip(str(e))
    truth = script_page(sample)
    t = Transcription(source=truth.source)
    a = t.add_annotator(Annotator(step="lines", name="sample"))
    t.classify(a, "", "direction", truth.direction(""))
    for ln in truth.ordered_lines():
        t.add_line(a, ln.id, ln.box)
    engine = TesseractRecognitionEngine(lang=lang, preserve_interword_spaces=spaces,
                                        weights=weights_of("tessdata-best"))
    engine.load()
    engine(image, t)
    pairs = [(truth.text_of(ref), t.text_of(out)) for ref, out in zip(truth.lines, t.lines)]
    assert sum(_distance(r, o) for r, o in pairs) / sum(len(r) for r, _ in pairs) <= most
    for ref, out in pairs:                               # words in reading order: those read right, in its order
        right = [w for w in out.split() if w in ref.split()]
        assert right == [w for w in ref.split() if w in right]
    if len(pairs[0][0].split()) > 1:                     # a line of words: some read right, in its order
        assert any(w in pairs[0][0].split() for w in pairs[0][1].split())
    for out in t.lines:                                  # the words are the line text's
        assert [w.text for w in out.reading.words] == t.text_of(out).split()


def test_words_are_grouped_as_the_line_text_s_words():
    from linecaster.data import Word
    from linecaster_tesseract.recognizer import as_text_words

    def w(text, x):
        return Word(text=text, box=[x, 0, 10, 10], confidence=0.5)

    same = [w("The", 0), w("ship", 20)]
    assert as_text_words(same, "The ship") is same
    rtl = as_text_words([w("مسب", 0), w("هللا", 20)], "بسم الله")            # letters in visual order
    assert [(x.text, x.box) for x in rtl] == [("بسم", [0.0, 0, 10, 10]), ("الله", [20.0, 0, 10, 10])]
    thai = as_text_words([w("ส", 0), w("ว", 10), w("ั", 20), w("ส", 30)], "สวัส")
    assert [(x.text, x.box) for x in thai] == [("สวัส", [0.0, 0.0, 40.0, 10.0])]
    odd = [w("ab", 0)]
    assert as_text_words(odd, "abc") is odd                                 # not groupable: Tesseract's


@pytest.mark.network
def test_the_page_engine_reads_the_whole_page_with_tesseract_s_own_segmentation():
    """Conformance, and what the engine sets: mode 3, no resolution (Tesseract's 70 dpi fallback), no variable; the
    hOCR is the raw output and the transcription is read from it."""
    out = check_engine(TesseractPageEngine, options={"weights": weights_of("tessdata"), "lang": "eng"})
    assert [ln.reading.text for ln in out.lines][0].startswith("The species")
    assert out.regions and all(ln.region for ln in out.lines) and out.lines[0].baseline
    assert all(w.confidence is not None and w.box for ln in out.lines for w in ln.reading.words)
    raw = out.outputs[0]
    assert raw.format == "hocr" and "class='ocr_page'" in raw.content and "scan_res 70 70" in raw.content
    assert "ocr_par" in raw.content and "ocrx_word" in raw.content
    a = out.annotators[0]
    assert a.engine == "tesseract.recognition.page.v1" and "Tesseract 5." in a.backend
    assert a.settings == {"lang": "eng", "data": "standard", "psm": 3, "oem": "default", "resolution": None,
                          "variables": {}}
    assert "Tesseract 5.5.4" in a.backend


def test_the_page_s_transcription_is_read_from_tesseract_s_hocr():
    """Without Tesseract: its hOCR of a page (as ``GetHOCRText`` gives it) becomes regions, lines and words."""
    hocr = """  <div class='ocr_page' id='page_1' title='image "unknown"; bbox 0 0 800 400; ppageno 0; scan_res 70 70'>
   <div class='ocr_carea' id='block_1_1' title="bbox 80 52 507 100">
    <p class='ocr_par' id='par_1_1' lang='eng' title="bbox 80 52 507 100">
     <span class='ocr_line' id='line_1_1' title="bbox 80 52 507 78; baseline 0 -1; x_size 30">
      <span class='ocrx_word' id='word_1_1' title='bbox 81 52 136 77; x_wconf 96'>The</span>
      <span class='ocrx_word' id='word_1_2' title='bbox 150 52 260 77; x_wconf 91'>species</span>
     </span>
    </p>
   </div>
   <div class='ocr_photo' id='block_1_2' title="bbox 80 120 507 380"></div>
  </div>
"""
    engine = TesseractPageEngine()
    engine.version = "5.5.4"
    t = engine.transcription(hocr)
    assert [(r.id, t.label(r.id)) for r in t.regions] == [("block_1_1", "text"), ("block_1_2", "picture")]
    assert [(ln.id, ln.region, ln.reading.text) for ln in t.lines] == [("line_1_1", "block_1_1", "The species")]
    assert [(w.text, w.confidence) for w in t.lines[0].reading.words] == [("The", 0.96), ("species", 0.91)]
    assert t.outputs[0].content == hocr and (t.source.image_width, t.source.image_height) == (800, 400)
    assert t.annotators[0].name == "tesseract standard/eng" and len(t.annotators) == 1
    with pytest.raises(ValueError, match="does not name the pinned weights"):
        TesseractPageEngine(data="best", weights=weights_of("tessdata"))
    assert TesseractPageEngine().data == "standard"                     # tesserocr's README's tessdata



def test_the_standard_tessdata_is_the_catalog_pin():
    td = tess.tessdata("standard")
    assert (td.model, td.repo) == ("tessdata", "tesseract-ocr/tessdata") and "eng.traineddata" in td.files
