"""Two transcriptions of one edition compared word by word (``linecaster transcriptions compare``): ``compare`` aligns
the words of two sequences of pages, ``a`` (the one whose pages are counted: a ground truth's pages, say) and ``b``
(another transcription of the same print: an edition read with ``linecaster.formats.edition``, say), tests whether
they are the same edition, and lists their differences.

What is compared, and how, is a comparison policy (a catalog entry, ``comparisons/<id>.yaml``;
``linecaster.catalog.schema.ComparisonDoc``):

- **the words**: each page's text in the policy's layers under its rendering policy (``linecaster.evaluation.render``:
  the running text, without footnotes, sidenotes and tables, for ``editions``), through the comparison strategy
  (``reading`` by default), cut into words (``WORD``: letters and digits, with apostrophes inside a word);
- **the alignment**: the n-grams of ``ngram`` words that occur once on each side and on both are alignment anchors; the longest
  chain of them increasing on both sides is kept (a longest increasing subsequence), and the words between two
  anchors are aligned by Levenshtein's edit operations (rapidfuzz). Pages one side lacks become one gap instead of
  scattered matches;
- **the differences**: a difference of at most ``small`` words a side is a **small difference**, classified
  (``CLASSES``), a larger one a **large difference**, kept apart. Words of ``b`` before ``a``'s first word or after its last are not differences;
- **the edition test**: each page break of ``b`` (where each of its pages but the first begins) is mapped through the
  alignment to ``a``: it is tested where one of the three words after it is aligned, and it lands where that word is
  at most ``tolerance`` words from a page start of ``a``. ``a`` and ``b`` are the same edition where at least
  ``aligned`` of ``a``'s words are aligned as equal and at least ``breaks_land`` of at least ``breaks_tested`` tested
  breaks land (``VERDICTS``).

The result (``Comparison``) holds a summary, a row per page of ``a`` (its words, equal words, small differences by
substantive and other, words in large differences), the small differences and the large ones; ``write`` stores them as
Parquet with a record (``comparison.json``) that names the policy, the strategy and the rendering policy with their
hashes, each side's source and conventions, and the linecaster that wrote it.
"""
from __future__ import annotations

import json
import re
import unicodedata
from bisect import bisect_right
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import regex

from linecaster.data.page import Page
from linecaster.data.transcription import Transcription

SCHEMA = "linecaster.comparison-record/1"
#: a word: letters, combining marks and digits of any script, with apostrophes inside it (marks count: casefolding
#: writes some precomposed letters as a letter and its marks, ὔ as ὔ)
WORD = regex.compile(r"[\p{L}\p{M}\p{N}]+(?:'[\p{L}\p{M}\p{N}]+)*")
#: the classes of a small difference, in the order they are tried
CLASSES = ("numbers_math", "letters", "join_split", "page_divided", "compound", "markers", "diacritics",
           "apostrophe_plural", "word_missing_or_extra", "word_substitution")
#: the classes that change what the text says
SUBSTANTIVE = frozenset({"word_substitution", "word_missing_or_extra"})
#: TeX's names that a formula written as text leaves as words
_TEX = frozenset({"frac", "tfrac", "dfrac", "omega", "phi", "alpha", "beta", "gamma", "delta", "mu", "pi", "theta",
                  "sqrt", "cdot", "times", "left", "right", "mathrm", "text", "int", "log", "sum", "lambda", "rho",
                  "sigma", "tau"})
#: the verdicts of the edition test
VERDICTS = ("same edition", "same text, no page test", "same text, other setting", "other text")


# ------------------------------------------------------------------------------------------------ words
def words(text: str) -> list[str]:
    """The words of a text (``WORD``), in order."""
    return WORD.findall(text or "")


def page_words(t: Transcription, policy, layers: Sequence[str], strategy) -> list[str]:
    """The words of one page: its text in ``layers`` under the rendering policy ``policy``, through ``strategy``
    (a ``ResolvedStrategy``)."""
    from linecaster.evaluation.render import text

    return words(strategy.text(text(t, tuple(layers), policy)))


