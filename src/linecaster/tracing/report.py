"""``linecaster traces OUT``: what a run's traces say (``OUT/traces/**/*.jsonl.gz``, OTLP JSON lines).

* **components**: per component (``--by component``; or per preset, or per task) the duration of its ``linecaster.component``
  spans (p50, p90, p99 over the traced pages), for served components the split of a request: the whole request as the
  pipeline saw it, and the server's queue, decode and model spans;
* **gaps**: the time each component had no page in it between its first and its last (it waited for its input), when
  every page was traced (``--trace-share 1``); from a sample they would only show the pages not traced;
* **slowest pages**: the ``N`` traced pages that took longest, with their attributes and slowest component;
* **tasks**: per task its duration, the warm-up of each component, the server starts, the reader's files and the
  writers' flushes.
"""
from __future__ import annotations

import gzip
import io
import json
from collections import defaultdict

BY = ("component", "preset", "task")


def _value(v: dict):
    if "stringValue" in v:
        return v["stringValue"]
    if "intValue" in v:
        return int(v["intValue"])
    if "doubleValue" in v:
        return float(v["doubleValue"])
    if "boolValue" in v:
        return bool(v["boolValue"])
    if "arrayValue" in v:
        return [_value(x) for x in v["arrayValue"].get("values", [])]
    return None


def _attrs(items) -> dict:
    return {a["key"]: _value(a.get("value") or {}) for a in items or ()}


def read_spans(out: str) -> list[dict]:
    """Every span under ``OUT/traces`` (any fsspec folder): ``{"trace", "span", "parent", "name", "start", "end"
    (seconds since the epoch), "seconds", "attrs", "error", "resource"}``."""
    from datatrove.io import get_datafolder

    folder = get_datafolder(f"{out.rstrip('/')}/traces")
    if not folder.exists(""):
        return []
    spans = []
    for name in sorted(folder.glob("**/*.jsonl.gz")):
        with folder.open(name, "rb") as raw:
            data = raw.read()
        try:
            text = gzip.decompress(data).decode("utf-8")
        except (EOFError, gzip.BadGzipFile):           # a file still being written (a running task): what is there
            text = _partial(data)
        for line in text.splitlines():
            if not line.strip():
                continue
            try:
                request = json.loads(line)
            except json.JSONDecodeError:
                continue
            for rs in request.get("resourceSpans", []):
                res = _attrs((rs.get("resource") or {}).get("attributes"))
                res["file"] = name
                for ss in rs.get("scopeSpans", []):
                    for s in ss.get("spans", []):
                        start, end = int(s["startTimeUnixNano"]) / 1e9, int(s["endTimeUnixNano"]) / 1e9
                        spans.append({"trace": s["traceId"], "span": s["spanId"], "parent": s.get("parentSpanId"),
                                      "name": s["name"], "start": start, "end": end, "seconds": end - start,
                                      "attrs": _attrs(s.get("attributes")),
                                      "error": (s.get("status") or {}).get("code") == 2, "resource": res})
    return spans


def _partial(data: bytes) -> str:
    out = io.BytesIO()
    try:
        with gzip.GzipFile(fileobj=io.BytesIO(data)) as f:
            while chunk := f.read(65536):
                out.write(chunk)
    except (EOFError, gzip.BadGzipFile, OSError):
        pass
    return out.getvalue().decode("utf-8", errors="ignore").rsplit("\n", 1)[0]


