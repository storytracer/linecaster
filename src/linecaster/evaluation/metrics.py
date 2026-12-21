"""One page of an output against its ground truth: what linecaster prepares for the scorers of a benchmark (the two
texts per text and lane; the elements cut and matched, their tables and formulas paired, the reading order's
positions), each scorer's values as rows, and the page's summaries: the words per content role and the role
confusion of regions matched by their boxes."""
from __future__ import annotations

from collections import Counter
from typing import Any

from linecaster.data.policy import DEFAULT_POLICY, RenderingPolicy
from linecaster.data.transcription import Transcription
from linecaster.evaluation.counts import edit_counts
from linecaster.evaluation.illegible import keeps_word
from linecaster.evaluation.lanes import DEFAULT_LANE, normalize
from linecaster.evaluation.render import illegible_spans, line_text, scored_text, text as render_text
from linecaster.evaluation.tokens import DEFAULT_WORDS, tokens


def words(s: str, lane: str = DEFAULT_LANE, tokenizer: str = DEFAULT_WORDS) -> Counter:
    """The words of a text, for a page's role words: the ``tokenizer``'s tokens (``linecaster.evaluation.tokens``)
    of the lane's text (the one scored); a word with an illegible character is left out (no output can be required to
    have it)."""
    return Counter(w for w in tokens(normalize(s, lane), tokenizer) if keeps_word(w))


def _overlap(a: Counter, b: Counter) -> int:
    return sum((a & b).values())


def role_words(t: Transcription, policy: RenderingPolicy = DEFAULT_POLICY, lane: str = DEFAULT_LANE,
               strategy="literal", tokenizer: str = DEFAULT_WORDS) -> dict[str, Counter]:
    """Content role -> the words (by ``lane`` and ``tokenizer``) of the lines in regions of that role (lines in no
    region: ``paragraph``), each line written as the scored texts are: its illegible spans as U+FFFD, then the output
    ``strategy`` (a reference, or the strategy resolved)."""
    from linecaster.catalog.registry import catalog

    written = catalog().strategy(strategy, use="output") if isinstance(strategy, str) else strategy
    prec = policy.precedence.get("role")
    illegible = illegible_spans(t)
    out: dict[str, Counter] = {}
    for ln in t.ordered_lines():
        s = line_text(t, ln, illegible)
        if not s:
            continue
        region = t.region_of(ln)
        role = (t.classification(region, "role", prec) if region else None) or "paragraph"
        out.setdefault(role, Counter()).update(words(written.text(s), lane, tokenizer))
    return out


def iou(a, b) -> float:
    ax0, ay0, ax1, ay1 = a[0], a[1], a[0] + a[2], a[1] + a[3]
    bx0, by0, bx1, by1 = b[0], b[1], b[0] + b[2], b[1] + b[3]
    w, h = min(ax1, bx1) - max(ax0, bx0), min(ay1, by1) - max(ay0, by0)
    inter = max(w, 0) * max(h, 0)
    union = a[2] * a[3] + b[2] * b[3] - inter
    return inter / union if union > 0 else 0.0


def confusion(truth: Transcription, output: Transcription, threshold: float = 0.5,
              policy: RenderingPolicy = DEFAULT_POLICY) -> list[dict[str, Any]]:
    """The role confusion of regions matched one to one by IoU (greedy, highest first, at least ``threshold``);
    unmatched regions on either side against ``none``. Only regions with boxes take part."""
    prec = policy.precedence.get("role")
    ts = [r for r in truth.regions if r.box is not None]
    os_ = [r for r in output.regions if r.box is not None]
    pairs = sorted(((iou(a.box, b.box), i, j) for i, a in enumerate(ts) for j, b in enumerate(os_)), reverse=True)
    used_t, used_o, counts = set(), set(), Counter()
    for score, i, j in pairs:
        if score < threshold:
            break
        if i in used_t or j in used_o:
            continue
        used_t.add(i), used_o.add(j)
        counts[(truth.role(ts[i].id, prec) or "paragraph", output.role(os_[j].id, prec) or "paragraph")] += 1
    for i, r in enumerate(ts):
        if i not in used_t:
            counts[(truth.role(r.id, prec) or "paragraph", "none")] += 1
    for j, r in enumerate(os_):
        if j not in used_o:
            counts[("none", output.role(r.id, prec) or "paragraph")] += 1
    return [{"role_true": a, "role_output": b, "count": n} for (a, b), n in sorted(counts.items())]


def _memo(memo: dict, scorer, key, comparison):
    """``scorer.score(comparison)``, once for each scorer class, settings and ``key``: two scorers that are one
    computation with different rates (the element's CER and its normalized edit distance) share it."""
    k = (type(scorer), tuple(sorted(vars(scorer).items())), key)
    if k not in memo:
        memo[k] = scorer.score(comparison)
    return memo[k]


