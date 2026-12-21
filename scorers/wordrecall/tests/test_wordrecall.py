"""linecaster-wordrecall: the checkout of the scoring code (on a repository made for the test), and, with the
network, the two scorers on pages in several scripts: the catalog's entries build them, and the counts are those the
pinned code gave. The fetch goes to linecaster's cache once, where every later test and run finds it. Run in an
environment with the package (README: the test command)."""
from __future__ import annotations

import json
import subprocess
import sys
from importlib.metadata import version

import pytest

import linecaster_wordrecall as wr
from linecaster.evaluation.api import PageExport, Scorer
from linecaster_wordrecall import WordOverExtraction, WordRecall

#: the scorers' ids in linecaster's catalog: their settings build the scorers, their rates are checked
RECALL, OVER_EXTRACTION = "bhl-ocr-eval-recall", "bhl-ocr-eval-over-extraction"
#: page: (full, body, output): the ground truth's full text (the body with its page header and number), its body
#: text, and the run's text
PAGES = {
    "latin": ("ON THE HILLS\nThe quick brown fox jumps over the lazy dog, 1850.\n12",
              "The quick brown fox jumps over the lazy dog, 1850.",
              "The quick brown fox jumps over the lazy dog, 1850. Extra words here"),
    # the output has the header and the page number too: they are in the full text, so they are not extra
    "furniture_read": ("ON THE HILLS\nThe quick brown fox jumps over the lazy dog, 1850.\n12",
                       "The quick brown fox jumps over the lazy dog, 1850.",
                       "ON THE HILLS\nThe quick brown fox jumps over the lazy dog, 1850.\n12"),
    # the code's own normalization: long s, a ligature, a word divided at a line's end, case, Markdown in the output
    "historical": ("Von dem Wa\u017f\u017fer\nDas Wa\u017f\u017fer \ufb01ndet \u017feinen Weg und flie\u00dft lang-\n\u017fam hinab.",
                   "Das Wa\u017f\u017fer \ufb01ndet \u017feinen Weg und flie\u00dft lang-\n\u017fam hinab.",
                   "# Von dem Wasser\n\nDas Wasser findet seinen Weg und **fliesst** langsam hinab."),
    "repeated": ("la la la la mer", "la la la la mer", "la la mer mer mer"),           # words count as often as they occur
    "greek": ("Ἐν ἀρχῇ ἦν ὁ λόγος, καὶ ὁ λόγος ἦν πρὸς τὸν θεόν.", "Ἐν ἀρχῇ ἦν ὁ λόγος, καὶ ὁ λόγος ἦν πρὸς τὸν θεόν.",
              "Εν ἀρχῇ ἦν ὁ λόγος καὶ ὁ λογος ἦν πρὸς τὸν θεόν."),
    "cyrillic": ("Въ началѣ бѣ Слово, и Слово бѣ къ Богу.", "Въ началѣ бѣ Слово, и Слово бѣ къ Богу.",
                 "ВЪ НАЧАЛЪ бѣ слово, и Слово бѣ къ Богу. Аминь."),
    # no whitespace: a run between punctuation is one word
    "chinese": ("天地玄黃，宇宙洪荒。日月盈昃，辰宿列張。", "天地玄黃，宇宙洪荒。日月盈昃，辰宿列張。",
                "天地玄黄，宇宙洪荒。日月盈昃，辰宿列張。"),
    # points and vowel marks are no word characters for the code: a pointed word falls into its letters
    "hebrew": ("בְּרֵאשִׁית בָּרָא אֱלֹהִים אֵת הַשָּׁמַיִם וְאֵת הָאָרֶץ", "בְּרֵאשִׁית בָּרָא אֱלֹהִים אֵת הַשָּׁמַיִם וְאֵת הָאָרֶץ",
               "בראשית בָּרָא אֱלֹהִים את הַשָּׁמַיִם וְאֵת הָאָרֶץ"),
    "arabic": ("بِسْمِ اللَّهِ الرَّحْمَٰنِ الرَّحِيمِ ١٢٣", "بِسْمِ اللَّهِ الرَّحْمَٰنِ الرَّحِيمِ ١٢٣", "بسم اللَّهِ الرَّحْمَٰنِ الرحيم 123"),
    # words with a U+FFFD are no recall targets; each takes one output word of its shape (Wort, Bart), so only
    # "dort" is extra
    "illegible": ("ein W\ufffdrt und noch ein \ufffd\ufffdrt hier", "ein W\ufffdrt und noch ein \ufffd\ufffdrt hier",
                  "ein Wort und noch ein Bart hier dort"),
    "illegible_no_fit": ("ein W\ufffdrt hier", "ein W\ufffdrt hier", "ein Worte hier"),   # another length: extra
    "missing": ("Kopf\nEine Seite ohne Ausgabe.", "Eine Seite ohne Ausgabe.", ""),      # a page the run lacks
    "empty_body": ("PLATE IV", "", "PLATE IV. Fig. 1"),                                 # furniture only
    "both_empty": ("", "", ""),
}
#: page: (recall_matched, recall_reference, recall, over_extraction_extra, over_extraction_output, over_extraction),
#: as the pinned code gave them
EXPECTED = {
    "latin": (10, 10, 1.0, 3, 13, 0.2308),
    "furniture_read": (10, 10, 1.0, 0, 14, 0.0),
    "historical": (9, 9, 1.0, 0, 12, 0.0),
    "repeated": (3, 5, 0.6, 2, 5, 0.4),
    "greek": (11, 13, 0.8462, 2, 13, 0.1538),
    "cyrillic": (8, 9, 0.8889, 2, 10, 0.2),
    "chinese": (3, 4, 0.75, 1, 4, 0.25),
    "hebrew": (19, 25, 0.76, 2, 21, 0.0952),
    "arabic": (6, 13, 0.4615, 3, 9, 0.3333),
    "illegible": (5, 5, 1.0, 1, 8, 0.125),
    "illegible_no_fit": (2, 2, 1.0, 1, 3, 0.3333),
    "missing": (0, 4, 0.0, 0, 0, 0.0),
    "empty_body": (0, 0, None, 2, 4, 0.5),
    "both_empty": (0, 0, None, 0, 0, 0.0),
}
COMMIT = "0123456789abcdef0123456789abcdef01234567"                # a full hash that names nothing


