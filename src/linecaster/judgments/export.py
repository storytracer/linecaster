"""Exports of a judgment task's items and verdicts, and people's verdicts read back.

* **The review folder** (``review``): ``index.html`` and ``data.js`` (the items, the task and its scheme), the
  images in ``images/``; it opens from the disk in any browser, with no server, and uploads nothing. One card per
  item with the task's views; the scheme's verdicts as buttons with their definitions, one key each; a target with
  two sides shown side by side in the order drawn for the item (``linecaster.engines.judging.order_of``: the task's
  seed and the item's id), the verdict read back through the scheme's mirror. **Blind mode** shows no other verdict
  (the sample's estimate needs verdicts nobody anchored), with ``reveal`` the others after one's own; **check mode**
  shows every verdict with its confidence and reason, and a filter for the items where they disagree. Progress is
  kept in the browser; the download is a ``linecaster.verdict/1`` file (the reviewer's name, the time, the time
  spent, the item's and the task's hashes, the side shown first, the note, the sample's set, stratum and inclusion
  probability).
* **W3C Web Annotation** (``web-annotation.jsonld``): an ``AnnotationPage`` with one ``Annotation`` per verdict
  (motivation ``assessing``; the value a ``TextualBody`` of purpose ``classifying``, a reason or note one of purpose
  ``commenting``; the target the item's image, with its box as a media fragment; ``creator`` the person or the
  software; ``generator`` linecaster), and a small linecaster context for what the model lacks (the item, the task,
  confidence, mode, order shown).
* **Label Studio** (``label-studio/``): the labeling configuration (``config.xml``: the image, the two sides, the
  verdicts as ``Choices``, a note) and the tasks (``tasks.json``; each model verdict a ``prediction`` in check mode,
  none in blind mode; the order shown and the item's hash in the task's data, so that an export reads back).
* **Argilla** (``argilla/``): the dataset's settings (``settings.json``: fields, a ``LabelQuestion`` with the
  verdicts, a ``TextQuestion`` for the note, metadata) and its records (``records.jsonl``, one model verdict as the
  suggestion in check mode).

``import_verdicts`` reads the review tool's files and Label Studio's JSON export back as ``linecaster.verdict/1``
records of annotators of kind ``human``, with the sample's set, stratum and inclusion probability where a draw
record is given; nothing is overwritten.
"""
from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

from linecaster.judgments.records import (CANNOT_TELL, AnnotatorRef, JudgmentItem, Sample, Verdict, by_annotator, read_items,
                                          read_verdicts, resolve_path, write_lines)

FORMATS = ("review", "web-annotation", "label-studio", "argilla")
#: the namespace of the terms the Web Annotation export adds
LC_NS = "https://linecaster.invalid/ns/judgments#"
WA_CONTEXT = ["http://www.w3.org/ns/anno.jsonld",
              {"lc": LC_NS, "item": "lc:item", "itemSha256": "lc:itemSha256", "task": "lc:task",
               "taskSha256": "lc:taskSha256", "confidence": "lc:confidence", "mode": "lc:mode",
               "shownOrder": "lc:shownOrder", "consistent": "lc:consistent", "sample": "lc:sample",
               "probabilities": {"@id": "lc:probabilities", "@type": "@json"}}]


def _sample_rows(sample: str | None) -> tuple[list[dict], dict | None]:
    if not sample:
        return [], None
    from linecaster.data.sampling import read_draw

    return read_draw(sample)


def _image(ref: str, base: Path, out: Path, mode: str, rename: str) -> str:
    path = resolve_path(ref, base)
    if path is None:
        return ref
    if mode == "link":
        import os

        return os.path.relpath(path.resolve(), out.resolve())
    target = out / "images" / f"{rename}{path.suffix.lower()}"
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.exists():
        shutil.copyfile(path, target)
    return f"images/{target.name}"


def _guide(path: str | None) -> dict | None:
    if not path:
        return None
    raw = Path(path).read_bytes()
    return {"name": Path(path).name, "sha256": "sha256:" + hashlib.sha256(raw).hexdigest(), "text": raw.decode("utf-8")}