def _named(scorers) -> list[tuple[str, str | None, Any]]:
    """``scorers`` as triples of a measure, its scorer's id and the scorer: a mapping of measures to scorer ids, or
    ids (each its own measure), each the catalog entry's own scorer (``linecaster.evaluation.scorers.native``); or
    triples, or pairs of a measure and a scorer (no id)."""
    from linecaster.evaluation.scorers import native

    if isinstance(scorers, dict):
        return [(m, sid, native(sid)) for m, sid in scorers.items()]
    out = []
    for s in scorers:
        if isinstance(s, str):
            out.append((s, s, native(s)))
        elif len(s) == 2:
            out.append((s[0], None, s[1]))
        else:
            out.append(tuple(s))
    return out


def score_page(truth: Transcription, output: Transcription | None, texts=("full", "body"), lanes=(DEFAULT_LANE,),
               policy: RenderingPolicy = DEFAULT_POLICY, boxes: bool = True, strategy: str = "literal",
               scorers=(), tokenizer: str = DEFAULT_WORDS, prepare: bool = False) -> dict[str, Any]:
    """One page's texts compared: ``rows``, one per scored text (``texts``: catalog entries by id,
    ``linecaster.evaluation.render.scored_text``), lane and scorer of the text slot (``scorers``: ids of
    catalog entries whose scorer runs in this process, or pairs of an id and a scorer): the scorer's values, and ``conventions``:
    the normalizations the ground truth declares (``Source.normalized``) that the lane and the output strategy do not
    apply (``linecaster.evaluation.lanes.uncovered``). ``roles`` (role -> true, output, both word counts, by the first
    lane and ``tokenizer``) and, with ``boxes``, ``confusion``. With ``prepare``, ``prepared``: the two strings of
    every text and lane, for scorers that run elsewhere. Both texts are written by the output ``strategy``
    (``literal``: as read) before a lane normalizes them. A missing output (a failed page) counts as empty."""
    from linecaster.evaluation.lanes import lane as lane_of, uncovered
    from linecaster.catalog.registry import catalog

    output = output if output is not None else Transcription()
    written = catalog().strategy(strategy, use="output")
    scorers = _named(scorers)
    rows, prepared, memo = [], [], {}
    for name in texts:
        st = scored_text(name)
        if "text" not in st.slots:
            raise ValueError(f"the scored text {name} is not compared by scorers of the text slot")
        ref, hyp = st.texts(truth, output, policy, written)
        around = written.text(render_text(truth, st.output, policy)) if st.maker is not None else None
        for ln in lanes:
            ln = lane_of(ln)
            pair = st.pair(ref, hyp, ln, around)
            conventions = uncovered(truth.source.normalized, ln, strategy)
            if prepare:
                prepared.append({"text": name, "lane": ln, "reference": pair.reference, "output": pair.output,
                                 "conventions": conventions})
            for m, sid, scorer in scorers:
                rows.append({"slot": "text", "measure": m, "scorer": sid, "text": name, "lane": ln,
                             **_memo(memo, scorer, (name, ln), pair), "conventions": conventions})
    first = lane_of(lanes[0]) if lanes else DEFAULT_LANE
    rt = role_words(truth, policy, first, written, tokenizer)
    ro = role_words(output, policy, first, written, tokenizer)
    roles = {role: {"true": sum(rt.get(role, Counter()).values()), "output": sum(ro.get(role, Counter()).values()),
                    "both": _overlap(rt.get(role, Counter()), ro.get(role, Counter()))}
             for role in sorted(set(rt) | set(ro))}
    out = {"rows": rows, "roles": roles, "prepared": prepared}
    if boxes:
        out["confusion"] = confusion(truth, output, policy=policy)
    return out


#: the fields every element row has besides its scorer's values (``score_elements``)
ELEMENT_FIELDS = ("level", "slot", "measure", "scorer", "text", "lane", "side", "element", "index", "kind", "role", "layer",
                  "group", "match", "table_kind", "as_table", "attributes")


def _element_row(**fields) -> dict[str, Any]:
    row = dict.fromkeys(ELEMENT_FIELDS)
    row.update(level="element", **fields)
    return row


