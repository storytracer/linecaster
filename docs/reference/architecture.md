# Architecture

What linecaster is made of and how a run fits together. Terms are the [glossary](glossary.md)'s; contracts, the
builder, failures and the run record are in [pipelines](pipelines.md), models, presets, recipes and engines in the
[catalog](catalog.md), the page record in the [data model](data-model.md).

## What linecaster is

An open, modular text-recognition suite for print and handwriting (OCR and HTR, old and new documents). It
combines layout, line, text, table and formula recognizers with rule-based steps (hierarchy, paragraphs,
document) into reproducible datatrove pipelines that turn page images into text: the text as read, texts written
by the transcription strategies a run names (normalized, flowed, dehyphenated only where a strategy says so), ALTO,
PAGE-XML and hOCR on request. It also reads ground truth in any format into the same
data model, writes it as page records and scores runs against it. It is a generalist tool: built on protocols (HTTP,
S3/fsspec, OAI-PMH, IIIF), formats (ALTO, PAGE-XML, hOCR, HTML, Parquet, JSON Lines) and standards (METS/MODS,
Unicode, CSS selectors, JSONPath), its code depends on no collection, site, institution or project; what a public
source's markup means is declarative data in its catalog (conventions). Everything that produces text from images,
and that reads, prepares and scores ground truth, lives here; evaluations and project pipelines (downstream projects) are
built on top of it.

## Packages

