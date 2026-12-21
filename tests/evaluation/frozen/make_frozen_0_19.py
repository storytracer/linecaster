"""Frozen reference files of linecaster's scoring, written by the released code it is run with (v0.19.2): the four
pages of ``make_frozen.py`` (running text with furniture and a footnote, a table, a formula, several scripts with an
illegible character) and its run, a ``linecaster.benchmark/4`` naming every scorer that runs in linecaster's process
under its measure (the texts ``full`` and ``body``; the lanes ``diplomatic``, ``reading`` and ``alnum``; the summary
``role_words``; a stratum of elements and one of pages; a bootstrap with resamples), and what scoring wrote:
``scores.parquet``, ``elements.parquet``, ``evidence.yaml``, the ``texts`` export, ``page-measures/2`` (with the
furniture-neutral comparison in ``alnum`` and ``diplomatic``) and the hashes of the scorers, strategies and
normalizations of that release's catalog index (``catalog.index``).

Usage: PYTHON -I make_frozen_0_19.py OUT   (PYTHON: the environment of the linecaster that freezes)
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

from linecaster import cli
from linecaster.catalog import yamlio
from linecaster.data.sample import listing_sha256

#: the pages and run of the 0.18.3 files, by path (``-I`` puts no folder of the script on the path)
_spec = importlib.util.spec_from_file_location("make_frozen", Path(__file__).with_name("make_frozen.py"))
pages = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(pages)

#: every scorer of 0.19.2 that runs in linecaster's process, under the measure its rates are named by
MEASURES = {"cer": "ocrd-cer", "wer": "ocrd-wer", "wer_uax29": "ocrd-wer-uax29", "cer_codepoint": "ocrd-cer-codepoint",
            "bag_of_words": "ocrd-bag-of-words", "element_cer": "ocrd-cer-element",
            "element_ned": "omnidocbench-edit-element", "teds": "pubtabnet-teds", "teds_s": "pubtabnet-teds-structure",
            "formula_cer": "ocrd-cer-formula", "formula_ned": "omnidocbench-edit-formula",
            "order_edit": "omnidocbench-edit-order", "order_kendall": "kendall-tau-order"}


def main(out: Path) -> None:
    out.mkdir(parents=True)
    pages.records(out / "gt", "ground_truth", pages.truth_pages())
    pages.records(out / "run" / "pages", "ocr_new", pages.run_pages())
    (out / "run" / "run.yaml").write_text(yamlio.dump({"run_id": "0" * 32, "pipeline_sha256": "sha256:" + "1" * 64,
                                                       "recipe": {"ref": "kraken-ppocrv6-medium-doclayoutv3"}}))
    ids = pages.IDS
    bench = {"schema": "linecaster.benchmark/4", "id": "frozen", "edition": 1,
             "dataset": {"repo": "example.org/gt@0123abc", "importer": "docling"},
             "pages": {"ids": ids, "sha256": listing_sha256(ids)},
             "supports": {"roles": ["header", "heading", "paragraph", "footnote", "page_number"],
                          "reading_order": True},
             "policy": "page-layers-footnotes-last", "measures": MEASURES, "summaries": ["role_words"],
             "texts": ["full", "body"], "lanes": ["diplomatic", "reading", "alnum"],
             "strata": ["layer", "profile.formulas"], "bootstrap": {"seed": 42, "resamples": 50}}
    (out / "benchmark.yaml").write_text(yamlio.dump(bench))
    cli.main(["score", str(out / "run"), str(out / "gt"), "--benchmark", str(out / "benchmark.yaml"),
              "--out", str(out / "scores")])
    # the texts export, as a scorer of the page slot would have it written, for the furniture-neutral comparison
    from linecaster.catalog.registry import CORE, rendering_policy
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
    index = yamlio.read(Path(CORE) / "catalog.index")
    (out / "catalog.index").write_text(yamlio.dump({k: index[k] for k in ("scorers", "strategies", "normalizations",
                                                                         "recipes")}))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