def export(items_path: str, verdict_paths: list[str], task_id: str, out: str, sample: str | None = None,
           mode: str = "blind", formats: list[str] | None = None, title: str | None = None, images: str = "copy",
           reveal: bool = False, limit: int | None = None, priority: list[str] | None = None,
           guide: str | None = None) -> dict[str, str]:
    """Write the review folder and the standard formats of a task's items (those of the draw record ``sample``, in
    its review order) with their verdicts into ``out``; returns what was written.

    The review order: check mode by set, each set in the draw's order; blind mode the sets of ``priority`` (default:
    the draw's first set, the disagreements) first, then the rest, each part in the order of the draw's keys, so that
    no run of one stratum tells the judge's verdict and any prefix of a part holds a random sample of each of its
    strata. Blind mode shows neither the set nor the stratum (``import_verdicts`` takes them from the draw).
    ``guide``: a text file (the review's criteria) the tool shows beside the task's rubric, its hash recorded."""
    from linecaster.data.transcription import producer
    from linecaster.engines.judging import keyed, order_of
    from linecaster.judgments.run import task_entry

    task, task_sha, vocabulary = task_entry(task_id)
    base = Path(items_path).resolve().parent
    items = {it.id: it for it in read_items(items_path) if it.task == task_id}
    verdicts = [v for v in read_verdicts(verdict_paths) if v.task == task_id]
    rows, manifest = _sample_rows(sample)
    if rows:
        set_order = [s["name"] for s in manifest["sets"]]
        if mode == "blind":            # a run of one stratum would tell the judge's verdict: the priority sets first
            first = set(priority or set_order[:1])        # (the disagreements), interleaved by the draw's keys
            rows = sorted(rows, key=lambda r: (r["set"] not in first, r["order_key"], r["item_id"]))
        else:
            rows = sorted(rows, key=lambda r: (set_order.index(r["set"]), r["position"]))
        missing = [r["item_id"] for r in rows if r["item_id"] not in items]
        if missing:
            raise ValueError(f"the draw names items the items file lacks: {missing[:5]}")
        chosen = [(items[r["item_id"]], r) for r in rows]
    else:
        chosen = [(it, None) for it in items.values()]
    if limit:
        chosen = chosen[:limit]
    out_p = Path(out)
    out_p.mkdir(parents=True, exist_ok=True)
    ann = by_annotator(verdicts)
    formats = list(formats or FORMATS)
    written: dict[str, str] = {}
    draw_id = manifest["record"]["sha256"] if manifest else None
    entries = []
    for it, row in chosen:
        name = hashlib.sha256(f"{task_id}\t{it.id}".encode()).hexdigest()[:16]
        imgs = {k: _image(ref, base, out_p, images, f"{name}-{k}") for k, ref in it.images.items()}
        its_verdicts = [{"annotator": a, "kind": v[it.id].annotator.kind, "value": v[it.id].value,
                         "confidence": v[it.id].confidence, "reason": v[it.id].reason or v[it.id].note}
                        for a, v in sorted(ann.items()) if it.id in v]
        vals = {x["value"] for x in its_verdicts if x["value"] is not None}
        e = {"id": it.id, "sha256": it.sha256, "cluster": it.cluster, "images": imgs, "texts": it.texts,
             "context": it.context.model_dump() if it.context else None, "order": order_of(task, it.id),
             "box": it.box}
        if row is not None and mode == "check":     # blind: the stratum would tell the judge's verdict; the
            e.update(set=row["set"], stratum=row["stratum"], pi=round(row["probability"], 6))   # import adds it
        if mode == "check" or reveal:
            e.update(verdicts=its_verdicts, disagree=len(vals) > 1)
        entries.append(e)
    scheme_values = []
    for key, value in keyed(vocabulary).items():
        t = vocabulary.values.get(value)
        scheme_values.append({"value": value, "key": "0" if value == CANNOT_TELL else key,
                              "definition": t.definition if t else "what is shown does not let you decide",
                              "counts": t.counts if t else [], "does_not_count": t.does_not_count if t else []})
    content_id = hashlib.sha256(json.dumps([task_sha, mode, [e["id"] for e in entries]]).encode()).hexdigest()[:16]
    data = {"schema": "linecaster.review/1", "id": content_id, "linecaster": producer(),
            "title": title or f"{task.description} ({len(entries)} items, {mode})", "mode": mode, "reveal": reveal,
            "sample": draw_id,
            "guide": _guide(guide),
            "task": {"id": task_id, "sha256": task_sha, "description": task.description, "target": task.target,
                     "sided": task.sided, "sides": task.sides.model_dump(), "views": task.views,
                     "rubric": task.rubric, "order": task.order, "seed": task.seed},
            "scheme": {"id": vocabulary.scheme, "values": scheme_values, "mirror": vocabulary.mirror},
            "items": entries}
    if "review" in formats:
        (out_p / "data.js").write_text("window.REVIEW = " + json.dumps(data, ensure_ascii=False, indent=0) + ";\n",
                                       encoding="utf-8")
        html = (Path(__file__).parent / "review.html").read_text(encoding="utf-8")
        (out_p / "index.html").write_text(html, encoding="utf-8")
        written["review"] = str(out_p / "index.html")
    item_of = {e["id"]: e for e in entries}
    chosen_verdicts = [v for v in verdicts if v.item in item_of]
    if "web-annotation" in formats:
        page = web_annotation(chosen_verdicts, item_of, task_id, producer())
        (out_p / "web-annotation.jsonld").write_text(json.dumps(page, ensure_ascii=False, indent=1) + "\n",
                                                     encoding="utf-8")
        written["web-annotation"] = str(out_p / "web-annotation.jsonld")
    if "label-studio" in formats:
        written["label-studio"] = label_studio(out_p / "label-studio", data, chosen_verdicts, mode)
    if "argilla" in formats:
        written["argilla"] = argilla(out_p / "argilla", data, chosen_verdicts, mode)
    (out_p / "README.md").write_text(_readme(data, written), encoding="utf-8")
    return written