# ------------------------------------------------------------------------------------------------ alignment
def alignment_anchors(a: Sequence[str], b: Sequence[str], n: int) -> list[tuple[int, int]]:
    """The n-grams of ``n`` words unique on each side and common to both, as (position in ``a``, position in ``b``):
    the longest chain increasing on both sides."""
    def unique(s):
        seen: dict[tuple, int] = {}
        dup: set[tuple] = set()
        for i in range(len(s) - n + 1):
            g = tuple(s[i:i + n])
            if g in seen:
                dup.add(g)
            else:
                seen[g] = i
        return {g: i for g, i in seen.items() if g not in dup}

    ua, ub = unique(a), unique(b)
    pairs = sorted((i, ub[g]) for g, i in ua.items() if g in ub)
    tails: list[int] = []
    tails_at: list[int] = []
    prev = [-1] * len(pairs)
    for k, (_, j) in enumerate(pairs):
        p = bisect_right(tails, j)
        if p > 0:
            prev[k] = tails_at[p - 1]
        if p == len(tails):
            tails.append(j)
            tails_at.append(k)
        else:
            tails[p] = j
            tails_at[p] = k
    out, k = [], tails_at[-1] if tails_at else -1
    while k >= 0:
        out.append(pairs[k])
        k = prev[k]
    return out[::-1]


def opcodes(a: Sequence[str], b: Sequence[str], n: int) -> list[tuple[str, int, int, int, int]]:
    """The edit operations (tag, a's start, a's end, b's start, b's end) that turn ``a`` into ``b``, anchored
    (``alignment_anchors``): ``equal`` for each anchor, Levenshtein's operations between two (``replace``, ``insert``,
    ``delete``, ``equal``)."""
    from rapidfuzz.distance import Levenshtein

    ops: list[tuple[str, int, int, int, int]] = []
    pa = pb = 0

    def between(i: int, j: int) -> None:
        if i > pa or j > pb:
            if i == pa:
                ops.append(("insert", pa, pa, pb, j))
            elif j == pb:
                ops.append(("delete", pa, i, pb, pb))
            else:
                for op in Levenshtein.opcodes(list(a[pa:i]), list(b[pb:j])):
                    ops.append((op.tag, op.src_start + pa, op.src_end + pa, op.dest_start + pb, op.dest_end + pb))

    for i, j in alignment_anchors(a, b, n):
        if i < pa or j < pb:                           # overlaps the anchor before
            continue
        between(i, j)
        ops.append(("equal", i, i + n, j, j + n))
        pa, pb = i + n, j + n
    between(len(a), len(b))
    return ops


# ------------------------------------------------------------------------------------------------ classes
def _plain(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s) if not unicodedata.combining(c)).lower()


def classify(a: Sequence[str], b: Sequence[str], before: tuple[str, str] = ("", ""), after: tuple[str, str] = ("", ""),
             markers: frozenset[str] = frozenset()) -> str:
    """The class (``CLASSES``) of a small difference: ``a``'s words against ``b``'s, with the word before and after
    it on each side (``before``, ``after``: a's, b's), case-insensitively. ``markers``: words a transcription adds as
    marks of its own (lowercase), a difference of only those is ``markers``."""
    both = [*a, *b]
    if any(re.fullmatch(r"\d+([.,]\d+)?", w) or w.lower() in _TEX for w in both):
        return "numbers_math"
    if both and all(len(w) == 1 and w.lower() not in ("a", "i", "o") for w in both):
        return "letters"
    ja, jb = ("".join(x).lower().replace("'", "") for x in (a, b))
    pa, pb = (x.lower().replace("'", "") for x in before)
    na, nb = (x.lower().replace("'", "") for x in after)
    if ja == jb:
        return "join_split"
    if a and b and (ja + na == jb or ja == jb + nb):
        return "page_divided"
    if (ja + na == jb + nb or pa + ja == pb + jb
            or (a and b and (ja == pa + jb or jb == pa + ja or ja == pb + jb or jb == pb + ja))):
        return "compound"
    if markers and {w.lower() for w in both} <= markers:
        return "markers"
    if _plain(ja) == _plain(jb):
        return "diacritics"
    if re.sub(r"s$", "", ja) == re.sub(r"s$", "", jb):
        return "apostrophe_plural"
    if not a or not b:
        return "word_missing_or_extra"
    return "word_substitution"


