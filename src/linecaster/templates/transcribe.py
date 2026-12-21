r"""Page images to text, by the models you pick from the catalog's presets (`linecaster presets list`). What
--recognition names decides the pipeline:

* **a vision-language model** (a chat preset, or a model's Hugging Face id) reads the whole page, or with a --layout
  preset each region the layout finds. Each task starts vLLM for the model (``VLMServer``) unless
  --recognition-endpoint names a running server.
* **a line recognizer** reads line by line: pick --layout (a layout model, or `single-region` for the page as one
  region) and --lines with it, optionally --tables and --formulas.
* **a page engine** reads the whole page too: a vendor's package (Indra OCR), one attached to a vLLM server (Surya
  OCR, OXR), or a client of a vendor's page pipeline behind its own HTTP API (Falcon-OCR). Each task starts the
  service the preset names (``VendorServer``: ``vllm serve`` on the pinned checkpoint, or the vendor image's
  entrypoint) unless --recognition-endpoint names a running one.

After either, the rule-based steps, each a preset too: headings (--hierarchy), paragraphs (--paragraphs; without
one the page stays as laid out) and the page's document (--document); they need the regions and lines a line
recognizer's steps or a grounding model give. Page records in OUT/pages; with --files per-page files in the
--formats asked for (`<item>/<page><suffix>.<ext>`, or with --naming flat `<page><suffix>.<ext>` in one folder;
--suffix SUFFIX, e.g. `.paddle`), written literally or by a --strategy: md and txt from the page's text (a
vision-language model's Markdown as it gave it) or its document, html and json from its document; with --item-texts
one file per item and --text (an item stage: the item's paragraphs and document made for the item as one, written by
each text's transcription strategy). Nothing is normalized unless a strategy is named. The script's environment has
Every engine runs in its own package's environment, behind a server each task starts for itself, so presets of
any engine packages combine; --endpoint names a server that runs already.

    linecaster transcribe IMAGES OUT --recognition lightonocr-2-1b                # vLLM here, else built by uv
    linecaster transcribe IMAGES OUT --recognition dots-ocr --recognition-endpoint http://127.0.0.1:8000/v1
    linecaster transcribe IMAGES OUT --layout pp-doclayoutv3 --recognition minicpm-ocr-1.0   # region by region
    ... --files OUT/files --formats md          # the model's Markdown, a file per page
    linecaster transcribe IMAGES OUT --layout pp-doclayoutv3 --lines pp-ocrv6-medium-det \
        --recognition paddlex-ppocrv6-medium                                              # a model for each step
    ... --recognition tesseract-best-latin --tables slanet-plus
    ... --hierarchy ratios --paragraphs unicode-paragraphs --document linked-document
    ... --item-texts OUT/texts --paragraphs unicode-paragraphs --document linked-document \
        --text literal:txt --text latin-historic+flow+unicode-marks:md     # texts by named strategies
    ... --set recognition.batch_size=4          # an option over the preset's
    ... --set document.sections=true            # also for the rule-based steps
    ... --set "recognition.repair_max_tokens=[8192, 12288]"   # a model's repair passes (below); =0: off
    ... --set recognition.max_tokens=6000 --set recognition.temperature=0   # the sampling over the preset's
    ... --no-repetition-detection               # loops run to max_tokens again (below)
    linecaster transcribe IMAGES OUT --recognition indra-ocr                              # a page engine
    ... --recognition oxr-1.0 --gpu-memory-utilization 0.3          # its vLLM's share: tasks that share a GPU
    ... --recognition falcon-ocr --recognition-endpoint http://127.0.0.1:8000             # its service runs already
    ... --files OUT/files --formats md,html,json --naming flat --suffix .paddle --furniture   # <page>.paddle.md, ...
    linecaster transcribe IMAGES OUT --recipe kraken-ppocrv6-medium-doclayoutv3   # a recipe fills the slots
    linecaster transcribe OUT2 --pages OUT/pages --repair-only --recognition lightonocr-3-0.8b
                                                # the repair pass over page records written before
    linecaster transcribe OUT2 --pages IMPORTED/pages --transcription ocr_original \
        --paragraphs unicode-paragraphs --document linked-document \
        --files OUT2/files --formats md --strategy latin-historic+unicode-marks+flow
                                                # no model: the rule-based steps on an imported text
    linecaster transcribe serve --layout pp-doclayoutv3 ...    # linecaster serve with the presets named
    linecaster transcribe ray start --head --num-gpus 8        # then --on ray --tasks 64
    ... --on hf-jobs --namespace NS --commit <sha> --tasks 64

``linecaster.execution.run`` has the options every pipeline shares; ``--recipe`` fills the slots.

**Page engines.** A vendor's service runs inside the vendor's image (the preset's ``serve.image``): the pipeline
runs there too, in its own uv environment, and the service in the image's own environments (``VendorServer`` leaves
the pipeline's out of its environment). Its entrypoint listens on the image's ports, so one task per machine starts
it; more tasks share one service with --recognition-endpoint. The vLLM an engine package attaches to (Surya,
GLM-OCR, PaddleOCR-VL, OXR) listens on a free port of its task, like every other server, and takes the share of the
GPU's memory its preset names unless --gpu-memory-utilization gives another (tasks that share a GPU). On HF Jobs the Job's image is the preset's
``serve.image`` unless --image is given; it needs uv (the vLLM images have it, the Falcon-OCR image does
not).

**Vision-language models.** The server is vLLM at the preset's release (linecaster's ``VLLM_VERSION`` unless the preset names another): the one on ``PATH`` or in the image when it is that
release (``--server-env auto``, the default: vLLM's image at linecaster's pin serves every preset on it), else in an
environment uv builds once per machine (``--server-env uv`` always; ``path`` takes the one there, whatever it is).

--recognition takes a chat preset of the catalog (``linecaster presets list``; ``id``) or a Hugging Face
id (that model's page preset, with --layout its region preset where it has one). On HF Jobs the server runs
in the Job's image: the one the preset was validated with (its ``serve.image``) unless --image is given. It
has ``uv``, Python 3.12 and ``vllm`` on PATH, so the pipeline runs in the uv environment the executor builds
(linecaster alone for page presets; with --layout also linecaster-paddlex for the layout model), and
``VLMServer`` starts the image's own server. Region reading starts it outside that environment (``outside_venv``), so neither the image's Python nor its CUDA libraries see the pipeline's
packages. vLLM takes --gpu-memory-utilization of the GPU (0.8, linecaster's default); with --layout the layout server loads into the rest after vLLM's memory profiling. Each task's server
listens on a free port of its own; two runs on one machine need a GPU each (``CUDA_VISIBLE_DEVICES``). vLLM starts
with ``VLLM_USE_FLASHINFER_SAMPLER=0`` on every machine (``VLMServer``).

--set STEP.OPTION=VALUE sets an option over the preset's: for --recognition the chat engine's ``max_tokens``,
``temperature``, ``top_p``, ``repair_max_tokens``, ``repair_temperature`` and ``repetition_detection``
(``linecaster.engines.chat.ChatAdapter``), for --layout the layout engine's options. They go into the run record and
change its ``pipeline_sha256``.

vLLM's repetition detection is on by default for presets served by vLLM 0.17.0 or later (patterns of 8 to 100 tokens
repeated 16 times): a completion that loops ends early with ``finish_reason`` ``repetition`` (stat
``finish_repetition``) and is not repaired, instead of running to ``max_tokens`` and through the repair passes.
--no-repetition-detection (``--set recognition.repetition_detection=false``) turns it off. Presets on an older vLLM run
without it, and asking for it there is refused: those servers would ignore it.

The repair pass (``--set recognition.repair_max_tokens=N``, N larger than the preset's ``max_tokens``; page presets
only): a page whose completion stopped at ``max_tokens`` is sent again right away, the same image, prompt and
``top_p``, with ``max_tokens`` N (at most the served context minus the page's prompt) and temperature
``repair_temperature`` (0.1); with a list of rising caps (``[8192, 12288]``), each repair that stops at its cap is
sent again with the next. The page keeps the first completion that finished (``stop``), its first one otherwise, and
its transcription records every pass as a raw output (``outputs``: its ``pass``, and ``kept`` for the one kept). The procedure is the reference
script's (uv-scripts/ocr ``lighton-ocr3-saturate.py`` at e2b0aa5), which suggests 8192 for LightOnOCR-3;
``lightonocr-3-0.8b`` repairs at 8192 and then 12288 (twice and three times its 4096), since dense tables needed
up to about 9,000 tokens. A page that
stops at ``max_tokens`` is often a repetition loop, which a repair does not end, but a dense table can simply need
more tokens and then finishes; the repair adds the second requests' tokens to the run (NOTES.md has the trials). A
page whose prompt leaves no more room in the context than the first request had gets no repair (stat
``repair_skipped``); a run warns at the start when N plus a page's largest prompt exceeds the context. With --repair-only (and --pages, page records of an earlier run of
the same model) only the repair requests are sent: for the pages that stopped at ``max_tokens`` and have no repair
yet; every other page is written as it was read.
"""
from linecaster.backends import Chat
from linecaster.components.items import ItemAssembler
from linecaster.components.composites.modular_transcriber import ModularTranscriber
from linecaster.components.document import DocumentComposer
from linecaster.components.hierarchy import HierarchyDetector
from linecaster.components.paragraphs import ParagraphBuilder
from linecaster.components.layout.layout_detector import LayoutDetector
from linecaster.components.lines.line_detector import LineDetector
from linecaster.components.formulas.formula_recognizer import FormulaRecognizer
from linecaster.components.recognition.line_recognizer import LineRecognizer
from linecaster.components.recognition.page_recognizer import PageRecognizer, RegionRecognizer
from linecaster.components.servers.serve import VLMServer
from linecaster.components.servers.service import VendorServer
from linecaster.components.tables.table_recognizer import TableRecognizer
from linecaster.components.writers.files import PAGE_FILE_EXTENSIONS, PageFileWriter
from linecaster.components.writers.items import ItemDocumentWriter, ItemTextWriter, parse_texts
from linecaster.engines.chat import ENGINE as CHAT_ENGINE, preset_ref
from linecaster.errors import PipelineConfigError
from linecaster.execution import run

