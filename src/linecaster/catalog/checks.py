"""The check set entry (``checks/<id>.yaml``, ``linecaster.check-set``): truth checks of a ground truth's pages, each a
test on the page's signals with its thresholds, the kind of defect it finds and what a page it finds gets (flagged
for review or excluded) (``docs/reference/evaluation.md``, "Truth checks").

A check set is data: every threshold, pattern and action is in the entry, none in code
(``linecaster.evaluation.checks`` computes the signals and applies the entry). A downstream project's own check set
is the same file outside the catalog (``linecaster ground-truth check --checks FILE.yaml``), and is recorded the same
way, by its hash.

Kept apart from ``linecaster.catalog.schema`` (which lists it among the formats), and importing nothing of linecaster.
"""
from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

#: the kinds of defect a truth check finds
FINDS = ("non_corresponding", "partial", "structure", "markup")
#: what a page a truth check finds gets: flagged for review, or excluded from what is built on the ground truth
ACTIONS = ("review", "exclude")
#: the signal families (``<family>.<name>``) and, for those with a closed list, their names
SIGNALS: dict[str, tuple[str, ...] | None] = {
    "model": None,                       # a decision tagger's probability of yes, by scheme
    "truth": ("words", "characters", "pictures", "tables", "data_tables", "formulas", "picture_only", "blank"),
    "reference": ("words", "shared", "coverage", "precision", "missing", "missing_real"),
    "pattern": None,                     # the matches of the check set's patterns, by pattern
    "removed": None,                     # the same in the text of lines a rendering leaves out
    "item": ("first", "last", "edge"),
}
_NAME = re.compile(r"^[a-z][a-z0-9_.-]*$")
_SIGNAL = re.compile(r"^(model|truth|reference|pattern|removed|item)\.([a-z][a-z0-9_]*)$")


