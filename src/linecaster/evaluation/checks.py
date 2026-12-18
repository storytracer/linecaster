"""Truth checks: a check set (``linecaster.catalog.checks``, a catalog entry or a file of one's own) applied to a
ground truth's page records, each page's **signals** computed once and every check's bounds tested on them.

A signal is one number about a page, by family:

* ``model.<scheme>``: a decision tagger's probability of yes for the scheme, from the raw output of the last
  annotator of the check set's tagging engine (and the model revision it names) on the ground truth's
  transcription (``tagging.decision.v1`` records it per scheme as ``yes``);
* ``truth.<name>``: what the ground truth records: ``words`` and ``characters`` of its text, ``pictures`` (picture
  and chart regions a rendering shows), ``tables`` (tables with cells), ``data_tables``, ``formulas``,
  ``picture_only`` and ``blank`` (1 or 0) as the page profile counts them (``linecaster.evaluation.profile``);
* ``reference.<name>``: the ground truth against another transcription of the page (the check set's
  ``reference``, such as the OCR delivered with it), as multisets of words (maximal runs of letters and digits,
  casefolded): the reference's ``words``, the words both share (``shared``), ``coverage`` (shared over the
  reference's words), ``precision`` (shared over the ground truth's words), the reference's words the ground truth
  lacks (``missing``) and those of them that match the set's ``real_word`` (``missing_real``);
* ``pattern.<name>``: the matches of the set's pattern in the ground truth's text outside its formulas (LaTeX
  between dollar signs, as ``Transcription.text`` writes a formula);
* ``removed.<name>``: the matches of the set's pattern in the text of the lines a rendering leaves out (lines of
  regions the default rendering policy puts nowhere: what the source's conventions removed);
* ``item.<name>``: where the page lies among its item's ground-truth pages by sequence (``first``, ``last``,
  ``edge`` = either; 1 or 0). The item's extent is that of the pages read, or the one given.

A page lacking a signal a check names (no tagger's answer, no reference, a sequence unknown) is not checked by it,
and counted as such. A check that finds a page gives a **finding**: the page, the check, the kind of defect, the
action (``review`` or ``exclude``), the reason, the score (the check's ``score`` signal) and the check's hash. Nothing
is changed: what is done with a finding is the downstream project's.

Import-light, like the rest of ``linecaster.evaluation``.
"""
from __future__ import annotations

import collections
import json
import re
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Any

from linecaster.data.page import Page
from linecaster.data.transcription import Transcription

#: the format of a findings file and of a signals file
FINDINGS_SCHEMA = "linecaster.truth-findings/1"
SIGNALS_SCHEMA = "linecaster.truth-signals/1"
_WORD = re.compile(r"[^\W_]+")
#: a formula as ``Transcription.text`` writes it (``$LaTeX$``, ``$$LaTeX$$``): its braces are not markup
_FORMULA = re.compile(r"\$\$.+?\$\$|\$[^$\n]*[\\{}^_][^$\n]*\$", re.S)


def load_check_set(ref: str):
    """A check set by catalog id, or from a YAML file (a path ending in ``.yaml`` or ``.yml``): ``(doc, sha256)``,
    the hash of its functional content."""
    from linecaster.catalog.checks import CheckSetDoc
    from linecaster.catalog.registry import canonical_sha256

    if ref.endswith((".yaml", ".yml")):
        from linecaster.catalog import yamlio

        doc = CheckSetDoc.model_validate(yamlio.load(Path(ref).read_text(encoding="utf-8")))
    else:
        from linecaster.catalog.registry import catalog

        doc = catalog().check_set(ref)
    return doc, canonical_sha256(doc.functional())


#: what ``Transcription.text`` writes around the words of tables and formulas: HTML tags, LaTeX commands
_MARKUP = re.compile(r"</?[A-Za-z][A-Za-z0-9]*(?:\s[^<>]*)?/?>|\\[A-Za-z]+")


def words(text: str, markup: bool = False) -> collections.Counter:
    """The words of a text as a multiset: maximal runs of letters and digits, casefolded. With ``markup``, outside
    HTML tags and LaTeX commands (the markup ``Transcription.text`` writes for tables and formulas; the cells' and
    the formulas' letters and digits stay words): a ground truth's text, not an OCR's, whose ``<`` and ``>`` are
    misread characters."""
    text = _MARKUP.sub(" ", text or "") if markup else text or ""
    return collections.Counter(w.casefold() for w in _WORD.findall(text))


def model_signals(t: Transcription, engine: str = "tagging.decision.v1", revision: str | None = None) -> dict[str, float]:
    """``model.<scheme>``: the probability of yes per scheme, from the raw output of the last annotator of
    ``engine`` (with ``revision``, if given) that answered it."""
    out: dict[str, float] = {}
    for i, a in enumerate(t.annotators):
        if a.engine != engine or (revision is not None and a.revision != revision):
            continue
        for o in t.outputs:
            if o.annotator != i or o.format != "json":
                continue
            try:
                evidence = json.loads(o.content)
            except (TypeError, ValueError):
                continue
            for scheme, entry in (evidence or {}).items():
                if isinstance(entry, dict) and isinstance(entry.get("yes"), (int, float)):
                    out[f"model.{scheme}"] = float(entry["yes"])
    return out