STEPS = ("layout", "lines", "recognition", "tables", "formulas")
#: the rule-based steps, each a slot (a preset; none: the step does not run)
RULE_SLOTS = ("hierarchy", "paragraphs", "document")
#: --naming: where per-page files go (a folder per item, or one folder)
NAMING = {"item": {"bucket_by_item": True}, "flat": {"bucket_by_item": False}}
#: the requests in flight when --window leaves them open: per served step, and at a vision-language model's server
WINDOW, VLM_WINDOW = 32, 48


def options(ap):
    ap.add_argument("--recognition", help="what reads the text (needed): a vision-language model (a chat preset's "
                                          "id or a model's Hugging Face id) or a line recognition preset")
    ap.add_argument("--layout", help="layout preset: needed with a line recognizer (single-region: the page is one "
                                     "region); with a vision-language model, the model reads each region")
    ap.add_argument("--lines", help="line detection preset (needed with a line recognizer)")
    ap.add_argument("--tables", help="table preset (reads the layout's table regions)")
    ap.add_argument("--formulas", help="formula preset (reads the layout's formula regions; without, they are read "
                                       "as text)")
    ap.add_argument("--direction", choices=["horizontal-lr", "horizontal-rl", "vertical-rl", "vertical-lr"],
                    help="the pages' writing direction the line assigner orders rows in (default: each region's "
                         "recorded direction, else horizontal-lr); a layout model without learned order takes its "
                         "own option (--set layout.direction=...)")
    ap.add_argument("--hierarchy", help="hierarchy preset: headings and their levels, initials (e.g. ratios)")
    ap.add_argument("--paragraphs", help="paragraphs preset: the text regions as running text, in paragraphs "
                                            "(e.g. unicode-paragraphs; none: the page stays as laid out)")
    ap.add_argument("--document", help="document preset: the page's document, for md, txt, html and json "
                                          "(e.g. linked-document)")
    ap.add_argument("--transcription", default="ocr_new", metavar="NAME",
                    help="--pages without --recognition: the transcription of the page records the rule-based steps "
                         "work on and the files are written from (default ocr_new; an import's, e.g. ocr_original)")
    ap.add_argument("--set", action="append", default=[], metavar="STEP.OPTION=VALUE",
                    help="an engine option over the preset's, e.g. recognition.batch_size=4; repeatable")
    ap.add_argument("--files", metavar="DIR", help="per-page files here, one per format (--formats, --naming, "
                                                   "--suffix); none for a page a component failed on (OUT/rejects lists it)")
    ap.add_argument("--formats", default="hocr,alto,page,txt,md,json",
                    help=f"formats for --files, comma-separated: {', '.join(PAGE_FILE_EXTENSIONS)}")
    ap.add_argument("--naming", choices=list(NAMING), default="item",
                    help="--files names: item, <item>/<page><suffix>.<ext>; flat, <page><suffix>.<ext> in one folder")
    ap.add_argument("--suffix", default="", metavar="SUFFIX",
                    help="--files: added to each file's stem, before the extension (e.g. .paddle: <page>.paddle.md)")
    ap.add_argument("--furniture", action="store_true",
                    help="--files: keep page headers and footers in md, txt and html (by default they are left out)")
    ap.add_argument("--policy", default="page-layers", metavar="ID",
                    help="the rendering policy (a catalog policy) the documents, files and texts are rendered "
                         "under: which content roles are body, furniture, notes or nowhere")
    ap.add_argument("--strategy", default="literal",
                    help="the transcription strategy the page files' md, txt, html and json are written by: literal "
                         "(the default: as read), a catalog strategy, or normalizations joined by +")
    ap.add_argument("--item-texts", metavar="DIR",
                    help="per-item texts, one file per item and --text (<strategy>/<item>.<ext>) and JSON Lines "
                         "(<strategy>.<format>/<rank>.jsonl.gz), from the item's document (needs --document)")
    ap.add_argument("--text", action="append", default=[], metavar="STRATEGY:FORMAT",
                    help="an item text (--item-texts): a transcription strategy (literal, a catalog strategy, or "
                         "normalizations joined by +) and a format (md, txt, html, json); repeatable; default "
                         "literal:txt")
    ap.add_argument("--window", type=int, default=None,
                    help=f"requests in flight: pages per served step (default {WINDOW}), or requests at a "
                         f"vision-language model's server (default {VLM_WINDOW})")
    ap.add_argument("--endpoint-for", action="append", default=[], metavar="STEP=URL",
                    help="a different server for one step")
    vlm = ap.add_argument_group("vision-language models")
    vlm.add_argument("--recognition-endpoint",
                     help="a running server for the model: an OpenAI-compatible one (.../v1), or a page engine's "
                          "service (its base URL)")
    vlm.add_argument("--boot-timeout", type=int, default=1800,
                     help="seconds a page engine's service may take to start")
    vlm.add_argument("--gpu-memory-utilization", type=float, default=None)
    vlm.add_argument("--no-speculative", action="store_true", help="plain decoding where the spec has a draft")
    vlm.add_argument("--initial-window", type=int, default=8)
    vlm.add_argument("--layout-window", type=int, default=16, help="pages in flight at the layout server")
    vlm.add_argument("--read-timeout", type=float, default=1800.0, help="seconds per request")
    vlm.add_argument("--no-repetition-detection", action="store_true",
                     help="turn off vLLM's repetition detection, on by default where the preset's vLLM takes it (a "
                          "looping completion then runs to max_tokens and through the repair passes); --set "
                          "recognition.repetition_detection.FIELD=N sets one of min_pattern_size, max_pattern_size, "
                          "min_count")
    vlm.add_argument("--repair-only", action="store_true",
                     help="with --pages: send only the repair pass (--set recognition.repair_max_tokens=N) for the "
                          "pages that stopped at max_tokens and have none yet; the others are written unchanged")


