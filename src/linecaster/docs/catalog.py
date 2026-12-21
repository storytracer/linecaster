"""The catalog's generated pages (``linecaster docs``, ``docs/catalog/``), one folder per kind: ``engines/``,
``models/``, ``presets/<step>/``, ``pipelines/``, ``recipes/``, ``policies/``, ``conventions/``,
``normalizations/``, ``strategies/``, ``comparisons/``, ``scored-texts/``, ``matchings/``, ``vocabularies/``, and an index
(``README.md``).

Nothing here is written by hand twice: facts come from the model, preset and recipe entries and from the
engines' and pipelines' source (``catalog.code``), prose from the documents' bodies. The pages quote no
measurements: linecaster's catalog holds no evidence records.
"""
from __future__ import annotations

import shutil
import unicodedata
from pathlib import Path

from linecaster.docs.common import GITHUB, HEADER, Links, table
from linecaster.catalog import code
from linecaster.catalog.registry import IN_PROCESS_ONLY, Catalog
from linecaster.catalog.schema import STEPS

STEP_TITLES = {"layout": "🗺️ Layout", "lines": "📏 Lines", "recognition": "👁️ Recognition", "tables": "📊 Tables",
               "formulas": "➗ Formulas", "image": "🖼️ Image", "normalization": "🔤 Normalization",
               "hierarchy": "🔠 Typography", "paragraphs": "📝 Recomposition", "document": "📄 Composition",
               "import": "📥 Import", "tagging": "🏷️ Tagging"}
#: the preset sections of the index: one per step, page presets (VLMs reading whole pages) last
SECTIONS = (*((STEP_TITLES[s], s, False) for s in STEPS), ("🤖 Vision-language models, whole pages", "recognition", True))
KINDS = ("engines", "models", "presets", "pipelines", "recipes", "policies", "conventions", "normalizations",
         "strategies", "comparisons", "scored-texts", "matchings", "vocabularies", "judgments", "scorers", "toolchains", "checks")


def preset_path(c: Catalog, pid: str) -> str:
    return f"presets/{c.preset(pid).step}/{pid}.md"


def _md(text: str) -> str:
    """A docstring as Markdown: reST's double backticks become single ones."""
    return text.replace("``", "`")


_table = table


def _model_url(c: Catalog, p) -> str | None:
    if p.model is None:
        return None
    m = c.model(p.model.id)
    if m.source.kind == "hf":
        return f"https://huggingface.co/{m.source.ref}/tree/{p.model.revision}"
    if m.source.kind == "git":
        return f"{m.source.ref}/tree/{p.model.revision}"
    if m.source.kind == "zenodo":
        return f"https://doi.org/{m.source.ref}"
    return m.source.ref


def preset_page(c: Catalog, pid: str) -> str:
    d, p = c.presets[pid]
    body = d.bodies["preset"][pid].strip()
    lines = [f"# {pid}", "", f"*Preset · {p.step} · {p.support}*", ""]
    if body:
        lines += [body, ""]
    if p.page_preset:
        lines += ["```bash", f"linecaster transcribe IMAGES OUT --recognition {pid}", "```", ""]
    rows = [("Step", p.step + (f" (reads {p.capabilities.unit}s)" if p.capabilities.unit else "")),
            ("Engine", f"[`{p.engine}`](../../engines/{p.engine}.md)")]
    if p.model is not None:
        m = c.model(p.model.id)
        pin = m.pin(p.model.revision)
        rows += [("Model", f"[{m.version or m.id}](../../models/{m.id}.md)"),
                 ("Revision", f"[`{pin.revision}`]({_model_url(c, p)})"), ("License", m.license)]
    for role, ref in p.submodels.items():
        rows.append((f"Model ({role})", f"[{ref.id}](../../models/{ref.id}.md) `{ref.revision[:12]}`"))
    if p.serve is not None:
        rows.append(("Server", f"{p.serve.server} {p.serve.version or ''}".strip()))
        if p.serve.image:
            rows.append(("Image", f"`{p.serve.image}`"))
    if p.requires:
        rows.append(("Requires", ", ".join(f"[`{t}`](../../toolchains/{t}.md)" for t in p.requires)
                     + " (`linecaster toolchains install`)"))
    if p.capabilities.produces:
        rows.append(("Produces", ", ".join(p.capabilities.produces)))
    if p.superseded_by:
        rows.append(("Superseded by", p.superseded_by))
    lines += _table(("", ""), rows)
    if p.options:
        lines += ["## Options", "", *_table(("Option", "Value"), [(k, f"`{v}`") for k, v in p.options.items()])]
    if p.by_script:
        lines += ["## Strategies by script", "", "Each decision is made by the strategy for the script around it; "
                  "`*` decides for every other script.", "",
                  *_table(("Script", "Preset"), [(f"`{code}`", f"[`{ref}`](../../{preset_path(c, ref.rsplit('@', 1)[0])})")
                                                 for code, ref in sorted(p.by_script.items())])]
    if p.provenance.derived_from:
        lines += ["## Provenance", "", *[f"- {x}" for x in p.provenance.derived_from], ""]
    return "\n".join(lines)


