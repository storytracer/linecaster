"""The ``linecaster`` command."""
from __future__ import annotations

import argparse
import json
import sys

from linecaster.data.sample import DEFAULT_SEED
from linecaster.errors import CatalogError, LinecasterError, PipelineConfigError, exit_code

#: how the flags' help names the default seed
DEFAULT_SEED_HELP = f"linecaster's default seed, {DEFAULT_SEED}"


def _serve(a) -> None:
    from linecaster.serving import Hosted, serve

    hosted = []
    if a.config:
        with open(a.config) as f:
            for m in json.load(f)["models"]:
                if m.get("preset"):        # a catalog preset, with options over the preset's
                    from linecaster.catalog.registry import engine_spec

                    spec, kw, r = engine_spec(m["preset"], served=True)
                    hosted.append(Hosted(m["name"], spec, {**kw, **m.get("overrides", {})},
                                         m.get("max_queue", a.max_queue), preset=r.ref, preset_sha256=r.sha256))
                else:
                    hosted.append(Hosted(m["name"], m["spec"], m.get("kwargs", {}), m.get("max_queue", a.max_queue)))
    kwargs = dict(kv.split("=", 1) for kv in a.kwargs)
    for kv in a.preset:
        from linecaster.catalog.registry import engine_spec

        name, ref = kv.split("=", 1)
        spec, kw, r = engine_spec(ref, served=True)
        kw.update(json.loads(kwargs.pop(name, "{}")))          # overrides, merged over the preset's options
        hosted.append(Hosted(name, spec, kw, a.max_queue, preset=r.ref, preset_sha256=r.sha256))
    for m in a.model:
        name, spec = m.split("=", 1)
        hosted.append(Hosted(name, spec, json.loads(kwargs.get(name, "{}")), a.max_queue))
    if not hosted:
        sys.exit("linecaster serve: no models (use --preset NAME=ID, --config or --model NAME=module:Class)")
    sock = None
    if a.socket_fd is not None:
        import socket

        sock = socket.socket(fileno=a.socket_fd)
    serve(hosted, a.host, a.port, a.decode_workers, a.traces, decoded_gb=a.decoded_gb, sock=sock)


def _traces(a) -> None:
    from linecaster.tracing.report import read_spans, render, summarize, tables

    spans = read_spans(a.out)
    if not spans:
        sys.exit(f"linecaster traces: no traces in {a.out.rstrip('/')}/traces")
    report = summarize(spans, by=a.by, slowest=a.slowest)
    if a.json:
        print(json.dumps(report, indent=1))
    elif sys.stdout.isatty():                      # the terminal's width, and its colours
        from rich.console import Console

        console = Console(emoji=False, highlight=False)
        for item in tables(report):
            console.print(item)
    else:
        print(render(report), end="")


def _ago(seconds: float) -> str:
    from linecaster.execution.console import duration

    return duration(seconds).replace(" ", "")


def _table(rows: list[tuple]) -> list[str]:
    widths = [max(len(str(r[i])) for r in rows) for i in range(len(rows[0]))]
    return ["  " + "  ".join(str(x).ljust(w) for x, w in zip(r, widths)).rstrip() for r in rows]


def render_broker(report: dict) -> str:
    """Returns ``linecaster broker status``'s text for a ``linecaster.net.broker.survey_all`` report: the format, the
    workers, the slots per machine and per kind its resources held, free, blocked per scope and broken."""
    from linecaster.net.broker import FORMAT
    from linecaster.net.proxies import TURN

    now = report["now"]
    fmt = report["format"] or "none (no broker.json)"
    lines = [f"broker {report['path']}", f"  format {fmt}" + ("" if report["format"] in (FORMAT, None) else
                                                           f" (this linecaster knows {FORMAT})")
             + f", lease time {_ago(report['lease_ttl'])}", ""]
    workers = report["workers"]
    live = sum(w["live"] for w in workers)
    lines.append(f"workers: {live} live, {len(workers) - live} stale")
    if workers:
        lines += _table([("worker", "machine", "run", "renewed", "")]
                        + [(w["worker"], w["machine"] or "-", w["run"] or "-", f"{_ago(w['age'])} ago",
                            "" if w["live"] else "stale") for w in workers])
    lines.append("")
    slots = report["slots"]
    lines.append(f"slots: {sum(c['live'] for c in slots.values())} live, "
                 f"{sum(c['stale'] for c in slots.values())} stale")
    if slots:
        lines += _table([("machine", "live", "stale")] + [(m, c["live"], c["stale"]) for m, c in slots.items()])
    for kind, k in report["kinds"].items():
        lines += ["", f"{kind}: {k['resources']} known"]
        broken = k["broken"]
        lines += _table([("held", "stale", "free", "broken", "expired marks"),
                         (k["held"]["live"], k["held"]["stale"], k["free"],
                          f"{broken['resources']} (until in {_ago(broken['until'] - now)})" if broken else 0,
                          k["expired_marks"])])
        blocked = {s: b for s, b in k["blocked"].items() if not s.startswith(TURN)}   # hand-overs, no blocks
        if blocked:
            lines += _table([("blocked at", kind, "until")]
                            + [(scope, b["resources"], f"in {_ago(b['until'] - now)}")
                               for scope, b in blocked.items()])
    return "\n".join(lines) + "\n"


def _broker(a) -> None:
    try:
        _broker_action(a)
    except ImportError as e:                # fsspec's: the path's filesystem is not installed (gs:// without gcsfs)
        raise PipelineConfigError(f"{a.path}: {e}") from None


def _broker_action(a) -> None:
    from linecaster.net import broker

    if a.action == "status":
        report = broker.survey_all(a.path)
        print(json.dumps(report, indent=1) if a.json else render_broker(report), end="\n" if a.json else "")
        return

    if a.action == "purge":
        def confirm_purge(result: dict) -> bool:
            removed = result["removed"]
            print(f"purge {result['path']}: " + ", ".join(f"{len(removed[c])} {c}" for c in broker.PURGED)
                  + f"; live: {result['live_workers']} workers, {result['live_marks']} marks", file=sys.stderr)
            if result["live_workers"]:
                print("live workers: a run may still use the broker", file=sys.stderr)
            return _ask(a, "Remove all of them?")

        result = broker.purge(a.path, dry_run=a.dry_run, confirm=confirm_purge)
        _report_removed(a, result, broker.PURGED)
        return

    def confirm(live: list[dict]) -> bool:
        print(f"{len(live)} live files (renewed within the lease time, or marks not expired); a run may still use "
              f"the broker:", file=sys.stderr)
        for f in live:
            print(f"  {f['path']} ({_ago(f['age'])} old)", file=sys.stderr)
        return _ask(a, "Remove them?")

    result = broker.clean(a.path, leases=a.leases, marks=a.marks, dry_run=a.dry_run, confirm=confirm)
    _report_removed(a, result, broker.CLEANED)


def _score(a) -> None:
    """``linecaster score``: a run's page records against a ground truth's, by a benchmark: score records
    (Parquet) and one evidence record. Where the run lacks pages of the benchmark they are scored as empty and
    everything is written, and the command ends with ``linecaster.errors.NotEligible`` (exit code 1): a script must
    not take the result for a complete one."""
    from pathlib import Path

    from linecaster.catalog import yamlio
    from linecaster.catalog.registry import rendering_policy
    from linecaster.evaluation.benchmark import read_benchmark
    from linecaster.evaluation.evidence import evidence, write_evidence
    from linecaster.evaluation.run import score_run, write_scores

    bench = read_benchmark(yamlio.read(a.benchmark))
    pages = Path(a.run) / "pages" if (Path(a.run) / "pages").is_dir() else Path(a.run)
    out = Path(a.out) if a.out else Path(a.run) / "scores"
    result = score_run(pages, a.truth, bench, transcription=a.transcription, policy=rendering_policy(bench.policy),
                       out=out)
    write_scores(result["records"], out / "scores.parquet")
    ev = evidence(result, bench, a.run, preset=a.preset, context=a.context)
    write_evidence(ev, out / "evidence.yaml")
    for name, m in sorted(result["rates"].items()):
        lo, hi = m.get("lo"), m.get("hi")
        interval = f" [{lo:.4f}, {hi:.4f}]" if lo is not None else ""
        print(f"{name:32s} {m['value']:.4f}{interval}" if m["value"] is not None else f"{name:32s} -")
    for ln, missing_n in sorted(result["conventions"].items()):
        print(f"conventions: lane {ln} does not apply {', '.join(missing_n)}, which the ground truth does")
    print(f"pages {result['pages_scored']}, missing {result['missing']}, failed {result['failed']}; "
          f"{'eligible' if result['eligible'] else 'NOT eligible'}; {out}")
    if not result["eligible"]:
        from linecaster.errors import NotEligible

        raise NotEligible(f"the run lacks {result['missing']} of the benchmark's pages: they are scored as empty "
                          f"and the results are written to {out}, but the run is not eligible")


def _measures(pairs: list[str]) -> dict[str, str]:
    """``--measure NAME=ID`` options as a benchmark's measures."""
    out = {}
    for pair in pairs:
        name, sep, sid = pair.partition("=")
        if not sep or not name or not sid:
            raise PipelineConfigError(f"--measure {pair}: name the measure and its scorer, NAME=ID (cer=ocrd-cer)")
        if name in out:
            raise PipelineConfigError(f"--measure {name}: named twice")
        out[name] = sid
    return out