def reader(a) -> str:
    """What --recognition names: ``"vlm"`` (a chat preset, or a Hugging Face id, which has a slash: a
    vision-language model reads pages or regions itself), ``"page"`` (a page engine's preset) or ``"lines"`` (a
    line recognizer reads the lines the steps before it find)."""
    from linecaster.catalog.registry import catalog, entry_id

    if not a.recognition:
        return "lines"
    c = catalog()
    pid = entry_id(a.recognition, "preset")
    if pid not in c.presets:
        return "vlm" if "/" in a.recognition else "lines"
    preset = c.preset(pid)
    if preset.engine == CHAT_ENGINE:
        return "vlm"
    return "page" if preset.page_preset else "lines"


def reads_pages(a) -> bool:
    """Whether a vision-language model reads the pages (``reader``)."""
    return reader(a) == "vlm"


def chosen(a) -> dict[str, str]:
    """The model steps picked, each with its preset; a vision-language model itself is not one of them (it runs on
    the ``Chat`` backend), only the layout model that finds its regions."""
    if reads_pages(a):
        return {"layout": a.layout} if a.layout else {}
    if reader(a) == "page":
        return {"recognition": a.recognition}
    picks = {"layout": a.layout, "lines": a.lines, "recognition": a.recognition, "tables": a.tables,
             "formulas": a.formulas}
    return {step: preset for step, preset in picks.items() if preset}