def _readme(data: dict, written: dict) -> str:
    t = data["task"]
    return (f"# {data['title']}\n\nTask `{t['id']}` ({t['sha256']}), {len(data['items'])} items, {data['mode']} mode. "
            f"Written by linecaster {data['linecaster']}.\n\n"
            "- `index.html`: the review tool; open it in a browser (no server). Keys: 1-9 verdicts, 0 cannot tell, "
            "arrows to move, n note, p page or crop, z zoom, d download. Progress is kept in the browser; "
            "the download is the verdict file (`linecaster.verdict/1`), read back with `linecaster judgments import`.\n"
            "- `web-annotation.jsonld`: every verdict as a W3C Web Annotation (an `AnnotationPage`).\n"
            "- `label-studio/`: `config.xml` (Settings > Labeling Interface > Code) and `tasks.json` (Import); the "
            "images are referenced as `images/...`: serve this folder (local files storage) or rewrite the paths. "
            "Read an export back with `linecaster judgments import EXPORT.json --items ...`.\n"
            "- `argilla/`: `settings.json` (the dataset's fields, questions and metadata) and `records.jsonl` "
            "(`rg.Dataset(...).records.log(records)`); image fields are paths relative to this folder.\n")


def web_annotation(verdicts: list[Verdict], items: dict[str, dict], task_id: str, generator: str) -> dict:
    """The verdicts as a W3C Web Annotation ``AnnotationPage``."""
    out = []
    for v in verdicts:
        it = items[v.item]
        src = it["images"].get("page") or it["images"].get("crop")
        target: dict = {"type": "SpecificResource", "source": {"id": src, "type": "Image"}}
        if it.get("box") and it["images"].get("page"):
            x, y, w, h = (round(c) for c in it["box"])
            target["selector"] = {"type": "FragmentSelector", "conformsTo": "http://www.w3.org/TR/media-frags/",
                                  "value": f"xywh={x},{y},{w},{h}"}
        body = [{"type": "TextualBody", "purpose": "classifying", "value": v.value if v.value is not None else ""}]
        comment = v.reason or v.note
        if comment:
            body.append({"type": "TextualBody", "purpose": "commenting", "value": comment})
        person = v.annotator.kind == "human"
        ident = hashlib.sha256(f"{v.task}\t{v.item}\t{v.annotator.name}\t{v.created}".encode()).hexdigest()[:24]
        a = {"id": f"urn:linecaster:verdict:{ident}", "type": "Annotation", "motivation": "assessing",
             "body": body, "target": target,
             "creator": {"type": "Person" if person else "Software", "name": v.annotator.name,
                         **({"id": f"urn:linecaster:preset:{v.annotator.preset}"} if v.annotator.preset else {})},
             "generator": {"type": "Software", "name": f"linecaster {generator}"},
             "item": v.item, "itemSha256": v.item_sha256 or it.get("sha256"), "task": v.task,
             "taskSha256": v.task_sha256}
        if v.created:
            a["created"] = v.created
        for k, field in (("confidence", "confidence"), ("mode", "mode"), ("shownOrder", "shown_order"),
                         ("consistent", "consistent"), ("probabilities", "probabilities")):
            if getattr(v, field) is not None:
                a[k] = getattr(v, field)
        out.append(a)
    return {"@context": WA_CONTEXT, "type": "AnnotationPage", "label": f"verdicts of task {task_id}",
            "items": out}


def _sides_shown(e: dict) -> tuple[str, str]:
    t = e["texts"] or {}
    return (t.get("b", ""), t.get("a", "")) if e["order"] == "ba" else (t.get("a", ""), t.get("b", ""))