def _evidence(a) -> None:
    """``linecaster evidence check|compare``: evidence records validated, or put side by side."""
    from linecaster.catalog import yamlio
    from linecaster.evaluation.evidence_format import Evidence5, read_evidence

    records = []
    for path in a.files:
        try:
            records.append((path, read_evidence(yamlio.read(path))))
        except Exception as e:  # noqa: BLE001 - name the file
            sys.exit(f"{path}: {e}")
    if a.action == "check":
        for path, ev in records:
            print(f"{path}: {ev.schema_} {ev.subject} OK")
        return
    new = [(p, e) for p, e in records if isinstance(e, Evidence5)]
    if len(new) != len(records):
        sys.exit("compare: an evidence/1 record does not say how it was scored")
    base = new[0][1]
    apart = [p for p, e in new[1:] if not base.comparable(e)]
    if apart or not base.comparable(base):
        sys.exit(f"not scored like {new[0][0]} (benchmark, policy, output strategy, texts, lanes, measures, word "
                 f"rules, matching or what the release states differ, or a record from before 0.10 names no hashes): {', '.join(apart) or new[0][0]}")
    names = sorted({k for _, e in new for k in e.metrics})
    print("metric".ljust(32) + "".join(e.subject[:24].rjust(26) for _, e in new))
    for k in names:
        row = []
        for _, e in new:
            m = e.metrics.get(k)
            row.append(("-" if m is None or m.value is None else f"{m.value:.4f}").rjust(26))
        print(k.ljust(32) + "".join(row))


def _images(a) -> None:
    """``linecaster images compare``: a GPU decode against Pillow's, per image (JSON lines) and in sum."""
    import json as _json

    import fsspec

    from linecaster.images import accel
    from linecaster.images.transcode import compare_decoders

    if not accel.gpu_available():
        raise PipelineConfigError("images compare: no CUDA device or no nvImageCodec here "
                                  "(pip install 'linecaster[nvimgcodec]')")
    paths = list(a.files)
    if a.paths_file:
        with fsspec.open(a.paths_file, "rt") as f:
            paths += [line.strip() for line in f if line.strip()]
    worst, n, gpu, differing = 0, 0, 0, 0
    for path in paths:
        with fsspec.open(path, "rb") as f:
            data = f.read()
        try:
            r = compare_decoders(data, a.device)
        except Exception as e:  # noqa: BLE001 - an image that cannot be decoded: said, the others go on
            print(_json.dumps({"path": path, "error": f"{type(e).__name__}: {e}"}), flush=True)
            continue
        print(_json.dumps({"path": path, **r}), flush=True)
        n += 1
        gpu += r["gpu"]
        differing += r["max_abs"] > 0
        worst = max(worst, r["max_abs"])
    print(f"{n} images, {gpu} decoded on the GPU, {differing} with pixels that differ from Pillow's, "
          f"largest difference {worst} (of 255)", file=sys.stderr)


def _ask(a, question: str) -> bool:
    """``linecaster broker``'s confirmation: yes with ``--yes``, else the answer on a terminal; refused without one."""
    if a.yes:
        return True
    if not sys.stdin.isatty():
        print(f"linecaster broker {a.action}: refused (no terminal to confirm on); stop the runs first, or pass "
              f"--yes", file=sys.stderr)
        return False
    return input(f"{question} [y/N] ").strip().lower() in ("y", "yes")


def _report_removed(a, result: dict, categories: tuple[str, ...]) -> None:
    if result["aborted"]:
        sys.exit(1)
    verb = "would remove" if result["dry_run"] else "removed"
    removed = result["removed"]
    for category in categories:
        for f in removed[category] if (a.verbose or a.dry_run) else []:
            print(f"{verb} {f['path']}" + (" (live)" if f["live"] else ""))
    print(f"{verb}: " + ", ".join(f"{len(removed[c])} {c}" for c in categories))


def _models(a) -> None:
    from linecaster.catalog.registry import catalog

    c = catalog()
    rows = [("preset", "step", "engine", "model", "license", "support")]
    for pid, (_, p) in sorted(c.presets.items()):
        if a.step and p.step != a.step:
            continue
        lic = c.model(p.model.id).license if p.model else "-"
        rows.append((p.ref, p.step, p.engine, p.model.id if p.model else "-", lic, p.support))
    widths = [max(len(r[i]) for r in rows) for i in range(len(rows[0]))]
    for r in rows:
        print("  ".join(x.ljust(w) for x, w in zip(r, widths)).rstrip())
    if c.recipes and not a.step:
        print("\nrecipe".ljust(1))
        for rid, (_, rc) in sorted(c.recipes.items()):
            print(f"{rc.ref}  {rc.pipeline}  " + " ".join(f"{k}={v}" for k, v in rc.presets.items()))


def _docs(a) -> None:
    from linecaster import docs

    files = docs.generate(a.out, a.readme)
    for path in docs.write(files, a.out):
        print(path)


def _catalog(a) -> None:
    from linecaster.catalog import registry

    if a.action == "verify":
        try:
            problems = registry.Catalog().verify()
        except CatalogError as e:                   # a file that does not load: unreadable, or not its schema
            problems = [str(e)]
        print("\n".join(problems) or "catalog OK")
        sys.exit(1 if problems else 0)
    if a.action == "show":
        from linecaster.catalog import yamlio

        c = registry.Catalog()
        kind = "recipe" if registry.entry_id(a.ref) in c.recipes else "preset"
        r = c.resolve_recipe(a.ref) if kind == "recipe" else c.resolve(a.ref)
        print(yamlio.dump({kind: r.ref, "sha256": r.sha256, **r.content}))
    elif a.action == "index":
        for path in registry.Catalog().write_index():
            print(path)
    elif a.action == "schemas":
        from linecaster import schemas as formats

        for path in formats.write_schemas(*([a.out] if a.out else [])):
            print(path)
    elif a.action == "environments":
        from linecaster.execution.environments import write_pins

        from linecaster.catalog.code import write_engines

        for path in [*write_pins(), write_engines()]:
            print(path)
    elif a.action == "pin":
        from linecaster.catalog import pin

        if a.hf:
            path = pin.pin_hf(registry.CORE, a.ref, a.hf, a.revision)
        else:
            path = pin.pin_github(registry.CORE, a.ref, a.github, a.revision, a.file, tag=a.tag)
        print(path)


def _fractions(specs: list[str]) -> dict[str, float] | None:
    """``NAME:FRACTION`` options as named fractions, in order."""
    out: dict[str, float] = {}
    for spec in specs or ():
        name, sep, value = spec.rpartition(":")
        try:
            out[name] = float(value)
        except ValueError:
            name = ""
        if not sep or not name:
            raise PipelineConfigError(f"--split {spec!r}: NAME:FRACTION (test:0.2)")
    return out or None


def _toolchains(a) -> None:
    """``linecaster toolchains list|install|check|path``."""
    from linecaster.catalog import toolchains
    from linecaster.catalog.registry import catalog

    c = catalog()
    if a.action == "list":
        for tid, (_, doc) in sorted(c.toolchains.items()):
            here = toolchains.path(tid)
            state = f"installed ({here})" if here else "not installed"
            print(f"{tid:36s} {', '.join(doc.platforms)}; {doc.installed_mb:,} MB; {state}")
        return
    if not a.id:
        raise PipelineConfigError(f"toolchains {a.action}: name the toolchain (linecaster toolchains list)")
    if a.action == "install":
        record = toolchains.install(a.id, lambda line: print(line, flush=True))
        print(f"{a.id}: {'installed' if record['installed'] else 'already installed'}, {record['megabytes']:,} MB; "
              f"{record['folder']}")
    elif a.action == "check":
        problems = toolchains.check(a.id)
        if problems:
            print(f"{a.id}: not complete on this machine\n- " + "\n- ".join(problems), file=sys.stderr)
            sys.exit(1)
        print(f"{a.id}: complete; {toolchains.path(a.id)}")
    else:
        here = toolchains.path(a.id)
        if here is None:
            print(f"{a.id}: not installed here (linecaster toolchains install {a.id})", file=sys.stderr)
            sys.exit(1)
        print(here)


def _scorers(a) -> None:
    """``linecaster scorers list|show|run|check``."""
    from linecaster.catalog.registry import catalog
    from linecaster.catalog.schema import SCORER_SLOTS

    c = catalog()
    if a.action == "list":
        for sid, (_, doc) in sorted(c.scorers.items(), key=lambda kv: (SCORER_SLOTS.index(kv[1][1].slot), kv[0])):
            imp = doc.implementation
            how = f"reference ({imp.reference})" if imp.kind == "reference" else imp.kind
            rates = ", ".join(f"{r} (main)" if r == doc.main_rate and len(doc.rates) > 1 else r for r in doc.rates)
            print(f"{sid:28s} {doc.slot:8s} {doc.metric.name}; {how}; rates: {rates}")
        recipes = sorted(k for k, (_, r) in c.recipes.items() if r.measures)
        for rid in recipes:
            print(f"scoring recipe {rid}: "
                  f"{', '.join(f'{m}={sid}' for m, sid in c.recipes[rid][1].measures.items())}")
    elif a.action == "show":
        if not a.scorer:
            raise PipelineConfigError("scorers show: name the scorer (--scorer ID)")
        from linecaster.catalog import yamlio

        for sid in a.scorer:
            r = c.scorer(sid)
            print(yamlio.dump({"id": sid, "sha256": r.sha256, **c.scorers[sid][1].model_dump(
                mode="json", by_alias=True, exclude_none=True, exclude={"schema_", "id"})}))
    elif a.action == "run":
        from linecaster.evaluation.outside import run_here

        if not (a.scorer and a.prepared and a.out):
            raise PipelineConfigError("scorers run: --scorer ID ..., --prepared FOLDER and --out FILE")
        print(f"{run_here(a.scorer, a.prepared, a.out, a.workers):,} rows; {a.out}")
    else:
        from linecaster.testing.scorers import behavior, render_behavior

        if not (a.scorer and a.truth and a.benchmark):
            raise PipelineConfigError("scorers check: --scorer ID ..., --ground-truth TRUTH and --benchmark FILE")
        report = behavior(a.scorer, a.truth, a.benchmark, pages=a.pages, seed=a.seed)
        if a.json:
            from pathlib import Path

            Path(a.json).write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
        print(render_behavior(report))


