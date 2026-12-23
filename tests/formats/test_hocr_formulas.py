"""hOCR formulas: a region's formula as MathML in its ``ocr_math``, its LaTeX the ``alttext`` and a TeX annotation."""
from linecaster.data.transcription import Formula
from linecaster.formats import from_hocr, to_hocr


def _line(n: int, y: int, text: str) -> str:
    return (f'<span class="ocr_line" id="line_{n}" title="bbox 100 {y} 900 {y + 40}">'
            f'<span class="ocrx_word" id="word_{n}" title="bbox 100 {y} 900 {y + 40}; x_wconf 90">{text}</span></span>')


def _region(cls: str, rid: str, y: int, body: str) -> str:
    return f'<div class="{cls}" id="{rid}" title="bbox 100 {y} 900 {y + 40}">{body}</div>'


PAGE = ('<html><head><meta name="ocr-system" content="a converter" /></head><body>'
        '<div class="ocr_page" id="page_1" title="bbox 0 0 1000 1000">'
        + _region("ocr_carea", "block_1", 100, f'<p class="ocr_par">{_line(1, 100, "Before")}</p>')
        + _region("ocr_math", "formula_1", 200, f'<p class="ocr_par">{_line(2, 200, "x2+y2")}</p>')
        + _region("ocr_carea", "block_2", 300, f'<p class="ocr_par">{_line(3, 300, "After")}</p>')
        + "</div></body></html>")


def _with_formula(latex: str = r"x^2+y^2", source: str | None = None):
    t = from_hocr(PAGE)
    t.formulas.append(Formula(annotator=0, target="formula_1", latex=latex, source=source))
    return t


def test_a_formula_is_written_as_mathml_in_place_of_its_regions_lines():
    data = to_hocr(_with_formula())
    assert b'<math xmlns="http://www.w3.org/1998/Math/MathML" display="block" alttext="x^2+y^2">' in data
    assert b'<annotation encoding="application/x-tex">x^2+y^2</annotation>' in data
    assert b"<msup><mi>x</mi><mn>2</mn></msup>" in data.replace(b"<mrow>", b"").replace(b"</mrow>", b"")
    assert b"x2+y2" not in data and b'id="formula_1_par"' not in data
    again = from_hocr(data)
    assert [(f.target, f.latex, f.source) for f in again.formulas] == [("formula_1", "x^2+y^2", None)]
    assert [ln.id for ln in again.lines] == ["line_1", "line_3"]
    assert again.line_ranks() == {"line_1": 0, "line_3": 1}


def test_the_latex_as_its_source_wrote_it_comes_back():
    again = from_hocr(to_hocr(_with_formula(r"\frac{1}{2}", source=r"\tfrac12")))
    assert [(f.latex, f.source) for f in again.formulas] == [(r"\frac{1}{2}", r"\tfrac12")]


def test_an_inline_formula_is_not_written_as_a_block():
    t = _with_formula()
    t.regions[1] = t.regions[1].model_copy(update={"label": "inline_formula"})
    assert b'display="block"' not in to_hocr(t)


def test_a_region_without_a_formula_or_with_empty_latex_keeps_its_lines():
    for t in (from_hocr(PAGE), _with_formula("  ")):
        again = from_hocr(to_hocr(t))
        assert again.formulas == [] and [ln.id for ln in again.lines] == ["line_1", "line_2", "line_3"]


def test_mathml_in_a_foreign_ocr_math_is_read_by_its_alttext_or_its_tex_annotation():
    alt = '<math alttext="a+b"><mi>a</mi><mo>+</mo><mi>b</mi></math>'
    ann = ('<math><semantics><mrow><mi>c</mi></mrow>'
           '<annotation encoding="application/x-tex">c</annotation></semantics></math>')
    for body, latex in ((alt, "a+b"), (ann, "c")):
        t = from_hocr(PAGE.replace(f'<p class="ocr_par">{_line(2, 200, "x2+y2")}</p>', body))
        assert [(f.target, f.latex) for f in t.formulas] == [("formula_1", latex)]
        assert t.annotators[t.formulas[0].annotator].name == "a converter"


def test_mathml_outside_an_ocr_math_is_no_formula_of_its_region():
    t = from_hocr(PAGE.replace("Before", 'Before <math alttext="z"><mi>z</mi></math>'))
    assert [f.target for f in t.formulas] == []


def test_the_scored_text_is_the_same_after_hocr():
    from linecaster.evaluation.render import text

    t = _with_formula()
    assert text(from_hocr(to_hocr(t)), "full") == text(t, "full") == "Before\n$x^2+y^2$\nAfter"


def test_latex_that_cannot_be_converted_keeps_its_annotation_and_an_empty_presentation(monkeypatch):
    import latex2mathml.converter

    def fail(latex):
        raise ValueError(latex)

    monkeypatch.setattr(latex2mathml.converter, "convert", fail)
    data = to_hocr(_with_formula())
    assert b"<semantics><mrow/><annotation" in data
    assert [f.latex for f in from_hocr(data).formulas] == ["x^2+y^2"]
