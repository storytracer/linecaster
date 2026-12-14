"""The page profile: values computed from one page's ground truth, by dimension (``PROFILE``), that mean the same in
any language, script and source. A sample rule's strata are made of them (``linecaster.data.sample``), and a
benchmark reports rates by them (``profile.<dimension>``, ``linecaster.evaluation.strata``). A profile is computed
when asked and never stored in a page record: the ground truth keeps what the page holds, not what is concluded
from it.

The text a profile reads is the page's read lines as the default rendering policy shows them (lines and regions it
puts nowhere left out), each as transcribed. The language that holds for a passage is the one recorded for it (a span
of a line, the line, its region, the page: ``Transcription.written``), else the ``language`` given. The two
dimensions of characters compare the passage with what Unicode's CLDR says of its language (``linecaster.text.cldr``):

* ``other_script_characters``: the scripts the language is written in; for a passage without a language CLDR
  lists, the dominant script of the page's text;
* ``long_tail_characters``: the language's exemplar characters (the main and the auxiliary set); a passage without
  a language CLDR has exemplar characters for is not judged, and a page none of whose letters could be judged has
  the value ``None`` (reported as ``unrecorded``).

Import-light, like the rest of ``linecaster.evaluation``.
"""
from __future__ import annotations

import math
import unicodedata
from typing import Any

import regex

from linecaster.data.policy import DEFAULT_POLICY, ROLES
from linecaster.data.refs import parse
from linecaster.data.transcription import Transcription

#: dimension -> its definition (written wherever a profile is reported)
PROFILE: dict[str, str] = {
    "blank": "no line with text, no picture or chart region and no formula",
    "picture_only": "a picture or chart region, and no text but captions, credits, text inside the pictures and the "
                    "page's furniture (running heads and feet, page numbers)",
    "data_tables": "the tables printed as tables (linecaster.evaluation.tables: not a contents list, not layout)",
    "formulas": "the formulas: formula regions and formula spans of lines",
    "footnotes": "the regions with a note's role (footnote, footnote_continued, endnote) and the note_of links",
    "digit_share": "the decimal digits (Unicode Nd) among the characters of the page's text that are not spaces",
    "other_script_characters": "the letters in a script other than those the passage's language is written in "
                               "(CLDR; without a language CLDR lists: other than the page's dominant script)",
    "long_tail_characters": "the letters of the language's own scripts that are not written with its exemplar "
                            "characters (CLDR: main and auxiliary), NFC and lowercased; None where no letter of the "
                            "page has a language with exemplar characters",
}
#: the roles of pictures: those whose region label is picture or chart and that a rendering shows
PICTURE_ROLES = frozenset(r for r, (_, label, layer) in ROLES.items() if label in ("picture", "chart")
                          and layer != "none")
#: the roles of text that belongs to a picture
PICTURE_TEXT_ROLES = frozenset({"caption", "credit"})
_DIGIT = regex.compile(r"\p{Nd}")
_NON_SPACE = regex.compile(r"\S")
_GRAPHEME = regex.compile(r"\X")


def _is_letter(ch: str) -> bool:
    return unicodedata.category(ch).startswith("L")


def _passages(gt: Transcription, lines, language: str | None) -> list[tuple[str, str | None]]:
    """The lines' texts cut where the recorded language changes: (text, language) pairs."""
    spans: dict[str, list[tuple[int, int, str]]] = {}
    for c in gt.classifications:
        if c.scheme != "language" or "[" not in c.target:
            continue
        ref = parse(c.target)
        if ref.page is None and ref.span is not None and ref.word is None and ref.cell is None:
            spans.setdefault(ref.id, []).append((*ref.span, c.value))
    out: list[tuple[str, str | None]] = []
    for ln, text in lines:
        base = gt.written(ln.id, "language") or language
        marked = spans.get(ln.id)
        if not marked:
            out.append((text, base))
            continue
        langs: list[str | None] = [base] * len(text)
        for start, end, value in marked:                      # a later classification wins, as everywhere
            for k in range(max(0, start), min(end, len(text))):
                langs[k] = value
        start = 0
        for k in range(1, len(text) + 1):
            if k == len(text) or langs[k] != langs[start]:
                out.append((text[start:k], langs[start]))
                start = k
    return out