def _truth_check(a) -> None:
    """``linecaster ground-truth check``: what a ground truth's page records hold, per page and in total."""
    from pathlib import Path

    from linecaster.evaluation.truth import check, render

    ids = set(Path(a.ids).read_text(encoding="utf-8").split()) if a.ids else None
    if (a.findings or a.signals or a.reference) and not a.checks:
        raise PipelineConfigError("ground-truth check: --findings, --signals and --reference need --checks")
    report = check(a.truth, a.transcription, ids)
    if a.json:
        Path(a.json).write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(render(report))
    if a.checks:
        from linecaster.evaluation import checks
        from linecaster.evaluation.truth import read_pages

        result = checks.run_checks(read_pages(a.truth), a.checks, a.transcription, a.reference, ids=ids)
        if a.findings:
            checks.write_findings(result, a.findings)
        if a.signals:
            checks.write_signals(result, a.signals)
        print()
        print(checks.render(result))


def _truth_profile(a) -> None:
    """``linecaster ground-truth profile``: each page's profile, and the totals by dimension."""
    from collections import Counter

    from linecaster.evaluation.profile import PROFILE, page_language, page_profile, passage_languages
    from linecaster.evaluation.truth import read_pages

    rows, missing = [], 0
    for page in read_pages(a.truth):
        t = page.transcriptions.get(a.transcription)
        if t is None:
            missing += 1
            continue
        language, source = page_language(t, a.language)
        rows.append({"page_id": page.page_id, "item_id": page.item_id, **page_profile(t, a.language),
                     "language": language, "language_source": source, "passage_languages": passage_languages(t)})
    if a.out:
        import pyarrow as pa
        import pyarrow.parquet as pq

        from linecaster.data.transcription import producer
        from linecaster.text import cldr

        types = {"page_id": pa.string(), "item_id": pa.string(), "blank": pa.bool_(), "picture_only": pa.bool_(),
                 "data_tables": pa.int64(), "formulas": pa.int64(), "footnotes": pa.int64(),
                 "digit_share": pa.float64(), "other_script_characters": pa.int64(),
                 "long_tail_characters": pa.int64(), "language": pa.string(), "language_source": pa.string(),
                 "passage_languages": pa.list_(pa.string())}
        table = pa.Table.from_pylist(rows, schema=pa.schema(list(types.items())))
        meta = {b"linecaster": producer().encode(), b"cldr": cldr.version().encode(),
                b"language": (a.language or "").encode(), b"transcription": a.transcription.encode(),
                b"profile": json.dumps(PROFILE).encode()}
        pq.write_table(table.replace_schema_metadata(meta), a.out, compression="zstd")
    from rich import box
    from rich.console import Console
    from rich.table import Table

    out = Table(box=box.SIMPLE, title=f"page profile of {a.truth} ({a.transcription}): {len(rows):,} pages"
                + (f", {missing:,} without the transcription" if missing else ""))
    for name, justify in (("dimension", "left"), ("pages", "right"), ("total", "right")):
        out.add_column(name, justify=justify, no_wrap=True)
    for dim in PROFILE:
        values = [r[dim] for r in rows]
        known = [v for v in values if v is not None]
        if dim == "digit_share":
            pages = f"{sum(1 for v in known if v >= 0.2):,} (0.2 or more)"
            total = f"{sum(known) / len(known):.3f} (mean)" if known else ""
        elif all(isinstance(v, bool) for v in known):
            pages, total = f"{sum(known):,}", ""
        else:
            pages, total = f"{sum(1 for v in known if v > 0):,}", f"{sum(known):,}"
        if len(known) < len(values):
            pages += f"; no value {len(values) - len(known):,}"
        out.add_row(dim, pages, total)
    Console().print(out)

    def counted(values) -> str:
        return ", ".join(f"{k} {n:,}" for k, n in Counter(values).most_common(8)) or "none"

    sources = Counter(r["language_source"] for r in rows)
    print("the page's language: " + "; ".join(
        f"{s} on {sources[s]:,} pages" + (f" ({counted(r['language'] for r in rows if r['language_source'] == s)})"
                                          if s != "none" and sources[s] else "")
        for s in ("recorded", "given", "none")))
    marked = [r for r in rows if r["passage_languages"]]
    print(f"languages recorded on passages: on {len(marked):,} pages"
          + (f"; pages per language: {counted(v for r in marked for v in r['passage_languages'])}" if marked else ""))
    if a.out:
        print(a.out)


def _truth_publish(a) -> None:
    """``linecaster ground-truth publish``: a ground truth's page records as a Hub dataset (Parquet and a dataset card)."""
    from linecaster.evaluation.publish import publish

    read_image = None
    if a.images is None and not a.no_images:
        from linecaster.components.images.image_converter import read_uri

        read_image = read_uri
    got = publish(a.truth, a.out, a.transcription, images=a.images, read_image=read_image,
                  splits=_fractions(a.split), seed=a.seed, license=a.license, name=a.name, shard_pages=a.shard_pages)
    print(f"pages {got['pages']:,} (with an image {got['images']:,}); "
          + ", ".join(f"{s} {n:,}" for s, n in got["splits"].items()) + f"; {a.out}/README.md")


def _benchmark_init(a) -> None:
    """``linecaster benchmark init``: a benchmark definition from a ground truth's page records."""
    from linecaster.data.sample import SampleRule
    from linecaster.evaluation.truth import benchmark, write_benchmark

    splits = _fractions(a.split)
    limits = (a.sample, a.sample_items, a.sample_per_item, a.per_stratum)
    rule = None
    from pathlib import Path

    strata = None
    if a.strata:
        from linecaster.catalog import yamlio

        strata = yamlio.read(Path(a.strata))
        strata = strata.get("strata") if isinstance(strata, dict) else strata
        if not isinstance(strata, list):
            raise PipelineConfigError(f"benchmark init: {a.strata} holds no list of strata rules (strata: [...])")
    if any(x is not None for x in limits) or splits or a.stratify or strata:
        try:
            rule = SampleRule(pages=a.sample, items=a.sample_items, per_item=a.sample_per_item, seed=a.seed,
                              stratify=a.stratify, per_stratum=a.per_stratum, splits=splits,
                              split=(a.in_split or next(iter(splits))) if splits else None, strata=strata)
        except ValueError as e:
            raise PipelineConfigError(f"benchmark init: {e}") from None

    try:
        data, comments = benchmark(a.truth, a.id or Path(a.out).name.split(".")[0], a.transcription, rule,
                                   dataset=a.dataset, importer=a.importer, profile_language=a.profile_language,
                                   scoring=a.scoring, measures=_measures(a.measure))
    except ValueError as e:
        raise PipelineConfigError(f"benchmark init: {e}") from None
    write_benchmark(data, comments, a.out)
    s = data["supports"]
    for c in data["pages"].get("stratum_counts") or ():
        print(f"stratum {c['name']}: {c['selected']:,} of {c['listed']:,} pages")
    if data["pages"].get("no_stratum"):
        print(f"in no stratum: {data['pages']['no_stratum']:,} pages")
    print(f"{data['id']}: {len(data['pages']['ids']):,} pages ({data['pages']['sha256']}); supports roles "
          f"{', '.join(s['roles']) or 'none'}, boxes {s['boxes']}, reading order {s['reading_order']}, notes "
          f"{s['notes']}, continuations {s['continuations']}; {a.out}")


