"""An entry of the catalog that decides how texts are compared or written (a normalization, a strategy, a rendering
policy, a comparison policy) names its sources where it follows one, and is linecaster's own rule where it names
none; the sources are no part of what it does."""
from __future__ import annotations

from linecaster.catalog.registry import catalog


def test_sources_are_no_part_of_an_entry_s_hash():
    c = catalog()
    doc = c.normalizations["line-end-hyphens"][1]
    assert doc.sources and "Omni Parse Bench" in doc.sources[0]
    assert c.normalization_functional(doc) == c.normalization_functional(doc.model_copy(update={"sources": []}))
    pid, (_, policy) = next(iter(c.policies.items()))
    assert c.policy_functional(policy) == c.policy_functional(policy.model_copy(update={"sources": ["x"]}))
    cid, (_, comparison) = next(iter(c.comparisons.items()))
    assert comparison.functional() == comparison.model_copy(update={"sources": ["x"]}).functional()
    assert c.strategies["typographic"][1].sources


def test_an_entry_without_sources_is_shown_as_linecaster_s_own_rule():
    from linecaster.docs.catalog import normalization_page, strategy_page

    c = catalog()
    own = next(n for n, (_, d) in c.normalizations.items() if not d.sources)
    assert "linecaster's own rule" in normalization_page(c, own)
    assert "## Sources" in normalization_page(c, "line-end-hyphens") and "Omni Parse Bench" in strategy_page(c, "typographic")