def label_studio(out: Path, data: dict, verdicts: list[Verdict], mode: str) -> str:
    """Label Studio's labeling configuration and tasks."""
    from xml.sax.saxutils import quoteattr

    out.mkdir(parents=True, exist_ok=True)
    t = data["task"]
    sided = t["sided"]
    parts = ['<View>', '  <Image name="image" value="$image" zoom="true"/>']
    if sided:
        parts += ['  <View style="display:grid;grid-template-columns:1fr 1fr;gap:1em">',
                  f'    <View><Header value={quoteattr(t["sides"]["a"])}/><Text name="a" value="$a"/></View>',
                  f'    <View><Header value={quoteattr(t["sides"]["b"])}/><Text name="b" value="$b"/></View>',
                  '  </View>']
        if t["target"] == "difference":
            parts.append('  <Text name="context" value="$context"/>')
    elif any((e["texts"] or {}).get("text") for e in data["items"]):
        parts.append('  <Text name="text" value="$text"/>')
    parts.append('  <Choices name="verdict" toName="image" choice="single" required="true" showInline="false">')
    for v in data["scheme"]["values"]:
        parts.append(f'    <Choice value={quoteattr(v["value"])} hint={quoteattr(v["definition"])}/>')
    parts += ['  </Choices>', '  <TextArea name="note" toName="image" rows="2" placeholder="note (optional)"/>',
              '</View>']
    (out / "config.xml").write_text("\n".join(parts) + "\n", encoding="utf-8")
    by_item: dict[str, list[Verdict]] = {}
    for v in verdicts:
        by_item.setdefault(v.item, []).append(v)
    mirror = data["scheme"]["mirror"]
    tasks = []
    for e in data["items"]:
        a, b = _sides_shown(e)
        d = {"image": "../" + (e["images"].get("crop") or e["images"].get("page") or ""), "item_id": e["id"],
             "item_sha256": e["sha256"], "task": t["id"], "task_sha256": t["sha256"], "order": e["order"]}
        if sided:
            d.update(a=a or "(nothing)", b=b or "(nothing)")
            if e.get("context"):
                d["context"] = f"{e['context']['before']} [[{a} | {b}]] {e['context']['after']}"
        elif (e["texts"] or {}).get("text") is not None:
            d["text"] = e["texts"]["text"]
        if e.get("set"):
            d.update(set=e["set"], stratum=e["stratum"], pi=e["pi"])
        task: dict = {"data": d}
        if mode == "check":
            task["predictions"] = [
                {"model_version": v.annotator.name, "score": v.confidence,
                 "result": [{"from_name": "verdict", "to_name": "image", "type": "choices",
                             "value": {"choices": [mirror.get(v.value, v.value) if e["order"] == "ba" else v.value]}}]}
                for v in by_item.get(e["id"], []) if v.value is not None and v.annotator.kind != "human"]
        tasks.append(task)
    (out / "tasks.json").write_text(json.dumps(tasks, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return str(out)


def argilla(out: Path, data: dict, verdicts: list[Verdict], mode: str) -> str:
    """Argilla's dataset settings and records."""
    out.mkdir(parents=True, exist_ok=True)
    t = data["task"]
    fields = [{"name": "image", "type": "image", "title": "the page image"}]
    if t["sided"]:
        fields += [{"name": "a", "type": "text", "title": t["sides"]["a"]},
                   {"name": "b", "type": "text", "title": t["sides"]["b"]}]
        if t["target"] == "difference":
            fields.append({"name": "context", "type": "text", "title": "context"})
    else:
        fields.append({"name": "text", "type": "text", "title": "text"})
    settings = {"guidelines": t["description"] + ("\n\n" + "\n".join(f"- {r}" for r in t["rubric"])
                                                  if t["rubric"] else ""),
                "fields": fields,
                "questions": [{"name": "verdict", "type": "label_selection", "required": True,
                               "labels": {v["value"]: v["value"] for v in data["scheme"]["values"]},
                               "description": "; ".join(f"{v['value']}: {v['definition']}"
                                                        for v in data["scheme"]["values"])},
                              {"name": "note", "type": "text", "required": False}],
                "metadata": [{"name": n, "type": "terms"} for n in ("item_id", "order", "stratum", "set")]}
    (out / "settings.json").write_text(json.dumps(settings, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    first_model: dict[str, Verdict] = {}
    for v in verdicts:
        if v.annotator.kind != "human" and v.value is not None and v.item not in first_model:
            first_model[v.item] = v
    mirror = data["scheme"]["mirror"]
    with open(out / "records.jsonl", "w", encoding="utf-8") as f:
        for e in data["items"]:
            a, b = _sides_shown(e)
            fields_v = {"image": "../" + (e["images"].get("crop") or e["images"].get("page") or "")}
            if t["sided"]:
                fields_v.update(a=a or "(nothing)", b=b or "(nothing)")
                if e.get("context"):
                    fields_v["context"] = f"{e['context']['before']} [[{a} | {b}]] {e['context']['after']}"
            else:
                fields_v["text"] = (e["texts"] or {}).get("text", "")
            rec = {"id": e["id"], "fields": fields_v,
                   "metadata": {"item_id": e["id"], "order": e["order"], "stratum": e.get("stratum"),
                                "set": e.get("set")}}
            s = first_model.get(e["id"])
            if mode == "check" and s is not None:
                rec["suggestions"] = [{"question_name": "verdict", "agent": s.annotator.name, "type": "model",
                                       "score": s.confidence,
                                       "value": mirror.get(s.value, s.value) if e["order"] == "ba" else s.value}]
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return str(out)


def import_verdicts(files: list[str], out: str, items: str | None = None, sample: str | None = None,
                    reviewer: str | None = None) -> int:
    """People's verdicts (the review tool's files, Label Studio JSON exports) as ``linecaster.verdict/1`` records of
    kind ``human`` in ``out``; returns their number. With ``items`` the items' hashes are checked; with ``sample``
    each verdict's sample (set, stratum, inclusion probability) is taken from the draw record."""
    from linecaster.data.transcription import producer

    known = {(it.task, it.id): it for it in read_items(items)} if items else {}
    rows, manifest = _sample_rows(sample)
    in_draw = {r["item_id"]: r for r in rows}
    got: list[Verdict] = []
    for path in files:
        text = Path(path).read_text(encoding="utf-8").strip()
        if text.startswith("["):
            got += _from_label_studio(json.loads(text), reviewer)
        else:
            got += read_verdicts([path])
    for v in got:
        if v.annotator.kind != "human":
            raise ValueError(f"{v.item}: a verdict of kind {v.annotator.kind} among people's verdicts")
        if reviewer and v.annotator.name in ("anonymous", ""):
            v.annotator.name = reviewer
        v.annotator.linecaster = v.annotator.linecaster or producer()
        it = known.get((v.task, v.item))
        if known and it is None:
            raise ValueError(f"verdict on item {v.item} of task {v.task}: no such item in {items}")
        if it is not None and v.item_sha256 and v.item_sha256 != it.sha256:
            raise ValueError(f"item {v.item}: the verdict was given on other content ({v.item_sha256}) than the "
                             f"items hold ({it.sha256})")
        r = in_draw.get(v.item)
        if r is not None:
            v.sample = Sample(draw=manifest["record"]["sha256"], set=r["set"], stratum=r["stratum"],
                              pi=r["probability"])
    write_lines(out, got)
    return len(got)


def _from_label_studio(tasks: list[dict], reviewer: str | None) -> list[Verdict]:
    """A Label Studio JSON export's annotations as verdicts (the order shown read back through the scheme's
    mirror)."""
    from linecaster.judgments.run import task_entry

    out = []
    mirrors: dict[str, dict] = {}
    for t in tasks:
        d = t.get("data") or {}
        task_id = d.get("task")
        if not task_id:
            raise ValueError("a Label Studio task without the linecaster task in its data (exported by linecaster?)")
        if task_id not in mirrors:
            mirrors[task_id] = task_entry(task_id)[2].mirror
        for a in t.get("annotations") or []:
            if a.get("was_cancelled"):
                continue
            value = note = None
            for r in a.get("result") or []:
                if r.get("from_name") == "verdict":
                    value = (r.get("value") or {}).get("choices", [None])[0]
                elif r.get("from_name") == "note":
                    note = " ".join((r.get("value") or {}).get("text") or []) or None
            if value is None:
                continue
            if d.get("order") == "ba":
                value = mirrors[task_id].get(value, value)
            who = reviewer or f"label-studio-user-{a.get('completed_by')}"
            out.append(Verdict(item=d["item_id"], item_sha256=d.get("item_sha256"), task=task_id,
                               task_sha256=d.get("task_sha256"), annotator=AnnotatorRef(kind="human", name=who),
                               value=value, mode="check" if t.get("predictions") else "blind",
                               shown_order=d.get("order"), note=note,
                               created=a.get("created_at"), lead_time_s=a.get("lead_time")))
    return out
