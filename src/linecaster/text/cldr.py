"""What Unicode's CLDR says of a language's writing: its exemplar characters (the letters and marks its texts are
commonly written with: the main set and the auxiliary one, of borrowed words and names) and its scripts. The data is an
extract of one CLDR release (``data/cldr.json``, written by ``tools/cldr_extract.py``; the release and its licence
are named in it and in ``data/cldr.LICENSE``); nothing is fetched.

A language is a BCP 47 tag. A tag CLDR has no data for falls back to what it starts with (``en-Latf`` to ``en``,
``sr-Latn-RS`` to ``sr-Latn``); a tag without a script subtag takes the exemplar characters of all the scripts its
language has locales in (``zh``: the simplified and the traditional set), since such a tag does not say which one a text
is in. A language CLDR does not describe (many historical ones) gives ``None``: nothing is guessed.

Import-light: the standard library only.
"""
from __future__ import annotations

import json
import unicodedata
from functools import lru_cache
from importlib import resources

#: ISO 15924 codes that name a combination or a variant of Unicode scripts, as the scripts their letters are in
SCRIPT_PARTS: dict[str, tuple[str, ...]] = {
    "Jpan": ("Hani", "Hira", "Kana"), "Hrkt": ("Hira", "Kana"), "Kore": ("Hang", "Hani"), "Hans": ("Hani",),
    "Hant": ("Hani",), "Hanb": ("Hani", "Bopo"), "Latf": ("Latn",), "Latg": ("Latn",), "Aran": ("Arab",),
    "Cyrs": ("Cyrl",), "Syre": ("Syrc",), "Syrj": ("Syrc",), "Syrn": ("Syrc",), "Geok": ("Geor",),
}


@lru_cache(maxsize=1)
def _data() -> dict:
    return json.loads(resources.files("linecaster.text").joinpath("data", "cldr.json").read_text(encoding="utf-8"))


def version() -> str:
    """The CLDR release the data is from."""
    return _data()["cldr"]


def _subtags(language: str) -> list[str]:
    parts = [p for p in language.replace("_", "-").split("-") if p]
    out = []
    for n, p in enumerate(parts):
        if n == 0:
            out.append(p.lower())
        elif len(p) == 4 and p.isalpha():
            out.append(p.title())
        elif len(p) == 2 and p.isalpha():
            out.append(p.upper())
        else:
            out.append(p.lower() if not p.isdigit() else p)
    return out


def script_subtag(language: str) -> str | None:
    """The script a tag names (``sr-Latn``: ``Latn``), ``None`` where it names none."""
    return next((p for p in _subtags(language)[1:] if len(p) == 4 and p.isalpha()), None)


def script_parts(script: str) -> frozenset[str]:
    """The Unicode scripts of an ISO 15924 code: its parts where it names a combination or a variant
    (``SCRIPT_PARTS``), else itself."""
    return frozenset(SCRIPT_PARTS.get(script, (script,)))


@lru_cache(maxsize=4096)
def exemplars(language: str, auxiliary: bool = True) -> frozenset[str] | None:
    """The exemplar characters of ``language``: the main set and, with ``auxiliary``, the auxiliary one, each element
    NFC, as CLDR writes it and lowercased. ``None`` where CLDR has none for the language (module docstring)."""
    table = _data()["exemplars"]
    parts = _subtags(language)
    if not parts:
        return None
    found = []
    for n in range(len(parts), 0, -1):
        tag = "-".join(parts[:n])
        if tag in table:
            found = [tag]
            break
    if found == [parts[0]] and script_subtag(language) is None:
        found += [t for t in table if t.startswith(parts[0] + "-")]        # every script the language has a locale in
    if not found:
        return None
    out: set[str] = set()
    for tag in found:
        for key in ("main", "auxiliary") if auxiliary else ("main",):
            for e in table[tag][key].split():
                out.add(e)
                out.add(unicodedata.normalize("NFC", e.lower()))
    return frozenset(out)


@lru_cache(maxsize=4096)
def language_scripts(language: str) -> frozenset[str] | None:
    """The Unicode scripts ``language`` is written in: those of the script its tag names (``sr-Latn``: Latin;
    ``en-Latf``: Latin), else those CLDR lists for the language as its usual ones (``ja``: Han, Hiragana, Katakana).
    ``None`` for a language CLDR does not list."""
    named = script_subtag(language)
    if named is not None:
        return script_parts(named)
    parts = _subtags(language)
    listed = _data()["scripts"].get(parts[0]) if parts else None
    if not listed:
        return None
    return frozenset(s for code in listed for s in script_parts(code))


def is_exemplar(grapheme: str, standard: frozenset[str]) -> bool:
    """Whether ``grapheme`` (NFC) is written with the characters of ``standard`` (``exemplars``): it or its lowercase
    is an element, or each of its code points is (a letter with marks the set lists apart, as the Indic scripts' vowel
    signs and Hebrew's points are)."""
    if grapheme in standard:
        return True
    low = unicodedata.normalize("NFC", grapheme.lower())
    if low in standard:
        return True
    return len(low) > 1 and all(ch in standard for ch in low)


__all__ = ["SCRIPT_PARTS", "exemplars", "is_exemplar", "language_scripts", "script_parts", "script_subtag", "version"]
