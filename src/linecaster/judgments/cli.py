"""``linecaster judgments <action>``: run a judge over items (run), draw a review sample (sample), export the review
folder and the standard formats (export), read people's verdicts back (import), agreement (agree) and rates
corrected by people's verdicts (estimate). The reference is ``docs/reference/judgments.md``."""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from linecaster.data.sample import DEFAULT_SEED


def _run(a) -> None:
    from linecaster.judgments.records import read_items, write_lines
    from linecaster.judgments.run import run

    items = read_items(a.items)
    items = [it for it in items if it.task == a.task]
    if a.limit:
        items = items[:a.limit]
    out = Path(a.out)
    done = [0]
    t0 = time.monotonic()

    def progress(it, v):
        done[0] += 1
        if done[0] % 50 == 0 or done[0] == len(items):
            print(f"  {done[0]:,} of {len(items):,} items ({time.monotonic() - t0:.0f} s)", file=sys.stderr)

    verdicts = run(items, Path(a.items).resolve().parent, a.task, a.judge, progress, url=a.endpoint,
                   concurrency=a.concurrency, model=a.served_model)
    write_lines(out, verdicts)
    counts: dict = {}
    for v in verdicts:
        counts[v.value] = counts.get(v.value, 0) + 1
    inconsistent = sum(1 for v in verdicts if v.consistent is False)
    cached = sum(1 for v in verdicts for o in v.orders if o.cached)
    print(f"{len(verdicts):,} verdicts of {a.judge} on task {a.task} -> {out}: "
          + ", ".join(f"{k} {n:,}" for k, n in sorted(counts.items(), key=lambda kv: -kv[1]))
          + f"; {inconsistent:,} inconsistent across orders; {cached:,} answers from the cache")


def _sample(a) -> None:
    from linecaster.judgments.records import read_items, read_verdicts
    from linecaster.judgments.sample import draw_review

    m = draw_review(read_items(a.items), read_verdicts(a.verdicts), a.task, a.judge, a.out, a.total, a.seed,
                    versus=a.versus, per_cluster=a.per_cluster, min_per_stratum=a.min_per_stratum,
                    first=a.first or [])
    print(f"{m['record']['pages']:,} items in {len(m['sets'])} sets from {m['population']['pages']:,} "
          f"(design {m['design']['sha256']})")
    for s in m["sets"]:
        print(f"  {s['name']}: {s['drawn']:,} of a frame of {s['frame']:,}" + (", a census" if s["census"] else ""))
    print(f"written to {a.out}")


def _export(a) -> None:
    from linecaster.judgments.export import export

    out = export(a.items, a.verdicts, a.task, a.out, sample=a.sample, mode=a.mode, formats=a.format or None,
                 title=a.title, images=a.images, reveal=a.reveal, limit=a.limit, priority=a.first or None,
                 guide=a.guide)
    for k, v in out.items():
        print(f"{k}: {v}")


def _import(a) -> None:
    from linecaster.judgments.export import import_verdicts

    n = import_verdicts(a.files, a.out, items=a.items, sample=a.sample, reviewer=a.reviewer)
    print(f"{n:,} verdicts of people -> {a.out}")


def _agree(a) -> None:
    from linecaster.judgments.agreement import report
    from linecaster.judgments.records import read_verdicts

    r = report(read_verdicts(a.verdicts), a.task, a.annotator or None, items_path=a.items, seed=a.seed,
               resamples=a.resamples)
    if a.json:
        print(json.dumps(r, indent=1, ensure_ascii=False))
        return
    from linecaster.judgments.agreement import render

    print(render(r))


def _estimate(a) -> None:
    from linecaster.judgments.estimate import estimate_rates, render
    from linecaster.judgments.records import read_items, read_verdicts

    r = estimate_rates(read_items(a.items), read_verdicts(a.verdicts), a.task, a.judge, a.human, a.sample,
                       values=a.value or None, score=a.score, also=a.also or None, seed=a.seed,
                       resamples=a.resamples, level=a.level)
    print(json.dumps(r, indent=1, ensure_ascii=False) if a.json else render(r))