def _ground_truth_parsers(sub) -> None:
    """``linecaster ground-truth check|profile|export|publish`` and ``linecaster benchmark init``."""
    tr = sub.add_parser("ground-truth", help="ground truths' page records: check what they hold (check), compute their page profiles (profile), write them "
                                             "and a run in an external benchmark's formats (export), publish them "
                                             "as a Hugging Face dataset (publish) (docs/reference/evaluation.md)")
    tsub = tr.add_subparsers(dest="action", required=True)
    tc = tsub.add_parser("check", help="per page and in total: lines, boxes outside the image, reading order, "
                                       "conventions' coverage, illegible characters, languages, scripts, directions, "
                                       "duplicates, roles, tables, formulas; with --checks, the truth checks of a "
                                       "check set")
    tc.add_argument("truth", help="the ground truth's page records (a folder: local or fsspec URI)")
    tc.add_argument("--transcription", default="ground_truth", help="the ground truth's transcription")
    tc.add_argument("--ids", help="a file of page ids (one per line): only these pages")
    tc.add_argument("--json", metavar="OUT", help="also write the report as JSON to OUT")
    tc.add_argument("--checks", metavar="ID|FILE.yaml", help="also run the truth checks of this check set (a catalog "
                                                             "entry, or a check set file of one's own) and report "
                                                             "what each found")
    tc.add_argument("--reference", metavar="NAME", help="with --checks: the transcription the reference signals "
                                                         "compare with (default: the check set's)")
    tc.add_argument("--findings", metavar="FILE.parquet", help="with --checks: write the findings, one row each "
                                                               "(linecaster.truth-findings/1)")
    tc.add_argument("--signals", metavar="FILE.parquet", help="with --checks: write every page's signals "
                                                              "(linecaster.truth-signals/1)")
    tc.set_defaults(handler=_truth_check)
    pf = tsub.add_parser("profile", help="each page's profile (blank, picture only, data tables, formulas, footnotes, "
                                         "share of digits, letters of other scripts, letters outside the "
                                         "language's usual ones) and the totals by dimension")
    pf.add_argument("truth", help="the ground truth's page records (a folder: local or fsspec URI)")
    pf.add_argument("--transcription", default="ground_truth", help="the ground truth's transcription")
    pf.add_argument("--language", metavar="TAG", help="the language (BCP 47) that holds where a page records none")
    pf.add_argument("--out", metavar="FILE.parquet", help="also write a row per page to this Parquet file")
    pf.set_defaults(handler=_truth_profile)
    ex = tsub.add_parser("export", help="a ground truth and a run in an external benchmark's formats, for its own "
                                        "evaluation to score (omnidocbench)")
    ex.add_argument("format", choices=["omnidocbench"], help="the benchmark's formats")
    ex.add_argument("out", help="the folder the export goes to (its README says how to score it)")
    ex.add_argument("--ground-truth", dest="truth", required=True, help="the ground truth's page records (a folder: local or fsspec URI)")
    ex.add_argument("--pages", required=True, help="the run's page records")
    ex.add_argument("--transcription", default="ocr_new", help="the run's transcription")
    ex.add_argument("--ground-truth-transcription", default="ground_truth", help="the ground truth's transcription")
    ex.add_argument("--ids", help="a file of page ids (one per line): only these pages")
    ex.add_argument("--tables", choices=["data", "all"], default="data",
                    help="which tables are tables, on both sides: data (printed as tables; linecaster.evaluation.tables) "
                         "or all")
    ex.add_argument("--strategy", help="an output strategy applied to every text of both sides (e.g. nfc)")
    ex.set_defaults(handler=_export)
    tp = tsub.add_parser("publish", help="the page records as Hub-ready Parquet (a row per page: id, item, image, "
                                         "text, the page record) with a generated dataset card")
    tp.add_argument("truth", help="the ground truth's page records")
    tp.add_argument("out", help="the dataset's folder (data/*.parquet, README.md)")
    tp.add_argument("--transcription", default="ground_truth", help="the ground truth's transcription")
    tp.add_argument("--images", metavar="FOLDER", help="the page images: the file of each image's name, else of the "
                                                       "page id (default: read from the records' image addresses)")
    tp.add_argument("--no-images", action="store_true", help="no image column values")
    tp.add_argument("--split", action="append", default=[], metavar="NAME:FRACTION",
                    help="a split of the items (all pages of an item in one), e.g. test:0.2; repeatable; default: "
                         "every page in train")
    tp.add_argument("--seed", type=int, default=DEFAULT_SEED,
                    help=f"the seed of the splits (default: {DEFAULT_SEED_HELP})")
    tp.add_argument("--license", help="the card's license, where the records record none (default: other)")
    tp.add_argument("--name", help="the card's title (default: OUT's name)")
    tp.add_argument("--shard-pages", type=int, default=1000, help="pages per Parquet file")
    tp.set_defaults(handler=_truth_publish)
    sc = sub.add_parser("scorers", help="the scorers of the catalog: list them and the scoring recipes (list), one "
                                        "with its hash (show), run reference scorers on prepared comparisons in "
                                        "their package's environment (run), check how scorers behave on a ground "
                                        "truth (check) (docs/reference/evaluation.md)")
    sc.add_argument("action", choices=["list", "show", "run", "check"])
    sc.add_argument("--scorer", action="append", default=[], metavar="ID", help="a scorer; repeatable")
    sc.add_argument("--prepared", metavar="FOLDER", help="run: a scoring's prepared comparisons (OUT/prepared)")
    sc.add_argument("--out", metavar="FILE", help="run: the rows' file (JSON Lines, gzipped)")
    sc.add_argument("--workers", type=int, default=1, help="run: the shards of a page slot's export scored at once")
    sc.add_argument("--ground-truth", dest="truth", help="check: the ground truth's page records")
    sc.add_argument("--benchmark", help="check: a benchmark definition (its texts, lanes, policy and page set)")
    sc.add_argument("--pages", type=int, default=50, help="check: at most this many pages of the benchmark")
    sc.add_argument("--seed", type=int, default=DEFAULT_SEED,
                    help=f"check: the seed of the changes it makes (default: {DEFAULT_SEED_HELP})")
    sc.add_argument("--json", metavar="OUT", help="check: also write the report as JSON to OUT")
    sc.set_defaults(handler=_scorers)
    tc = sub.add_parser("toolchains", help="the toolchains of the catalog, programs a machine may lack, pinned: list "
                                           "them and whether each is installed here (list), install one into "
                                           "linecaster's cache (install), say whether it is complete (check; exit "
                                           "code 1 if not), print its folder (path) (docs/reference/catalog.md)")
    tc.add_argument("action", choices=["list", "install", "check", "path"])
    tc.add_argument("id", nargs="?", metavar="ID", help="a toolchain (linecaster toolchains list)")
    tc.set_defaults(handler=_toolchains)
    tr2 = sub.add_parser("transcriptions", help="two transcriptions of one edition: compare them word by word "
                                                 "(compare) (docs/reference/comparison.md)")
    trsub = tr2.add_subparsers(dest="action", required=True)
    cp = trsub.add_parser("compare", help="align A's and B's words, test whether they are the same edition (B's page "
                                          "breaks landing on A's page starts), classify the differences; writes "
                                          "OUT/comparison.json, pages.parquet, differences.parquet, large.parquet")
    cp.add_argument("a", help="the pages counted: a folder of page records (in sequence order) or an HTML edition "
                              "with page breaks (a file ending .htm or .html, read with --a-conventions)")
    cp.add_argument("b", help="the other transcription: page records or an HTML edition, as A")
    cp.add_argument("out", help="the folder the results go to")
    cp.add_argument("--policy", default="editions", help="the comparison policy (a catalog entry; default editions)")
    cp.add_argument("--strategy", help="a comparison strategy in place of the policy's (reading+ae-oe+primes)")
    for side in ("a", "b"):
        cp.add_argument(f"--{side}-conventions", help=f"{side.upper()}'s conventions when it is an HTML edition (a "
                                                       "catalog entry; it decides the page breaks)")
        cp.add_argument(f"--{side}-transcription", help=f"{side.upper()}'s transcription compared (page records; "
                                                         "default: a page's only one, else ground_truth)")
        cp.add_argument(f"--{side}-item", help=f"only the pages of this item of {side.upper()}'s page records")
    cp.set_defaults(handler=_transcriptions_compare)
    bm = sub.add_parser("benchmark", help="benchmark definitions: one from a ground truth's data (init)")
    bsub = bm.add_subparsers(dest="action", required=True)
    bi = bsub.add_parser("init", help="a linecaster.benchmark/5 definition: the measures named, supports from the data, the page set "
                                      "with its hash (all pages, or a sample, stratified, of a split), lanes "
                                      "diplomatic and reading, a comment per script recorded")
    bi.add_argument("truth", help="the ground truth's page records")
    bi.add_argument("out", help="the definition's file (YAML)")
    bi.add_argument("--scoring", metavar="RECIPE", help="the scoring recipe the benchmark names (linecaster recipes "
                                                         "of the pipeline score.v1); this or --measure is needed")
    bi.add_argument("--measure", action="append", default=[], metavar="NAME=ID",
                    help="a measure the benchmark names and its scorer (linecaster scorers list), e.g. cer=ocrd-cer; "
                         "repeatable")
    bi.add_argument("--id", help="the benchmark's id (default: OUT's name)")
    bi.add_argument("--transcription", default="ground_truth", help="the ground truth's transcription")
    bi.add_argument("--dataset", metavar="REPO@REVISION", help="the dataset (default: the one its sources name)")
    bi.add_argument("--importer", help="what made the page records (default: the import annotator's preset or "
                                       "engine, else the source's format)")
    bi.add_argument("--sample", type=int, metavar="N", help="at most N pages (stratified: shared in proportion)")
    bi.add_argument("--sample-items", type=int, metavar="M", help="at most M items")
    bi.add_argument("--sample-per-item", type=int, metavar="K", help="at most K pages of each item")
    bi.add_argument("--seed", "--sample-seed", type=int, default=DEFAULT_SEED,
                    help=f"the sample's and splits' seed (default: {DEFAULT_SEED_HELP})")
    bi.add_argument("--stratify", metavar="SCHEME", help="strata by a page value: a scheme recorded on the page "
                                                         "(language, script, direction, ...), metadata.KEY, "
                                                         "source.FIELD or profile.DIMENSION")
    bi.add_argument("--strata", metavar="FILE.yaml", help="strata rules over the page profile, in order: a list of "
                                                          "{name, where, take} (or a mapping with it under strata); "
                                                          "in place of --stratify, --per-stratum and --sample")
    bi.add_argument("--profile-language", metavar="TAG", help="the language (BCP 47) page profiles are computed "
                                                              "with where a page records none")
    bi.add_argument("--per-stratum", type=int, metavar="K", help="K pages of each stratum")
    bi.add_argument("--split", action="append", default=[], metavar="NAME:FRACTION",
                    help="splits of the items, e.g. test:0.2 and train:0.8; the benchmark takes --in-split's pages")
    bi.add_argument("--in-split", metavar="NAME", help="the split the benchmark takes (default: the first named)")
    bi.set_defaults(handler=_benchmark_init)