def model_page(c: Catalog, mid: str, out: Path, links: Links) -> str:
    d, m = c.models[mid]
    lines = [f"# {mid}", "", f"*Model · {m.version or mid} · {m.license}*", ""]
    body = d.bodies["model"][mid].strip()
    if body:
        lines += [body, ""]
    url = {"hf": f"https://huggingface.co/{m.source.ref}", "zenodo": f"https://doi.org/{m.source.ref}"}.get(
        m.source.kind, m.source.ref)
    rows = [("Source", f"[{m.source.ref}]({url})"), ("License", m.license)]
    for label, value in (("Languages", ", ".join(m.languages)), ("Scripts", ", ".join(m.scripts)),
                         ("Parameters", m.params or ""),
                         ("Derived from", "; ".join(f"{x.relation} of {x.ref}" for x in m.derived_from))):
        if value:
            rows.append((label, value))
    lines += _table(("", ""), rows)
    pins = [(f"`{pin.revision}`", pin.pinned, pin.tag or "", len(pin.files),
             f"[{Path(pin.card).name}]({links.to(d.root / 'models' / mid / pin.card, out / 'models')})") for pin in m.pins]
    lines += ["## Pins", "", "Each with the upstream card as published at that revision, verbatim.", "",
              *_table(("Revision", "Pinned", "Tag", "Files", "Card"), pins)]
    users = sorted(pid for pid, (_, p) in c.presets.items()
                   if (p.model and p.model.id == mid) or any(r.id == mid for r in p.submodels.values()))
    if users:
        lines += ["## Presets", "", *[f"- [`{pid}`](../{preset_path(c, pid)})" for pid in users], ""]
    return "\n".join(lines)


def engine_page(c: Catalog, e: code.Engine, out: Path, links: Links) -> str:
    lines = [f"# {e.id}", "", f"*Engine · {e.step or '-'} · package `{e.package}`*", "", _md(e.doc), ""]
    rows = [("Class", f"`{e.target}`"), ("Source", f"[{e.source.name}]({links.to(e.source, out / 'engines')})")]
    if e.capabilities.get("unit"):
        rows.append(("Reads", f"{e.capabilities['unit']}s"))
    if e.capabilities.get("produces"):
        rows.append(("Produces", ", ".join(e.capabilities["produces"])))
    if e.scripts:
        rows.append(("Scripts", "all" if e.scripts == ["*"] else ", ".join(e.scripts)))
    if e.id in IN_PROCESS_ONLY:
        rows.append(("Runs", "in the pipeline's process"))
    lines += _table(("", ""), rows)
    if e.options:
        lines += ["## Options", "", *_table(("Option", "Type", "Default", "Description"),
                                            [(f"`{o.name}`", f"`{o.type}`", f"`{o.default}`" if o.default else "",
                                              o.description) for o in e.options])]
    if e.adapters:
        lines += ["## Adapters", "", "Each preset names one in `options.adapter`: the request and the parsing of "
                                     "the answer.", "",
                  *_table(("Adapter", "Source"), [(f"`{a}`", f"[{src.name}]({links.to(src, out / 'engines')})")
                                                  for a, src in sorted(e.adapters.items())])]
    users = sorted(pid for pid, (_, p) in c.presets.items() if p.engine == e.id)
    if users:
        lines += ["## Presets", "", *[f"- [`{pid}`](../{preset_path(c, pid)})" for pid in users], ""]
    return "\n".join(lines)


def pipeline_page(c: Catalog, pl: code.Pipeline, out: Path, links: Links) -> str:
    template = f"linecaster.templates.{pl.template.stem}"
    lines = [f"# {pl.id}", "", f"*Pipeline · `{pl.command}` · "
                               f"template [`{template}`]({links.to(pl.template, out / 'pipelines')})*", "", _md(pl.doc), ""]
    if pl.slots:
        lines += ["## Slots", "", "Each slot takes a preset of that step; a recipe fills them all.", "",
                  *_table(("Slot", "Option"), [(slot, f"`--{opt}`") for slot, opt in pl.slots.items()])]
    if pl.options:
        lines += ["## Options", "", "Besides the options every pipeline shares (`linecaster.execution.run`).", "",
                  *_table(("Option", "Values", "Default", "Description"),
                          [(f"`{o.name}`", o.type, f"`{o.default}`" if o.default not in ("", "None") else "",
                            o.description) for o in pl.options])]
    users = sorted(rid for rid, (_, r) in c.recipes.items() if r.pipeline == pl.id)
    if users:
        lines += ["## Recipes", "", *[f"- [`{rid}`](../recipes/{rid}.md)" for rid in users], ""]
    return "\n".join(lines)