# ------------------------------------------------------------------------------------------------ comparing
@dataclass
class Side:
    """One side's pages as compared: their ids, labels, positions and words."""

    page_ids: list[str]
    labels: list[str | None]
    positions: list[int | None]
    words: list[list[str]]
    sources: list[dict] = field(default_factory=list)

    @property
    def flat(self) -> tuple[list[str], list[int], list[int]]:
        """All words in order, the page of each, and where each page's words begin."""
        out, page, firsts = [], [], []
        for k, ws in enumerate(self.words):
            firsts.append(len(out))
            out += ws
            page += [k] * len(ws)
        return out, page, firsts


@dataclass
class Comparison:
    """What ``compare`` found: ``summary`` (one row: sizes, the share of ``a``'s words aligned, differences, the
    edition test and its verdict), ``pages`` (a row per page of ``a``), ``differences`` (the small ones, classified),
    ``large`` (the large ones), and ``record`` (what was compared and how, with hashes)."""

    summary: dict[str, Any]
    pages: list[dict[str, Any]]
    differences: list[dict[str, Any]]
    large: list[dict[str, Any]]
    record: dict[str, Any]


def _transcription(page: Page, name: str | None) -> Transcription | None:
    if name is not None:
        return page.transcriptions.get(name)
    if len(page.transcriptions) == 1:
        return next(iter(page.transcriptions.values()))
    return page.transcriptions.get("ground_truth")


def _source(t: Transcription) -> dict:
    rules = [a for a in t.annotators if a.conventions]
    return {k: v for k, v in {"format": t.source.format, "uri": t.source.uri, "sha256": t.source.sha256,
                              "dataset": t.source.dataset,
                              "conventions": rules[0].conventions if rules else None,
                              "conventions_sha256": rules[0].conventions_sha256 if rules else None}.items()
            if v is not None}


def side(pages: Sequence[Page], policy, layers: Sequence[str], strategy, transcription: str | None = None) -> Side:
    """The words of ``pages`` (in the order given) as compared: each page's ``transcription`` (default: its only
    one, else ``ground_truth``; a page without it has no words)."""
    ids, labels, positions, ws, sources, seen = [], [], [], [], [], set()
    for p in pages:
        t = _transcription(p, transcription)
        ids.append(p.page_id)
        labels.append(p.metadata.get("page_label", p.metadata.get("label")))
        positions.append(p.sequence)
        ws.append(page_words(t, policy, layers, strategy) if t is not None else [])
        if t is not None:
            s = _source(t)
            key = json.dumps(s, sort_keys=True)
            if key not in seen:
                seen.add(key)
                sources.append(s)
    return Side(ids, labels, positions, ws, sources)


def _policy(policy):
    from linecaster.catalog.registry import catalog, canonical_sha256
    from linecaster.catalog.schema import ComparisonDoc

    c = catalog()
    if isinstance(policy, str):
        doc = c.comparisons[c.comparison(policy).id][1]
    elif isinstance(policy, ComparisonDoc):
        doc = policy
    else:
        doc = ComparisonDoc.model_validate(policy)
    return doc, canonical_sha256(doc.functional())