def sets(a) -> dict[str, dict]:
    """``--set`` by step: the model steps picked and the rule-based ones; for a vision-language model
    ``recognition`` holds the chat engine's options, and --no-repetition-detection is
    ``recognition.repetition_detection=false`` unless --set gives it."""
    steps = [*chosen(a), *(s for s in RULE_SLOTS if getattr(a, s))]
    if not reads_pages(a):
        return run.overrides(a.set, steps=steps)
    out = run.overrides(a.set, steps=["recognition", *steps])
    if getattr(a, "no_repetition_detection", False):
        rec = out.setdefault("recognition", {})
        if "repetition_detection" not in rec:
            rec["repetition_detection"] = False
    return out


def models(a) -> list[dict]:
    over = sets(a)
    found = [{"name": step, "preset": preset, **({"overrides": over[step]} if step in over else {})}
             for step, preset in chosen(a).items()]
    if reader(a) == "page" and a.recognition_endpoint:           # a service that runs already: the engine asks there
        found[0]["overrides"] = {**found[0].get("overrides", {}), "endpoint": a.recognition_endpoint}
    return found


def after_recognition(a, over: dict) -> list:
    """What follows recognition, whoever read the text: the rule-based steps picked, the page files, the page
    records and, with --item-texts, the item stage."""
    if a.item_texts and not a.document:
        raise PipelineConfigError("transcribe: --item-texts writes the item's document; pick --document (e.g. "
                                  "linked-document)")
    texts = parse_texts(a.text or ["literal:txt"]) if a.item_texts else ()
    formats = tuple(a.formats.split(","))
    unknown = sorted(set(formats) - set(PAGE_FILE_EXTENSIONS))
    if unknown:
        raise PipelineConfigError(f"transcribe: unknown --formats {unknown}; choose from "
                                  f"{', '.join(PAGE_FILE_EXTENSIONS)}")
    name = a.transcription
    return [
        *([HierarchyDetector(a.hierarchy, name, options=over.get("hierarchy"))] if a.hierarchy else []),
        *([ParagraphBuilder(a.paragraphs, name, options=over.get("paragraphs"))] if a.paragraphs else []),
        *([DocumentComposer(a.document, name, options=over.get("document"), policy=a.policy)] if a.document else []),
        # no files for a page a component failed on: OUT/rejects lists it, the page records keep it with its errors
        *([PageFileWriter(a.files, formats=formats, transcription=name, furniture=a.furniture, skip_failed=True,
                          suffix=a.suffix, policy=a.policy, strategy=a.strategy, **NAMING[a.naming])]
          if a.files else []),
        run.pages(a),
        # after the page writers, the item stage: the ItemAssembler gathers each item's pages into an item record; with
        # several tasks the builder cuts here (the pages in item shards, then a stage over whole items)
        *([ItemAssembler(), *([ParagraphBuilder(a.paragraphs, name, unit="item", options=over.get("paragraphs"))]
                       if a.paragraphs else []),
           DocumentComposer(a.document, name, unit="item", options=over.get("document"), policy=a.policy),
           ItemDocumentWriter(a.item_texts, texts=[f"{s}:{f}" for s, f in texts], policy=a.policy),
           ItemTextWriter(a.item_texts, texts=[f"{s}:{f}" for s, f in texts], policy=a.policy)]
          if a.item_texts else []),
    ]