def recipe_page(c: Catalog, rid: str) -> str:
    d, rc = c.recipes[rid]
    body = d.bodies["recipe"][rid].strip()
    lines = [f"# {rid}", "", f"*Recipe · pipeline [`{rc.pipeline}`](../pipelines/"
                             f"{rc.pipeline}.md) · {rc.support}*", ""]
    if body:
        lines += [body, ""]
    if rc.scorers:                                           # a scoring recipe: named by a benchmark
        lines += ["A benchmark names this scoring recipe (`scoring: " + rid + "`), or `linecaster benchmark init "
                  f"TRUTH OUT.yaml --scoring {rid}` writes one that does.", ""]
        lines += _table(("Measure", "Scorer", "Slot", "What it measures"), [
            (f"`{m}`", f"[`{sid}`](../scorers/{sid}.md)", c.scorers[sid][1].slot, _md(c.scorers[sid][1].metric.name))
            for m, sid in rc.measures.items()])
    else:
        lines += ["```bash", f"linecaster transcribe IMAGES OUT --recipe {rid}", "```", "",
                  "A slot named on the command line replaces the recipe's preset there, and the run record lists it "
                  "as an override.", ""]
        lines += _table(("Slot", "Preset"), [(slot, f"[`{ref}`](../{preset_path(c, ref.rsplit('@', 1)[0])})")
                                             for slot, ref in rc.presets.items()])
    if rc.options:
        lines += _table(("Option", "Value"), [(k, f"`{v}`") for k, v in rc.options.items()])
    if rc.provenance.derived_from:
        lines += ["## Provenance", "", *[f"- {x}" for x in rc.provenance.derived_from], ""]
    return "\n".join(lines)


def conventions_page(c: Catalog, cid: str) -> str:
    """A conventions entry: what it is, its parent, its prose, and its rules (match, decision, why)."""
    d, doc = c.conventions_entries[cid]
    resolved = c.conventions(doc.ref)
    parent = f" · extends [`{doc.extends}`]({doc.extends}.md)" if doc.extends else ""
    lines = [f"# {cid}", "", f"*Conventions · format `{doc.format}`{parent}*", "",
             _md(doc.description), "", f"Resolved: `{resolved.ref}`, {len(resolved.rules)} rules.", ""]
    if doc.source:
        lines += _table(("Written against", ""), [(k, _md(v)) for k, v in doc.source.items()])
    body = d.bodies["conventions"][cid].strip()
    if body:
        lines += [body, ""]
    lines += ["## Rules", "", *_table(("Rule", "Match", "Decision", "Why"), [
        (f"`{r.id}`", f"`{r.match.model_dump(exclude={'kind'}, exclude_none=True)}`",
         f"`{r.decision}`" + (f" `{r.params}`" if r.params else ""), _md(r.why)) for r in doc.rules])]
    if doc.disable:
        lines += ["## Disabled", "", *_table(("Rule", "Why"), [(f"`{k}`", _md(v)) for k, v in doc.disable.items()])]
    return "\n".join(lines)


def _sources(doc) -> list[str]:
    """An entry's sources as lines of a page, or that it is linecaster's own rule."""
    if not doc.sources:
        return ["Sources: none; linecaster's own rule.", ""]
    return ["## Sources", "", *(f"- {_md(x)}" for x in doc.sources), ""]


def policy_page(c: Catalog, pid: str) -> str:
    """A rendering policy: its rules (what goes into which layer), its sources."""
    _, doc = c.policies[pid]
    lines = [f"# {pid}", "", "*Rendering policy*", "", _md(doc.description), "", *_sources(doc)]
    lines += ["## Rules", "", *_table(("Role", "Production", "Status", "Layer"), [
        (r.role or "any", r.production or "any", r.status or "any", f"`{r.to}`") for r in doc.rules])]
    return "\n".join(lines)


def comparison_page(c: Catalog, cid: str) -> str:
    """A comparison policy: what is compared and how, its edition test."""
    _, doc = c.comparisons[cid]
    e = doc.edition
    lines = [f"# {cid}", "", "*Comparison policy*", "", _md(doc.description), "", *_sources(doc)]
    lines += ["## Settings", "", *_table(("Setting", "Value"), [
        ("rendering policy", f"[`{doc.rendering}`](../policies/{doc.rendering}.md)"),
        ("layers", ", ".join(f"`{x}`" for x in doc.layers)),
        ("comparison strategy", f"`{doc.strategy}`"),
        ("alignment anchors", f"unique {doc.ngram}-word n-grams"),
        ("small difference", f"at most {doc.small} words a side"),
        ("edition test", f"aligned ≥ {e.aligned}; ≥ {e.breaks_tested} page breaks tested, ≥ {e.breaks_land} of "
                         f"them within {e.tolerance} words of a page start")])]
    return "\n".join(lines)


def _chars(s: str) -> str:
    """Characters as shown in a page: as code where each is visible on its own (a letter, digit, punctuation or
    symbol), else as code points (a combining mark, a format character, a space: ``U+0640``)."""
    if s and all(unicodedata.category(c)[0] in "LNPS" for c in s):
        return f"`{s}`"
    return " ".join(f"U+{ord(c):04X}" for c in s) or "nothing"