#: the verbs: each runs a pipeline, the pipeline template of this id (``linecaster.templates``), and takes the
#: pipelines' options (``IN OUT ... --on local|ray|hf-jobs|sky-jobs``)
VERBS = {"transcribe": "transcribe.v1", "harvest": "harvest.v1", "convert": "convert.v1", "bind": "bind.v1",
         "import": "import_transcriptions.v1", "score": "score.v1"}
#: what ``linecaster --help`` says first: the verbs and the nouns that are not subcommands of its parser
OVERVIEW = f"""\
pipelines (each with its own --help):
  linecaster {{{",".join(VERBS)}}} IN OUT ... [--on local|ray|hf-jobs|sky-jobs]

servers and clusters:
  linecaster server start --preset NAME=ID ...   a server for presets, in their engine package's environment
  linecaster ray ...                             Ray's own commands, with the pipelines' packages
  linecaster sky-jobs {{status,stop}} OUT        the SkyPilot managed jobs of a run (--on sky-jobs)

judgments:
  linecaster judgments {{run,sample,export,import,agree,estimate}} ...   judges, people's review, agreement, rates"""
#: set in an environment the command started itself in (``_in_environment``): its name
ENVIRONMENT = "LINECASTER_ENVIRONMENT"
#: options that make ``linecaster score`` a pipeline over tasks; without them it scores in this process
SCORE_AS_PIPELINE = ("--on", "--tasks", "--workers")


def environment_command(name: str, args: list[str]) -> list[str] | None:
    """The command that runs ``linecaster ARGS`` in the environment ``name`` (``pipeline``, or an engine package's):
    uv with the environment's script and lock, or, installed without the repository, with the script generated
    from the package data; ``None`` when there is no such environment."""
    from linecaster.execution.environments import packaged_text, script_of, written

    script = script_of(name)
    if script is not None:
        return ["uv", "run", "--quiet", "--locked", "--script", str(script), *args]
    text = packaged_text(name)
    return None if text is None else ["uv", "run", "--quiet", "--script", str(written(text)), *args]


def _in_environment(name: str, args: list[str]) -> None:
    """Go on as ``linecaster ARGS`` in the environment ``name``: this process becomes uv's, which builds the
    environment on its first use. Returns when this already is that environment, or when there is no script for it
    (the command then runs where it is)."""
    import os

    if os.environ.get(ENVIRONMENT) == name:
        return
    cmd = environment_command(name, args)
    if cmd is None:
        return
    env = {k: v for k, v in os.environ.items() if k != "VIRTUAL_ENV"}       # the environment's own, not this one
    os.execvpe(cmd[0], cmd, {**env, ENVIRONMENT: name})


def _verb(verb: str, rest: list[str]) -> None:
    """``linecaster <verb> ...``: the pipeline of that name, in the pipelines' environment."""
    _in_environment("pipeline", [verb, *rest])
    from linecaster import templates
    from linecaster.execution import run
    from linecaster.execution.environments import script_of

    template = templates.template(VERBS[verb])
    script = script_of("pipeline") or __file__
    sys.argv = [f"linecaster {verb}", *rest]                   # the usage line names the command
    run.main(str(script), template.__doc__, template.options, template.models, template.pipeline,
             getattr(template, "PIPELINE", None), getattr(template, "SLOTS", None), argv=rest, title=verb)


def _score_pipeline(argv: list[str]) -> list[str]:
    """``linecaster score RUN TRUTH ...`` as the score pipeline's arguments: OUT (``--out``, default RUN/scores),
    the run's page records, the ground truth, and the rest as given."""
    ap = argparse.ArgumentParser(prog="linecaster score", add_help=False)
    ap.add_argument("run")
    ap.add_argument("truth")
    ap.add_argument("--out")
    a, rest = ap.parse_known_args(argv)
    run_folder = a.run.rstrip("/")
    pages = run_folder if run_folder.endswith("/pages") else f"{run_folder}/pages"
    return [a.out or f"{run_folder}/scores", "--pages", pages, "--ground-truth", a.truth, *rest]


def _server(argv: list[str]) -> None:
    """``linecaster server start ...``: ``linecaster serve`` in the environment of the engine package its presets
    are in. A server hosts the engines of one package; presets of several need a server each."""
    if argv[:1] != ["start"]:
        sys.exit("usage: linecaster server start --preset NAME=ID ... [--port PORT] (the options of linecaster serve)")
    args = argv[1:]
    from linecaster.catalog.registry import engine_spec
    from linecaster.execution.environments import environment_of

    refs = [args[i + 1].split("=", 1)[1] for i, x in enumerate(args[:-1]) if x == "--preset" and "=" in args[i + 1]]
    names = {environment_of(engine_spec(ref, installed=False, served=True)[0]) for ref in refs} - {None}
    if len(names) > 1:
        raise PipelineConfigError(f"the presets are in the engine packages {', '.join(sorted(names))}: a server hosts "
                                  "one package's engines; start one for each")
    for name in names:
        _in_environment(name, ["serve", *args])
    main(["serve", *args])


def _sky_jobs(argv: list[str]) -> None:
    """``linecaster sky-jobs status OUT``: the run's ledger and its jobs that are still active;
    ``linecaster sky-jobs stop OUT``: cancel every job of the run and wait until none is active (exit 1 if some
    still are)."""
    if len(argv) != 2 or argv[0] not in ("status", "stop"):
        sys.exit("usage: linecaster sky-jobs {status,stop} OUT")
    from linecaster.execution import sky

    action, out = argv[0], argv[1].rstrip("/")
    try:
        if action == "stop":
            sys.exit(1 if sky.stop(out) else 0)
        print(json.dumps(sky.status(out), indent=1))
    except sky.SkyError as e:
        sys.exit(f"{e}: nothing is known of the run's jobs")


