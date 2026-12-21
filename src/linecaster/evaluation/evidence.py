"""An evidence record (``linecaster.evidence/5``) from a scored run: the subject (the run's recipe, or the preset
named) with its hash, the run (from its run record), the benchmark (its hash, and its ``benchmark/4`` hash where it
has one), the scoring (policy, output strategy, scored texts, lanes, each with its hash; the measures, each with its
scorer and the scorer's hash, its pooling and its own texts and lanes; the word rules, the element rules and
matching; the rule for an illegible character, what the bootstrap resampled, the libraries the numbers depend on;
the linecaster that scored), the rates with their intervals, the slices and strata, the counts and the hardware."""
from __future__ import annotations

import datetime as dt
import hashlib
from pathlib import Path
from typing import Any

from linecaster.evaluation import scorer
from linecaster.evaluation.benchmark import Benchmark


def _run_record(run: str | Path) -> tuple[dict[str, Any], str | None]:
    from linecaster.catalog import yamlio

    import fsspec

    base = str(run).rstrip("/")
    for path in (f"{base}/run.yaml", f"{base.rsplit('/', 1)[0]}/run.yaml"):     # local or fsspec (s3://)
        try:
            with fsspec.open(path, "rb") as fh:
                data = fh.read()
        except (FileNotFoundError, OSError):
            continue
        return yamlio.load(data.decode("utf-8")) or {}, "sha256:" + hashlib.sha256(data).hexdigest()
    for folder in (base, base.rsplit('/', 1)[0]):      # a run of slices only: the earliest slice's record
        try:
            fs, root = fsspec.core.url_to_fs(folder)
            names = sorted(fs.glob(f"{root.rstrip('/')}/run-*.yaml"))
        except (FileNotFoundError, OSError, ValueError):
            continue
        if names:
            with fs.open(names[0], "rb") as fh:
                data = fh.read()
            return yamlio.load(data.decode("utf-8")) or {}, "sha256:" + hashlib.sha256(data).hexdigest()
    return {}, None