def line_by_line(a, script: str) -> list:
    """A model for each step: layout (or the page as one region), lines, line assignment and a line recognizer,
    then tables and formulas where picked."""
    from linecaster.backends import Served

    missing = [f"--{s}" for s in ("layout", "lines") if not getattr(a, s)]
    if missing:
        raise PipelineConfigError(f"transcribe: {a.recognition} reads lines: pick {' and '.join(missing)} "
                                  "(`linecaster presets list` lists the presets; --layout single-region reads the page "
                                  "as one region)")
    given = [f"--{o.replace('_', '-')}" for o in ("recognition_endpoint", "repair_only", "no_repetition_detection",
                                                  "no_speculative") if getattr(a, o)]
    if given:
        raise PipelineConfigError(f"transcribe: {', '.join(given)} for a vision-language model; {a.recognition} is a "
                                  "line recognizer")
    over = sets(a)
    window = a.window or WINDOW
    b, servers = run.engines(a, models(a), script, window)
    for kv in a.endpoint_for:
        step, url = kv.split("=", 1)
        b[step] = Served(url, model=step, max_window=window)
    return [
        run.reader(a),
        ModularTranscriber(lines=LineDetector(b["lines"]), recognition=LineRecognizer(b["recognition"]),
                           layout=LayoutDetector(b["layout"]), formulas_separately="formulas" in b,
                           direction=a.direction),
        *([TableRecognizer(b["tables"])] if "tables" in b else []),
        *([FormulaRecognizer(b["formulas"])] if "formulas" in b else []),
        *after_recognition(a, over),
        *servers,                                 # last: lives until every page is written
    ]


