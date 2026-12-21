"""Scored texts: catalog entries that say what of a page both sides are compared by (``linecaster.evaluation.render``)."""
from __future__ import annotations

import pytest

from linecaster.catalog.schema import ScoredTextDoc
from linecaster.data import Annotator, Transcription
from linecaster.evaluation.render import scored_text, text


def _page() -> Transcription:
    t = Transcription()
    a = t.add_annotator(Annotator(step="import", name="test", kind="human"))
    for k, (role, s) in enumerate([("header", "THE HISTORY"), ("paragraph", "Body text."), ("page_number", "12")]):
        t.add_region(a, f"r{k}", [0, 60 * k, 1000, 50], role=role)
        t.add_line(a, f"r{k}_l0", region=f"r{k}", text=s)
    t.add_order(a, [r.id for r in t.regions], [ln.id for ln in t.lines])
    return t


def test_full_and_body_are_entries_with_the_layers_of_both_sides():
    full, body = scored_text("full"), scored_text("body")
    assert full.truth == full.output == ("body", "furniture", "notes") and full.maker is None
    assert body.truth == body.output == ("body", "notes")
    assert full.slots == ("text", "element", "table", "formula")
    assert full.sha256 != body.sha256 and full.sha256.startswith("sha256:")
    t = _page()
    assert text(t, "full") == text(t, ("body", "furniture", "notes")) == "THE HISTORY\nBody text.\n12"
    assert text(t, "body") == "Body text."
    assert full.texts(t, Transcription()) == ("THE HISTORY\nBody text.\n12", "")
    with pytest.raises(KeyError, match="unknown scored text 'both'"):
        scored_text("both")


def test_an_entry_names_known_layers_and_settings_only_with_a_class():
    base = {"schema": "linecaster.scored-text", "id": "x", "description": "d", "truth": ["body"], "output": ["body"]}
    assert ScoredTextDoc.model_validate(base).functional() == {"truth": ["body"], "output": ["body"], "settings": {}}
    with pytest.raises(ValueError, match="unknown layers"):
        ScoredTextDoc.model_validate({**base, "truth": ["bodies"]})
    with pytest.raises(ValueError, match="settings are a class's"):
        ScoredTextDoc.model_validate({**base, "settings": {"lines": 4}})
    # the description and the sources describe and are no part of the hash
    a = ScoredTextDoc.model_validate({**base, "description": "other", "sources": ["example.org"]})
    assert a.functional() == ScoredTextDoc.model_validate(base).functional()
