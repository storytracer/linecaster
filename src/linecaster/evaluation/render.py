"""The texts a benchmark scores, rendered from an annotation set under a rendering policy in the layers of a scored
text (a catalog entry, ``scored-texts/<id>.yaml``: ``full``, the layers ``body``, ``furniture`` and ``notes``,
everything printed on the page; ``body``, the body and the notes; ``scored_text``), as laid out (the read lines in
reading order, one per line; a region with a table as its table). What a policy puts in the
``notes`` layer follows the body's last line, in its own order (``notes_last``): where the page prints its footnotes,
wherever the reading order has them. What an annotator wrote about a figure
(descriptions) is in the layer the policy puts it in (``RenderingPolicy.described``; ``metadata``, in neither, by
default), after its region's text. A ground truth's illegible spans (``status`` ``illegible`` on a span of a line)
become U+FFFD, one per character; its corrections are not applied."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from linecaster.data.policy import DEFAULT_POLICY, RenderingPolicy
from linecaster.data.refs import parse
from linecaster.data.transcription import Transcription, render_table
from linecaster.evaluation.illegible import REPLACEMENT

#: the slots whose scorers compare a scored text that names no ``slots``
TEXT_SLOTS = ("text", "element", "table", "formula")


@dataclass(frozen=True)
class ScoredText:
    """A scored text as this release has it (``scored_text``): its id and hash, the layers of each side, the slots
    whose scorers may compare it, and ``maker``: what makes a lane's two strings from both sides' texts (its entry's
    class built with its settings; ``None``: each side's text through the lane)."""

    id: str
    sha256: str
    truth: tuple[str, ...]
    output: tuple[str, ...]
    slots: tuple[str, ...] = TEXT_SLOTS
    maker: Any = None

    def texts(self, truth: Transcription, output: Transcription, policy: RenderingPolicy = DEFAULT_POLICY,
              written=None) -> tuple[str, str]:
        """Both sides' texts in their layers, as laid out, written by the output strategy ``written`` (a resolved
        strategy; ``None``: as read)."""
        w = (lambda x: x) if written is None else written.text
        return w(text(truth, self.truth, policy)), w(text(output, self.output, policy))

    def pair(self, reference: str, output: str, lane: str, truth_as_output: str | None = None):
        """The two strings of ``lane`` (``linecaster.evaluation.api.TextPair``): both texts through the lane, or
        what the maker makes of them (``truth_as_output``: the ground truth in the output side's layers, which a
        maker may need)."""
        from linecaster.evaluation.api import TextPair
        from linecaster.evaluation.lanes import normalize

        if self.maker is None:
            return TextPair(normalize(reference, lane), normalize(output, lane))
        return self.maker.pair(reference, output, lane, truth_as_output)


_SCORED: dict = {}


def scored_text(ref: str) -> ScoredText:
    """The scored text ``ref`` (a catalog entry's id) of this release, cached per catalog; an unknown id is a
    ``KeyError``."""
    from linecaster.catalog.registry import catalog
    from linecaster.errors import CatalogError

    c = catalog()
    key = (id(c), ref)
    if key not in _SCORED:
        try:
            resolved = c.scored_text(ref)
        except CatalogError as e:
            raise KeyError(e.args[0]) from None
        content = resolved.content
        maker = None
        if content.get("class"):
            from linecaster.evaluation.api import load

            maker = load(content["class"])(**content.get("settings", {}))
        _SCORED[key] = ScoredText(resolved.id, resolved.sha256, tuple(content["truth"]), tuple(content["output"]),
                                  tuple(content.get("slots") or TEXT_SLOTS), maker)
    return _SCORED[key]


def notes_last(items: list, layer) -> list:
    """``items`` (in reading order) with those in the ``notes`` layer moved behind the last one in the ``body``
    layer, in their own order; ``layer(item)`` is an item's layer. Unchanged without both."""
    notes = [x for x in items if layer(x) == "notes"]
    rest = [x for x in items if layer(x) != "notes"]
    end = max((i for i, x in enumerate(rest) if layer(x) == "body"), default=None)
    if not notes or end is None:
        return items
    return rest[:end + 1] + notes + rest[end + 1:]


def illegible_spans(t: Transcription) -> dict[str, list[tuple[int, int]]]:
    """Line id -> its illegible spans (``status`` ``illegible`` on a span of the line)."""
    out: dict[str, list[tuple[int, int]]] = {}
    for c in t.classifications:
        if c.scheme == "status" and c.value == "illegible":
            ref = parse(c.target)
            if ref.page is None and ref.span is not None and ref.word is None:
                out.setdefault(ref.id, []).append(ref.span)
    return out


def text(t: Transcription, layers: tuple[str, ...] | str, policy: RenderingPolicy = DEFAULT_POLICY) -> str:
    """The text of ``t``'s regions in ``layers`` (the layers, or a scored text whose two sides have the same
    layers, by its id: ``full``, ``body``), as laid out. A region
    with a table is its table, one with a formula (a ``Formula`` of the region) ``$LaTeX$``, as a ground truth writes a
    formula, in place of its lines; such a region without lines (a layout's formula read by a formula model) takes
    its place in the regions' reading order, before the first line of a later region. A description in ``layers``
    follows its region (a picture without lines in the picture's place), one per line; the page's come last."""
    if isinstance(layers, str):
        st = scored_text(layers)
        if st.truth != st.output:
            raise ValueError(f"the scored text {layers} renders each side in other layers: name the layers")
        layers = st.truth
    illegible = illegible_spans(t)
    layer = {r.id: policy.layer_of(t, r.id) for r in t.regions}
    tables = {tb.target: tb for tb in t.tables if tb.cells}
    formulas = {f.target: f for f in t.formulas if f.target in layer and f.latex.strip()}
    rank = t.region_ranks()
    with_lines = {t.region_of(ln) for ln in t.lines}
    described = {region: [(lr, s) for lr, s in ds if lr in layers] for region, ds in policy.described(t).items()}
    described = {region: ds for region, ds in described.items() if ds}
    pending = [r.id for r in sorted(t.regions, key=lambda r: rank.get(r.id, len(rank)))
               if (r.id in tables or r.id in formulas or r.id in described) and r.id not in with_lines]
    ordered = t.ordered_lines()
    last = {region: ln.id for ln in ordered if (region := t.region_of(ln)) is not None}
    out, done = [], set()                          # out: (layer, text)

    def whole(region: str) -> str:
        if region in tables:                                 # a cell's text as it is compared: its whitespace collapsed
            return render_table(tables[region], lambda c: " ".join((c.text or "").split()))
        return f"${formulas[region].latex.strip()}$"

    def before(r: int) -> None:
        while pending and rank.get(pending[0], len(rank)) < r:
            region = pending.pop(0)
            if (region in tables or region in formulas) and layer.get(region, policy.layer(None)) in layers:
                out.append((layer.get(region, policy.layer(None)), whole(region)))
            out.extend(described.pop(region, ()))

    for ln in ordered:
        region = t.region_of(ln)
        before(rank.get(region, len(rank)))
        own = layer.get(region, policy.layer(None))
        if own in layers:
            if region in tables or region in formulas:
                if region not in done:
                    done.add(region)
                    out.append((own, whole(region)))
            else:
                s = line_text(t, ln, illegible)
                if s is not None:
                    out.append((own, s))
        if last.get(region) == ln.id:
            out.extend(described.pop(region, ()))
    before(len(rank) + 1)
    for ds in described.values():                  # the page's, and those of regions the order leaves out
        out.extend(ds)
    return "\n".join(s for _, s in notes_last(out, lambda x: x[0]))


def line_text(t: Transcription, ln, illegible: dict[str, list[tuple[int, int]]]) -> str | None:
    """A line's text as scored: its reading, its illegible spans as U+FFFD, one per character."""
    s = t.text_of(ln)
    if s is None:
        return None
    for start, end in illegible.get(ln.id, ()):
        s = s[:start] + REPLACEMENT * (end - start) + s[end:]
    return s


class FurnitureNeutral:
    """The furniture-neutral comparison (the scored text ``furniture-neutral``): the ground truth's text without its
    page furniture (its entry's ``truth`` layers: the body and the notes) against the output's whole text with the
    page's furniture set aside: from the top and from the bottom, at most ``lines`` lines at each end are set aside
    while at least ``share`` of a line's words (in the lane) are words of the ground truth's furniture lines on
    that page (its lines in the output's layers that are not lines of its own text, each furniture word used once),
    blank lines passed over. A system that writes the page's running head, page number or signature mark then loses
    nothing for it, and one that leaves them out loses nothing either. ``written`` is the share of the ground truth's
    furniture words found anywhere in the output (a summary of the page, which no scorer computes)."""

    def __init__(self, lines: int = 4, share: str = "2/3"):
        from fractions import Fraction

        self.lines = int(lines)
        self.share = Fraction(share) if isinstance(share, str) else Fraction(share).limit_denominator(1000)

    @staticmethod
    def furniture_lines(full: str, body: str) -> list[str]:
        """The lines of ``full`` that are not lines of ``body`` (each body line matched once), blank lines left out:
        the page's furniture as the ground truth writes it."""
        from collections import Counter

        left = Counter(body.splitlines())
        out = []
        for line in full.splitlines():
            if left[line] > 0:
                left[line] -= 1
            elif line.strip():
                out.append(line)
        return out

    def furniture(self, full: str, body: str, lane: str):
        """The ground truth's furniture words in ``lane``, as a multiset."""
        from collections import Counter

        from linecaster.evaluation.lanes import normalize

        return Counter(w for line in self.furniture_lines(full or "", body or "") for w in normalize(line, lane).split())

    def set_aside(self, output: str, furniture, lane: str) -> str:
        """``output`` without the furniture lines at its ends: from the top, then from the bottom, at most ``lines``
        lines each, while a line is blank or at least ``share`` of its words (in ``lane``) are words of
        ``furniture`` not yet used."""
        from collections import Counter

        from linecaster.evaluation.lanes import normalize

        lines = (output or "").splitlines()
        pool = Counter(furniture)
        frac = self.share

        def is_furniture(line: str) -> bool:
            w = normalize(line, lane).split()
            if not w:
                return False
            hit = Counter(w) & pool
            if sum(hit.values()) * frac.denominator >= frac.numerator * len(w):
                pool.subtract(hit)
                return True
            return False

        top = 0
        while top < min(self.lines, len(lines)) and (not lines[top].strip() or is_furniture(lines[top])):
            top += 1
        end = len(lines)
        while end > top and len(lines) - end < self.lines and (not lines[end - 1].strip()
                                                               or is_furniture(lines[end - 1])):
            end -= 1
        return "\n".join(lines[top:end])

    def pair(self, reference: str, output: str, lane: str, truth_as_output: str | None):
        """The lane's two strings: the ground truth's text (``reference``) and the output with the furniture of
        the ground truth (its lines in ``truth_as_output`` that ``reference`` lacks) set aside, both through the
        lane."""
        from linecaster.evaluation.api import TextPair
        from linecaster.evaluation.lanes import normalize

        reference, output = reference or "", output or ""
        furn = self.furniture(truth_as_output or "", reference, lane)
        return TextPair(normalize(reference, lane), normalize(self.set_aside(output, furn, lane), lane))

    def written(self, reference: str, output: str, lane: str, truth_as_output: str | None) -> tuple[int, int]:
        """The ground truth's furniture words found anywhere in the output, and all of them (in ``lane``)."""
        from collections import Counter

        from linecaster.evaluation.lanes import normalize

        furn = self.furniture(truth_as_output or "", reference or "", lane)
        return sum((furn & Counter(normalize(output or "", lane).split())).values()), sum(furn.values())