def _sampling(argv: list[str]) -> None:
    """``linecaster sample draw`` and ``linecaster sample estimate`` (``linecaster.data.sampling``,
    ``linecaster.evaluation.estimates``)."""
    ap = argparse.ArgumentParser(prog="linecaster sample", description="sampling designs: draw a sample by a design "
                                 "(draw), and estimate rates from its record (estimate) (docs/reference/sampling.md)")
    sub = ap.add_subparsers(dest="action", required=True)
    d = sub.add_parser("draw", help="draw a sample by a sampling design from a population table: OUT/draw.parquet, "
                                    "OUT/draw.yaml (the manifest), OUT/design.yaml")
    d.add_argument("design", help="the design (linecaster.sampling-design/1 YAML)")
    d.add_argument("population", help="the population table: one row per page (Parquet or CSV)")
    d.add_argument("out", help="the folder the draw record is written to")
    d.add_argument("--total", type=int, help="the total T the sizes follow from (default: the design's)")
    d.add_argument("--seed", type=int, help="the seed of the order (default: the design's seed, else "
                                            f"{DEFAULT_SEED_HELP})")
    e = sub.add_parser("estimate", help="rates from a draw record and the values measured on its pages, each with "
                                        "its interval and the population it speaks for")
    e.add_argument("record", help="the draw record's folder (or its draw.parquet)")
    e.add_argument("values", help="a table of the pages' values (Parquet or CSV), with the record's page column")
    e.add_argument("--numerator", required=True, help="the column summed over pages for the rate's numerator")
    e.add_argument("--denominator", help="the column summed for its denominator (default: 1 per page, a mean)")
    e.add_argument("--by", help="a column to estimate apart for each of its values (the system measured)")
    e.add_argument("--target", action="append", default=[],
                   help="population, stratum:<name> or set:<name>; repeatable (default: the population, every "
                        "stratum and every set)")
    e.add_argument("--weights", choices=["design", "none", "strata"], help="with --target: design (each page by its "
                   "weighting cell, the default), none (pooled as drawn) or strata (each stratum by itself, summed: "
                   "censuses counted once, a sampled stratum by its cells)")
    e.add_argument("--via", help="with --target: the set the estimate comes from")
    e.add_argument("--resample", choices=["clusters", "pages"], default="clusters",
                   help="what the bootstrap draws within each weighting cell: its clusters (default) or its pages")
    e.add_argument("--seed", type=int, default=DEFAULT_SEED,
                   help=f"the bootstrap's seed (default: {DEFAULT_SEED_HELP})")
    e.add_argument("--resamples", type=int, default=2000)
    e.add_argument("--level", type=float, default=0.95)
    e.add_argument("--json", action="store_true", help="one JSON object per estimate")
    r = sub.add_parser("report", help="scored runs on a drawn sample: each page's measures, design-weighted rates "
                                      "per system with intervals, variants and paired differences; OUT/measures.parquet, "
                                      "rates, pairs (Parquet and CSV), report.md, report.yaml (every input by hash)")
    r.add_argument("record", help="the draw record's folder (or its draw.parquet), or a page list read as a simple "
                                  "random sample: a text file of page ids, or a table with page_id (and cluster, "
                                  "item_id and any columns for variants)")
    r.add_argument("--frame", type=int, help="with a page list: the pages it was drawn from (default: not known, "
                                             "which changes no rate)")
    r.add_argument("--census", action="store_true", help="with a page list: it is every page of its frame, so "
                                                         "nothing is resampled (no sampling error)")
    r.add_argument("--cluster-column", metavar="COLUMN", help="the clusters resampled (and of --weighting clusters "
                   "and post): this column of the record or of --pages, instead of the record's cluster")
    r.add_argument("scores", nargs="*", help="scored folders (linecaster score's OUT), each SYSTEM=FOLDER or FOLDER "
                                             "(the system named after the folder)")
    r.add_argument("--out", required=True, help="the folder the report is written to")
    r.add_argument("--measures", help="a page measures table (linecaster.page-measures/3; /1 and /2 are read) to read "
                                      "instead of scored folders (an earlier report's measures.parquet)")
    r.add_argument("--measure", action="append", default=[], help="a measure reported (repeatable; default: every "
                                                                   "measure of the scorings)")
    r.add_argument("--lane", action="append", default=[], help="the lanes the scored text --text is computed in "
                                                               "from the scorings' texts exports (repeatable; "
                                                               "default alnum)")
    r.add_argument("--target", action="append", default=[], help="population, stratum:<name> or set:<name> "
                                                                 "(repeatable; default: the population and every set)")
    r.add_argument("--weighting", action="append", default=[], metavar="NAME=SPEC",
                   help="NAME=none, NAME=design, NAME=strata (each stratum by itself, summed), NAME=clusters (the "
                        "mean over clusters, title-balanced), NAME=cells:RECORD or NAME=cells-sampled:RECORD (another "
                        "draw's weighting cells); repeatable (default: 'as drawn=none' and 'design=design')")
    r.add_argument("--variant", action="append", default=[], metavar="NAME: COND[; COND]",
                   help="a domain: the pages where every condition holds (column, !column, column==v, column!=v, "
                        "column>=n, ...) on the record's, --pages' or --flags' columns; repeatable")
    r.add_argument("--split", action="append", default=[], metavar="COLUMN",
                   help="one variant per value of a column of the record or --pages (repeatable)")
    r.add_argument("--pages", action="append", default=[], metavar="FILE",
                   help="more columns per page for variants (Parquet or CSV with the record's page column); a "
                        "findings table (page id, check) gives a column per check and 'flagged'")
    r.add_argument("--flags", action="append", default=[], metavar="FILE",
                   help="columns per system and page (a column 'system' beside the page column): checks of the "
                        "systems' outputs, for variants")
    r.add_argument("--exclude", action="append", default=[], metavar="FILE",
                   help="pages without a value in every rate (a file of page ids, one per line, or a table with the "
                        "page column); repeatable")
    r.add_argument("--pairs", action="append", default=[], metavar="MEASURE",
                   help="paired differences for this measure (repeatable)")
    r.add_argument("--pairs-target", action="append", default=[], help="the targets of the pairs (default: all)")
    r.add_argument("--pairs-weighting", action="append", default=[], help="the weightings of the pairs (default: "
                                                                          "all)")
    r.add_argument("--pairs-variant", action="append", default=[], help="the variants of the pairs (default: all)")
    r.add_argument("--pairs-system", action="append", default=[], help="the systems compared pairwise (default: "
                                                                       "all)")
    r.add_argument("--reference", help="a system every other is also compared with, as its own family")
    r.add_argument("--noise", type=float, help="the ground truth's own error rate: a difference whose interval leaves "
                                               "out [-noise, noise] is beyond it")
    r.add_argument("--ground-truth", help="the ground truth's revision, recorded as given")
    r.add_argument("--run", action="append", default=[], metavar="SYSTEM=FILE",
                   help="a run's manifest (its run record or listing), recorded by hash")
    r.add_argument("--resample", choices=["clusters", "pages"], default="clusters")
    r.add_argument("--p-value", choices=["bootstrap", "normal"], default="bootstrap",
                   help="the pairs' p-values: resamples counted, or the difference over its bootstrap standard error")
    r.add_argument("--fpc", action="store_true", help="with a page list and --frame, pages resampled: apply the "
                                                      "finite-population correction (sampling fraction n / frame)")
    r.add_argument("--text", default="furniture-neutral", metavar="ID",
                   help="a scored text computed from each scoring's texts export where the scoring did not score it, "
                        "in each --lane (a catalog entry; default furniture-neutral)")
    r.add_argument("--seed", type=int, default=DEFAULT_SEED,
                   help=f"the seed of the resamples (default: {DEFAULT_SEED_HELP})")
    r.add_argument("--resamples", type=int, default=2000)
    r.add_argument("--level", type=float, default=0.95)
    r.add_argument("--min-pages", type=int, default=30, help="fewer pages with the measure: too few (default 30)")
    r.add_argument("--min-clusters", type=int, default=5, help="fewer clusters: too few (default 5)")
    r.add_argument("--workers", type=int, default=1, help="scored folders read at once")
    a = ap.parse_args(argv)
    try:
        if a.action == "draw":
            from linecaster.data.sampling import draw_files

            m = draw_files(a.design, a.population, a.out, a.total, a.seed).manifest()
            print(f"{m['record']['pages']:,} pages in {len(m['sets'])} sets from {m['population']['pages']:,} "
                  f"(design {m['design']['sha256']}, population {m['population']['sha256']})")
            for s in m["sets"]:
                print(f"  {s['name']}: {s['drawn']:,} of {s['size']:,} from a frame of {s['frame']:,}"
                      + (f", limit {s['limit']}" if s["limit"] is not None else "")
                      + (f", short by {s['short']:,}" if s["short"] else "") + (", a census" if s["census"] else ""))
            print(f"written to {a.out}")
            return
        if a.action == "report":
            return _report(a)
        _estimate(a)
    except (ValueError, FileNotFoundError) as err:          # SamplingError among them
        sys.exit(f"linecaster sample {a.action}: {err}")


def _estimate(a) -> None:
    from pathlib import Path

    import pyarrow.csv as pc
    import pyarrow.parquet as pq

    from linecaster.data.sampling import read_draw
    from linecaster.evaluation.estimates import estimate, standard_targets

    rows, manifest = read_draw(a.record)
    page = next(k for k in rows[0]) if rows else "page_id"
    path = Path(a.values)
    table = pc.read_csv(path) if path.suffix == ".csv" else pq.read_table(path)
    cols = [page, a.numerator, *([a.denominator] if a.denominator else []), *([a.by] if a.by else [])]
    missing = [x for x in cols if x not in table.column_names]
    if missing:
        raise ValueError(f"{a.values} has no column {', '.join(missing)}")
    groups: dict = {}
    for r in table.select(cols).to_pylist():
        if r[a.numerator] is None or (a.denominator and r[a.denominator] is None):
            continue
        groups.setdefault(r[a.by] if a.by else None, {})[r[page]] = (
            float(r[a.numerator]), float(r[a.denominator]) if a.denominator else 1.0)
    targets = ([(t, a.weights or "design") for t in a.target] if a.target else standard_targets(manifest))
    for key in sorted(groups, key=lambda k: (k is None, str(k))):
        for t, w in targets:
            est = estimate(rows, manifest, groups[key], t, w, a.via if a.target else None, a.seed, a.resamples,
                           a.level, page, a.resample)
            if a.json:
                print(json.dumps({**({a.by: key} if a.by else {}), **est.to_dict()}, ensure_ascii=False))
                continue
            fmt = (lambda v: "–" if v is None else f"{v:.4f}")
            print(f"{'' if key is None else str(key) + '  '}{t} ({w} weights, from {est.via}): {fmt(est.value)} "
                  f"[{fmt(est.lo)}, {fmt(est.hi)}], {est.pages:,} pages, {est.clusters:,} clusters"
                  + (f", {est.missing:,} without a value" if est.missing else "") + f"\n    {est.speaks_for}")


def _table_rows(path: str) -> list[dict]:
    """The rows of a Parquet or CSV table."""
    import pyarrow.csv as pc
    import pyarrow.parquet as pq

    return (pc.read_csv(path) if path.endswith(".csv") else pq.read_table(path)).to_pylist()