def _rule(rule: dict) -> str:
    """A normalization's rule, in a line."""
    (kind, value), = rule.items()
    if kind == "map":
        shown = ", ".join(f"{_chars(k)} → {_chars(v)}" if v else f"{_chars(k)} removed"
                          for k, v in list(value.items())[:12])
        return f"map: {shown}" + (" …" if len(value) > 12 else "")
    if kind == "patterns":
        return f"{len(value)} pattern{'s' if len(value) != 1 else ''}: " + ", ".join(
            f"`{x['match']}`" for x in value[:4]) + (" …" if len(value) > 4 else "")
    if kind == "keep":
        what = [*value.get("categories", []), *value.get("ranges", [])]
        return f"keep: {', '.join(what)}" + (" and U+FFFD" if "\ufffd" in value.get("also", "") else "")
    return f"{kind}: `{value}`"


def normalization_page(c: Catalog, nid: str) -> str:
    """A normalization: what it does, for what, its rule."""
    _, doc = c.normalizations[nid]
    meta = [f"for {' and '.join(doc.use)}", f"scripts {', '.join(doc.scripts)}"]
    if doc.languages:
        meta.append(f"languages {', '.join(doc.languages)} (language-specific)")
    lines = [f"# {nid}", "", f"*Normalization · {' · '.join(meta)}*", "", _md(doc.description), "",
             f"Rule: {_rule(doc.rule.model_dump(mode='json', exclude_none=True))}", "", *_sources(doc)]
    if doc.subsumes:
        lines += ["Includes the effect of " + ", ".join(f"[`{x}`]({x}.md)" for x in doc.subsumes) + ".", ""]
    users = sorted(sid for sid, (_, st) in c.strategies.items() if nid in st.normalizations)
    if users:
        lines += ["Strategies with it: " + ", ".join(f"[`{x}`](../strategies/{x}.md)" for x in users) + ".", ""]
    return "\n".join(lines)


def scored_text_page(c: Catalog, tid: str) -> str:
    """A scored text: the layers of each side, the class that makes a lane's strings with its settings, the slots
    whose scorers compare it, its hash."""
    _, doc = c.scored_texts[tid]
    rows = [("ground truth's layers", ", ".join(f"`{x}`" for x in doc.truth)),
            ("output's layers", ", ".join(f"`{x}`" for x in doc.output))]
    if doc.class_:
        rows.append(("class", f"`{doc.class_}`"))
        rows += [(f"setting `{k}`", f"`{v}`") for k, v in doc.settings.items()]
    rows.append(("compared by the slots", ", ".join(f"`{x}`" for x in (doc.slots or ("text", "element", "table",
                                                                                      "formula")))))
    rows.append(("hash", f"`{c.scored_text(tid).sha256}`"))
    lines = [f"# {tid}", "", "*Scored text*", "", _md(doc.description), "", *_sources(doc),
             "## Settings", "", *_table(("Setting", "Value"), rows)]
    return "\n".join(lines)


def matching_page(c: Catalog, mid: str) -> str:
    """A matching: its class and settings, its hash, how it differs from its sources."""
    _, doc = c.matchings[mid]
    rows = [("class", f"`{doc.class_}`"), *((f"setting `{k}`", f"`{v}`") for k, v in doc.settings.items()),
            ("hash", f"`{c.matching(mid).sha256}`")]
    lines = [f"# {mid}", "", "*Matching of elements*", "", _md(doc.description), "", *_sources(doc),
             "## Settings", "", *_table(("Setting", "Value"), rows)]
    if doc.differs:
        lines += ["## Differs", "", _md(doc.differs), ""]
    return "\n".join(lines)


def strategy_page(c: Catalog, sid: str) -> str:
    """A strategy: its normalizations in order."""
    _, doc = c.strategies[sid]
    lines = [f"# {sid}", "", f"*Strategy · for {doc.use}*", "", _md(doc.description), "", *_sources(doc),
             "## Normalizations", "",
             *_table(("", "Normalization", "What it does"), [
                 (str(k + 1), f"[`{n}`](../normalizations/{n}.md)", _md(c.normalizations[n][1].description))
                 for k, n in enumerate(doc.normalizations)])]
    if doc.differs:
        lines += ["## Differs", "", _md(doc.differs), ""]
    return "\n".join(lines)