def percentile(values: list[float], q: float) -> float | None:
    """The nearest-rank percentile ``q`` (0-100) of ``values``."""
    if not values:
        return None
    v = sorted(values)
    k = max(0, min(len(v) - 1, int(-(-q * len(v) // 100)) - 1))
    return v[k]


def _dist(values: list[float]) -> dict:
    return {"n": len(values), "p50": percentile(values, 50), "p90": percentile(values, 90),
            "p99": percentile(values, 99), "total": sum(values)}


def _task_key(res: dict) -> str:
    stage = res.get("linecaster.stage")
    task = res.get("linecaster.task")
    return (f"{stage}/" if stage else "") + (f"task {task}" if task is not None else res.get("file", "?"))


def _group(s: dict, by: str) -> str:
    a = s["attrs"]
    if by == "preset":
        p = a.get("linecaster.preset")      # traces from before 0.10 also carry linecaster.edition
        return f"{p}@{a['linecaster.edition']}" if p and a.get("linecaster.edition") else (p or "(no preset)")
    if by == "task":
        return _task_key(s["resource"])
    return a.get("linecaster.component.name") or a.get("linecaster.component") or "?"


def _idle(intervals: list[tuple[float, float]]) -> tuple[float, float]:
    """(seconds with no interval open between the first start and the last end, that whole span)."""
    if not intervals:
        return 0.0, 0.0
    intervals.sort()
    busy, (cs, ce) = 0.0, intervals[0]
    for s, e in intervals[1:]:
        if s > ce:
            busy += ce - cs
            cs, ce = s, e
        else:
            ce = max(ce, e)
    busy += ce - cs
    whole = max(e for _, e in intervals) - intervals[0][0]
    return max(0.0, whole - busy), whole


def summarize(spans: list[dict], by: str = "component", slowest: int = 10) -> dict:
    """The report as data (``--json``)."""
    children = defaultdict(list)
    for s in spans:
        if s["parent"]:
            children[(s["trace"], s["parent"])].append(s)
    tasks = [s for s in spans if s["name"] == "linecaster.task"]
    roots = [s for s in spans if s["name"] in ("linecaster.page", "linecaster.item") and not s["parent"]]
    components = [s for s in spans if s["name"] == "linecaster.component"]
    fully = bool(tasks) and all(t["attrs"].get("linecaster.sample") == 1 for t in tasks)

    groups: dict[str, dict] = {}
    for s in components:
        g = groups.setdefault(_group(s, by), {"seconds": [], "request": [], "prepare": [], "queue": [],
                                             "decode": [], "model": [], "errors": 0, "intervals": defaultdict(list)})
        g["seconds"].append(s["seconds"])
        g["errors"] += s["error"]
        g["intervals"][_task_key(s["resource"])].append((s["start"], s["end"]))
        for c in children[(s["trace"], s["span"])]:
            if c["name"] == "linecaster.request.prepare":
                g["prepare"].append(c["seconds"])
            elif c["name"] == "linecaster.request":
                g["request"].append(c["seconds"])
                for sc in children[(c["trace"], c["span"])]:
                    kind = sc["name"].rsplit(".", 1)[-1]
                    if sc["name"].startswith("linecaster.serving.") and kind in ("queue", "decode", "model"):
                        g[kind].append(sc["seconds"])
    component_rows = {}
    for name, g in groups.items():
        row = {"seconds": _dist(g["seconds"]), "errors": g["errors"]}
        if g["request"]:
            row["served"] = {k: _dist(g[k]) for k in ("prepare", "request", "queue", "decode", "model") if g[k]}
        if fully:
            idle = whole = 0.0
            for intervals in g["intervals"].values():
                i, w = _idle(intervals)
                idle, whole = idle + i, whole + w
            row["gaps"] = {"idle_seconds": idle, "active_window_seconds": whole,
                           "idle_share": idle / whole if whole else 0.0}
        component_rows[name] = row

    def page_row(r: dict) -> dict:
        kids = [c for c in children[(r["trace"], r["span"])] if c["name"] == "linecaster.component"]
        worst = max(kids, key=lambda c: c["seconds"], default=None)
        lines = max((c["attrs"].get("linecaster.lines", 0) for c in kids), default=None)
        return {"id": r["attrs"].get("linecaster.page.id") or r["attrs"].get("linecaster.item.id"),
                "item": r["attrs"].get("linecaster.item.id") if r["attrs"].get("linecaster.page.id") else None,
                "trace_id": r["trace"], "seconds": r["seconds"], "failed": r["error"],
                "unfinished": bool(r["attrs"].get("linecaster.unfinished")), "lines": lines,
                "slowest_component": ({"component": worst["attrs"].get("linecaster.component.name")
                                   or worst["attrs"].get("linecaster.component"), "seconds": worst["seconds"]}
                                  if worst else None), "task": _task_key(r["resource"])}

    task_rows = {}
    for t in sorted(tasks, key=lambda t: _task_key(t["resource"])):
        kids = children[(t["trace"], t["span"])]
        files = [c for c in kids if c["name"] == "linecaster.reader.file"]
        flushes = [c for c in kids if c["name"] == "linecaster.writer.flush"]
        task_rows[_task_key(t["resource"])] = {
            "seconds": t["seconds"], "failed": t["error"], "gpu": t["resource"].get("linecaster.gpu"),
            "sample": t["attrs"].get("linecaster.sample"),
            "warm_up": [{"span": c["name"], "component": c["attrs"].get("linecaster.component.name")
                         or c["attrs"].get("linecaster.component"), "seconds": c["seconds"]}
                        for c in sorted(kids, key=lambda c: c["start"])
                        if c["name"] in ("linecaster.warm_up", "linecaster.server.start")],
            "reader_files": {"n": len(files), "pages": sum(c["attrs"].get("linecaster.pages", 0) for c in files),
                             "seconds_own": sum(c["attrs"].get("linecaster.seconds.own", 0.0) for c in files)},
            "writer_flush_seconds": sum(c["seconds"] for c in flushes)}
    return {"spans": len(spans), "tasks": len(tasks),
            "units": {"traced": len(roots), "failed": sum(r["error"] for r in roots)},
            "by": by, "components": component_rows, "gaps_available": fully,
            "slowest": [page_row(r) for r in sorted(roots, key=lambda r: -r["seconds"])[:slowest]],
            "per_task": task_rows}


#: a component whose p99 per page is under this many seconds is named in one line, not given a row
NEGLIGIBLE = 0.05


def _f(v) -> str:
    """Seconds for a column: two decimals under ten, one under a hundred, none above."""
    if v is None:
        return "-"
    return f"{v:.2f} s" if v < 10 else f"{v:.1f} s" if v < 100 else f"{v:.0f} s"


def _plain(name: str) -> str:
    """A component's name without the symbol the console puts before it: symbols are as wide as two letters in a
    terminal and break a table's columns."""
    import re

    return re.sub(r"^[^\w(]+", "", name or "?").strip() or "?"


def _table(title: str, header: tuple, rows: list[tuple], right: tuple[int, ...] = (), wide: tuple[int, ...] = ()):
    """A rich table: ``header`` over ``rows`` (cells are text or rich ``Text``), the columns in ``right``
    right-aligned, those in ``wide`` never wrapped (ids)."""
    from rich import box
    from rich.table import Table
    from rich.text import Text

    table = Table(title=title, title_justify="left", title_style="bold cyan", box=box.SIMPLE_HEAD, pad_edge=False,
                  show_edge=False, header_style="bold", border_style="bright_black")
    for i, name in enumerate(header):
        table.add_column(str(name), justify="right" if i in right else "left", no_wrap=i in wide or i in right,
                         overflow="fold")
    for row in rows:
        table.add_row(*(x if isinstance(x, Text) else str(x) for x in row))
    return table


def _heat(value: float | None, most: float | None):
    """A time as text, coloured by its share of the longest in its table: red from a half, yellow from a tenth,
    green below. The eye then finds where the time went without reading the numbers."""
    from rich.text import Text

    if value is None:
        return Text("-", style="bright_black")
    share = value / most if most else 0.0
    return Text(_f(value), style="bold red" if share >= 0.5 else "yellow" if share >= 0.1 else "green")


def _share(value: float):
    """A share of waiting time as text: red from a half, yellow from a fifth, green below."""
    from rich.text import Text

    return Text(f"{100 * value:.0f} %", style="bold red" if value >= 0.5 else "yellow" if value >= 0.2 else "green")


def tables(report: dict) -> list:
    """The report as things rich prints, in order: a line of totals, then a table each for the time per page by
    component (the components that take next to none in one line under it), for how long a component waited for
    pages, for the slowest pages and for the tasks with their servers' start. Times are coloured by their share of
    the longest in their table, failures red."""
    from rich.text import Text

    units, tasks = report["units"], report["tasks"]
    failed = units["failed"]
    out: list = [Text.assemble((f"{units['traced']}", "bold"), " pages or items traced, ",
                               (f"{tasks}", "bold"), f" task{'' if tasks == 1 else 's'}, {report['spans']} spans (",
                               (f"{failed} failed", "bold red" if failed else "green"), ")"), Text("")]
    if report["components"]:
        shown = {k: r for k, r in report["components"].items()
                 if (r["seconds"]["p99"] or 0) >= NEGLIGIBLE or r["errors"] or r.get("served")}
        rest = [_plain(k) for k in report["components"] if k not in shown]
        most = max((r["seconds"]["p99"] or 0 for r in shown.values()), default=0)
        rows = []
        for name, row in shown.items():
            d = row["seconds"]
            rows.append((Text(_plain(name), style="bold"), d["n"], _heat(d["p50"], most), _heat(d["p90"], most),
                         _heat(d["p99"], most), Text(str(row["errors"]), style="bold red") if row["errors"] else ""))
            for part, dd in (row.get("served") or {}).items():
                rows.append((Text("  " + part, style="bright_black"), Text(str(dd["n"]), style="bright_black"),
                             _heat(dd["p50"], most), _heat(dd["p90"], most), _heat(dd["p99"], most), ""))
        out.append(_table("Time per page", (report["by"], "n", "median", "p90", "p99", "errors"), rows,
                          right=(1, 2, 3, 4, 5)))
        if rest:
            out.append(Text(f"under {NEGLIGIBLE} s per page: {', '.join(rest)}", style="bright_black"))
        out.append(Text(""))
        if report["gaps_available"]:
            gaps = [(Text(_plain(name), style="bold"), _share(row["gaps"]["idle_share"]),
                     f"{_f(row['gaps']['idle_seconds'])} of {_f(row['gaps']['active_window_seconds'])}")
                    for name, row in shown.items() if row.get("gaps")]
            if gaps:
                out += [_table("Waiting for pages", (report["by"], "share of its working time", "seconds"), gaps,
                               right=(1, 2)), Text("")]
        else:
            out += [Text("Waiting for pages: only with every page traced (--trace-share 1)", style="bright_black"),
                    Text("")]
    if report["slowest"]:
        slowest = report["slowest"]
        most = max(p["seconds"] for p in slowest)
        worsts = [p["slowest_component"] for p in slowest]
        # one component that takes nearly all of every page's time (a pipeline with one model) says nothing per row
        names = {w["component"] for w in worsts if w}
        one = (len(names) == 1 and all(w and p["seconds"] and w["seconds"] >= 0.95 * p["seconds"]
                                       for w, p in zip(worsts, slowest)))
        rows = []
        for p, worst in zip(slowest, worsts):
            flags = (" failed" if p["failed"] else "") + (" unfinished" if p["unfinished"] else "")
            row = [Text.assemble((str(p["id"]), "bold"), (flags, "bold red")), _heat(p["seconds"], most),
                   p["lines"] if p["lines"] is not None else "-"]
            if not one:
                share = worst["seconds"] / p["seconds"] if worst and p["seconds"] else None
                row += [_plain(worst["component"]) if worst else "-", f"{100 * share:.0f} %" if share is not None else "-"]
            rows.append((*row, Text(p["trace_id"], style="bright_black")))
        header = ("page", "time", "lines") + (() if one else ("slowest component", "share of the time")) + ("trace",)
        out.append(_table("Slowest pages", header, rows, right=(1, 2) if one else (1, 2, 4),
                          wide=(0, len(header) - 1)))
        if one:
            out.append(Text(f"nearly all of each page's time: {_plain(next(iter(names)))}", style="bright_black"))
        out.append(Text(""))
    rows = []
    for key, t in report["per_task"].items():
        share = t["sample"]
        traced = "every page traced" if share == 1 else f"{share:.0%} of pages traced" if share is not None else ""
        whole = t["seconds"]
        rows.append((Text(key, style="bold"), Text.assemble("whole task", (" (failed)" if t["failed"] else "", "bold red")),
                     Text(", ".join(x for x in (t.get("gpu") or "", traced) if x), style="bright_black"),
                     Text(_f(whole), style="bold")))
        for w in t["warm_up"]:
            start = w["span"] == "linecaster.server.start"
            rows.append(("", Text("server start", style="magenta") if start else "warm-up", _plain(w["component"]),
                         _heat(w["seconds"], whole)))
        rf = t["reader_files"]
        if rf["n"]:
            rows.append(("", "reading", f"{rf['n']} files, {rf['pages']} pages", _heat(rf["seconds_own"], whole)))
        if t["writer_flush_seconds"] >= NEGLIGIBLE:
            rows.append(("", "writer flush", "", _heat(t["writer_flush_seconds"], whole)))
    if rows:
        out.append(_table("Tasks", ("task", "what", "", "time"), rows, right=(3,), wide=(0,)))
    return out


def render(report: dict, width: int | None = None) -> str:
    """The report as plain text, ``width`` columns wide (default 160): what ``linecaster traces`` prints when its
    output is not a terminal."""
    import io

    from rich.console import Console

    buffer = io.StringIO()
    console = Console(file=buffer, width=width or 160, force_terminal=False, color_system=None, emoji=False,
                      highlight=False)
    for item in tables(report):
        console.print(item)
    return "\n".join(line.rstrip() for line in buffer.getvalue().splitlines()).rstrip() + "\n"
