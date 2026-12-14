"""CLDR's exemplar characters and scripts of a language (``linecaster.text.cldr``): the sets, the fallback of a tag,
languages CLDR does not describe."""
import json
from importlib import resources

from linecaster.text import cldr


def test_the_data_names_its_release_and_its_licence_is_shipped():
    files = resources.files("linecaster.text").joinpath("data")
    data = json.loads(files.joinpath("cldr.json").read_text(encoding="utf-8"))
    assert data["cldr"] == cldr.version() and data["source"].endswith(".zip") and data["unicode"]
    assert "UNICODE LICENSE V3" in files.joinpath("cldr.LICENSE").read_text(encoding="utf-8")


def test_main_and_auxiliary_exemplar_characters():
    en = cldr.exemplars("en")
    assert {"a", "z", "é", "æ"} <= en and "ſ" not in en and "ß" not in en
    assert "é" not in cldr.exemplars("en", auxiliary=False)
    assert {"ä", "ß"} <= cldr.exemplars("de", auxiliary=False)
    assert "ё" in cldr.exemplars("ru") and "ѣ" not in cldr.exemplars("ru")


def test_a_tag_falls_back_to_what_it_starts_with():
    assert cldr.exemplars("en-Latf") == cldr.exemplars("en")
    assert cldr.exemplars("de-AT") == cldr.exemplars("de") == cldr.exemplars("DE_at")
    assert cldr.exemplars("sr-Latn-RS") == cldr.exemplars("sr-Latn")
    assert "ž" in cldr.exemplars("sr-Latn") and "ж" not in cldr.exemplars("sr-Latn")


def test_a_tag_without_a_script_takes_every_script_its_language_has_a_locale_in():
    assert {"ж", "ž"} <= cldr.exemplars("sr")
    zh = cldr.exemplars("zh")
    assert {"东", "東"} <= zh                              # simplified and traditional
    assert "東" not in cldr.exemplars("zh-Hans") and "东" in cldr.exemplars("zh-Hans")


def test_a_language_cldr_does_not_describe_has_no_exemplars():
    assert cldr.exemplars("la") is None and cldr.exemplars("grc") is None
    assert cldr.exemplars("xx-unknown") is None and cldr.exemplars("") is None


def test_a_language_s_scripts():
    assert cldr.language_scripts("en") == {"Latn"}
    assert cldr.language_scripts("en-Latf") == {"Latn"}       # a variant of a script: its script
    assert cldr.language_scripts("ja") == {"Hani", "Hira", "Kana"}
    assert cldr.language_scripts("ko") == {"Hang", "Hani"}
    assert cldr.language_scripts("sr") == {"Cyrl", "Latn"} and cldr.language_scripts("sr-Latn") == {"Latn"}
    assert cldr.language_scripts("la") == {"Latn"} and cldr.language_scripts("grc") == {"Grek"}
    assert cldr.language_scripts("xx") is None


def test_a_grapheme_is_written_with_the_exemplars_whole_lowercased_or_mark_by_mark():
    en, hi, he = cldr.exemplars("en"), cldr.exemplars("hi"), cldr.exemplars("he")
    assert cldr.is_exemplar("É", en) and not cldr.is_exemplar("ſ", en) and not cldr.is_exemplar("a̋", en)
    assert cldr.is_exemplar("कि", hi)                       # a letter with a vowel sign the set lists apart
    assert cldr.is_exemplar("בְּ", he)                       # a letter with points
    assert cldr.is_exemplar("İ", cldr.exemplars("tr")) and cldr.is_exemplar("I", cldr.exemplars("tr"))