def by_a_vlm(a, script: str):
    """A vision-language model reads the page (``PageRecognizer``) or, with --layout, each region the layout finds
    (``RegionRecognizer``), on the ``Chat`` backend; returns the components and what a Job needs (the model's image,
    whether the task installs the engine packages)."""
    regions = bool(a.layout)
    given = [f"--{s}" for s in ("lines", "tables", "formulas") if getattr(a, s)]
    if given:
        raise PipelineConfigError(f"transcribe: {a.recognition} is a vision-language model and reads the page "
                                  f"itself: leave out {' and '.join(given)}")
    if a.repair_only and (regions or not a.pages):
        raise PipelineConfigError("transcribe: --repair-only reads page records (--pages OUT/pages) of whole pages, "
                                  "without --layout")
    over = sets(a)
    vlm = Chat(preset_ref(a.recognition, prefer="region" if regions else "page"),
               a.recognition_endpoint or None, max_window=a.window or VLM_WINDOW,
               initial_window=a.initial_window, read_timeout=a.read_timeout,
               overrides=over.get("recognition"))
    spec = vlm.adapter
    if regions != (spec.unit == "region"):
        reads = "regions" if spec.unit == "region" else "whole pages"
        raise PipelineConfigError(f"transcribe: {a.recognition} reads {reads}"
                                  + ("; pick --layout for it" if not regions else "; pick a region preset with --layout"))
    steps = [run.reader(a)]
    servers = []
    if regions:
        b, servers = run.engines(a, models(a), script, a.layout_window)
        steps += [LayoutDetector(b["layout"]), RegionRecognizer(vlm)]
    else:
        steps += [PageRecognizer(vlm, repair_only=a.repair_only)]
    if not a.recognition_endpoint:
        draft = getattr(spec, "draft_model", None)
        extra = [] if a.no_speculative or not draft else spec.speculative_args(draft, spec.draft_revision)
        gmu = a.gpu_memory_utilization if a.gpu_memory_utilization is not None else 0.8
        # last: boots first, so vLLM's memory profiling is done before a layout server loads
        servers.append(VLMServer(spec, gpu_memory_utilization=gmu, extra_args=extra,
                                 outside_venv=regions, server_env=run.server_env(a)))
    return steps + after_recognition(a, over) + servers, {"image": spec.job_image, "engines": regions}