def truth_signals(t: Transcription) -> dict[str, float]:
    """``truth.<name>``: what the ground truth records of the page."""
    from linecaster.data.policy import DEFAULT_POLICY
    from linecaster.evaluation.profile import PICTURE_ROLES, page_profile

    profile = page_profile(t)
    text = t.text
    pictures = sum(1 for r in t.regions if t.role(r.id) in PICTURE_ROLES and DEFAULT_POLICY.layer_of(t, r.id) != "none")
    return {"truth.words": float(sum(words(text, markup=True).values())), "truth.characters": float(len(text)),
            "truth.pictures": float(pictures), "truth.tables": float(sum(1 for tb in t.tables if tb.cells)),
            "truth.data_tables": float(profile["data_tables"]), "truth.formulas": float(profile["formulas"]),
            "truth.picture_only": float(profile["picture_only"]), "truth.blank": float(profile["blank"])}


def reference_signals(truth: str, reference: str, real_word: str) -> dict[str, float]:
    """``reference.<name>``: the ground truth's text ``truth`` against the reference's text ``reference``."""
    a, b = words(truth, markup=True), words(reference)
    shared = sum((a & b).values())
    ref_words, truth_words = sum(b.values()), sum(a.values())
    missing = b - a
    real = re.compile(real_word)
    out = {"reference.words": float(ref_words), "reference.shared": float(shared),
           "reference.missing": float(sum(missing.values())),
           "reference.missing_real": float(sum(n for w, n in missing.items() if real.fullmatch(w)))}
    if ref_words:
        out["reference.coverage"] = shared / ref_words
    if truth_words:
        out["reference.precision"] = shared / truth_words
    return out


def pattern_signals(text: str, patterns: dict[str, str]) -> dict[str, float]:
    """``pattern.<name>``: the matches of each pattern in ``text`` outside its formulas (``$LaTeX$``, whose braces
    are not markup)."""
    text = _FORMULA.sub(" ", text or "")
    return {f"pattern.{name}": float(len(re.findall(expr, text))) for name, expr in patterns.items()}


def removed_text(t: Transcription) -> str:
    """The text of the lines the default rendering policy leaves out (their region's layer is ``none``)."""
    from linecaster.data.policy import DEFAULT_POLICY

    hidden = {r.id for r in t.regions if DEFAULT_POLICY.layer_of(t, r.id) == "none"}
    return "\n".join(t.text_of(ln) or "" for ln in t.lines if ln.region in hidden)


def item_signals(sequence: int | None, extent: tuple[int, int] | None) -> dict[str, float]:
    """``item.<name>``: whether the page is the first or last of its item's ground-truth pages."""
    if sequence is None or extent is None:
        return {}
    first, last = float(sequence == extent[0]), float(sequence == extent[1])
    return {"item.first": first, "item.last": last, "item.edge": float(bool(first or last))}


def page_signals(page: Page, doc, transcription: str = "ground_truth", reference: str | None = None,
                 extent: tuple[int, int] | None = None) -> dict[str, float] | None:
    """Every signal of one page under check set ``doc`` (``None`` without the ground truth's transcription);
    ``reference`` names the reference transcription in the set's place."""
    t = page.transcriptions.get(transcription)
    if t is None:
        return None
    text = t.text
    out = {**model_signals(t, doc.tagger.engine, doc.tagger.revision), **truth_signals(t),
           **pattern_signals(text, doc.patterns), **item_signals(page.sequence, extent),
           **{f"removed.{k.split('.', 1)[1]}": v for k, v in pattern_signals(removed_text(t), doc.patterns).items()}}
    ref = page.transcriptions.get(reference or doc.reference)
    if ref is not None:
        out.update(reference_signals(text, ref.text, doc.real_word))
    return out


def apply(doc, signals: dict[str, float]) -> tuple[list[dict], list[str]]:
    """The checks of ``doc`` on one page's ``signals``: the findings (``check``, ``finds``, ``action``, ``reason``,
    ``score``) and the checks that could not test the page (a signal missing)."""
    found, unchecked = [], []
    for c in doc.checks:
        if any(name not in signals for name in c.when):
            unchecked.append(c.id)
            continue
        if all(bounds.holds(signals[name]) for name, bounds in c.when.items()):
            found.append({"check": c.id, "finds": c.finds, "action": c.action, "reason": c.reason,
                          "score": signals.get(c.scored_by())})
    return found, unchecked


def extents(pages: Iterable[Page]) -> dict[str, tuple[int, int]]:
    """Each item's first and last ground-truth page by sequence, over ``pages``."""
    out: dict[str, tuple[int, int]] = {}
    for p in pages:
        if p.sequence is None:
            continue
        lo, hi = out.get(p.item_id, (p.sequence, p.sequence))
        out[p.item_id] = (min(lo, p.sequence), max(hi, p.sequence))
    return out