| Package | Holds |
|---|---|
| `linecaster.data` | the data model: `Item`, `Page`, `PageImage`, annotation sets (`AnnotationSet`, `Transcription`) with their annotators (`Annotator`), raw outputs (`RawOutput`) and annotations, `Text`, rendering policies (`RenderingPolicy`), the measurements vocabulary, samples: the sample rule (`linecaster.data.sample`) and sampling designs with their draws (`linecaster.data.sampling`) |
| `linecaster.formats` | ALTO, PAGE-XML and hOCR out and in; HTML in (`HtmlConverter`, by HTML's semantics and a source's conventions); plain text in; DoclingDocuments in (the `docling` extra); the IIIF annotation page |
| `linecaster.document` | a page's or an item's document (`Document`, its blocks and their origins), built from transcriptions (`DocumentBuilder`) and written as HTML, Markdown, text and JSON |
| `linecaster.conventions` | conventions: their format (`linecaster.conventions`), layering, decisions, matchers (CSS selectors, JSONPath, regular expressions), coverage, and anchors into a source text by alignment |
| `linecaster.normalization` | the normalizations' rules on characters, LaTeX as text |
| `linecaster.text` | pure functions on text and on transcriptions: the rules of the hierarchy and paragraphs steps (`hierarchy`, `paragraphs`), scripts and writing directions, offsets through a change of text, a page's literal text |
| `linecaster.images` | the working image, plots |
| `linecaster.engines` | the engine API (`linecaster.engines.api`) and the built-in engines: the rule-based steps (`hierarchy`, `paragraphs`, `document`, `image`), the importers, the taggers and the single-region layout |
| `linecaster.core` | what every component builds on: `Component`, `PageComponent`, `ModelComponent`, `RuleComponent`, contracts, composites |
| `linecaster.components` | the components, one package per step or kind ([components](../components/README.md)) |
| `linecaster.backends` | `InProcess`, `Served`, `Chat` |
| `linecaster.engines.chat` | one adapter per VLM family, `ADAPTERS` |
| `linecaster.evaluation` | scoring: lanes, the scorer API (`linecaster.evaluation.api`: the slots and their comparisons) and linecaster's own scorers (`linecaster.evaluation.scorers`), elements, benchmarks, score records, evidence records, ground-truth tools, estimates from a draw record (`linecaster.evaluation.estimates`) |
| `linecaster.serving` | `linecaster serve` |
| `linecaster.net` | http(s) fetching (`linecaster.net.http`), the HTTP policy, the proxy pools ([http](http.md)) |
| `linecaster.net.broker` | the [broker](broker.md): leases, marks and worker slots in a shared folder; `linecaster broker` |
| `linecaster.pipeline` | `Pipeline`: a list of components checked, run and recorded as one |
| `linecaster.execution` | the builder, the pipelines' command line (`options`, `wiring`, `allocation`, `run`), executors, the run record, Jobs helpers, logs |
| `linecaster.templates` | the pipeline templates, one per verb of the command line ([pipelines](pipelines.md#pipeline-templates)) |
| `linecaster.catalog` | the catalog: its entries (normalizations, strategies and scorers among them), their schemas, the index, fetching pins |
| `linecaster.schemas` | every format by its schema id, and the JSON Schemas written from them |
| `linecaster.secrets` | `EnvVar`: a credential named by its environment variable |
| `linecaster.tracing` | tracing (OpenTelemetry) and `linecaster traces` |
| `linecaster.docs` | `linecaster docs`: the generated pages of the components and the catalog |
| `linecaster.testing` | test helpers: sample pages, fake engines (`fake.<step>.v1`, the page engine `fake.recognition.page.v1`), a fake chat server, a fake HTTP service, the conformance checks `check_engine`, `check_component` and `check_scorer`, the pytest markers |

The packages are layers, and a module imports at its top only from its own layer or below
(`tests/test_import_rule.py`):

`errors`, `secrets` ← `data` ← `text`, `normalization`, `conventions`, `images` ← `formats` ← `document` ←
`engines` ← `catalog` ← `evaluation` ← `net`, `backends` ← `core` ← `tracing` ← `components` ← `serving` ←
`execution`, `pipeline` ← `templates` ← `schemas`, `docs`, `testing`, `cli`

An import inside a function may reach up: the builder puts writers into a pipeline, and the catalog asks which
engines are installed.

`linecaster.data`, `formats`, `document`, `conventions`, `normalization`, `text`, `images`, `engines` and
`evaluation` load neither datatrove nor saturate, nor linecaster's components or runtime (`tests/test_import_rule.py`),
so downstream projects can use the data model and the formats without the pipeline machinery. datatrove and saturate are
required dependencies, datatrove with its `io` and `s3` extras (`s3://` paths work everywhere), and so is httpx
(`http(s)://` through `linecaster.net`); engines, Ray and PDFium are not (engine packages and extras).

## Components and backends

A component is a datatrove `PipelineStep` with a contract; a pipeline is a list of components run by a datatrove executor.
Each step or kind of component has a subpackage of `linecaster.components` ([components](../components/README.md) has a page per component).

**Model components** (`ModelComponent`: `LayoutDetector`, `LineDetector`, `LineRecognizer`, `TableRecognizer`,
`FormulaRecognizer`, `PageRecognizer`, `RegionRecognizer`) each have a backend:

- `InProcess("pkg:Class", **kwargs)` (or a preset ref) loads the engine in the worker, in `warm_up()` before the
  first page; a loaded engine is never pickled. In-process is always available and is the parity reference.
- `Served(endpoint, model=name)` and `Chat(preset, endpoint)` (a VLM) stream pages through saturate
  (`AdaptiveClient` and `through()`): a window of pages in flight, adapted to the server's queue gauges and 429s;
  results passed on as they finish; secrets as `EnvVar`. The streaming exists once, in `ModelComponent`.

A page that failed a step carries `doc.metadata["errors"]`, passes later model steps at once and goes to
`rejects/`; more failures than the error budget fail the task ([pipelines](pipelines.md#failures)). Library code
raises `linecaster.errors`, never `SystemExit`.

**Rule components** (`RuleComponent`: `HierarchyDetector`, `ParagraphBuilder`, `DocumentComposer`; and `ImageConverter`)
run a built-in engine of a rule-based step in the pipeline's process, picked by a preset.

## One page per request

A request carries one page; engines batch only within a page (kraken batches a page's lines). A page's result
depends only on the page, never on what else is in flight, so runs are deterministic whatever the executor, the
number of tasks or the backend.

## Servers

- **`linecaster serve`** hosts engines: stateless (no state between requests), one worker per model (several
  replicas per model were measured at +7–10 % and removed; NOTES.md), each with a bounded queue (`--max-queue`; a
  full queue answers 429 with `Retry-After`). Routes: `POST /v1/linecaster/{step}` (the image and the transcription
  so far in, the transcription with its part and the call's annotator added out; both `linecaster.page/6`
  annotation sets), `GET /v1/models`, `/health` (`status` and `protocol`, the transcription format:
  `linecaster.page/6`) and vLLM-shaped `/metrics` (the gauges saturate reads). A `Served` client asks a server that
  already answers for its `protocol` when it warms up and refuses one that names another format or none
  (`ServerError`): both sides run the same linecaster version. Built-in engines are not served: they run in the pipeline's process.
- **VLMs** run behind OpenAI-compatible servers (vLLM, hosted endpoints): `PageRecognizer` and
  `RegionRecognizer` on the `Chat` backend, on `/v1/chat/completions`, served only. `PageRecognizer` also runs a
  **page engine** (an engine whose unit is the page) on the `Served` backend, hosted by its package's server: a
  vendor's package (Indra OCR), a vendor's package attached to a vLLM server (Surya OCR, OXR), or a client of a vendor's page
  pipeline behind its own HTTP API (Falcon-OCR). A VLM is a catalog preset
  (engine `chat.v1`; its data: revision, prompt, sampling, serve block) plus an adapter in
  `linecaster.engines.chat.ADAPTERS` (its code: the request, the parsing; `chat_model(<preset>)`).
- **Servers inside a task**: every task starts its own. The server components `EngineServer` (`linecaster serve`,
  one for each engine package the task's presets need, started with `uv run --script` from the package's
  environment) and `VLMServer` (vLLM) are added by the pipeline templates and by `Pipeline`, never listed
  by hand. They are the last items of a stage's list: datatrove chains generators, and only the last one lives
  until every page is written. When a task starts, each server reserves a free loopback port
  (`linecaster.execution.servers.point_to_servers`): `linecaster serve` is handed the bound socket, so the port is
  its own from then on; vLLM gets a port number that a lock file keeps other linecaster tasks off (in a
  container, `linecaster.components.servers.container`, as on the machine: the container uses the host's network
  and is named after its port). The
  task's `Served` and `Chat` backends, built without an endpoint, are then pointed to those ports. A server runs
  under `linecaster.guard`, which ends it and everything it started when the task's process ends, however it ends.
  `VendorServer` starts the **service** a page preset's `serve` block names: `vllm serve` on the pinned checkpoint
  (fetched and checked) for an engine package that attaches to vLLM, or a vendor image's entrypoint (with the
  weights downloaded to the folder it reads first), ready once its health URLs answer; it runs under the guard
  too, without the pipeline's environment, in the image's own. Its vLLM listens on a free port the task reserves like any vLLM's,
  and the task's `linecaster serve` starts the engine with that address (its `endpoint` option). A preset that
  installs into its vLLM (`serve.server_packages`: a model's own vLLM plugin) gets it in an environment of its own
  that uv builds, never the vLLM on `PATH`; `{model}` in a flag is the fetched pin's folder; and a run's
  `--gpu-memory-utilization` replaces the share of the GPU's memory the preset names (tasks that share a GPU). Where no engine
  server of the task hosts the preset (the engine in the pipeline's process, or behind a server that runs already)
  it listens on port 8000, where the engines look, and a second such task on the machine is refused. A vendor's
  entrypoint listens on the image's fixed ports: one service per machine.

## Engines

An engine is a class with a versioned id ([catalog](catalog.md#engines)). Engine packages live in
`engines/<engine>/`, each its own package: `linecaster-kraken`, `linecaster-paddlex`, `linecaster-tesseract`, the
page engines' `linecaster-indra`, `linecaster-indra2` (indra-ocr 1.3 and its model variants),
`linecaster-liteparse`, `linecaster-surya`, `linecaster-glmocr`, `linecaster-falcon`, `linecaster-oxr` and `linecaster-services` (the clients of Falcon-OCR's and OXR's services), and the importer `linecaster-mediawiki` (MediaWiki wikitext through wikitextprocessor). An
engine class (`<Provider><Step>Engine`) has `engine_id` (the entry point's name in `linecaster.engines`), `step`,
`capabilities` (unit, produces), an `Options` model (its keyword arguments; a preset's `weights` besides), `load()`
and `__call__(image, transcription, **params) -> Transcription` (the page image as an RGB array, or the image file's
bytes for an engine whose `image_input` is `"bytes"`, and the transcription so far, returned with its part added);
`linecaster serve` calls an engine with one page at a time, or from as many threads as the engine's `max_in_flight`
says where the engine batches the pages in flight itself (`falcon-perception.recognition.v1`);
an importer (step `import`) is called with a source document (`SourceFile`) and returns a new transcription. Engines with weights load exactly the pin (`weights`,
`linecaster.catalog.fetch`). PaddleX's models load from the pinned snapshot (`create_predictor(model_dir=...)`);
`small-models-for-glam/kraken-blla-base` (the BLLA base model of September 2026) is pinned in
`linecaster_kraken.models`, and no engine uses it. Engine packages carry code only; their presets and models are in
linecaster's catalog. They import from linecaster only `linecaster.data` and the engine API
(`linecaster.engines.api`: the `Engine` protocol, `Capabilities`, the weight helpers, and for importers `Importer`,
`conventions`, `HtmlConverter`, `SourceMap`), have versions of their own
with a range of linecaster releases, and their tests in `engines/<engine>/tests/` ([catalog](catalog.md#engines)).

## Scorer packages

A scorer is a catalog entry with a slot ([evaluation](evaluation.md#scorers)). linecaster's own scorers are classes
in `linecaster.evaluation.scorers` and run in the scoring process. A reference scorer runs outside code as it is, and a
**scorer package** hosts it, as an engine package hosts engines: `scorers/<name>/`, each its own package
(`linecaster-dinglehopper`, `linecaster-omnidocbench`, `linecaster-wordrecall`) with an environment of its own
(`environments/linecaster-<name>.py`). A scorer class has a `slot` and `score(comparison)`, is built from its
entry's settings, and is registered under its name in the entry-point group `linecaster.scorers`
(`"dinglehopper.cer" = "linecaster_dinglehopper:DinglehopperCer"`), the name its catalog entry gives as
`implementation.scorer`. A scorer package holds the adapter only: the outside code comes at the exact version the
entry names, and the entries are in linecaster's catalog. It imports from linecaster only `linecaster.data` and the
scorer API (`linecaster.evaluation.api`: `SLOTS`, the comparisons `TextPair`, `ElementGroup`, `TablePair`,
`FormulaPair`, `Order` and `PageExport`, the `Scorer` protocol); `tests/test_import_rule.py` reads the packages with
`ast` and fails on any other import. It has a version of its own with a range of linecaster releases, and its tests
in `scorers/<name>/tests/`, run in an environment that has it.

## Tests

`uv run pytest` runs the core's tests, one after the other; `uv run pytest -n auto` (pytest-xdist, in the `dev`
group) runs them on every core. Tests marked `gpu` or `network` (`linecaster.testing.markers`: `gpu`, `network`,
`slow`; `--strict-markers`) skip where the device or the network is missing. The CI workflow
(`.github/workflows/ci.yml`, CPU only, no secrets, uv's cache kept between runs) runs `uv sync --locked
--all-extras` (the extras' readers are tested and documented too), `uv run pytest -n auto -m "not gpu and not
network"`, `linecaster catalog verify`, `linecaster docs` and the site's strict build (the generated
pages are not in git, so CI writes them and a broken reference in them fails the build). The docs workflow
(`.github/workflows/docs.yml`) writes them too and publishes the site, built by Zensical, with mike (Zensical's fork) on the `gh-pages` branch, which GitHub Pages serves
(`https://storytracer.github.io/linecaster/`): a release tag `v<major>.<minor>.<patch>` as version `<major>.<minor>`,
with `latest` (the site's default) moved to it; nothing else is published. The engines' environments are too large for it
(torch): their tests (`engines/<engine>/tests/`) and the PEP 723 test
scripts (`tests/test_engines_catalog.py`, `tests/test_page_engines_catalog.py`, `tests/test_line_recognizers.py`) run locally. Every built-in engine and every public
component passes the conformance checks of `linecaster.testing` (`check_engine`: the engine protocol; `check_component`:
the contract against what the component does to sample pages, `to_dict()`, pickling, `warm_up()`, failed pages).

A scorer package's tests run in an environment that has the package (`uv run tests/test_dinglehopper_scorers.py`
installs `linecaster-dinglehopper` and runs `scorers/dinglehopper/tests/`). Two uv scripts hold linecaster's own
scorers against the outside code their entries name, with that code's own dependencies: `uv run
tests/test_teds_reference.py` (the table scorers against the TEDS paper's code) and `uv run
tests/test_scorer_references.py` (the scorers that equal a library function). Both are skipped in the core
environment ([evaluation](evaluation.md#checking-scorers-linecaster-scorers-check)).

An engine package's tests run in an environment that has the engine: `uv run tests/test_engines_catalog.py
engines/<engine>/tests`. `tests/test_engines_catalog.py` holds kraken, PaddleX and Tesseract for the catalog's
line-recognizer presets.

## The command line and the environments

`linecaster <verb>` runs a pipeline, and a noun manages a thing:

| Command | Does |
|---|---|
| `linecaster transcribe` | a vision-language model or a page engine per page, or lines and a line recognizer with a layout, optionally tables, formulas, then post-processing; every step a preset the user picks (`transcribe.v1`) |
| `linecaster harvest` | downloads page images (and a library's OCR, manifests) once into item folders, plus page records (`harvest.v1`) |
| `linecaster bind` | item texts and item documents from page records (`bind.v1`) |
| `linecaster convert` | page images converted to JPEG, JPEG 2000, PNG or WebP by an image preset, on NVIDIA GPUs where the machine has them (`convert.v1`) |
| `linecaster import` | transcriptions in any format read into page records by an importer, a ground truth by default (`import_transcriptions.v1`) |
| `linecaster score` | page records scored against a ground truth under a benchmark: in this process, or with `--on`, `--tasks` or `--workers` as a pipeline over tasks (`score.v1`) |
| `linecaster presets list`, `catalog`, `ground-truth`, `benchmark`, `evidence`, `traces`, `broker`, `images`, `docs`, `sample write`, `sample draw`, `sample estimate` | what the catalog, a ground truth, a run or a broker holds |
| `linecaster scorers list`, `show`, `run`, `check` | the catalog's scorers and scoring recipes, one scorer's entry with its hash, the reference scorers of a scorer package on a scoring's prepared comparisons (what a scoring starts in the package's environment), and how scorers behave on a ground truth ([evaluation](evaluation.md#scorers)) |
| `linecaster ray ...` | Ray's own command line with the pipelines' packages |
| `linecaster server start` | `linecaster serve` in the environment of the engine package its presets are in |

Every verb builds a pipeline template, library code in `linecaster.templates.<name>` (its options, engines,
components, pipeline id and slots), and takes the same command line from `linecaster.execution.run.main`: `IN OUT`,
the template's options, `--on local|ray|hf-jobs|sky-jobs` (default `local`), `--endpoint` (a server that runs already).
Slots have no default presets: every slot is picked, or a recipe fills them (`--recipe`). A downstream project's
script can run a template in its own environment with its own defaults
([pipelines](pipelines.md#pipeline-templates)). Each pipeline's page in the
[catalog's docs](../catalog/README.md) lists its slots and options.

There are no environment folders. An **environment** is a uv script with a lock next to it, in `environments/`:

| Environment | Holds |
|---|---|
| `linecaster-pipeline.py` | what a pipeline runs in: the core with Ray, nvImageCodec and RapidFuzz, and the MediaWiki importer; no model engine |
| `linecaster-<package>.py` | an engine package and the core: `kraken`, `paddlex`, `tesseract`, `indra`, `surya`, `services`, `falcon`, `oxr` |
| `linecaster-<package>.py` | a scorer package and the core: `dinglehopper`, `omnidocbench`, `wordrecall` |

A script holds no code: it is the `linecaster` command with the environment's packages. A verb goes on in the
pipelines' environment (`uv run --locked --script environments/linecaster-pipeline.py <verb> ...`), and each task
starts `linecaster serve` in the environment of each engine package its presets need
(`linecaster.execution.wiring.engines` groups the models by package). OCR libraries pin versions that conflict, so
no environment holds them all, and none has to: presets of any packages combine in one run. The files are named
`linecaster-<package>.py`, not `<package>.py`, which Python would import in the library's place.

A scoring starts `linecaster scorers run` in the same way, once for each scorer package whose reference scorers its
benchmark names, in that package's environment ([evaluation](evaluation.md#reference-scorers)).

The repository is not a uv workspace (engine pins conflict). A script lists what it needs itself; `s3://` paths
need no extra (the core installs datatrove's `s3` extra, s3fs). A source is declared by the package that needs it,
and `uv lock` applies the sources of path dependencies too: `stubs/opencv-contrib-python` (the headless build of
the version PaddleX pins; one cv2) by `linecaster-paddlex`.
`tests/test_scripts.py` checks sources, locks and wheels for both machines (uv's `required-environments` does not
work in scripts).

A machine without a checkout (an HF Job) gets an engine package's environment as a generated script
(`linecaster.execution.environments.script_text`): linecaster and the package from the repository's archive at the
run's commit, every other package at the version the environment's lock holds, the script's overrides carried along.
A task writes it to the user's cache under a name made from its text, so uv builds it once.

An installation without the repository works the same way. The package carries what each script and its lock hold
(`linecaster/execution/pins/<name>.json`, written by `linecaster catalog environments`; a test fails when it is
stale), and the command generates an environment's script from it: the repository's packages from its archive at
the commit the installation came from (its installation record, else the release's tag), every other package at
the lock's version. It has no engine package's source either, so the package also carries each of their engines' class
and capabilities (`linecaster/catalog/engines.json`, written and checked the same way): a preset finds its
package's environment, and a recipe's pipeline is the one a checkout builds. With `--on ray` its workers run the
generated pipelines' environment, and with `--on hf-jobs` its Jobs install the commit it came from, at the pins of
the package data.

A Ray job's workers run in the folder the job was launched in where the machine has it (the launching machine, or
one that shares its filesystem), so a relative path of the command line names the same folder in every task; Ray's
own folder for a worker holds only the job's code.

torch is never a dependency of the core. Only `linecaster-kraken` pins it (`torch==2.14.0`: kraken's upper bound is
`<=2.14`, and the PyPI 2.14 wheels are the CUDA 13 build on Linux, aarch64 and x86_64). Each lock's torch is fixed
in `tests/test_scripts.py` (`TORCH`), so it changes only on purpose:

| Environment | torch | Why |
|---|---|---|
| `environments/linecaster-kraken.py`, `tests/test_engines_catalog.py` | 2.14.0 | `linecaster-kraken`'s pin |
| `environments/linecaster-paddlex.py` | 2.14.0 | its own, with torchvision 0.29.0: PP-FormulaNet runs on PaddleX's transformers engine, which needs both; the builds kraken is pinned to, so formulas read the same as they did next to kraken |
| `environments/linecaster-surya.py`, `tests/test_page_engines_catalog.py` | 2.14.0 | surya-ocr's (`>=2.7,<3`), not pinned: the version it was locked at |
| `environments/linecaster-glmocr.py`, `tests/test_glmocr_engine_catalog.py` | 2.14.0 | its own, with torchvision 0.29.0: the GLM-OCR SDK's layout model runs on torch; the build its pipeline was checked on |
| `tools/cuda_probe.py` | 2.14.0 | its own pin: it probes the CUDA build of `linecaster-kraken`'s torch on a Jobs host |
| `environments/linecaster-falcon.py`, `tests/test_falcon_engine_catalog.py` | 2.11.0 | its own, with torchvision 0.26.0: `falcon-perception` compiles its model with `torch.compile` on the release it is developed on (its lock), and not on 2.13 |
| `environments/linecaster-oxr.py`, `tests/test_oxr_engine_catalog.py` | 2.11.0 | its own, with torchvision 0.26.0: OXR's layout model (D-FINE) runs on torch; the release its makers run it on in their image |
| `environments/linecaster-pipeline.py`, `linecaster-tesseract.py`, `linecaster-indra.py`, `linecaster-indra2.py`, `linecaster-liteparse.py`, `linecaster-services.py`, `linecaster-dinglehopper.py`, `linecaster-omnidocbench.py`, `linecaster-wordrecall.py`, `tests/test_line_recognizers.py`, linecaster's own (`uv.lock`) | none | nothing there needs it |

## Executors and Jobs

| `--on` | Executor |
|---|---|
| `local` | datatrove's `LocalPipelineExecutor` |
| `ray` | `RayGPUExecutor` for stages with servers and single-stage pipelines with engines (each task holds one GPU; without `--tasks`, 4 tasks per GPU of the cluster, and one per GPU where each task starts a VLM's server, which takes minutes), `RayExecutor` (datatrove's `RayPipelineExecutor`) otherwise, on CPUs (an item stage, a harvest; extra `[ray]`); both stop the run at an error that is not the pages', fail a launch that left tasks unfinished, and check first that a live node can run a task |
| `hf-jobs` | `JobsExecutor`: datatrove's `JobsPipelineExecutor` with JSON-lines logs; `GPUJobsExecutor` for multi-GPU flavors |
| `sky-jobs` | `SkyJobsExecutor`: datatrove's `JobsPipelineExecutor` whose jobs are SkyPilot managed jobs, one single-GPU machine each, launched and watched through SkyPilot's own installation (`linecaster.execution.sky_client`), with a window of machines, a ledger and a cap |

datatrove's `JobsPipelineExecutor` is experimental and dill-pickles the pipeline, so the launching machine and the
Jobs (HF Jobs or SkyPilot's) run the same Python minor version (3.12). `uv run` outside a project drops `[tool.uv.sources]`:
`linecaster.execution.jobs.dependencies(commit, script)` spells out a pipeline's dependencies and sources as URLs, the
installed packages' own sources from the script's lock (the commit must be pushed), and pins every other package at
the lock's version; each Job runs a uv script that carries the pins and the script's overrides, which `uv run --with`
would ignore ([pipelines](running.md#hf-jobs-helpers)).

Workers that share something beyond their tasks (a proxy list, whose proxies each worker may use only while no other
does) agree through the [broker](broker.md), a folder any executor's workers can reach, on any storage datatrove
supports: leases say who holds what, marks what is unavailable until when, and a worker is a slot of its machine that
outlives the processes (on Ray every task is one) that take it over.

## The run layout

One job is one pipeline for one batch on one executor; resume is datatrove's, per task, so tasks stay small. A
pipeline reads the previous folder and writes complete page records with one more part filled in:

| Folder | Holds |
|---|---|
| `originals/` | the delivered images and files; never modified |
| `OUT/pages/` | page records (`PageJsonlWriter`, `PageParquetWriter`), bucketed by item id: a whole item in one file, so no joins |
| `OUT/rejects/` | every page that carries errors (`RejectWriter`, put before the first writer by the builder): key, field, error, raw value |
| `OUT/logs/` | datatrove's completion markers, logs and stats; `OUT/logs/broker/`, the [broker](broker.md) by default |
| `OUT/traces/` | the traces ([tracing](tracing.md)) |
| `OUT/run.yaml` | the run record ([pipelines](pipelines.md#the-run-record)) |
| `OUT/sample.parquet` | the sample a run read, one row per page in sample order ([pipelines](running.md#samples)) |
| `OUT/manifests/` | the manifests a sample read (with `sample.jsonl`), or a harvest saved |

`PageRecordReader` reads page records of linecaster's writers, fetching images again by URI (`uri_map` for local
copies). Checks like `PageValidator` record on the page why it failed.

**Readers** follow datatrove's conventions (`BaseDiskReader`: `data_folder`, `paths_file`, `glob_pattern`,
`limit`/`skip` per task; files distributed over tasks in turn, Parquet tables by rows in equal shards,
`linecaster.components.readers.tables`, so a table needs no splitting): `ImageFolderReader` (image files),
`ImageParquetReader` (an image column: bytes, an HF image struct or a path), `ManifestReader` (IIIF or METS, parsed
by `linecaster.formats.manifests`, its files fetched through `linecaster.net.http`; a manifest,
or a row of a Parquet item table, is an entry, so an item stays in one task; a IIIF Collection entry is its
manifests, one level; `existing_ocr` fetches a library's OCR as a document media, which a `TranscriptionConverter`
reads as `ocr_original`, the builder adding one when missing), `PdfReader` (PDF files as items, pages rendered with
pypdfium2, extra `[pypdfium2]`) and `PageRecordReader`. Readers that fetch over http(s) request ahead in a window
that grows while no request waits for the rate limits (`linecaster.net.http.prefetched`), through one fetcher per
process and configuration, so the limits hold across a worker's tasks; `ImageParquetReader` and `ManifestReader`
suggest a task count from their input (`auto_tasks`), which a pipeline without engines runs with
([pipelines](running.md#tasks-workers-and-rate-limits)).

**The workflow** is harvest → transcribe → bind: `linecaster harvest` downloads images (and OCR, manifests) once
into item folders plus page records, the transcribe pipelines read those with `--pages`, `linecaster bind` makes
item texts and documents. An item's pages can land in different tasks; item-level steps are a second stage over item
shards (`--item-shards N` writes `OUT/pages/<shard>/<rank>`, `linecaster bind` reads whole shards), as datatrove's
own multi-stage pipelines read per-bucket folders ([pipelines](pipelines.md#the-item-stage)).