def toolchain_page(c: Catalog, tid: str) -> str:
    """A toolchain: what it provides, its parts with their pins, who requires it, and its prose."""
    d, doc = c.toolchains[tid]
    body = d.bodies["toolchain"][tid].strip()
    body = "\n".join(body.split("\n")[1:]).strip() if body.startswith("# ") else body
    lines = [f"# {tid}", "", f"*Toolchain · {', '.join(doc.platforms)} · {doc.support}*", "", _md(doc.description), "",
             f"Install with `linecaster toolchains install {tid}`: about {doc.download_mb:,} MB are downloaded and "
             f"{doc.installed_mb:,} MB installed, into linecaster's cache, without root.", "",
             "## Provides", ""]
    if doc.terms:
        lines[-2:-2] = [f"Whoever installs it accepts the terms of what it installs: {_md(doc.terms)}", ""]
    if doc.provides:
        lines += _table(("Program", "Version output matches"), [
            (f"`{p.name}`", f"`{p.version}`" if p.version else "") for p in doc.provides])
    if doc.libraries:
        lines += _table(("Library", "Checked"), [
            (f"`{x.name}`", "is there and loads" if x.load else "is there") for x in doc.libraries])
    if doc.applies:
        lines += ["## Applied", "", f"Only on a machine whose NVIDIA driver supports a CUDA version below "
                  f"{doc.applies.cuda_driver_below} and on which CUDA initializes with the toolchain's "
                  f"`{doc.applies.library}`; elsewhere it is neither applied nor needed, and whatever requires it "
                  "says which it was.", ""]
    if doc.probe.kpsewhich:
        lines += ["Its `kpsewhich` finds: " + ", ".join(f"`{f}`" for f in doc.probe.kpsewhich) + ".", ""]
    lines += ["## Parts", ""]
    for name, part in doc.parts.items():
        if part.kind == "conda":
            rows = [("Installer", "micromamba, pinned by SHA-256: " + ", ".join(
                f"[{platform}]({pin.url})" for platform, pin in part.micromamba.items()))]
            rows += [(f"Packages, {platform}", f"{len(packages)} conda packages, each pinned by SHA-256: " + ", ".join(
                f"`{p.url.rsplit('/', 1)[-1].rsplit('.', 2 if p.url.endswith('.tar.bz2') else 1)[0]}`"
                for p in packages)) for platform, packages in part.packages.items()]
        elif part.kind == "deb":
            rows = [(f"Package, {platform}", f"<{pin.url}>, SHA-256 `{pin.sha256}`")
                    for platform, pin in part.packages.items()]
        else:
            rows = [("Release", f"TeX Live {part.year}, its frozen repository"),
                    ("Repository", ", ".join(f"<{r}>" for r in part.repositories)),
                    ("Installer", f"`{part.installer}`, SHA-512 `{part.installer_sha512}`"),
                    ("Package database", f"`{part.database}`, SHA-512 `{part.database_sha512}`"),
                    ("Scheme", f"`{part.scheme}`"), ("Packages", ", ".join(f"`{p}`" for p in part.packages))]
        lines += [f"### `{name}` ({part.kind})", "", *_table(("", ""), rows)]
    users = [f"- scorer [`{sid}`](../scorers/{sid}.md)" for sid, (_, s) in sorted(c.scorers.items())
             if tid in s.requires]
    users += [f"- preset [`{pid}`](../{preset_path(c, pid)})" for pid, (_, p) in sorted(c.presets.items())
              if tid in p.requires]
    if users:
        lines += ["## Required by", "", *users, ""]
    if body:
        lines += ["## Notes", "", body, ""]
    lines += [f"Hash in this release: `{c.toolchain(tid).sha256}`", ""]
    return "\n".join(lines)


#: a scorer's kind of implementation, as its page says it
KIND_SAYS = {"reference": "outside code, run as it is", "library": "outside code, imported",
             "optimization": "an optimization of outside code", "definition": "implemented from its definition"}


def scorer_page(c: Catalog, sid: str) -> str:
    """A scorer: its measure with its sources, its implementation, its settings and rates, and its prose."""
    d, doc = c.scorers[sid]
    imp = doc.implementation
    body = d.bodies["scorer"][sid].strip()
    body = "\n".join(body.split("\n")[1:]).strip() if body.startswith("# ") else body
    lines = [f"# {sid}", "", f"*Scorer · slot `{doc.slot}` · {KIND_SAYS[imp.kind]} · {doc.support}*", "",
             f"**{_md(doc.metric.name)}.** {_md(doc.metric.definition)}", ""]
    if doc.metric.sources:
        lines += ["Defined in:", "", *[f"- {_md(s)}" for s in doc.metric.sources], ""]
    rows = [("Kind", imp.kind)]
    if imp.class_:
        rows.append(("Class", f"`{imp.class_}`"))
    if imp.package:
        rows += [("Scorer package", f"`{imp.package}` (`{imp.scorer}`)"), ("Runs", _md(imp.reference or ""))]
    if imp.equal_to:
        rows.append(("Tested equal to", f"[`{imp.equal_to}`]({imp.equal_to}.md)" if imp.equal_to in c.scorers
                     else _md(imp.equal_to)))
    if imp.formula:
        rows.append(("Formula", _md(imp.formula)))
    if imp.test:
        rows.append(("Test", f"`{imp.test}`"))
    if imp.differs:
        rows.append(("Differs" if imp.equal_to else "Decided here", _md(imp.differs)))
    lines += ["## Implementation", "", *_table(("", ""), rows)]
    if doc.settings:
        lines += ["## Settings", "", *_table(("Setting", "Value"), [(k, f"`{v}`") for k, v in doc.settings.items()])]
    if doc.requires:
        lines += ["## Requires", "", "Toolchains that have to be installed where the scorer runs (`linecaster "
                  "toolchains install ID`); the scorer takes its programs from them alone.", "",
                  *[f"- [`{tid}`](../toolchains/{tid}.md)" for tid in doc.requires], ""]
    lines += ["## Rates", "", *_table(("Rate", "Is", "Better"), [
        (f"`{name}`", ("the sum of " + " + ".join(f"`{x}`" for x in r.numerator) + (
            " over the rows (a mean)" if r.denominator == 1 else
            " over the sum of " + " + ".join(f"`{x}`" for x in r.denominator))), r.better)
        for name, r in doc.rates.items()])]
    if body:
        lines += ["## Notes", "", body, ""]
    lines += [f"Hash in this release: `{c.scorer(sid).sha256}`", ""]
    return "\n".join(lines)