def _entry(scorer: str) -> dict:
    """The catalog's entry of a scorer, as a scoring reads it (``linecaster.evaluation.outside.run_here``)."""
    from linecaster.catalog.registry import catalog

    return catalog().scorer(scorer).content


def _export(folder, pages: dict[str, tuple[str, str, str]]) -> PageExport:
    """An export of texts as ``linecaster.evaluation.outside.export_texts`` writes one."""
    import pyarrow as pa
    import pyarrow.parquet as pq

    rows = [{"page_id": p, "full": full, "body": body, "output": output} for p, (full, body, output) in pages.items()]
    (folder / "texts").mkdir(parents=True)
    pq.write_table(pa.Table.from_pylist(rows, schema=pa.schema([(n, pa.string()) for n in rows[0]])),
                   folder / "texts" / "texts.parquet")
    return PageExport(str(folder / "texts"), tuple(pages), str(folder / "work"))


def _rate(rows: list[dict], spec: dict) -> float | None:
    """A rate as ``linecaster.evaluation.aggregate.rates`` computes it: summed numerators over summed
    denominators."""
    from linecaster.evaluation.aggregate import rates

    return rates([{"level": "page", **r} for r in rows], (tuple(spec["numerator"]), tuple(spec["denominator"])),
                 resamples=0, pooling="micro")["value"]


# ------------------------------------------------------------------------------------- without the network

def test_importing_the_package_imports_no_scoring_code():
    code = ("import sys, linecaster_wordrecall; "
            "raise SystemExit(any(m in sys.modules for m in ('scorer', 'normalizers', 'jiwer', 'pyarrow')))")
    assert subprocess.run([sys.executable, "-c", code]).returncode == 0


def test_the_environment_holds_the_pinned_jiwer():
    assert version("jiwer") == "4.0.0"


def test_a_scorer_needs_its_settings_and_a_full_commit_hash():
    for cls in (WordRecall, WordOverExtraction):
        with pytest.raises(TypeError):
            cls()                                                    # no default names a repository or a commit
        with pytest.raises(TypeError):
            cls(repository="https://example.org/code.git", commit=COMMIT)          # nor an export
        for commit in ("main", "v1.0", COMMIT[:12], COMMIT.upper(), None):
            with pytest.raises(ValueError, match="full commit hash"):
                cls(repository="https://example.org/code.git", commit=commit, export="texts")
        scorer = cls(repository="https://example.org/code.git", commit=COMMIT, export="texts")
        assert isinstance(scorer, Scorer) and scorer.slot == "page"
    with pytest.raises(ValueError, match="full commit hash"):
        wr.checkout("https://example.org/code.git", "main")