def evidence(result: dict[str, Any], benchmark: Benchmark, run: str | Path, preset: str | None = None,
             context: str | None = None, notes: str | None = None, date: dt.date | None = None):
    """The evidence record of ``result`` (``score_run``'s) for the run folder ``run`` (its ``pages/`` or the
    folder itself): the run record's recipe unless ``preset`` names the preset measured; a
    ``linecaster.evaluation.evidence_format.Evidence5``."""
    from linecaster.catalog.registry import catalog, canonical_sha256, entry_id
    from linecaster.evaluation.illegible import STATEMENT as ILLEGIBLE
    from linecaster.evaluation.evidence_format import Evidence5
    from linecaster.evaluation.elements import ELEMENTS_VERSION
    from linecaster.evaluation.lanes import resolve
    from linecaster.evaluation.tokens import DEFAULT_WORDS, WORDS_VERSION

    record, record_sha = _run_record(run)
    recipe = (record.get("recipe") or {}) if preset is None else {}
    if preset is None and not recipe.get("ref"):
        raise ValueError("the run names no recipe: name the preset measured (--preset id)")
    subject_sha = recipe.get("sha256") if recipe else next(
        (e["sha256"] for e in record.get("catalog") or [] if e["kind"] == "preset" and e["id"] == entry_id(preset)),
        None)
    c = catalog()
    policy_sha = canonical_sha256(c.policy_functional(c.policies[entry_id(benchmark.policy)][1]))
    hw = record.get("hardware") or None

    def picked(rates_: dict) -> dict:
        return {k: {key: v.get(key) for key in ("value", "lo", "hi", "n") if key in v} for k, v in rates_.items()}

    metrics = picked(result["rates"])
    for role, r in (result.get("roles") or {}).items():
        for key in ("precision", "recall"):
            metrics[f"role_{key}_{role}"] = {"value": r[key], "n": result["pages_scored"]}
    matching = benchmark.elements.lane if benchmark.element_metrics else None
    software = {k: v for k, v in (record.get("software") or {}).get("packages", {}).items()
                if k in ("vllm", "linecaster-kraken", "linecaster-paddlex", "torch")}
    def named_texts(ids):
        return [{"id": t, "sha256": c.scored_text(t).sha256} for t in ids]

    def measure(m, spec):
        return {"name": m, "id": spec.scorer, "sha256": c.scorer(spec.scorer).sha256,
                "main": c.scorers[spec.scorer][1].main_rate, "pooling": spec.pooling,
                **({"texts": named_texts(spec.texts)} if spec.texts is not None else {}),
                **({"lanes": [{"id": x, "sha256": resolve(x).sha256} for x in spec.lanes]}
                   if spec.lanes is not None else {})}

    return Evidence5.model_validate({
        "schema": "linecaster.evidence/5", "preset": entry_id(preset) if preset else None,
        "recipe": recipe.get("ref") if recipe else None, "sha256": subject_sha, "context": context,
        "source": "own-run",
        "run": {"uri": str(run), "run_id": record.get("run_id"), "pipeline_sha256": record.get("pipeline_sha256"),
                "record_sha256": record_sha},
        "benchmark": {"ref": benchmark.ref, "sha256": benchmark.sha256, "sha256_4": benchmark.sha256_4},
        "scoring": {"policy": {"id": entry_id(benchmark.policy), "sha256": policy_sha},
                    "output": {"id": benchmark.output, "sha256": c.strategy(benchmark.output, use="output").sha256},
                    "texts": named_texts(benchmark.texts),
                    "lanes": [{"id": ln, "sha256": resolve(ln).sha256} for ln in benchmark.lanes],
                    "measures": [measure(m, spec) for m, spec in benchmark.measures.items()],
                    "words": {"tokenizer": DEFAULT_WORDS, "version": WORDS_VERSION}
                    if "role_words" in benchmark.summaries else None,
                    "elements": {"version": ELEMENTS_VERSION, "lane": {"id": matching,
                                                                       "sha256": resolve(matching).sha256},
                                 "matching": {"id": benchmark.elements.matching,
                                              "sha256": c.matching(benchmark.elements.matching).sha256}}
                    if matching else None,
                    "illegible": ILLEGIBLE,
                    "aggregation": {"interval": "percentile-bootstrap", "over": benchmark.bootstrap.over,
                                    **({"cluster": benchmark.bootstrap.cluster} if benchmark.bootstrap.cluster
                                       else {})},
                    "software": scoring_software(),
                    "scorer": scorer()},
        "metrics": metrics,
        "slices": {name: {"definition": sl["definition"], "pages": sl["pages"], "metrics": picked(sl["rates"])}
                   for name, sl in (result.get("slices") or {}).items()},
        "strata": {dim: {value: {"pages": st["pages"], "elements": st["elements"], "metrics": picked(st["rates"])}
                         for value, st in values.items()}
                   for dim, values in (result.get("strata") or {}).items()},
        "counts": {k: int(result[k]) for k in ("pages_scored", "missing", "failed")},
        "date": date or dt.date.today(), "hardware": hw, "software": software, "notes": notes})


def scoring_software() -> dict[str, str]:
    """The versions of the libraries a scoring's numbers depend on, installed here: ``regex`` (grapheme clusters),
    ``rapidfuzz`` (edit distances), ``uniseg`` (word boundaries)."""
    from importlib.metadata import PackageNotFoundError, version

    out = {}
    for name in ("regex", "rapidfuzz", "uniseg"):
        try:
            out[name] = version(name)
        except PackageNotFoundError:
            pass
    return out


def write_evidence(ev, path: str | Path) -> Path:
    """The record (an ``Evidence5``) as YAML, its first line naming its schema (as every linecaster YAML file)."""
    from linecaster.catalog import yamlio

    data = ev.model_dump(mode="json", by_alias=True, exclude_none=True)
    text = ("# yaml-language-server: $schema=https://github.com/storytracer/linecaster/raw/main/src/linecaster/"
            "catalog/schemas/evidence-4.json\n" + yamlio.dump(data))
    if "://" in str(path):                                  # object storage: through fsspec
        import fsspec

        with fsspec.open(str(path), "wt", encoding="utf-8") as fh:
            fh.write(text)
        return path
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path