def _terms(terms: dict, answers: dict | None = None) -> list[str]:
    """A vocabulary's values (or reasons) as sections: the definition, what counts and what does not."""
    out = []
    for name, t in terms.items():
        answer = f" (answer `{answers[name]}`)" if answers and name in answers else ""
        out += [f"### `{name}`{answer}", "", _md(t.definition), ""]
        if t.counts:
            out += ["Counts:", "", *[f"- {_md(x)}" for x in t.counts], ""]
        if t.does_not_count:
            out += ["Does not count:", "", *[f"- {_md(x)}" for x in t.does_not_count], ""]
    return out


def check_set_page(c: Catalog, cid: str) -> str:
    """A check set: what it looks for, the settings its signals depend on, and each check with its bounds, its action
    and its reasons."""
    from linecaster.catalog.registry import canonical_sha256

    doc = c.check_set(cid)
    lines = [f"# {cid}", "", f"*Check set · {len(doc.checks)} truth checks · `{canonical_sha256(doc.functional())}`*",
             "", _md(doc.description), "",
             f"- Model signals: the answers of `{doc.tagger.engine}`"
             + (f" at the model revision `{doc.tagger.revision}`" if doc.tagger.revision else "") + ".",
             f"- Reference signals: against the transcription `{doc.reference}`; a real word matches "
             f"`{doc.real_word}`.", ""]
    if doc.patterns:
        lines += [*_table(("Pattern", "Expression"), [(f"`{k}`", f"`{v}`") for k, v in doc.patterns.items()]), ""]
    lines += ["## Checks", ""]
    for ch in doc.checks:
        bounds = "; ".join(f"`{name}` " + ", ".join(f"{k} {v:g}" for k, v in b.model_dump(exclude_none=True).items())
                           for name, b in ch.when.items())
        lines += [f"### `{ch.id}`", "", f"*Finds {ch.finds.replace('_', ' ')} · {ch.action} · score "
                  f"`{ch.scored_by()}`*", "", f"When: {bounds}.", "", _md(ch.reason), ""]
        if ch.why:
            lines += [f"Why: {_md(ch.why)}", ""]
    return "\n".join(lines)


def vocabulary_page(c: Catalog, scheme: str) -> str:
    """A vocabulary: what its scheme classifies, each value's definition, what counts and what does not; the content
    roles' PAGE-XML types, region labels and default layers (``linecaster.data.policy.ROLES``)."""
    _, doc = c.vocabularies[scheme]
    kind = "property scheme, yes or no" if doc.property else ("open scheme" if doc.open else "closed scheme")
    lines = [f"# {scheme}", "", f"*Vocabulary · {kind} · classifies {', '.join(f'{t}s' for t in doc.targets)}*", "",
             _md(doc.description), ""]
    if doc.open:
        lines += [f"Its values match `{doc.pattern}`.", ""]
    if doc.values:
        lines += ["## Values", "", *_terms(doc.values, doc.answers)]
    if doc.reasons:
        lines += ["## Reasons", "", "Why something present in a source is no text of the page (a classification's "
                  "`reason`).", "", *_terms(doc.reasons)]
    if scheme == "role":
        from linecaster.data.policy import ROLES

        lines += ["## Mappings", "", *_table(("Role", "PAGE-XML", "Region label", "Default layer"), [
            (f"`{r}`", f"`{page}`", f"`{label}`", layer) for r, (page, label, layer) in ROLES.items()])]
    if doc.provenance:
        lines += ["## Provenance", "", *[f"- {_md(x)}" for x in doc.provenance], ""]
    return "\n".join(lines)


def judgment_page(c: Catalog, tid: str) -> str:
    """A judgment task: its target, scheme, views, order and rubric (``docs/reference/judgments.md``)."""
    _, doc = c.judgments[tid]
    r = c.judgment(tid)
    lines = [f"# {tid}", "", f"*Judgment task · target {doc.target} · scheme [`{doc.scheme}`](../vocabularies/"
             f"{doc.scheme}.md)*", "", _md(doc.description), "",
             *_table(("Field", "Value"), [("views", ", ".join(doc.views)),
                                          ("order", doc.order + (f" (seed {doc.seed})" if doc.sided else "")),
                                          *([("sides", f"{doc.sides.a}, {doc.sides.b}")] if doc.sided else []),
                                          ("hash", f"`{r.sha256}`")])]
    if doc.rubric:
        lines += ["## Rubric", "", *[f"- {_md(x)}" for x in doc.rubric], ""]
    return "\n".join(lines)