def compare(a: Sequence[Page], b: Sequence[Page], policy="editions", *, strategy: str | None = None,
            a_transcription: str | None = None, b_transcription: str | None = None,
            markers: Sequence[str] = ()) -> Comparison:
    """Compares two transcriptions of one edition, page sequences ``a`` and ``b``, word by word.

    Args:
        a: the pages whose words are counted (each difference is on one of them), in order.
        b: the other transcription's pages, in order; where each but the first begins is a page break the edition
            test maps onto ``a``.
        policy: the comparison policy (a catalog entry's id, a ``ComparisonDoc`` or its fields as a dict).
        strategy: a comparison strategy in place of the policy's (a strategy's id or normalizations joined by +).
        a_transcription, b_transcription: the transcription of each page compared (default: a page's only one,
            else ``ground_truth``).
        markers: words a transcription adds as marks of its own (an illustration's mark, say), whose differences
            are the class ``markers``; none by default.

    Example:
        result = compare(truth_pages, edition.pages)
        result.summary["verdict"], result.summary["substantive"]
    """
    from linecaster.catalog.registry import catalog

    doc, policy_sha = _policy(policy)
    c = catalog()
    rendering = c.policy(doc.rendering)
    from linecaster.catalog.registry import canonical_sha256

    rendering_sha = canonical_sha256(c.policy_functional(c.policies[doc.rendering][1]))
    strat = c.strategy(strategy or doc.strategy, use="comparison")
    n, small, test = doc.ngram, doc.small, doc.edition
    marks = frozenset(m.lower() for m in markers)
    sa = side(a, rendering, doc.layers, strat, a_transcription)
    sb = side(b, rendering, doc.layers, strat, b_transcription)
    wa, apage, firsts = sa.flat
    wb, _, bfirsts = sb.flat
    eq_a = [False] * len(wa)
    b2a: dict[int, int] = {}
    stats = [dict(equal=0, substantive=0, other=0, large=0) for _ in sa.words]
    differences, large = [], []

    def where(i1: int) -> dict:
        k = apage[min(i1, len(apage) - 1)]
        return dict(page_id=sa.page_ids[k], page_label=sa.labels[k], position=sa.positions[k],
                    pos=round((min(i1, len(wa)) - firsts[k]) / max(1, len(sa.words[k])), 3)), k

    for tag, i1, i2, j1, j2 in opcodes(wa, wb, n):
        if tag == "equal":
            for d in range(i2 - i1):
                eq_a[i1 + d] = True
                b2a[j1 + d] = i1 + d
            continue
        xa, xb = wa[i1:i2], wb[j1:j2]
        if not apage:
            continue
        if len(xa) > small or len(xb) > small:
            for i in range(i1, i2):
                stats[apage[i]]["large"] += 1
            if xa or 0 < i1 < len(wa):
                loc, _ = where(i1)
                large.append(dict(**loc, pages=len({apage[i] for i in range(i1, i2)}), a_words=len(xa),
                                   b_words=len(xb), a=" ".join(xa[:80]), b=" ".join(xb[:80]),
                                   context=" ".join(wa[max(0, i1 - 6):i1]) + " [[…]] " + " ".join(wa[i2:i2 + 6])))
            continue
        if not xa and (i1 == 0 or i1 >= len(wa)):      # b's words before a's first or after its last
            continue
        cls = classify(xa, xb, (wa[i1 - 1] if i1 else "", wb[j1 - 1] if j1 else ""),
                       (wa[i2] if i2 < len(wa) else "", wb[j2] if j2 < len(wb) else ""), marks)
        loc, k = where(i1)
        stats[k]["substantive" if cls in SUBSTANTIVE else "other"] += 1
        differences.append(dict(**loc, cls=cls, substantive=cls in SUBSTANTIVE, a=" ".join(xa), b=" ".join(xb),
                                context=" ".join(wa[max(0, i1 - 6):i1]) + " [[" + " ".join(xa) + " | "
                                + " ".join(xb) + "]] " + " ".join(wa[i2:i2 + 6])))
    for i, e in enumerate(eq_a):
        if e:
            stats[apage[i]]["equal"] += 1
    # the edition test: b's page breaks mapped onto a
    breaks = [bfirsts[k] for k in range(1, len(bfirsts))]
    tested = land = 0
    for pos in breaks:
        ai = next((b2a[j] for j in range(pos, min(pos + 3, len(wb))) if j in b2a), None)
        if ai is None:
            continue
        tested += 1
        k = apage[ai]
        land += (ai - firsts[k]) <= test.tolerance or (k + 1 < len(firsts) and firsts[k + 1] - ai <= test.tolerance)
    aligned = sum(eq_a) / len(wa) if wa else None
    landed = land / tested if tested else None
    if aligned is None or aligned < test.aligned:
        verdict = "other text"
    elif tested >= test.breaks_tested and landed >= test.breaks_land:
        verdict = "same edition"
    elif tested < test.breaks_tested:
        verdict = "same text, no page test"
    else:
        verdict = "same text, other setting"
    substantive = sum(d["substantive"] for d in differences)
    summary = dict(a_pages=len(sa.words), b_pages=len(sb.words), a_words=len(wa), b_words=len(wb),
                   aligned=round(aligned, 4) if aligned is not None else None, small=len(differences),
                   substantive=substantive,
                   substantive_per_1k=round(1000 * substantive / len(wa), 3) if wa else None,
                   large=len(large), large_words=sum(s["large"] for s in stats), breaks=len(breaks),
                   breaks_tested=tested, breaks_land=round(landed, 3) if landed is not None else None,
                   verdict=verdict)
    pages = [dict(page_id=pid, page_label=label, position=pos, words=len(ws), **s)
             for pid, label, pos, ws, s in zip(sa.page_ids, sa.labels, sa.positions, sa.words, stats)]
    from linecaster.data.transcription import producer

    record = dict(schema=SCHEMA, linecaster=producer(),
                  policy=dict(id=doc.id, sha256=policy_sha, content=doc.functional()),
                  strategy=dict(id=strat.id, sha256=strat.sha256),
                  rendering=dict(id=doc.rendering, sha256=rendering_sha),
                  a=dict(pages=len(sa.words), sources=sa.sources), b=dict(pages=len(sb.words), sources=sb.sources),
                  markers=sorted(marks), summary=summary)
    return Comparison(summary, pages, differences, large, record)


