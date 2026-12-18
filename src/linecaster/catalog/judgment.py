"""The judgment task entry (``judgments/<id>.yaml``, ``linecaster.judgment``): what a judge and the people who review
it are asked about one kind of item, declared once (``docs/reference/judgments.md``).

A judgment task names its **target** (what is judged against its page: a zone of it, one ``text``, two texts side
by side, a ``pair``, or a ``difference``, a place where two texts differ, with its context), its **scheme** (a
closed vocabulary of the catalog: the verdicts with their definitions), the **views** shown (the page, a crop around
the target, the texts, the context), a **rubric** (further rules in the scheme's terms) and, for a target with two
sides, the **order** they are shown in (``both``: the judge is asked in both orders, its answers read back
through the scheme's ``mirror``, and two answers that differ are ``cannot_tell``; people see one order per item,
drawn from ``seed``). The question a judge is asked
is generated from the task and the vocabulary, never paraphrased (``linecaster.judgments.judge``), and the review
tool shows people the same definitions.

Kept apart from ``linecaster.catalog.schema`` and importing nothing of linecaster but the vocabulary's targets.
"""
from __future__ import annotations

import datetime as dt
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from linecaster.catalog.vocabulary import SIDED_TARGETS

#: what a judgment task judges against its page
JUDGMENT_TARGETS = ("page", "region", "line", "text", "pair", "difference")
#: what the judge and the people are shown
VIEWS = ("page", "crop", "texts", "context")


class _Doc(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Sides(_Doc):
    """How the two sides of a ``pair`` or ``difference`` are named where they are shown."""

    a: str = Field("transcription A", description="the first side's name as shown (a role at most, never its source)")
    b: str = Field("transcription B", description="the second side's name as shown (a role at most, never its source)")


class JudgmentProvenance(_Doc):
    derived_from: list[str] = Field(default_factory=list, description="where the task's wording comes from")
    created: dt.date | None = None


class JudgmentDoc(_Doc):
    """A judgment task. Its functional content (hashed in ``catalog.index``) is everything but ``description`` and
    ``provenance``: what a judge is asked and what people see."""

    schema_: Literal["linecaster.judgment"] = Field(alias="schema")
    id: str
    description: str = Field(description="what the task decides, in a sentence (not functional)")
    target: Literal["page", "region", "line", "text", "pair", "difference"] = Field(
        description="what is judged against its page: a zone (page, region, line), one text (text), two texts "
                    "side by side (pair), a place where two texts differ with its context (difference)")
    scheme: str = Field(description="the vocabulary of the verdicts (vocabularies/<scheme>.yaml), closed, with the "
                                    "target among its targets")
    views: list[Literal["page", "crop", "texts", "context"]] = Field(
        min_length=1, description="what is shown, in this order: the page, a crop around the target, the texts "
                                  "(of a difference: each side's words there), the context (the words around a "
                                  "difference, the place marked)")
    rubric: list[str] = Field(default_factory=list, description="further rules, each a sentence in the scheme's terms, "
                                                                "shown after the definitions")
    order: Literal["fixed", "random", "both"] = Field(
        "fixed", description="a target with two sides: fixed (A first), random (one order per item, from seed), "
                             "both (the judge asked in both orders, its answers read back through the scheme's "
                             "mirror; people see one order per item, from seed)")
    sides: Sides = Field(default_factory=Sides)
    seed: int = Field(0, description="the seed of the order per item (random, both)")
    provenance: JudgmentProvenance = Field(default_factory=JudgmentProvenance)
    support: Literal["core", "experimental", "legacy"] = "experimental"

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    @field_validator("id")
    @classmethod
    def _id(cls, v):
        import re

        if not re.match(r"^[a-z0-9][a-z0-9.\-]*$", v):
            raise ValueError(f"judgment task ids are lowercase slugs: {v!r}")
        return v

    @model_validator(mode="after")
    def _shape(self):
        if self.order != "fixed" and self.target not in SIDED_TARGETS:
            raise ValueError(f"order {self.order} needs a target with two sides ({', '.join(SIDED_TARGETS)})")
        if "context" in self.views and self.target != "difference":
            raise ValueError("the view context belongs to a difference")
        if "texts" in self.views and self.target in ("page", "region", "line"):
            raise ValueError("the view texts needs a target with text (text, pair, difference)")
        if len(set(self.views)) != len(self.views):
            raise ValueError(f"views: a view twice in {self.views}")
        return self

    @property
    def sided(self) -> bool:
        """Whether the target has two sides, A and B."""
        return self.target in SIDED_TARGETS

    def functional(self) -> dict:
        """What it does: everything but its description and provenance, as the index hashes it."""
        return self.model_dump(mode="json", by_alias=True, exclude={"description", "provenance"},
                               exclude_defaults=True)