def index_page(c: Catalog, engines: dict, pipelines: dict) -> str:
    lines = ["# Catalog", "", "Generated by `linecaster docs` from the catalog's entries and the "
             "engines' and pipelines' source.", ""]
    if c.recipes:
        lines += ["## 🍳 Recipes", "", *_table(("Recipe", "Pipeline", "Support"), [
            (f"[`{rid}`](recipes/{rid}.md)", f"`{r.pipeline}`", r.support) for rid, (_, r) in sorted(c.recipes.items())])]
    if pipelines:
        lines += ["## 🧩 Pipelines", "", *_table(("Pipeline", "Slots"), [
            (f"[`{pid}`](pipelines/{pid}.md)", ", ".join(pl.slots)) for pid, pl in sorted(pipelines.items())])]
    if engines:
        lines += ["## ⚙️ Engines", "", *_table(("Engine", "Step", "Package"), [
            (f"[`{eid}`](engines/{eid}.md)", e.step or "-", f"`{e.package}`") for eid, e in sorted(engines.items())])]
    lines += ["## 🎛️ Presets", ""]
    for title, step, page in SECTIONS:
        ps = sorted(pid for pid, (_, p) in c.presets.items() if p.step == step and p.page_preset == page)
        if not ps:
            continue
        rows = [(f"[`{pid}`]({preset_path(c, pid)})", f"`{c.preset(pid).engine}`",
                 c.model(c.preset(pid).model.id).license if c.preset(pid).model else "-") for pid in ps]
        lines += [f"### {title}", "", *_table(("Preset", "Engine", "License"), rows)]
    if c.conventions_entries:
        lines += ["## 🧭 Conventions", "", *_table(("Conventions", "Format", "Extends"), [
            (f"[`{cid}`](conventions/{cid}.md)", f"`{doc.format}`", f"`{doc.extends}`" if doc.extends else "-")
            for cid, (_, doc) in sorted(c.conventions_entries.items())])]
    if c.policies:
        lines += ["## 🗂️ Rendering policies", "", *_table(("Policy", "Description"), [
            (f"[`{pid}`](policies/{pid}.md)", _md(doc.description.split(". ")[0])) for pid, (_, doc)
            in sorted(c.policies.items())])]
    if c.strategies:
        lines += ["## ✍️ Strategies", "", "Texts are written `literal` (the readings as given) or by a strategy of "
                  "normalizations; lanes are strategies for comparison.", "",
                  *_table(("Strategy", "For", "Normalizations"), [
                      (f"[`{sid}`](strategies/{sid}.md)", doc.use, ", ".join(f"`{n}`" for n in doc.normalizations))
                      for sid, (_, doc) in sorted(c.strategies.items())])]
    if c.comparisons:
        lines += ["## ⚖️ Comparison policies", "", "How two transcriptions of one edition are compared word by word "
                  "(`linecaster transcriptions compare`).", "", *_table(("Policy", "Strategy", "Rendering policy"), [
                      (f"[`{cid}`](comparisons/{cid}.md)", f"`{doc.strategy}`", f"`{doc.rendering}`")
                      for cid, (_, doc) in sorted(c.comparisons.items())])]
    if c.scored_texts:
        lines += ["## 📃 Scored texts", "", "What of a page a benchmark compares: the layers of each side, and what "
                  "is made of them.", "", *_table(("Scored text", "Ground truth", "Output", "Slots"), [
                      (f"[`{tid}`](scored-texts/{tid}.md)", ", ".join(doc.truth), ", ".join(doc.output),
                       ", ".join(doc.slots or ("text", "element", "table", "formula")))
                      for tid, (_, doc) in sorted(c.scored_texts.items())])]
    if c.matchings:
        lines += ["## 🧷 Matchings", "", "How a page's elements of both sides are matched before the scorers of "
                  "elements, tables, formulas and the reading order compare them.", "",
                  *_table(("Matching", "Class"), [(f"[`{mid}`](matchings/{mid}.md)", f"`{doc.class_}`")
                                                  for mid, (_, doc) in sorted(c.matchings.items())])]
    if c.scorers:
        lines += ["## 🎯 Scorers", "", "A benchmark names its scorers or a scoring recipe: linecaster prescribes no "
                  "metric. Each scorer computes one published measure in one slot.", "",
                  *_table(("Scorer", "Slot", "Measure", "Implementation"), [
                      (f"[`{sid}`](scorers/{sid}.md)", doc.slot, _md(doc.metric.name), doc.implementation.kind)
                      for sid, (_, doc) in sorted(c.scorers.items(), key=lambda kv: (kv[1][1].slot, kv[0]))])]
    if c.toolchains:
        lines += ["## 🧰 Toolchains", "", "Programs a machine may lack, pinned so that every machine installs the "
                  "same ones (`linecaster toolchains install ID`); an entry that needs one requires it.", "",
                  *_table(("Toolchain", "Provides", "Platforms", "Installed size"), [
                      (f"[`{tid}`](toolchains/{tid}.md)",
                       ", ".join(f"`{p.name}`" for p in [*doc.provides, *doc.libraries]),
                       ", ".join(doc.platforms), f"{doc.installed_mb:,} MB")
                      for tid, (_, doc) in sorted(c.toolchains.items())])]
    if c.vocabularies:
        lines += ["## 📖 Vocabularies", "", "What the values of a classification scheme mean; the taggers' questions "
                  "are generated from them.", "", *_table(("Scheme", "Values", "Classifies"), [
                      (f"[`{sid}`](vocabularies/{sid}.md)", "open" if doc.open else ", ".join(
                          f"`{v}`" for v in doc.values), ", ".join(doc.targets))
                      for sid, (_, doc) in sorted(c.vocabularies.items())])]
    if c.judgments:
        lines += ["## ⚖️ Judgment tasks", "", "Questions a judge and people answer about many items "
                  "([judgments](../reference/judgments.md)).", "", *_table(("Task", "Target", "Scheme"), [
                      (f"[`{tid}`](judgments/{tid}.md)", doc.target, f"`{doc.scheme}`")
                      for tid, (_, doc) in sorted(c.judgments.items())])]
    if c.check_sets:
        lines += ["## 🔎 Check sets", "", "Truth checks of a ground truth's pages (`linecaster ground-truth check "
                  "--checks ID`).", "", *_table(("Check set", "Checks", "Finds"), [
                      (f"[`{cid}`](checks/{cid}.md)", str(len(doc.checks)),
                       ", ".join(sorted({ch.finds.replace('_', ' ') for ch in doc.checks})))
                      for cid, (_, doc) in sorted(c.check_sets.items())])]
    if c.normalizations:
        lines += ["## 🔤 Normalizations", "", *_table(("Normalization", "For", "Languages"), [
            (f"[`{nid}`](normalizations/{nid}.md)", ", ".join(doc.use), ", ".join(doc.languages) or "-")
            for nid, (_, doc) in sorted(c.normalizations.items())])]
    lines += ["## 📦 Models", "", *_table(("Model", "Upstream", "License"), [
        (f"[`{mid}`](models/{mid}.md)", m.version or "", m.license) for mid, (_, m) in sorted(c.models.items())])]
    return "\n".join(lines)