def _report(a) -> None:
    """``linecaster sample report`` (``linecaster.evaluation.report``)."""
    from concurrent.futures import ProcessPoolExecutor
    from pathlib import Path

    from linecaster import __version__
    from linecaster.catalog.registry import sha256_file
    from linecaster.data.sampling import read_draw
    from linecaster.evaluation import report as R

    rec_path = Path(a.record)
    listed = None
    if rec_path.is_file() and rec_path.name != "draw.parquet":   # a page list, read as a simple random sample
        listed = (_table_rows(a.record) if a.record.endswith((".parquet", ".csv"))
                  else [{"page_id": x} for x in rec_path.read_text(encoding="utf-8").split()])
        rows, manifest = [], {}
    else:
        if a.frame or a.census:
            raise ValueError("--frame and --census are for a page list; a draw record names its frames")
        rows, manifest = read_draw(a.record)
    page = "page_id"
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    lanes = a.lane or ["alnum"]
    if a.measures:
        if a.scores:
            raise ValueError("give scored folders or --measures, not both")
        measures_file = Path(a.measures)
    elif a.scores:
        named = [(s.split("=", 1) if "=" in s else (Path(s).name, s)) for s in a.scores]
        args = [(folder, name, tuple(lanes), a.text) for name, folder in named]
        if a.workers > 1:
            import multiprocessing as mp

            with ProcessPoolExecutor(a.workers, mp_context=mp.get_context("spawn")) as ex:
                parts = list(ex.map(_page_measures, args))
        else:
            parts = [_page_measures(x) for x in args]
        measures_file = R.write_measures(parts, out / "measures.parquet")
    else:
        raise ValueError("give scored folders or --measures")
    measure_rows, meta = R.read_measures(measures_file)
    known = [m["name"] for m in meta["measures"]]
    unknown = [m for m in a.measure + a.pairs if m.removesuffix(R.PAGE_MEAN) not in known]
    if unknown:
        raise ValueError(f"no measure {', '.join(unknown)}; the table has {', '.join(known)}")
    pages: dict[str, dict] = {}
    for f in a.pages:
        t = _table_rows(f)
        if t and "check" in t[0] and page in t[0]:              # a findings table: a column per check, 'flagged'
            for r in t:
                p = pages.setdefault(r[page], {})
                p[f"check:{r['check']}"] = True
                p["flagged"] = True
                if r.get("action"):
                    p[f"flagged:{r['action']}"] = True
            names = {k for p in pages.values() for k in p}
            for r in rows or listed or []:
                p = pages.setdefault(r[page], {})
                for k in names:
                    p.setdefault(k, False)
            continue
        for r in t:
            pages.setdefault(r[page], {}).update({k: v for k, v in r.items() if k != page})
    flags: dict[tuple[str, str], dict] = {}
    for f in a.flags:
        for r in _table_rows(f):
            flags.setdefault((r["system"], r[page]), {}).update({k: v for k, v in r.items()
                                                                 if k not in ("system", page)})
    exclude: set[str] = set()
    for f in a.exclude:
        if f.endswith((".parquet", ".csv")):
            exclude |= {r[page] for r in _table_rows(f)}
        else:
            exclude |= set(Path(f).read_text(encoding="utf-8").split())
    weightings = [R.Weighting.parse(w) for w in a.weighting] or None
    records: dict = {w.record: read_draw(w.record) for w in (weightings or []) if w.kind == "cells"}
    records.update({w.record: {str(r["cell"]): int(r["pages"]) for r in _table_rows(w.record)}
                    for w in (weightings or []) if w.kind == "post"})
    if listed is not None:                                      # its clusters: a listed column, else the item
        items = {r[page]: r["item_id"] for r in measure_rows if r.get("item_id")}
        listed = [{**x, "item_id": x.get("item_id") or items.get(x[page])} for x in listed]
        rows, manifest = R.page_list_record(listed, a.frame, rec_path.name, sha256_file(rec_path), census=a.census)
    if a.cluster_column:                                        # the clusters resampled: another column's values
        col = a.cluster_column
        got = [{**pages.get(r[page], {}), **r}.get(col) for r in rows]
        if any(v is None for v in got):
            raise ValueError(f"--cluster-column {col}: {sum(v is None for v in got):,} pages have no value")
        rows = [{**r, "cluster": str(v)} for r, v in zip(rows, got)]
    record = (rows, manifest)
    variants = [R.Variant.parse(v) for v in a.variant]
    columns = [{**r, **pages.get(r[page], {})} for r in rows]
    for col in a.split:
        variants += R.split(columns, col)
    plan = R.Plan(measures=a.measure or known, targets=a.target, variants=variants, pair_measures=a.pairs,
                  pair_targets=a.pairs_target, pair_weightings=a.pairs_weighting, pair_variants=a.pairs_variant,
                  pair_systems=a.pairs_system or None, reference=a.reference, noise=a.noise, seed=a.seed,
                  resamples=a.resamples, level=a.level, min_pages=a.min_pages, min_clusters=a.min_clusters,
                  resample=a.resample, p_value=a.p_value)
    if a.fpc:
        if listed is None or not a.frame or a.resample != "pages":
            raise ValueError("--fpc needs a page list, its --frame and --resample pages")
        plan.fpc = len(rows) / a.frame
    if weightings:
        plan.weightings = weightings
    result = R.report(measure_rows, record, plan, records, pages, flags, exclude, page)
    files = lambda d: {f.name: sha256_file(f) for f in sorted(Path(d).iterdir()) if f.is_file()}   # noqa: E731
    rec_files = files(rec_path if rec_path.is_dir() else rec_path.parent) if listed is None else {
        rec_path.name: sha256_file(rec_path)}
    man = {"schema": R.REPORT_SCHEMA, "linecaster": __version__,
           "draw": {"record": str(a.record), "files": rec_files, "design": manifest["design"]["sha256"],
                    "population": manifest["population"]["sha256"], "seed": manifest["seed"],
                    "total": manifest.get("total"), "page_list": listed is not None,
                    "frame": manifest["sets"][0]["frame"] if listed is not None else None},
           "cluster_column": a.cluster_column,
           "ground_truth": a.ground_truth,
           "measures": {"file": str(measures_file), "sha256": sha256_file(measures_file),
                        "written_by": meta["linecaster"], "computed": meta.get("computed", meta.get("furniture")),
                        "inputs": meta["inputs"]},
           "runs": {k: {"file": v, "sha256": sha256_file(v)} for k, v in (x.split("=", 1) for x in a.run)},
           "weightings": [{"name": w.name, "kind": w.kind, "record": w.record, "sizes": w.sizes,
                           "files": (files(w.record) if Path(w.record).is_dir() else
                                     {Path(w.record).name: sha256_file(w.record)}) if w.record else None,
                           "means": w.describe()} for w in plan.weightings],
           "variants": [{"name": v.name, "domain": v.describe()} for v in variants],
           "pages": [{"file": f, "sha256": sha256_file(f)} for f in a.pages],
           "flags": [{"file": f, "sha256": sha256_file(f)} for f in a.flags],
           "exclude": [{"file": f, "sha256": sha256_file(f)} for f in a.exclude], "excluded_pages": len(exclude),
           "plan": {"measures": plan.measures, "targets": plan.targets or "the population and every set",
                    "pairs": plan.pair_measures, "pairs_targets": plan.pair_targets,
                    "pairs_weightings": plan.pair_weightings, "pairs_variants": plan.pair_variants,
                    "pairs_systems": plan.pair_systems, "reference": plan.reference, "noise": plan.noise,
                    "seed": plan.seed, "resamples": plan.resamples, "level": plan.level, "resample": plan.resample,
                    "min_pages": plan.min_pages, "min_clusters": plan.min_clusters, "p_value": plan.p_value,
                    "fpc": plan.fpc},
           "counts": {"rates": len(result["rates"]), "pairs": len(result["pairs"]),
                      "systems": sorted({r["system"] for r in measure_rows})}}
    R.write(result, man, plan, out)
    print(f"{len(result['rates']):,} rates, {len(result['pairs']):,} pairs of "
          f"{len(man['counts']['systems'])} systems: {out}/report.md")


def _page_measures(arg: tuple) -> dict:
    from linecaster.evaluation.report import page_measures

    folder, name, lanes, text = arg
    return page_measures(folder, name, lanes, text)