def run_checks(pages: Iterable[Page], ref: str, transcription: str = "ground_truth", reference: str | None = None,
               item_extents: dict[str, tuple[int, int]] | None = None,
               ids: set[str] | None = None) -> dict[str, Any]:
    """Check set ``ref`` (an id or a YAML file) over ``pages``: ``{"check_set", "findings", "signals", "summary"}``.
    Without ``item_extents`` the items' extents are those of ``pages`` (all of them, also outside ``ids``); with
    ``ids`` only those pages are checked."""
    from linecaster.catalog.registry import canonical_sha256

    doc, sha = load_check_set(ref)
    pages = list(pages)
    spans = item_extents if item_extents is not None else extents(pages)
    hashes = {c.id: canonical_sha256(doc.check_functional(c.id)) for c in doc.checks}
    findings, rows = [], []
    summary = {c.id: {"finds": c.finds, "action": c.action, "pages": 0, "found": 0, "unchecked": 0}
               for c in doc.checks}
    missing = 0
    for p in pages:
        if ids is not None and p.page_id not in ids:
            continue
        s = page_signals(p, doc, transcription, reference, spans.get(p.item_id))
        if s is None:
            missing += 1
            continue
        rows.append({"page_id": p.page_id, "item_id": p.item_id, **s})
        found, unchecked = apply(doc, s)
        for c in doc.checks:
            summary[c.id]["pages"] += 1
        for cid in unchecked:
            summary[cid]["unchecked"] += 1
        for f in found:
            summary[f["check"]]["found"] += 1
            findings.append({"page_id": p.page_id, "item_id": p.item_id, **f, "check_sha256": hashes[f["check"]]})
    return {"check_set": {"id": doc.id, "sha256": sha, "checks": hashes, "transcription": transcription,
                          "reference": reference or doc.reference},
            "findings": findings, "signals": rows, "summary": summary, "pages_without_truth": missing}


def write_findings(result: dict[str, Any], path: str | Path) -> None:
    """The findings as Parquet (``linecaster.truth-findings/1``): one row per finding; the metadata name the check
    set with its hash, every check's hash and the linecaster that wrote it."""
    _write(result["findings"], ["page_id", "item_id", "check", "finds", "action", "reason", "score", "check_sha256"],
           FINDINGS_SCHEMA, result, path)


def write_signals(result: dict[str, Any], path: str | Path) -> None:
    """Every checked page's signals as Parquet (``linecaster.truth-signals/1``): one row per page, a column per
    signal (empty where the page lacks it)."""
    names = sorted({k for r in result["signals"] for k in r} - {"page_id", "item_id"})
    _write(result["signals"], ["page_id", "item_id", *names], SIGNALS_SCHEMA, result, path)


def _write(rows: list[dict], columns: list[str], schema: str, result: dict, path) -> None:
    import pyarrow as pa
    import pyarrow.parquet as pq

    from linecaster.data.transcription import producer

    table = pa.table({c: [r.get(c) for r in rows] for c in columns}) if rows else pa.table(
        {c: pa.array([], pa.string()) for c in columns})
    meta = {"schema": schema, "linecaster": producer(), "check_set": result["check_set"],
            "summary": result["summary"]}
    table = table.replace_schema_metadata({b"linecaster": json.dumps(meta, ensure_ascii=False).encode()})
    pq.write_table(table, str(path))


def render(result: dict[str, Any]) -> str:
    """A text report: the check set, then per check the pages checked, those it could not check and those found."""
    cs = result["check_set"]
    lines = [f"check set {cs['id']} ({cs['sha256'][:12]}) on {cs['transcription']}, reference {cs['reference']}", "",
             f"{'check':<28} {'finds':<18} {'action':<8} {'pages':>8} {'unchecked':>10} {'found':>8}"]
    for cid, s in result["summary"].items():
        lines.append(f"{cid:<28} {s['finds']:<18} {s['action']:<8} {s['pages']:>8} {s['unchecked']:>10} "
                     f"{s['found']:>8}")
    pages = {f["page_id"] for f in result["findings"]}
    excluded = {f["page_id"] for f in result["findings"] if f["action"] == "exclude"}
    lines += ["", f"pages found by any check: {len(pages)}; of them for exclusion: {len(excluded)}"]
    if result.get("pages_without_truth"):
        lines.append(f"pages without the transcription: {result['pages_without_truth']}")
    return "\n".join(lines)


def iter_findings(path: str | Path) -> Iterator[dict]:
    """The rows of a findings file."""
    import pyarrow.parquet as pq

    yield from pq.read_table(str(path)).to_pylist()


__all__ = ["FINDINGS_SCHEMA", "SIGNALS_SCHEMA", "apply", "extents", "item_signals", "iter_findings",
           "load_check_set", "model_signals", "page_signals", "pattern_signals", "reference_signals", "render",
           "run_checks", "truth_signals", "words", "write_findings", "write_signals"]
