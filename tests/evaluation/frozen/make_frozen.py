"""Frozen reference files of linecaster's scoring, written by the released code it is run with (v0.18.3, the main
checkout's environment): four synthetic pages (running text with furniture and a footnote, a table, a formula,
several scripts with an illegible character), a run that misreads them, a ``linecaster.benchmark/3`` naming every
scorer that runs in linecaster's process, and what scoring wrote: ``scores.parquet``, ``elements.parquet``,
``evidence.yaml``, the ``texts`` export and ``page-measures/1``.

Usage: PYTHON -I make_frozen.py OUT   (PYTHON: the environment of the linecaster that freezes)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from linecaster import cli
from linecaster.catalog import yamlio
from linecaster.data import Annotator, Page, Source, Transcription
from linecaster.data.sample import listing_sha256
from linecaster.data.transcription import Cell, Formula, Table

IDS = [f"library.test_item1_000{k}" for k in range(1, 5)]
SCORERS = ["cer", "cer-codepoint", "bag-of-words", "element-cer", "ned", "teds", "teds-structure", "formula-cer",
           "formula-ned", "order-edit", "order-kendall"]


def table(rows, target):
    cells = [Cell(start_row=i, end_row=i + 1, start_col=j, end_col=j + 1, text=s)
             for i, row in enumerate(rows) for j, s in enumerate(row) if s is not None]
    return Table(annotator=0, target=target, num_rows=len(rows), num_cols=max(len(r) for r in rows), cells=cells)


def page(kind: str, *blocks) -> Transcription:
    """Regions in order: (role, [lines]), ("formula", latex), ("table", [[cells]])."""
    t = Transcription(source=Source(kind=kind, image_width=1000, image_height=1000))
    a = t.add_annotator(Annotator(step="import", name="test", kind="human" if kind == "ground_truth" else "model"))
    for k, (role, body) in enumerate(blocks):
        rid = f"r{k}"
        t.add_region(a, rid, [0, 60 * k, 1000, 50], role=role)
        if role == "formula":
            t.add_line(a, f"{rid}_l0", region=rid, text=body)
            t.formulas.append(Formula(annotator=a, target=rid, latex=body))
        elif role == "table":
            t.tables.append(table(body, rid))
            for i, row in enumerate(body):
                t.add_line(a, f"{rid}_l{i}", region=rid, text=" ".join(s for s in row if s))
        else:
            for i, s in enumerate(body):
                t.add_line(a, f"{rid}_l{i}", region=rid, text=s)
    t.add_order(a, [r.id for r in t.regions], [ln.id for ln in t.lines])
    return t


def truth_pages() -> dict[str, Transcription]:
    g = "ground_truth"
    return {
        IDS[0]: page(g, ("header", ["THE VOYAGE OF THE SHIP"]), ("heading", ["Chapter One"]),
                     ("paragraph", ["The ship sailed from the harbor at dawn,", "and the crew sang as the wind rose."]),
                     ("paragraph", ["Nobody spoke of the storm¹ that night."]),
                     ("footnote", ["¹ A storm of the year 1791."]), ("page_number", ["12"])),
        IDS[1]: page(g, ("paragraph", ["Table 2. Ships and crews."]),
                     ("table", [["Ship", "Crew", "Year"], ["Hope", "42", "1790"], ["Dawn", None, "1791"]])),
        IDS[2]: page(g, ("paragraph", ["The energy of a body at rest is"]), ("formula", r"E = m c^{2}"),
                     ("paragraph", ["where c is the speed of light."])),
        IDS[3]: page(g, ("paragraph", ["नमस्ते दुनिया", "مرحبا بالعالم"]), ("paragraph", ["东京は晴れです。", "café crème"]),
                     ("paragraph", ["สวัสดีครับ", "the s�ip and the sea"])),
    }


def run_pages() -> dict[str, Transcription]:
    p = "produced"
    return {
        IDS[0]: page(p, ("paragraph", ["THE VOYAGE OF THE SHIP"]), ("paragraph", ["Chapter One"]),
                     ("paragraph", ["The ship sailed from the harbr at dawn,", "and the crew sang as the wind rose."]),
                     ("paragraph", ["Nobody spoke of the storm1 that night.", "1 A storm of the year 1791."]),
                     ("paragraph", ["12"])),
        IDS[1]: page(p, ("paragraph", ["Table 2. Ships and crews."]),
                     ("table", [["Ship", "Crew", "Year"], ["Hope", "47", "1790"], ["Dawn", "", "1791"]])),
        IDS[2]: page(p, ("paragraph", ["The energy of a body at rest is"]), ("formula", r"E = mc^2"),
                     ("paragraph", ["where c is the sped of light."])),
        IDS[3]: page(p, ("paragraph", ["नमस्ते दुनीया", "مرحبا بالعالم"]), ("paragraph", ["东京晴れです。", "cafe crème"]),
                     ("paragraph", ["สวัสดีคับ", "the ship and the sea"])),
    }


def records(folder: Path, name: str, pages: dict[str, Transcription]) -> None:
    folder.mkdir(parents=True)
    with open(folder / "00000.jsonl", "w", encoding="utf-8") as f:
        for pid, t in pages.items():
            pg = Page(page_id=pid, item_id="library.test_item1" if pid in IDS[:2] else "library.test_item2", transcriptions={name: t})
            f.write(json.dumps({"schema": "linecaster.page/3", "id": pid, "text": t.text, "page": pg.record()},
                               ensure_ascii=False) + "\n")


def main(out: Path) -> None:
    out.mkdir(parents=True)
    records(out / "gt", "ground_truth", truth_pages())
    records(out / "run" / "pages", "ocr_new", run_pages())
    (out / "run" / "run.yaml").write_text(yamlio.dump({"run_id": "0" * 32, "pipeline_sha256": "sha256:" + "1" * 64, "recipe": {"ref": "kraken-ppocrv6-medium-doclayoutv3"}}))
    bench = {"schema": "linecaster.benchmark/3", "id": "frozen", "edition": 1,
             "dataset": {"repo": "example.org/gt@0123abc", "importer": "docling"},
             "pages": {"ids": IDS, "sha256": listing_sha256(IDS)},
             "supports": {"roles": ["header", "heading", "paragraph", "footnote", "page_number"],
                          "reading_order": True},
             "policy": "page-layers-footnotes-last", "scorers": SCORERS, "summaries": ["role_words"],
             "texts": ["full", "body"], "lanes": ["diplomatic", "reading", "alnum"],
             "bootstrap": {"seed": 42, "resamples": 50}}
    (out / "benchmark.yaml").write_text(yamlio.dump(bench))
    cli.main(["score", str(out / "run"), str(out / "gt"), "--benchmark", str(out / "benchmark.yaml"),
              "--out", str(out / "scores")])
    # the texts export, as a scorer of the page slot would have it written, for the furniture-neutral measure
    from linecaster.catalog.registry import rendering_policy
    from linecaster.evaluation.benchmark import read_benchmark
    from linecaster.evaluation.outside import PREPARED, write_export
    from linecaster.evaluation.report import page_measures, write_measures
    from linecaster.evaluation.run import read_records

    bm = read_benchmark(yamlio.read(out / "benchmark.yaml"))
    truths = {r["id"]: r for r in read_records(out / "gt")}
    outputs = {r["id"]: r for r in read_records(out / "run" / "pages")}
    write_export("texts", out / "scores" / PREPARED, truths, outputs, bm, "ocr_new", rendering_policy(bm.policy))
    write_measures([page_measures(out / "scores", "frozen", lanes=("alnum", "diplomatic"))],
                   out / "page-measures.parquet")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