def score_elements(truth: Transcription, output: Transcription | None, texts=("full", "body"), lanes=(DEFAULT_LANE,),
                   policy: RenderingPolicy = DEFAULT_POLICY, strategy: str = "literal", settings=None,
                   tables: str = "data", matching_lane: str | None = None, scorers=(),
                   matching_unit: str = "grapheme") -> dict[str, Any]:
    """One page compared element by element (``linecaster.evaluation.elements``, ``linecaster.evaluation.matching``)
    by ``scorers`` (ids of catalog entries, or pairs of an id and a scorer, of the element, table, formula or order
    slot). ``rows``, one per
    scorer and:

    * element slot: each ground-truth element (``side`` ``truth``) of a text and lane, with the values its group's
      comparison gives it (a missed element all deletions), and each output element no ground-truth element of that
      text matches (``side`` ``output``; all insertions);
    * table slot: each ground-truth table of a text and lane, against the output table of its group (``as_table``:
      whether there is one);
    * formula slot: each ground-truth formula of the first text, its cleaned LaTeX without spaces against that of
      the output formula of its group (``linecaster.normalization.formulas.clean``);
    * order slot: the page (``level`` ``page``): the output's positions of the matched ground-truth elements that the
      ground truth orders (furniture an order leaves out is not ordered).

    And ``page``: the groups' kinds, ``tables_output`` and ``tables_output_matched``. Both sides are written by the
    output ``strategy``, then each lane (a formula as LaTeX between delimiters, so that a lane that reads formulas
    reads it as the characters it prints; elements with nothing in the matching lane are matched among themselves
    by their text as written); elements are matched once, by ``matching_lane`` (default the first lane; a
    benchmark's ``elements.lane``, ``alnum`` by default), in ``matching_unit``s."""
    from linecaster.catalog.registry import catalog
    from linecaster.evaluation.api import ElementGroup, FormulaPair, Order, TablePair
    from linecaster.normalization.formulas import clean
    from linecaster.evaluation.counts import units
    from linecaster.evaluation.elements import elements
    from linecaster.evaluation.lanes import lane as lane_of
    from linecaster.evaluation.matching import Settings, encode, match, similarity

    settings = settings or Settings()
    written = catalog().strategy(strategy, use="output")
    te, oe = elements(truth, policy, tables), elements(output, policy, tables)
    lanes = [lane_of(x) for x in lanes] or [DEFAULT_LANE]
    ml = lane_of(matching_lane) if matching_lane else lanes[0]
    by_slot: dict[str, list] = {}
    for m, sid, scorer in _named(scorers):
        by_slot.setdefault(scorer.slot, []).append((m, sid, scorer))
    memo: dict = {}

    def prepared(e, ln):
        # a formula is LaTeX: between delimiters, on one line, the lanes that read formulas read it as what it prints
        content = "\\(" + " ".join(e.content.split()) + "\\)" if e.kind == "formula" else e.content
        return normalize(written.text(content), ln)

    a, b = encode([units(prepared(e, ml), matching_unit) for e in te],
                  [units(prepared(e, ml), matching_unit) for e in oe])
    groups = match(a, b, settings)
    # elements with nothing in the matching lane (a row of asterisks, a rule of dashes) cannot match there: they
    # are matched among themselves by their text as written, before any of them counts as missed or extra
    bare_g = [g for grp in groups if grp.kind == "missed" for g in grp.truth if len(a[g]) == 0]
    bare_o = [o for grp in groups if grp.kind == "extra" for o in grp.output if len(b[o]) == 0]
    if bare_g and bare_o:
        from linecaster.evaluation.matching import Group

        a2, b2 = encode([units(prepared(te[g], DEFAULT_LANE), matching_unit) for g in bare_g],
                        [units(prepared(oe[o], DEFAULT_LANE), matching_unit) for o in bare_o])
        again = [Group(grp.kind, tuple(bare_g[g] for g in grp.truth), tuple(bare_o[o] for o in grp.output))
                 for grp in match(a2, b2, settings)]
        moved_g, moved_o = set(bare_g), set(bare_o)
        groups = [grp for grp in groups if not (grp.kind == "missed" and grp.truth[0] in moved_g)
                  and not (grp.kind == "extra" and grp.output[0] in moved_o)] + again
        groups.sort(key=lambda grp: (0, grp.truth[0]) if grp.truth else (1, grp.output[0]))
    rows: list[dict[str, Any]] = []

    def ident(e):
        return e.region or (e.lines[0] if e.lines else f"#{e.index}")

    def attrs(e):
        return [[s, v] for s, v in e.attributes]

    def described(e, side: str) -> dict[str, Any]:
        return dict(side=side, element=ident(e), index=e.index, kind=e.kind, role=e.role, layer=e.layer,
                    table_kind=e.table_kind, attributes=attrs(e))

    # tables and formulas paired within their groups, once (by the matching lane's similarity)
    table_pair: dict[int, int | None] = {}
    formula_pair: dict[int, int | None] = {}
    for kind, pairing in (("table", table_pair), ("formula", formula_pair)):
        for grp in groups:
            gs = [g for g in grp.truth if te[g].kind == kind]
            os_ = [o for o in grp.output if oe[o].kind == kind]
            free = list(os_)
            for g in gs:
                best = max(free, key=lambda o: (similarity(a[g], b[o]), -o), default=None)
                pairing[g] = best
                if best is not None:
                    free.remove(best)
    tables_output = sum(1 for e in oe if e.kind == "table")
    tables_output_matched = sum(1 for o in table_pair.values() if o is not None)

    def cells_as_written(g: int, o: int | None, text_of) -> tuple:
        both = (te[g].table, oe[o].table) if o is not None else (te[g].table,)
        return tuple(text_of(" ".join((c.text or "").split())) for t in both for c in t.cells)

    for t_index, name in enumerate(texts):
        st = scored_text(name)
        used = sorted(s for s in by_slot if s in ("element", "table") or (s == "formula" and t_index == 0))
        refused = [s for s in used if s not in st.slots]
        if refused:
            raise ValueError(f"the scored text {name} is not compared by scorers of the {', '.join(refused)} slot")
        layers, out_layers = st.truth, st.output
        for ln in lanes:
            text_of = (lambda s, ln=ln: normalize(written.text(s), ln))
            for k, grp in enumerate(groups):
                gs = [g for g in grp.truth if te[g].layer in layers]
                os_ = [o for o in grp.output if oe[o].layer in out_layers]
                common = dict(text=name, lane=ln, group=k, match=grp.kind)
                if gs:
                    hyp = " ".join(prepared(oe[o], ln) for o in os_)
                    group = ElementGroup(tuple(prepared(te[g], ln) for g in gs), hyp)
                    for m, sid, scorer in by_slot.get("element", ()):
                        for g, values in zip(gs, _memo(memo, scorer, group, group)):
                            rows.append(_element_row(**common, slot="element", measure=m, scorer=sid,
                                                     **described(te[g], "truth"), **values))
                    for g in gs:
                        e = te[g]
                        if e.kind != "table":
                            continue
                        o = table_pair.get(g)
                        pair = TablePair(e.table, oe[o].table if o is not None else None, text_of)
                        for m, sid, scorer in by_slot.get("table", ()):
                            # the structure once per pair; the contents once per distinct writing of the cells
                            key = (g, o) if getattr(scorer, "structure_only", False) else (
                                g, o, cells_as_written(g, o, text_of))
                            rows.append(_element_row(**{**common, **described(e, "truth")}, slot="table", measure=m, scorer=sid,
                                                     **_memo(memo, scorer, key, pair), as_table=o is not None))
                else:
                    for o in os_:
                        e = oe[o]
                        group = ElementGroup((), prepared(e, ln))
                        for m, sid, scorer in by_slot.get("element", ()):
                            values = _memo(memo, scorer, group, group)[0]
                            if not values.get("i") and not values.get("m"):
                                continue                     # an output element without text adds nothing
                            rows.append(_element_row(**common, slot="element", measure=m, scorer=sid,
                                                     **described(e, "output"), **values))
        if t_index == 0:                                     # formulas: no lane writes LaTeX; the first text's
            for k, grp in enumerate(groups):
                for g in (g for g in grp.truth if te[g].layer in layers and te[g].kind == "formula"):
                    e, o = te[g], formula_pair.get(g)
                    other = oe[o] if o is not None else None
                    pair = FormulaPair("".join(clean(e.latex or e.content).split()),
                                       "".join(clean(other.latex or other.content).split()) if other else "")
                    for m, sid, scorer in by_slot.get("formula", ()):
                        rows.append(_element_row(text=name, lane=None, group=k, match=grp.kind, slot="formula",
                                                 measure=m, scorer=sid, **described(e, "truth"), **_memo(memo, scorer, pair, pair)))

    ranked = truth.region_ranks()
    positions = {}
    for grp in groups:
        if grp.truth and grp.output:
            for g in grp.truth:
                if not ranked or te[g].region is None or te[g].region in ranked:     # what the truth orders
                    positions[g] = min(grp.output)
    order = Order(tuple(positions[g] for g in sorted(positions)))
    for m, sid, scorer in by_slot.get("order", ()):
        rows.append({"level": "page", "slot": "order", "measure": m, "scorer": sid, **scorer.score(order)})
    kinds = Counter(grp.kind for grp in groups)
    page = {"groups": len(groups), **{f"groups_{k}": kinds.get(k, 0) for k in
                                      ("one", "split", "merge", "many", "missed", "extra", "page")},
            "elements_truth": len(te), "elements_output": len(oe), "tables_output": tables_output,
            "tables_output_matched": tables_output_matched}
    return {"rows": rows, "page": page}