class _Doc(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Bounds(_Doc):
    """Bounds on one signal; every bound given must hold."""

    min: float | None = Field(None, description="the signal is at least this")
    above: float | None = Field(None, description="the signal is greater than this")
    max: float | None = Field(None, description="the signal is at most this")
    below: float | None = Field(None, description="the signal is less than this")

    @model_validator(mode="after")
    def _some(self):
        if all(v is None for v in (self.min, self.above, self.max, self.below)):
            raise ValueError("a bound needs min, above, max or below")
        return self

    def holds(self, value: float) -> bool:
        """Whether ``value`` lies within every bound given."""
        return ((self.min is None or value >= self.min) and (self.above is None or value > self.above)
                and (self.max is None or value <= self.max) and (self.below is None or value < self.below))


class Check(_Doc):
    """One truth check: a page is found when every bound of ``when`` holds for its signals."""

    id: str = Field(description="the check's name, unique in its set (lowercase, digits, '.', '-' and '_')")
    finds: Literal["non_corresponding", "partial", "structure", "markup"] = Field(
        description="the kind of defect: non_corresponding (the transcription is of another page or holds text not "
                    "on it), partial (it covers only part of the page), structure (its structure disagrees with "
                    "the page's: a table, formula or figure on one side only), markup (the source's markup left in "
                    "the text)")
    when: dict[str, Bounds] = Field(min_length=1, description="signal -> its bounds; all must hold. A page without "
                                                              "one of the signals is not checked")
    score: str | None = Field(None, description="the signal reported as the finding's score (default: the first of "
                                                "when)")
    action: Literal["review", "exclude"] = Field(description="what a page found gets: review (flagged for a "
                                                             "person), exclude (left out of what is built on the "
                                                             "ground truth)")
    reason: str = Field(min_length=1, description="what a finding means, as one sentence a reviewer reads")
    why: str | None = Field(None, description="why the check and its thresholds are as they are (not functional)")

    @field_validator("id")
    @classmethod
    def _id(cls, v):
        if not _NAME.match(v):
            raise ValueError(f"check ids are lowercase names with digits, '.', '-' and '_': {v!r}")
        return v

    @model_validator(mode="after")
    def _signals(self):
        for name in [*self.when, *([self.score] if self.score else [])]:
            m = _SIGNAL.match(name)
            if m is None:
                raise ValueError(f"{name!r} is no signal (<family>.<name>; families: {', '.join(SIGNALS)})")
            names = SIGNALS[m.group(1)]
            if names is not None and m.group(2) not in names:
                raise ValueError(f"{name!r}: {m.group(1)} signals are {', '.join(names)}")
        return self

    def scored_by(self) -> str:
        """The signal reported as the score."""
        return self.score or next(iter(self.when))


class Tagger(_Doc):
    """Whose answers the ``model.*`` signals are."""

    engine: str = Field("tagging.decision.v1", description="the tagging engine whose raw output holds the "
                                                           "probabilities of yes (by scheme)")
    revision: str | None = Field(None, description="the model's revision the annotator must record; none: any")


class CheckSetDoc(_Doc):
    """A check set. Its functional content (hashed in ``catalog.index`` and recorded with every finding) is
    everything but ``description``, the checks' ``why`` and ``provenance``."""

    schema_: Literal["linecaster.check-set"] = Field(alias="schema")
    id: str = Field(description="the check set's id, also its file's name")
    description: str = Field(description="what the checks look for, in a sentence (not functional)")
    tagger: Tagger = Field(default_factory=Tagger, description="whose answers the model.* signals are")
    reference: str = Field("ocr_original", description="the transcription of the page the reference.* signals "
                                                       "compare the ground truth with (another reading of the page, "
                                                       "such as the OCR delivered with it)")
    real_word: str = Field(r"[^\W\d_]{3,}", description="reference.missing_real counts the reference's words that "
                                                        "match this expression in full (a word, not noise read from "
                                                        "a picture)")
    patterns: dict[str, str] = Field(default_factory=dict, description="name -> a regular expression whose matches "
                                                                       "in the ground truth's text are the signal "
                                                                       "pattern.<name>, in the text of the lines "
                                                                       "it leaves out removed.<name>")
    checks: list[Check] = Field(min_length=1, description="the checks, in the order they are reported")
    provenance: list[str] = Field(default_factory=list, description="where the checks come from (not functional)")

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    @model_validator(mode="after")
    def _shape(self):
        if not _NAME.match(self.id):
            raise ValueError(f"check set ids are lowercase names with digits, '.', '-' and '_': {self.id!r}")
        ids = [c.id for c in self.checks]
        if len(set(ids)) != len(ids):
            raise ValueError(f"check ids repeat: {sorted(i for i in set(ids) if ids.count(i) > 1)}")
        for expr in (self.real_word, *self.patterns.values()):
            re.compile(expr)
        bad = [k for k in self.patterns if not re.match(r"^[a-z][a-z0-9_]*$", k)]
        if bad:
            raise ValueError(f"pattern names are lowercase names with underscores: {bad}")
        for c in self.checks:
            for name in [*c.when, c.scored_by()]:
                if name.startswith(("pattern.", "removed.")) and name.split(".", 1)[1] not in self.patterns:
                    raise ValueError(f"check {c.id}: {name} names no pattern of the set ({sorted(self.patterns)})")
        return self

    def functional(self) -> dict:
        """What it does: everything but its description, the checks' reasons for being and its provenance."""
        data = self.model_dump(mode="json", by_alias=True, exclude={"description", "provenance"},
                               exclude_none=True)
        for c in data["checks"]:
            c.pop("why", None)
        return data

    def check_functional(self, check_id: str) -> dict:
        """What one check does: the check and the set's settings its signals depend on."""
        data = self.functional()
        (check,) = [c for c in data["checks"] if c["id"] == check_id]
        return {"check": check, **{k: data[k] for k in ("tagger", "reference", "real_word", "patterns") if k in data}}


__all__ = ["ACTIONS", "FINDS", "SIGNALS", "Bounds", "Check", "CheckSetDoc", "Tagger"]
