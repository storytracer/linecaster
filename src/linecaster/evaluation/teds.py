"""Tree-edit-distance similarity of tables (TEDS; Zhong, ShafieiBavani and Jimeno Yepes, 2020), as OmniDocBench
scores tables, computed by the Zhang–Shasha algorithm without a dependency (it gives the same optimal distance as
APTED).

A table is a tree built from its cells (``Table.cells``), not from HTML: ``table`` → one ``tr`` per row (by the
row a cell starts in) → one ``td`` per cell with its row and column spans and its content. Header cells are cells
(``th`` and ``thead`` are not distinguished, as OmniDocBench's normalization has it). Inserting or deleting a node
costs 1; renaming costs 1 between nodes of different tags or spans, else the normalized edit distance of the two
cells' contents (``content``: the caller's comparison, after its strategy and lane, in its unit; 0 for TEDS-S, the
structure alone). ``TEDS = 1 - distance / max(nodes)``, the nodes those below the table (its rows and cells), as the
paper's reference implementation counts them; two tables without cells score 1.

Both grids are filled before they are compared: a position of the grid that no cell covers is an empty cell, so
that a table that writes its empty cells and one that leaves them out are the same table.

A cell's content is cut into its units once, and the edit distances of every cell of one table to every cell of the
other are computed in one call (``cell_costs``); the tree edit distance looks them up.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

from linecaster.data.transcription import Table


@dataclass
class Node:
    tag: str
    span: tuple[int, int] = (1, 1)
    content: str = ""
    children: list["Node"] = field(default_factory=list)


def tree(table: Table, text: Callable[[str], str] = lambda s: s) -> Node:
    """``table`` as its tree (module docstring); ``text`` writes each cell's content as it is compared."""
    rows: dict[int, list] = {}
    covered: set[tuple[int, int]] = set()
    for c in table.cells:
        covered.update((r, k) for r in range(c.start_row, c.end_row) for k in range(c.start_col, c.end_col))
        rows.setdefault(c.start_row, []).append((c.start_col, Node(
            "td", (c.end_row - c.start_row, c.end_col - c.start_col), text(" ".join((c.text or "").split())))))
    if covered:                                              # the grid's empty positions: empty cells
        height, width = max(r for r, _ in covered) + 1, max(k for _, k in covered) + 1
        for r in range(height):
            for k in range(width):
                if (r, k) not in covered:
                    rows.setdefault(r, []).append((k, Node("td", (1, 1), "")))
    return Node("table", children=[Node("tr", children=[n for _, n in sorted(cells, key=lambda x: x[0])])
                                   for _, cells in sorted(rows.items())])


def _postorder(root: Node) -> tuple[list[Node], list[int]]:
    """The nodes in postorder and each one's leftmost leaf descendant (its postorder index)."""
    nodes: list[Node] = []
    lmd: list[int] = []

    def walk(n: Node) -> int:
        first = None
        for c in n.children:
            leftmost = walk(c)
            if first is None:
                first = leftmost
        nodes.append(n)
        lmd.append(first if first is not None else len(nodes) - 1)
        return lmd[-1]

    walk(root)
    return nodes, lmd


def distance(a: Node, b: Node, rename: Callable[[Node, Node], float]) -> float:
    """The tree edit distance of ``a`` and ``b`` (Zhang and Shasha, 1989), unit insertions and deletions."""
    na, la = _postorder(a)
    nb, lb = _postorder(b)
    kr_a = sorted({max(i for i in range(len(na)) if la[i] == v) for v in set(la)})
    kr_b = sorted({max(j for j in range(len(nb)) if lb[j] == v) for v in set(lb)})
    td = [[0.0] * len(nb) for _ in range(len(na))]
    for i in kr_a:
        for j in kr_b:
            li, lj = la[i], lb[j]
            m, n = i - li + 2, j - lj + 2
            fd = [[0.0] * n for _ in range(m)]
            for x in range(1, m):
                fd[x][0] = fd[x - 1][0] + 1
            for y in range(1, n):
                fd[0][y] = fd[0][y - 1] + 1
            for x in range(1, m):
                for y in range(1, n):
                    ia, jb = li + x - 1, lj + y - 1
                    if la[ia] == li and lb[jb] == lj:
                        fd[x][y] = min(fd[x - 1][y] + 1, fd[x][y - 1] + 1, fd[x - 1][y - 1] + rename(na[ia], nb[jb]))
                        td[ia][jb] = fd[x][y]
                    else:
                        p, q = la[ia] - li, lb[jb] - lj
                        fd[x][y] = min(fd[x - 1][y] + 1, fd[x][y - 1] + 1, fd[p][q] + td[ia][jb])
    return td[len(na) - 1][len(nb) - 1]


def _size(n: Node) -> int:
    return 1 + sum(_size(c) for c in n.children)


def _cells(root: Node) -> list[Node]:
    return [c for row in root.children for c in row.children]


def cell_costs(a: Node, b: Node, unit: str = "grapheme") -> dict[tuple[int, int], float]:
    """The normalized edit distance of every cell of ``a`` to every cell of ``b`` (two trees of ``tree``), by the
    cells' ``id()``: their contents cut into units once, each distinct unit written as one code point, and all
    distances computed in one call (``rapidfuzz.process.cdist``)."""
    from rapidfuzz import process
    from rapidfuzz.distance import Levenshtein

    from linecaster.evaluation.counts import units

    ca, cb = _cells(a), _cells(b)
    if not ca or not cb:
        return {}
    codes: dict[str, str] = {}

    def encoded(n: Node) -> str:
        return "".join(codes.setdefault(u, chr(0x10000 + len(codes))) for u in units(n.content, unit))

    ea, eb = [encoded(n) for n in ca], [encoded(n) for n in cb]
    found = process.cdist(ea, eb, scorer=Levenshtein.distance)
    out: dict[tuple[int, int], float] = {}
    for i, x in enumerate(ca):
        row = found[i]
        for j, y in enumerate(cb):
            m = max(len(ea[i]), len(eb[j]))
            out[id(x), id(y)] = int(row[j]) / m if m else 0.0
    return out


def teds(truth: Table, output: Table, text: Callable[[str], str] = lambda s: s, unit: str = "grapheme",
         structure_only: bool = False) -> float:
    """TEDS of ``output`` against ``truth`` (module docstring): 1 for equal tables, 0 for nothing alike; with
    ``structure_only`` TEDS-S, the cells' contents ignored."""
    a, b = tree(truth, text), tree(output, text)
    costs = {} if structure_only else cell_costs(a, b, unit)

    def rename(x: Node, y: Node) -> float:
        if x.tag != y.tag or x.span != y.span:
            return 1.0
        if structure_only or x.tag != "td":
            return 0.0
        return costs[id(x), id(y)]

    size = max(_size(a), _size(b)) - 1                     # the nodes below the table, as the reference counts
    return 1.0 - distance(a, b, rename) / size if size else 1.0


__all__ = ["Node", "cell_costs", "distance", "teds", "tree"]