def by_a_page_engine(a, script: str):
    """A page engine reads the whole page (``PageRecognizer`` on the engine, hosted by its package's server), with
    the service its preset names (``VendorServer``) unless --recognition-endpoint names a running one; returns the
    components and what a Job needs (the service's image)."""
    from linecaster.catalog.registry import catalog

    given = [f"--{s}" for s in ("layout", "lines", "tables", "formulas") if getattr(a, s)]
    if given:
        raise PipelineConfigError(f"transcribe: {a.recognition} is a page engine and reads the page itself: leave "
                                  f"out {' and '.join(given)}")
    p = catalog().preset(a.recognition.partition("@")[0])
    b, servers = run.engines(a, models(a), script)
    steps = [run.reader(a), PageRecognizer(b["recognition"])]
    if p.serve is not None and not a.recognition_endpoint:
        # last: the service starts before the engine loads (components warm up as the stream reaches them, the last first)
        servers.append(VendorServer(a.recognition, boot_timeout=a.boot_timeout, server_env=run.server_env(a),
                                    gpu_memory_utilization=a.gpu_memory_utilization))
    return (steps + after_recognition(a, sets(a)) + servers,
            {"image": p.serve.image if p.serve is not None else None, "engines": True})


def rules_only(a, script: str):
    """No model: the rule-based steps picked (hierarchy, paragraphs, document) and the files and texts, on page
    records an import or an earlier run wrote (``--pages``), read without their images: the steps after recognition
    for a text something else read (a library's own OCR, imported with ``linecaster import``)."""
    given = [f"--{o.replace('_', '-')}" for o in ("layout", "lines", "tables", "formulas", "recognition_endpoint",
                                                  "repair_only") if getattr(a, o)]
    if given:
        raise PipelineConfigError(f"transcribe: {', '.join(given)} for a model, and no --recognition names one "
                                  "(without it --pages runs the rule-based steps alone)")
    if not (any(getattr(a, s) for s in RULE_SLOTS) or a.files or a.item_texts):
        raise PipelineConfigError("transcribe: --pages without --recognition runs the rule-based steps on the page "
                                  "records: pick --hierarchy, --paragraphs or --document, or --files or --item-texts")
    return [run.reader(a, read_images=False), *after_recognition(a, sets(a))], {"image": None, "engines": False}


def pipeline(a, script: str):
    if not a.recognition and a.pages:
        return rules_only(a, script)
    if not a.recognition:
        raise PipelineConfigError("transcribe: pick --recognition (`linecaster presets list --step recognition` "
                                  "lists the presets): a vision-language model, a page engine, or a line recognizer "
                                  "with --layout and --lines; or --pages alone, for the rule-based steps on page "
                                  "records")
    if a.transcription != "ocr_new":
        raise PipelineConfigError("transcribe: --transcription names the page records' transcription for --pages "
                                  "without --recognition; a model's reading is ocr_new")
    return {"vlm": by_a_vlm, "page": by_a_page_engine, "lines": line_by_line}[reader(a)](a, script)


#: what a recipe for this pipeline names (``linecaster.catalog.schema.RecipeDoc.pipeline``) and its slots
PIPELINE = "transcribe.v1"
SLOTS = {"layout": "layout", "lines": "lines", "recognition": "recognition", "tables": "tables", "formulas": "formulas",
         "hierarchy": "hierarchy", "paragraphs": "paragraphs", "document": "document"}