def main(argv: list[str]) -> None:
    ap = argparse.ArgumentParser(prog="linecaster judgments", description="judgment tasks: a judge over items "
                                 "(run), a review sample (sample), the review folder and standard exports (export), "
                                 "people's verdicts read back (import), agreement (agree), corrected rates (estimate) "
                                 "(docs/reference/judgments.md)")
    sub = ap.add_subparsers(dest="action", required=True)
    r = sub.add_parser("run", help="a judge preset over a task's items: OUT, its verdicts as JSON Lines")
    r.add_argument("items", help="the items (linecaster.judgment-item/1 JSON Lines)")
    r.add_argument("out", help="the verdicts file written (linecaster.verdict/1 JSON Lines)")
    r.add_argument("--task", required=True, help="the judgment task (its id in the catalog)")
    r.add_argument("--judge", required=True, help="the judge preset (tagging.judge.v1)")
    r.add_argument("--endpoint", required=True, help="the OpenAI-compatible server that hosts the judge's model, "
                                                     "already running (its .../v1 URL)")
    r.add_argument("--served-model", help="the name the server hosts the model under (default: the preset's)")
    r.add_argument("--concurrency", type=int, help="items in flight at once (default: the preset's)")
    r.add_argument("--limit", type=int, help="the first N items only (a smoke run)")
    s = sub.add_parser("sample", help="a review sample of a task's judged items by a sampling design generated "
                                      "from the judge's verdicts (strata by verdict, disagreements first): a draw "
                                      "record in OUT")
    s.add_argument("items")
    s.add_argument("verdicts", nargs="+", help="verdict files")
    s.add_argument("--out", required=True)
    s.add_argument("--task", required=True)
    s.add_argument("--judge", required=True, help="the annotator whose verdicts make the strata (its name)")
    s.add_argument("--versus", help="another annotator: items where it and the judge differ are a stratum of "
                                    "their own, drawn first")
    s.add_argument("--total", type=int, required=True, help="the sample's size")
    s.add_argument("--seed", type=int, default=DEFAULT_SEED,
                   help=f"the seed (default: linecaster\'s default seed, {DEFAULT_SEED})")
    s.add_argument("--per-cluster", type=int, default=3, help="at most this many items of one cluster per set")
    s.add_argument("--min-per-stratum", type=int, default=30,
                   help="each stratum at least this many items, or all it has")
    s.add_argument("--first", action="append", help="a stratum to put first in the review order (repeatable); "
                                                    "the disagreements are always first")
    e = sub.add_parser("export", help="the review folder (index.html, no server) and the standard formats")
    e.add_argument("items")
    e.add_argument("verdicts", nargs="*", help="verdict files (models' and people's)")
    e.add_argument("--task", required=True)
    e.add_argument("--out", required=True, help="the folder written")
    e.add_argument("--sample", help="a draw record (linecaster judgments sample): its items, in its review order")
    e.add_argument("--mode", choices=["blind", "check"], default="blind",
                   help="blind: no verdict shown (for estimates); check: the verdicts shown")
    e.add_argument("--reveal", action="store_true", help="blind mode: show the other verdicts after one is given")
    e.add_argument("--format", action="append", choices=["review", "web-annotation", "label-studio", "argilla"],
                   help="what to write (repeatable; default all)")
    e.add_argument("--images", choices=["copy", "link"], default="copy",
                   help="the images copied into the folder (default) or referenced where they are")
    e.add_argument("--title", help="the review's title")
    e.add_argument("--limit", type=int, help="the first N items only")
    e.add_argument("--guide", help="a text file of the review's criteria, shown in the tool (its hash recorded)")
    e.add_argument("--first", action="append", help="blind mode: a set reviewed first (repeatable; default: the "
                                                    "draw's first set)")
    i = sub.add_parser("import", help="people's verdict files (the review tool's download, or a Label Studio JSON "
                                      "export) as linecaster.verdict/1 records of annotators of kind human")
    i.add_argument("files", nargs="+")
    i.add_argument("--out", required=True, help="the verdicts file written")
    i.add_argument("--items", help="the items (checks the hashes; needed for Label Studio)")
    i.add_argument("--sample", help="the draw record the reviewed items come from (each verdict's sample)")
    i.add_argument("--reviewer", help="the reviewer's name or pseudonym, where the file has none")
    g = sub.add_parser("agree", help="agreement between annotators on a task: raw agreement, Cohen's kappa, Gwet's "
                                     "AC1, Krippendorff's alpha, Fleiss' kappa, confusion tables")
    g.add_argument("verdicts", nargs="+")
    g.add_argument("--task", required=True)
    g.add_argument("--annotator", action="append", help="annotators compared (default: all)")
    g.add_argument("--items", help="the items (their clusters: the bootstrap resamples them)")
    g.add_argument("--seed", type=int, default=DEFAULT_SEED,
                   help=f"the seed (default: linecaster\'s default seed, {DEFAULT_SEED})")
    g.add_argument("--resamples", type=int, default=2000)
    g.add_argument("--json", action="store_true")
    t = sub.add_parser("estimate", help="the rate of each verdict over all judged items: people only (design "
                                        "weights) and the judge corrected by people (stratified PPI++), with "
                                        "intervals")
    t.add_argument("items")
    t.add_argument("verdicts", nargs="+")
    t.add_argument("--task", required=True)
    t.add_argument("--judge", required=True, help="the judge's annotator name")
    t.add_argument("--human", action="append", required=True, help="the people's annotator names (repeatable)")
    t.add_argument("--sample", required=True, help="the draw record the people reviewed")
    t.add_argument("--value", action="append", help="the verdicts estimated (default: every value)")
    t.add_argument("--score", choices=["value", "probability"], default="value",
                   help="the judge's score per item: 1 for its verdict (value) or its probability")
    t.add_argument("--also", action="append", help="another annotator whose accuracy against people is estimated "
                                                   "(repeatable)")
    t.add_argument("--seed", type=int, default=DEFAULT_SEED,
                   help=f"the seed (default: linecaster\'s default seed, {DEFAULT_SEED})")
    t.add_argument("--resamples", type=int, default=2000)
    t.add_argument("--level", type=float, default=0.95)
    t.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    try:
        {"run": _run, "sample": _sample, "export": _export, "import": _import, "agree": _agree,
         "estimate": _estimate}[a.action](a)
    except (ValueError, FileNotFoundError) as err:
        sys.exit(f"linecaster judgments {a.action}: {err}")