def page_profile(gt: Transcription, language: str | None = None) -> dict[str, Any]:
    """The profile of a page with ground truth ``gt`` (``PROFILE``'s dimensions, in its order); ``language`` (BCP 47)
    holds where the ground truth records none."""
    from linecaster.evaluation.tables import table_kind
    from linecaster.evaluation.truth import NOTE_ROLES
    from linecaster.text import cldr
    from linecaster.text.scripts import dominant_script, script_of

    roles = {r.id: gt.role(r.id) for r in gt.regions}
    layers = {r.id: DEFAULT_POLICY.layer_of(gt, r.id) for r in gt.regions}
    shown = {rid for rid, layer in layers.items() if layer != "none"}
    pictures = {rid for rid in shown if roles[rid] in PICTURE_ROLES}
    lines = []
    for ln in gt.ordered_lines():
        region = gt.region_of(ln)
        if region is not None and region in layers and region not in shown:
            continue
        text = gt.text_of(ln)
        if text and text.strip():
            lines.append((ln, text, region))
    formulas = len({f.target for f in gt.formulas})

    def beside_the_picture(region: str | None) -> bool:
        return region in pictures or (region in layers and (layers[region] == "furniture"
                                                            or roles[region] in PICTURE_TEXT_ROLES))

    whole = "\n".join(text for _, text, _ in lines)
    non_space = len(_NON_SPACE.findall(whole))
    fallback = dominant_script(whole)
    fallback_scripts = cldr.script_parts(fallback) if fallback else frozenset()
    other = long_tail = 0
    judged = False
    for text, lang in _passages(gt, [(ln, text) for ln, text, _ in lines], language):
        expected = (cldr.language_scripts(lang) if lang else None) or fallback_scripts
        standard = cldr.exemplars(lang) if lang else None
        for g in _GRAPHEME.findall(unicodedata.normalize("NFC", text)):
            if not _is_letter(g[0]):
                continue
            script = script_of(g[0])
            if script is None:
                continue
            if script not in expected:
                other += 1
            elif standard is not None:
                judged = True
                if not cldr.is_exemplar(g, standard):
                    long_tail += 1
    return {
        "blank": not lines and not pictures and not formulas,
        "picture_only": bool(pictures) and all(beside_the_picture(region) for _, _, region in lines),
        "data_tables": sum(1 for tb in gt.tables if tb.cells and table_kind(tb) == "data"),
        "formulas": formulas,
        "footnotes": sum(1 for rid in shown if roles[rid] in NOTE_ROLES) + sum(
            1 for ln in gt.links if ln.kind == "note_of"),
        "digit_share": len(_DIGIT.findall(whole)) / non_space if non_space else 0.0,
        "other_script_characters": other,
        "long_tail_characters": long_tail if judged else None,
    }


def profile_value(profile: dict[str, Any] | None, dimension: str) -> str | None:
    """A profile's value in ``dimension`` as a page value (a stratum's name): ``yes`` or ``no`` for a dimension that
    holds or not and for a count that is above zero or not; for ``digit_share`` the tenth it lies in, by its lower
    bound (``0.2``: from 0.2 to under 0.3); ``None`` where the profile has none. An unknown dimension is a
    ``ValueError``."""
    if dimension not in PROFILE:
        raise ValueError(f"profile.{dimension}: not a dimension of the page profile ({', '.join(PROFILE)})")
    value = (profile or {}).get(dimension)
    if value is None:
        return None
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, int):
        return "yes" if value > 0 else "no"
    return f"{min(math.floor(value * 10 + 1e-9), 10) / 10:.1f}"


__all__ = ["PICTURE_ROLES", "PROFILE", "page_profile", "profile_value"]