def test_an_export_that_lacks_a_page_is_refused_before_anything_is_fetched(tmp_path, monkeypatch):
    monkeypatch.setenv("LINECASTER_CACHE", str(tmp_path / "cache"))
    export = _export(tmp_path, {"a": ("x", "x", "x")})
    scorer = WordRecall(repository=str(tmp_path / "no-such-repository"), commit=COMMIT, export="texts")
    with pytest.raises(ValueError, match="lacks the texts of 1 pages"):
        scorer.score(PageExport(export.folder, ("a", "b"), export.work))
    assert not (tmp_path / "cache").exists()


def _git(folder, *args: str) -> str:
    done = subprocess.run(["git", "-c", "user.name=test", "-c", "user.email=test@example.org", *args], cwd=folder,
                          capture_output=True, text=True, check=True)
    return done.stdout.strip()


def test_the_checkout_is_the_pinned_commit_and_nothing_else(tmp_path, monkeypatch):
    """On a repository made for the test: the commit is fetched into the cache once; a commit the repository lacks,
    a checkout whose ``HEAD`` moved and a checkout with a changed file are refused."""
    monkeypatch.setenv("LINECASTER_CACHE", str(tmp_path / "cache"))
    source = tmp_path / "source"
    (source / "scoring").mkdir(parents=True)
    (source / "scoring" / "scorer.py").write_text("SCORER_VERSION = 'first'\n", encoding="utf-8")
    _git(source, "init", "--quiet")
    _git(source, "config", "uploadpack.allowAnySHA1InWant", "true")
    _git(source, "add", ".")
    _git(source, "commit", "--quiet", "-m", "first")
    first = _git(source, "rev-parse", "HEAD")
    (source / "scoring" / "scorer.py").write_text("SCORER_VERSION = 'second'\n", encoding="utf-8")
    _git(source, "commit", "--quiet", "-am", "second")
    second = _git(source, "rev-parse", "HEAD")

    folder = wr.checkout(str(source), first)                         # not the branch's head: the commit named
    assert folder == tmp_path / "cache" / "scorers" / "wordrecall" / first
    assert (folder / "scoring" / "scorer.py").read_text(encoding="utf-8") == "SCORER_VERSION = 'first'\n"
    assert wr.checkout(str(tmp_path / "gone"), first) == folder      # from the cache: nothing is fetched again

    with pytest.raises(RuntimeError, match="git fetch"):
        wr.checkout(str(source), COMMIT)                             # a commit the repository does not have
    assert not (tmp_path / "cache" / "scorers" / "wordrecall" / COMMIT).exists()

    (folder / "scoring" / "scorer.py").write_text("SCORER_VERSION = 'changed'\n", encoding="utf-8")
    with pytest.raises(RuntimeError, match="files of the pinned commit are changed"):
        wr.checkout(str(source), first)
    _git(folder, "checkout", "--quiet", "--", ".")
    assert wr.checkout(str(source), first) == folder

    moved = wr.checkout(str(source), second)
    _git(moved, "fetch", "--quiet", str(source), first)
    _git(moved, "checkout", "--quiet", "--detach", first)
    with pytest.raises(RuntimeError, match="not the pinned commit"):
        wr.checkout(str(source), second)


def test_modules_of_the_same_names_from_elsewhere_are_refused(tmp_path):
    """The scoring code is imported by bare module names: a module of such a name from another place would be
    taken for it."""
    (tmp_path / "scoring").mkdir()
    code = ("import sys, types, linecaster_wordrecall as wr\n"
            "sys.modules['normalizers'] = types.ModuleType('normalizers')\n"
            "try:\n    wr.load(sys.argv[1])\nexcept RuntimeError as e:\n"
            "    raise SystemExit(0 if 'loaded from elsewhere' in str(e) else 2)\nraise SystemExit(1)\n")
    assert subprocess.run([sys.executable, "-c", code, str(tmp_path)]).returncode == 0


# ----------------------------------------------------------------------------- the pinned code (the network)