def main(argv: list[str] | None = None) -> None:
    argv = sys.argv[1:] if argv is None else list(argv)
    head = argv[0] if argv else None
    try:
        if head == "score" and any(x == o or x.startswith(o + "=") for x in argv for o in SCORE_AS_PIPELINE):
            _in_environment("pipeline", argv)                 # as given: the environment's command turns them
            return _verb("score", _score_pipeline(argv[1:]))    # into the pipeline's arguments itself
        if head in VERBS and head != "score":
            return _verb(head, argv[1:])
        if head == "ray":                                      # Ray's own commands, with the pipelines' packages
            _in_environment("pipeline", argv)
            from linecaster.execution import run

            return run.ray_cli(argv[1:])
        if head == "python":                                   # a Ray worker started in an environment's script
            from linecaster.execution import run

            run.worker_python(argv[1:])
        if head == "server":
            return _server(argv[1:])
        if head == "sky-jobs":
            return _sky_jobs(argv[1:])
        if head == "judgments":
            from linecaster.judgments.cli import main as judgments

            return judgments(argv[1:])
    except LinecasterError as e:
        print(e, file=sys.stderr)
        sys.exit(exit_code(e))
    if head == "sample" and argv[1:2] in (["draw"], ["estimate"], ["report"]):
        try:
            return _sampling(argv[1:])
        except LinecasterError as e:
            print(e, file=sys.stderr)
            sys.exit(exit_code(e))
    if head in ("presets", "sample"):                          # their action is said, then dropped
        action = {"presets": "list", "sample": "write"}[head]
        if argv[1:2] != [action]:
            sys.exit(f"usage: linecaster {head} {action} ..." if head == "presets"
                     else "usage: linecaster sample write|draw|estimate|report ...")
        argv = [head, *argv[2:]]
    ap = argparse.ArgumentParser(prog="linecaster", formatter_class=argparse.RawDescriptionHelpFormatter,
                                 description=OVERVIEW)
    sub = ap.add_subparsers(dest="command", required=True, title="other commands")
    s = sub.add_parser("serve", help="host engines over HTTP (for components with a Served backend)")
    s.add_argument("--config", help="JSON file: {\"models\": [{\"name\", \"preset\", \"overrides\"} or "
                                    "{\"name\", \"spec\", \"kwargs\"}, optional \"max_queue\"]}")
    s.add_argument("--preset", action="append", default=[], metavar="NAME=ID[@EDITION]",
                   help="host a catalog preset under NAME")
    s.add_argument("--model", action="append", default=[], metavar="NAME=module:Class")
    s.add_argument("--kwargs", action="append", default=[], metavar="NAME=JSON")
    s.add_argument("--host", default="127.0.0.1", help="bind address (default loopback only)")
    s.add_argument("--port", type=int, default=8100)
    s.add_argument("--socket-fd", type=int, default=None, metavar="FD",
                   help="listen on the bound socket inherited as this file descriptor instead of --host and --port "
                        "(a task that starts the server binds it)")
    s.add_argument("--max-queue", type=int, default=64, help="requests a model accepts before answering 429")
    s.add_argument("--decode-workers", type=int, default=4)
    s.add_argument("--decoded-gb", type=float, default=4.0, metavar="GB",
                   help="decoded page images the server keeps, so the steps of one page (layout, lines, recognition) "
                        "decode it once (default 4 GB)")
    s.add_argument("--traces", default=None, metavar="FILE",
                   help="write the spans of traced requests to FILE (OTLP JSON lines, .jsonl.gz; default "
                        "LINECASTER_TRACES, which a pipeline task sets for the server it starts)")
    m = sub.add_parser("presets", help="the catalog's presets")
    m.add_argument("--step", default=None)
    c = sub.add_parser("catalog", help="pin models, verify and index the catalog (docs/reference/catalog.md)")
    c.add_argument("action", choices=["verify", "show", "index", "pin", "schemas", "environments"])
    c.add_argument("ref", nargs="?", help="show: a preset or recipe id; pin: a model id")
    c.add_argument("--hf", help="pin: Hugging Face repo")
    c.add_argument("--github", help="pin: GitHub owner/name")
    c.add_argument("--revision", help="pin: commit, tag or branch (Hugging Face) / full commit (GitHub)")
    c.add_argument("--tag", help="pin (GitHub): the tag or branch the commit was taken from")
    c.add_argument("--file", action="append", default=[], help="pin (GitHub): a file to hash; repeatable")
    c.add_argument("--out", help="schemas: output folder (default: the package's schemas/)")
    d = sub.add_parser("docs", help="write the generated docs (not in git; before building the site): the catalog's "
                                    "and the components' pages, the site's index and changelog, and llms.txt")
    d.add_argument("--out", default="docs", help="the docs folder (default docs)")
    d.add_argument("--readme", default="README.md", help="the README the site's index is made from (default "
                                                         "README.md)")
    sub.add_parser("sample", add_help=False,
                   help="the sample of an input without a run (--sample N, --sample-per-item K, --sample-items M, "
                        "--sample-seed S, and the pipelines' input options): OUT/sample.parquet, as a run writes it")
    t = sub.add_parser("traces", help="what a run's traces say: per component the time per page (p50/p90/p99), the split "
                                      "of served requests, gaps, the slowest pages, per task the warm-up")
    t.add_argument("out", help="the run folder (its traces/)")
    t.add_argument("--by", choices=["component", "preset", "task"], default="component",
                   help="group the time per page by component, preset or task")
    t.add_argument("--slowest", type=int, default=10, metavar="N", help="the N slowest traced pages")
    t.add_argument("--json", action="store_true", help="the report as JSON")
    sc = sub.add_parser("score", help="score a run's page records against a ground truth's, by a benchmark: score "
                                      "records and an evidence record (docs/reference/evaluation.md)")
    sc.add_argument("run", help="the run folder (OUT) or its pages/")
    sc.add_argument("truth", help="the ground truth's page records")
    sc.add_argument("--benchmark", required=True, help="the benchmark definition (linecaster.benchmark/5 YAML; /1 to /4 are read)")
    sc.add_argument("--transcription", default="ocr_new", help="the run's transcription scored")
    sc.add_argument("--preset", help="the preset measured (its id), when the run follows no recipe")
    sc.add_argument("--context", help="for a preset measured inside a pipeline: the rest of it")
    sc.add_argument("--out", help="where scores.parquet and evidence.yaml go; default RUN/scores")
    _ground_truth_parsers(sub)
    ev = sub.add_parser("evidence", help="evidence records: check (validate) or compare (side by side, only those "
                                         "scored the same way)")
    ev.add_argument("action", choices=["check", "compare"])
    ev.add_argument("files", nargs="+", help="evidence record files (YAML)")
    i = sub.add_parser("images", help="image codecs: how a GPU decode compares with Pillow's (compare)")
    isub = i.add_subparsers(dest="action", required=True)
    ic = isub.add_parser("compare", help="decode each image on the GPU and with Pillow, the same colour handling after "
                                         "both, and say how the pixels differ (one JSON line each, a sum at the end)")
    ic.add_argument("files", nargs="*", help="image files, any fsspec path")
    ic.add_argument("--paths-file", help="a file listing image files, one per line")
    ic.add_argument("--device", type=int, default=0, help="the CUDA device")
    b = sub.add_parser("broker", help="what a broker's folder holds (status); remove its expired files or, after "
                                      "a hard kill, all leases (clean); reset it (purge) (docs/reference/broker.md)")
    bsub = b.add_subparsers(dest="action", required=True)
    bs = bsub.add_parser("status", help="the workers, slots, and per kind the resources held, free, blocked, broken")
    bs.add_argument("path", help="the broker's folder, any fsspec path (e.g. OUT/logs/broker, s3://bucket/broker)")
    bs.add_argument("--json", action="store_true", help="one JSON object with the same content")
    bc = bsub.add_parser("clean", help="remove expired heartbeats, leases and marks (safe while a run goes on); "
                                       "--leases after a hard kill")
    bc.add_argument("path", help="the broker's folder, any fsspec path")
    bc.add_argument("--leases", action="store_true",
                    help="also remove every heartbeat, slot lease and resource lease, live or not (after a hard "
                         "kill; only when no run uses the broker); marks are kept")
    bc.add_argument("--marks", action="store_true", help="also remove every mark, live or not (blocked proxies are "
                                                         "tried again at once)")
    bc.add_argument("--dry-run", action="store_true", help="list what would be removed; remove nothing")
    bc.add_argument("--yes", action="store_true", help="remove live files without asking")
    bc.add_argument("-v", "--verbose", action="store_true", help="list each removed file")
    bp = bsub.add_parser("purge", help="reset the broker: remove every file of its layout, broker.json among them, "
                                       "live or not (asks first)")
    bp.add_argument("path", help="the broker's folder, any fsspec path")
    bp.add_argument("--dry-run", action="store_true", help="list what would be removed; remove nothing")
    bp.add_argument("--yes", action="store_true", help="remove without asking")
    bp.add_argument("-v", "--verbose", action="store_true", help="list each removed file")
    a, rest = ap.parse_known_args(argv)
    if rest and a.command != "sample":
        ap.error(f"unrecognized arguments: {' '.join(rest)}")
    try:
        if a.command == "sample":
            from linecaster.execution import run

            run.sample(rest)
        elif a.command == "serve":
            _serve(a)
        elif a.command == "presets":
            _models(a)
        elif a.command == "catalog":
            _catalog(a)
        elif a.command == "docs":
            _docs(a)
        elif a.command == "traces":
            _traces(a)
        elif a.command == "broker":
            _broker(a)
        elif a.command == "images":
            _images(a)
        elif a.command == "score":
            _score(a)
        elif a.command == "evidence":
            _evidence(a)
        elif a.command in ("ground-truth", "benchmark", "scorers", "toolchains", "transcriptions"):
            a.handler(a)
    except LinecasterError as e:            # the exit code (2: a pipeline that cannot run)
        print(e, file=sys.stderr)
        sys.exit(exit_code(e))



def _transcriptions_compare(a) -> None:
    from pathlib import Path

    from linecaster.evaluation.comparison import compare, write
    from linecaster.errors import PipelineConfigError

    def pages(path: str, conventions: str | None, item: str | None):
        if path.lower().endswith((".htm", ".html")):
            from linecaster.formats.edition import read_edition

            if conventions is None:
                raise PipelineConfigError(f"{path}: an HTML edition needs its conventions (--a-conventions, "
                                          "--b-conventions), which say where its pages break")
            return read_edition(Path(path).read_bytes(), conventions, item_id=Path(path).stem,
                                uri=Path(path).name).pages
        from linecaster.evaluation.truth import read_pages

        found = [p for p in read_pages(path) if item is None or p.item_id == item]
        return sorted(found, key=lambda p: (p.item_id or "", p.sequence if p.sequence is not None else 0, p.page_id))

    r = compare(pages(a.a, a.a_conventions, a.a_item), pages(a.b, a.b_conventions, a.b_item), a.policy,
                strategy=a.strategy, a_transcription=a.a_transcription, b_transcription=a.b_transcription)
    write(r, a.out)
    s = r.summary
    print(f"{s['verdict']}: aligned {s['aligned']}, page breaks {s['breaks_tested']} tested, {s['breaks_land']} "
          f"landing; {s['a_words']:,} words, {s['small']:,} small differences ({s['substantive']:,} substantive, "
          f"{s['substantive_per_1k']} per 1,000 words), {s['large']:,} large differences; {a.out}")


def _export(a) -> None:
    from pathlib import Path

    from linecaster.evaluation.omnidocbench import export
    from linecaster.evaluation.run import read_truth, truth_ids

    ids = set(Path(a.ids).read_text().split()) if a.ids else truth_ids(a.truth)
    counts = export(a.out, read_truth(a.truth, ids), read_truth(a.pages, ids), a.transcription, a.ground_truth_transcription,
                    a.tables, a.strategy)
    print(f"pages {counts['pages']:,}, missing {counts['missing']:,}, failed {counts['failed']:,}; {a.out}/README.md "
          f"says how OmniDocBench scores it")


if __name__ == "__main__":
    main()