def write(result: Comparison, out: str | Path) -> list[Path]:
    """Writes ``result`` to the folder ``out``: ``comparison.json`` (the record, with the summary),
    ``pages.parquet``, ``differences.parquet`` and ``large.parquet`` (each with the linecaster that wrote it in its
    metadata)."""
    import pyarrow as pa
    import pyarrow.parquet as pq

    from linecaster.data.transcription import producer

    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "comparison.json").write_text(json.dumps(result.record, indent=2, ensure_ascii=False) + "\n",
                                         encoding="utf-8")
    written = [out / "comparison.json"]
    schemas = {
        "pages": dict(page_id=pa.string(), page_label=pa.string(), position=pa.int64(), words=pa.int64(),
                      equal=pa.int64(), substantive=pa.int64(), other=pa.int64(), large=pa.int64()),
        "differences": dict(page_id=pa.string(), page_label=pa.string(), position=pa.int64(), pos=pa.float64(),
                            cls=pa.string(), substantive=pa.bool_(), a=pa.string(), b=pa.string(),
                            context=pa.string()),
        "large": dict(page_id=pa.string(), page_label=pa.string(), position=pa.int64(), pos=pa.float64(),
                       pages=pa.int64(), a_words=pa.int64(), b_words=pa.int64(), a=pa.string(), b=pa.string(),
                       context=pa.string())}
    for name, fields in schemas.items():
        schema = pa.schema(list(fields.items()), metadata={b"linecaster": producer().encode(),
                                                           b"linecaster.comparison": result.record["policy"]["sha256"]
                                                           .encode()})
        pq.write_table(pa.Table.from_pylist(getattr(result, name), schema=schema), out / f"{name}.parquet",
                       compression="zstd")
        written.append(out / f"{name}.parquet")
    return written


__all__ = ["CLASSES", "Comparison", "SUBSTANTIVE", "VERDICTS", "WORD", "alignment_anchors", "classify", "compare", "opcodes",
           "page_words", "side", "words", "write"]