def pages(c: Catalog, out: str | Path, links: Links | None = None, repo: Path | None = code.REPO) -> dict[str, str]:
    """Every page of the catalog by its path below ``out`` (the catalog's folder of the docs), each with the generated
    header. Engine and pipeline pages need the repository checkout (``repo``); ``links`` default to links relative
    to ``out``."""
    out = Path(out)
    links = links or Links(out, repo)
    engines = code.engines(repo) if repo is not None and repo.exists() else {}
    pipelines = code.pipelines(repo) if repo is not None and repo.exists() else {}
    found = {}
    for pid in c.presets:
        found[preset_path(c, pid)] = preset_page(c, pid)
    for mid in c.models:
        found[f"models/{mid}.md"] = model_page(c, mid, out, links)
    for rid in c.recipes:
        found[f"recipes/{rid}.md"] = recipe_page(c, rid)
    for cid in c.conventions_entries:
        found[f"conventions/{cid}.md"] = conventions_page(c, cid)
    for pid in c.policies:
        found[f"policies/{pid}.md"] = policy_page(c, pid)
    for nid in c.normalizations:
        found[f"normalizations/{nid}.md"] = normalization_page(c, nid)
    for sid in c.strategies:
        found[f"strategies/{sid}.md"] = strategy_page(c, sid)
    for cid in c.comparisons:
        found[f"comparisons/{cid}.md"] = comparison_page(c, cid)
    for tid in c.scored_texts:
        found[f"scored-texts/{tid}.md"] = scored_text_page(c, tid)
    for mid in c.matchings:
        found[f"matchings/{mid}.md"] = matching_page(c, mid)
    for sid in c.vocabularies:
        found[f"vocabularies/{sid}.md"] = vocabulary_page(c, sid)
    for tid in c.judgments:
        found[f"judgments/{tid}.md"] = judgment_page(c, tid)
    for sid in c.scorers:
        found[f"scorers/{sid}.md"] = scorer_page(c, sid)
    for tid in c.toolchains:
        found[f"toolchains/{tid}.md"] = toolchain_page(c, tid)
    for cid in c.check_sets:
        found[f"checks/{cid}.md"] = check_set_page(c, cid)
    for eid, e in engines.items():
        found[f"engines/{eid}.md"] = engine_page(c, e, out, links)
    for pid, pl in pipelines.items():
        found[f"pipelines/{pid}.md"] = pipeline_page(c, pl, out, links)
    found["README.md"] = index_page(c, engines, pipelines)
    return {rel: f"{HEADER}\n{text.rstrip(chr(10))}\n" for rel, text in sorted(found.items())}


def write(c: Catalog, out: str | Path, repo: Path | None = code.REPO) -> list[Path]:
    """Every page, into ``out``; the folders of the kinds are generated and replaced. Engine and pipeline pages
    need the repository checkout (``repo``). ``linecaster docs`` writes these with the rest of the docs
    (``linecaster.docs``)."""
    out = Path(out)
    for comp in KINDS:
        shutil.rmtree(out / comp, ignore_errors=True)
    written = []
    for rel, text in pages(c, out, repo=repo).items():
        path = out / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        written.append(path)
    return written