@pytest.fixture(scope="module")
def scored(tmp_path_factory) -> dict[str, list[dict]]:
    """The fixture pages scored by both scorers, each built from its catalog entry; the code comes from
    linecaster's cache, fetched on the first use."""
    folder = tmp_path_factory.mktemp("wordrecall")
    export = _export(folder, PAGES)
    rows = {}
    for sid in (RECALL, OVER_EXTRACTION):
        entry = _entry(sid)
        from linecaster.evaluation.outside import installed

        scorer = installed()[entry["implementation"]["scorer"]].load()(**entry["settings"])
        rows[sid] = scorer.score(PageExport(export.folder, export.pages, str(folder / f"{sid}.work")))
    rows["work"] = folder
    return rows


@pytest.mark.network
def test_recall_on_the_fixture_pages(scored):
    rows = scored[RECALL]
    assert [r["page_id"] for r in rows] == list(PAGES)
    assert all(set(r) == {"page_id", "recall_matched", "recall_reference", "recall"} for r in rows)
    assert {r["page_id"]: (r["recall_matched"], r["recall_reference"], r["recall"]) for r in rows} == {
        name: expected[:3] for name, expected in EXPECTED.items()}
    json.dumps(rows, allow_nan=False)


@pytest.mark.network
def test_over_extraction_on_the_fixture_pages(scored):
    rows = scored[OVER_EXTRACTION]
    assert [r["page_id"] for r in rows] == list(PAGES)
    assert all(set(r) == {"page_id", "over_extraction_extra", "over_extraction_output", "over_extraction"}
               for r in rows)
    assert {r["page_id"]: (r["over_extraction_extra"], r["over_extraction_output"], r["over_extraction"])
            for r in rows} == {name: expected[3:] for name, expected in EXPECTED.items()}
    json.dumps(rows, allow_nan=False)


@pytest.mark.network
def test_the_counts_reproduce_the_codes_own_page_rates(scored):
    """A row's two counts give the page's own rate, rounded to four places as the code rounds it; a page without a
    denominator has no recall, and an over-extraction of 0."""
    for r in scored[RECALL]:
        own = round(r["recall_matched"] / r["recall_reference"], 4) if r["recall_reference"] else None
        assert r["recall"] == own, r["page_id"]
    for r in scored[OVER_EXTRACTION]:
        own = round(r["over_extraction_extra"] / r["over_extraction_output"], 4) if r["over_extraction_output"] else 0.0
        assert r["over_extraction"] == own, r["page_id"]


@pytest.mark.network
def test_the_entries_rates_pool_the_counts(scored):
    """The catalog's rates are the summed counts over the pages, as the code's own reports pool them: a page the
    run lacks adds its body's words to recall and nothing to over-extraction."""
    matched, reference = sum(e[0] for e in EXPECTED.values()), sum(e[1] for e in EXPECTED.values())
    extra, output = sum(e[3] for e in EXPECTED.values()), sum(e[4] for e in EXPECTED.values())
    assert _entry(RECALL)["rates"]["recall"]["better"] == "higher"
    assert _entry(OVER_EXTRACTION)["rates"]["over_extraction"]["better"] == "lower"
    assert _rate(scored[RECALL], _entry(RECALL)["rates"]["recall"]) == pytest.approx(matched / reference)
    assert _rate(scored[OVER_EXTRACTION], _entry(OVER_EXTRACTION)["rates"]["over_extraction"]) == pytest.approx(
        extra / output)


@pytest.mark.network
def test_a_run_records_the_code_it_ran(scored):
    for sid in (RECALL, OVER_EXTRACTION):
        settings = _entry(sid)["settings"]
        record = json.loads((scored["work"] / f"{sid}.work" / "run.json").read_text(encoding="utf-8"))
        assert (record["repository"], record["commit"]) == (settings["repository"], settings["commit"])
        assert (record["scorer_version"], record["norm_version"], record["jiwer"]) == ("3.0", "2026-11-30a", "4.0.0")
        assert record["pages"] == len(PAGES) and record["adapter"] == wr.__version__
        assert f"scorer {record['scorer_version']}, norm {record['norm_version']}" in _entry(sid)["implementation"][
            "reference"]


@pytest.mark.network
def test_the_code_is_the_checkouts(scored):
    settings = _entry(RECALL)["settings"]
    folder = wr.checkout(settings["repository"], settings["commit"])
    assert folder == wr.cache_dir() / "scorers" / "wordrecall" / settings["commit"]
    code = wr.load(folder)
    assert all(m.__file__.startswith(str(folder / "scoring")) for m in code)
    assert sys.modules["scorer"] is code.scorer and str(folder / "scoring") not in sys.path
