# CLAUDE.md

Rules for working on linecaster, each with its reason. What linecaster is and how it works is in `docs/reference/`:
[architecture](docs/reference/architecture.md), [pipelines](docs/reference/pipelines.md),
[catalog](docs/reference/catalog.md), [data model](docs/reference/data-model.md),
[evaluation](docs/reference/evaluation.md), [sampling designs](docs/reference/sampling.md), [judgments](docs/reference/judgments.md), [serialization](docs/reference/serialization.md),
[tracing](docs/reference/tracing.md), [HTTP](docs/reference/http.md), [compatibility](docs/reference/compatibility.md),
with the [glossary](docs/reference/glossary.md) and the [conventions](docs/reference/conventions.md). Measurements and
decisions are in `NOTES.md`, changes in `CHANGELOG.md`.

## Scope

- **linecaster is a generalist OCR harness focused on historical texts.** Its purpose is to transcribe digitised
  historical material (printed books, newspapers, journals, manuscripts, in any language and script) and to measure
  how well that was done. The focus decides what is built first and what the defaults and the docs assume: whole
  items as well as pages, the text as printed beside the text as read, ground truth made by libraries and
  volunteers, existing OCR as a baseline, samples drawn from large collections. It restricts nothing: any model and
  any page image run through linecaster, and work for modern documents is welcome where it costs historical work
  nothing. A tool for every kind of document has no way to choose between features; a stated focus gives one.
- **It is generalist in what it depends on: never a specific collection, site, institution or project.** It
  is built on protocols (HTTP, S3/fsspec, OAI-PMH, IIIF), formats (ALTO, PAGE-XML, hOCR, Parquet, JSON Lines) and
  standards (METS/MODS, Unicode). Project-specific code, defaults and names belong in downstream projects, and no project,
  collection, institution or machine is named in the repository (code, docs, catalog, tests, NOTES.md,
  CHANGELOG.md); examples use `example.org`, tests `library.test` and `example.org`. A project's choices would
  otherwise become everyone's defaults.
- **The one exception: declarative conventions of public sources, as catalog entries.** What a public source's
  markup or export means (a wiki's templates and classes, a TEI customization, a repository's PAGE-XML profile) may
  live in the catalog (`catalog/data/conventions/<format>/<source>.yaml`), written only in linecaster's formats
  (`linecaster.conventions`) and validated against their schemas. The conditions keep linecaster generic:
  - **declarative only**: no code names a source or branches on one; what needs computation is a decision of the
    format's generic vocabulary or of an engine package, never a source's own code;
  - **opt-in, never a default**: nothing applies a source's conventions unless a run or ground truth names the
    entry, which its annotator records with its hash;
  - **meaning, not a project's choices**: an entry says what the source's markup means, each rule with its `why` and
    `decided`, its Markdown sidecar what the rules cannot say; what one dataset counts as its ground truth stays in
    that downstream project, as its own policy;
  - **no data**: tests use fixtures written for them, not copied pages; regression runs on real pages, and their
    records, live with the evaluations or datasets that run them;
  - **names stay inside the entries**: a source is named only in its conventions entry and that entry's generated
    docs; code, other docs and tests keep `example.org`;
  - **layered like every entry**: an entry extends at most one other (shared conventions once, each source only
    what differs); it is versioned by the release, like every catalog entry.
  Conventions are facts about a source that every reader of it needs once; kept in downstream projects, each would decide
  them again, differently.
- **Everything that produces text from images, and that reads, prepares and scores ground truth, lives here**;
  evaluations and project pipelines (downstream projects) build on linecaster, never the other way round. One direction of
  dependency keeps linecaster usable by all of them.
- **No project chains in linecaster.** It ships components, backends, the data model, the run layout, the job helpers
  and pipeline-building helpers; pipelines only as pipeline templates (`linecaster.templates`, the verbs of the
  command line), recipes as catalog entries, and in `tests/`. A recipe is named after its components (`<recognizer>-<layout model>`: `kraken-ppocrv6-medium-doclayoutv3`), never after a project; a downstream project's
  pipeline lives in its own repository.
- **Generic readers only**: folders, buckets, HF datasets, and the standards for items' manifests (IIIF
  Presentation, METS/MODS, also via OAI-PMH), which linecaster parses itself (`linecaster.formats.manifests`), and
  http(s) through its own HTTP layer (`linecaster.net`). Corpus or institution adapters belong in downstream projects.
  Standards outlive institutions' APIs.
- **linecaster is not a data repository**: the catalog holds no evidence records and the docs quote no
  measurements. linecaster keeps the evidence format and the tooling that produces evidence, evaluations and
  ground-truth datasets ([catalog](docs/reference/catalog.md#measurements-live-elsewhere)); the records live with the
  evaluation that made them, and linecaster's own measurements and decisions in NOTES.md.

## Terms and conventions

- **Use the glossary's terms and no others; add a term there before using it.** A *component* is a datatrove
  `PipelineStep`, a *pipeline* a list of components, and *executor*, *job*, *task*, *shard*, *worker* mean what they
  mean in datatrove; never call a linecaster concept a "module". One word with one meaning is what keeps the code,
  the docs and the downstream projects readable together.
- **Follow the conventions** (names, American spelling, YAML and Markdown, contracts, docstrings, tracing,
  logging, errors, secrets). They are what makes names guessable and pipelines checkable.
- **Data model classes are plain nouns** (`Item`, `Page`, `PageImage`, `Transcription`): no "Class" suffixes. The
  bare word "document" means linecaster's output document (`linecaster.document.Document`); datatrove's class is
  always written "datatrove `Document`". A word used for two things has to be qualified every time.

## Dependencies

- **datatrove and saturate are the integration and required dependencies**: `datatrove[io,s3]>=0.10.1,<0.11` (it has
  `JobsPipelineExecutor`; its `s3` extra is s3fs, so `s3://` paths need no extra of linecaster's) and `saturate==0.3.0` (0.x changes without deprecation). linecaster adds only what they
  lack.
- **The data model, the formats, the document, the conventions, the normalizations, the text and image helpers,
  the engines and the scorer** (`linecaster.data`, `linecaster.formats`, `linecaster.document`,
  `linecaster.conventions`, `linecaster.normalization`, `linecaster.text`, `linecaster.images`, `linecaster.engines`,
  `linecaster.evaluation`) **import neither datatrove nor saturate, nor linecaster's components or execution**
  (`tests/test_import_rule.py`). Downstream projects and evaluations use them without the pipeline machinery.
- **A light core**: no kraken, torch, PaddlePaddle, ONNX Runtime or vLLM in the core, not even as an extra, and no
  LiteLLM anywhere. The one exception to few core dependencies is OpenTelemetry (`opentelemetry-api`, `-sdk`,
  `-exporter-otlp-proto-http`, with protobuf), required because tracing is always on. Engines bring their own
  stacks, whose pins conflict.
- **One version of each runtime across linecaster**: one vLLM (`linecaster.catalog.schema.VLLM_VERSION`, every
  vLLM preset's unless it names another) and one Ray (the `ray` extra's exact pin, which every lock resolves:
  `tests/test_locks.py`). Another version only where linecaster's fails, named where it is needed.
- **Extras only for genuinely optional things, each named after the one dependency it brings**; no umbrella or alias
  extras. Tools for working on linecaster are dependency groups (`dev`, `docs`), not extras. An extra then says
  exactly what it installs.
- **I/O through datatrove**: one datatrove `Document` per page; datatrove's readers, writers, `DataFolder` (fsspec)
  and executors for everything. Every executor and storage datatrove supports then works.
- **The User-Agent stays datatrove's, `HF-Research/1.0`, deliberately** (`linecaster.net.http.USER_AGENT`, the
  default of every request; `--user-agent` and an HTTP policy's `user_agent` override it). datatrove is integral to
  linecaster, and its media fetcher (`HTTPFetchReader`) sends this User-Agent: a run that fetches with both then
  presents itself as one client to every host.
- **Only `linecaster-kraken` pins torch (`torch==2.14.0`), and only environments with it are bound by the pin**;
  the core never depends on torch, and other engines take what their own dependencies allow. The Falcon
  environment names torch 2.11.0 itself, the release its library compiles on. The PaddleX
  environment names the same torch and torchvision builds itself, for its formula model
  ([architecture](docs/reference/architecture.md#the-command-line-and-the-environments), `tests/test_scripts.py`). 2.14 is kraken's upper
  bound, and the PyPI 2.14 wheels are the CUDA 13 build on Linux (aarch64 and x86_64), which Blackwell GPUs need.
- **torch never changes as a side effect of a resolve** (a new dependency with its own torch bound, another package
  index, `uv run --with` on Jobs) in any environment: a change of build is deliberate, applies to one named
  environment, updates `TORCH` in `tests/test_scripts.py` and is recorded in NOTES.md. Another build moves numerics.
- **Python 3.12 (`requires-python >=3.12`) and uv ≥ 0.13.6 (`[tool.uv] required-version`) on every machine.** All
  machines then read the same locks.

## Commands, environments and servers

- **One command line: a verb runs a pipeline, a noun manages a thing.** `linecaster <verb> IN OUT ... --on
  local|ray|hf-jobs|sky-jobs` (`transcribe`, `harvest`, `convert`, `bind`, `import`, `score`; `local` is the default), and
  `linecaster <noun> <action>` (`presets list`, `catalog verify`, `ray start`, `server start`). Where a run runs is
  always `--on`, never another command. A user learns one shape, and the mechanism behind it stays out of sight.
- **A verb holds no pipeline code: it runs the pipeline template of its name (`linecaster.templates.<name>`)**
  (`tests/test_scripts.py`). Downstream projects' scripts then run the same templates, and tests and the docs build
  them without any engine.
- **Every engine of an engine package runs behind a server; the pipeline's process holds no model.** Each task
  starts `linecaster serve` once for each engine package its presets need, and vLLM for a vision-language
  model; built-in engines (the rule-based steps, the single-region layout, importers) run in the pipeline's
  process. OCR libraries pin versions that conflict, so only separate processes let any presets combine, and served
  runs measured faster than in-process ones (NOTES.md).
- **A task owns its servers, and no port is ever named.** A server listens on a free loopback port its task
  reserves, is never listed in a pipeline by hand, and ends with its task however the task ends
  (`linecaster.guard`). `--endpoint` names a server that runs already. Two runs on one machine then never collide.
  The exception is a vendor's service image, whose ports are fixed inside the image.
- **A vision-language model's server comes from its makers' image where the machine can run it, and from uv
  elsewhere** (`--server-env auto`): the server on `PATH` at the preset's release (a Job in the image), else the
  preset's image in a container (Docker with the NVIDIA runtime), else the release built by uv. One preset names
  one server release whichever way it is obtained; a preset that installs into its server is built by uv, in an
  environment of its own. The image is what the server's makers test, and clusters without Docker still run.
- **A server's behaviour does not depend on the machine's toolchain.** vLLM starts with
  `VLLM_USE_FLASHINFER_SAMPLER=0` everywhere, a uv-built server sees none of the machine's cuDNN, and a server's
  compilers are limited by the machine's free memory (`MAX_JOBS`). The same page then reads the same on every
  machine, and no start-up takes a machine down (NOTES.md).
- **No environment folders: an environment is a uv script with its lock** (`environments/linecaster-<name>.py`):
  `linecaster-pipeline.py` for the pipelines, and one for each engine package. A script holds no code (it is the
  `linecaster` command with the environment's packages), and it is never named `<package>.py`, which Python would
  import in the library's place. The machine is the executor's business (`--on`), not an environment's.
- **After changing a script's metadata: `uv lock --script <script>`, then `linecaster catalog environments`**
  (the locks' versions as package data, from which an installation without the repository builds its
  environments); `tests/test_scripts.py` checks pins, sources, locks, the package data and wheels for both
  architectures (aarch64 and x86_64). uv's `required-environments` does not work in scripts, so the test does it.
- **A script lists only what it needs itself, with a comment saying why; a source is declared by the package that
  needs it** (the OpenCV stub by linecaster-paddlex;
  `tests/test_scripts.py`). `uv lock` applies the sources of path and git dependencies too; only `uv run --with`
  ignores them, and `jobs.dependencies` takes them from the script's lock. A source then has one place, and a script
  names no package only to carry its source.
- **An engine package's environment keeps the versions its presets were validated with.** The environments of
  kraken and PaddleX hold the third-party versions the recipe `kraken-ppocrv6-medium-doclayoutv3` was locked at, so the recipe reads as it
  did; a lock that moves one of them (Pillow, ONNX Runtime, transformers, torch) is a change of outputs, named in
  CHANGELOG.md.
- **A recipe needs no environment of its own**: it stays YAML in the catalog, and each of its presets runs in its
  engine package's environment (`linecaster transcribe IN OUT --recipe <id>`).
- **The repository is not a uv workspace.** Engine pins conflict.
- **No default presets**: every slot is picked or filled by a recipe. A run then names exactly what it ran.

## Models and the catalog

- **kraken's models always come from their pinned Hugging Face mirrors**
  (`small-models-for-glam/kraken-ppocrv6-{tiny,small,medium}`, revisions and hashes in their model entries), never
  from Zenodo; the Zenodo DOIs are provenance, in each pin's `doi`. Zenodo throttles.
- **PaddleX's official models are its `PaddlePaddle/<name>_onnx` / `_safetensors` repositories, pinned in the
  catalog; new models with `linecaster catalog pin`.** Engines load exactly the pin.
- **The release versions the catalog; nothing changes behaviour unseen.** Entries carry no edition (since 0.10, as
  Haystack's components): an entry is its id, and what it does is the hash of its functional content, listed in the
  committed `catalog.index` (`linecaster catalog index`; `verify` fails when it is stale). A change of behaviour
  shows in the index's diff and is named in CHANGELOG.md under *Changed outputs*; a run record names every entry
  it used with its settings and hash, and the linecaster version that ran it, which reproduces it. A reference
  from before 0.10 (`id@N`) resolves to the release's entry with a warning. Model pins (revision, file hashes) are
  data identity and stay exact.
- **Data formats keep their own versions; the catalog's files do not.** A file that outlives the code and is read by
  others (page records `linecaster.page/N`, documents, run records, evidence, benchmarks, scores, samples, the
  broker's state) names its format version, and the version rises only on an incompatible change (a field removed,
  renamed or given another meaning); an added optional field keeps it. Readers upgrade every older version on load
  and refuse an unknown one; writers write the current one. Every data file names the linecaster that wrote it
  (an annotator's `linecaster`, a document's `producer`, Parquet metadata). A reader years from now needs the
  format, not the release.
- **No text changes silently: the record holds the text as read, a strategy writes the rest.** A reading is what the
  model or source gave, exactly (not even NFC); no step stores a derived text, and every edit is the source's. A
  normalization (NFC, the long s, ligatures, a division mark removed, rows joined) is applied only when a text is
  written or compared, by the transcription strategy that text names (`literal`, or the catalog's normalizations in
  order), and no default names one. Dehyphenation, modernizing letter forms and the like are language- and
  script-specific, opinionated decisions: a recipe may choose them (`kraken-ppocrv6-medium-doclayoutv3`'s `unicode-marks`), a default never.
  Under `flow` a division mark nothing resolved is joined without a space and kept (`de-pends`): nothing is guessed.
  A measurement showed why (94.5 % of compounds divided at their own hyphen wrongly joined by a rule that looked
  safe); a silent change of a ground truth's or a corpus's text is a fault no one sees.
- **Presets are linecaster's own; their reference is provenance.** A preset starts from its reference (the model
  card, or the reference script it follows at a pinned commit, named in its card), which stays recorded, and
  overrides a setting only with a stated reason: a maintainer's decision for how linecaster runs things (a vLLM
  version, a server setting), or a measurement on linecaster's own ground truth for what the model produces. The
  card says which settings differ from the reference and why, CHANGELOG.md names the override, NOTES.md holds the
  measurement. The references come from people who tuned them; an override without a reason is a guess.
- **No measurements in the catalog or the docs; a measurement elsewhere is an evidence record with its source, and a
  claim is never a measurement.** linecaster is not a data repository, and a number that is not shipped cannot go
  stale.

## Scoring

- **linecaster prescribes no metric and invents none.** A scorer is a catalog entry: a published definition with
  its source, an implementation at a version, its settings. A different setting is a different scorer. No scorer
  is a default: a benchmark names its scorers or a scoring recipe. A measure nobody else can check weakens every
  result reported with it.
- **Scoring is outsourced: every number is tied to an outside reference as closely as it can be**, in this order of
  preference (an entry's `implementation.kind`):
  1. **`reference`: run the outside code as it is**, wherever code for the measure exists: its authors' or a
     maintained tool's, at a pinned version, in its own environment, never copied in.
  2. **`library`: import the part of it that computes the measure**, where the whole cannot take what linecaster
     prepares or gives no value per page; the entry names the function and pins the package.
  3. **`optimization`: linecaster's own faster version only of 1 or 2**, with a test that shows it equal and every
     difference stated in the entry.
  4. **`definition`: where no code exists, the formula of a paper or a specification is implemented**; the entry
     cites the section and the formula and says that no code is known, and its tests use the source's worked
     examples where it gives any.
- **What cannot be outsourced stays linecaster's and is stated in every record**: what is compared (the text, the
  lane, the matching, how tables and formulas are read), how results are combined (pooling, weights, intervals),
  and the rule for an illegible character of the ground truth (U+FFFD). The scorer decides the number.

## Determinism

- **One page per request; batching only within a page.** A page's result then depends only on the page, never on
  what else is in flight.

## Machines

- **Validate on both architectures: an aarch64 and an x86_64 machine with NVIDIA GPUs and CUDA 13** (for example a
  Blackwell GB10 and an Ada-generation card, the generation of HF Jobs' L4). No macOS for now. Both architectures run
  in production, and the locks and wheels must hold on both.

## Hugging Face Jobs

- **The namespace and bucket agreed with the maintainer (a spending cap agreed per session; report the cost of every
  run), flavor `l4x1`, outputs and datatrove's `logging_dir` in that bucket.** `--namespace` has no default.
  Spending stays visible and outputs in one place.
- **Always a small smoke job before a full run.** A mistake then costs minutes, not a full run.
- **The launching machine and the Jobs run the same Python minor version (3.12).** datatrove's experimental
  `JobsPipelineExecutor` dill-pickles the pipeline.
- **A Job's dependencies come from `linecaster.execution.jobs.dependencies(commit, script)`, and the commit must be
  pushed.** `uv run --with` drops `[tool.uv.sources]`, so it spells out the script's sources and, from its lock, those
  of the packages it installs; it pins every other package at the lock's version, and the Job runs a uv script that
  carries the pins and the overrides (`uv run --with` ignores both). A Job then resolves what the lock holds.
- **No credential is stored in a pipeline or a repository.** Pipelines are pickled and recorded.

## Docs

- **Generated docs are written by `linecaster docs` at build time, never by hand and never committed**: the
  catalog's and the components' pages, `docs/index.md`, `docs/changelog.md` and `docs/llms*.txt` (git ignores them; CI
  and the docs workflow run it before building the site). Run `linecaster docs` before `zensical serve` to preview.
  Committed files outside `docs/` link to generated pages on the site (`latest`), never by relative path. The
  reference then cannot drift from the code, and no commit carries a regenerated page.
- **Reference docs (`docs/reference/`) describe what is, without history**; history belongs in `CHANGELOG.md` (with
  upgrade notes first) and NOTES.md. A reader needs the current state, and git keeps the rest.
- **Breaking changes follow the [compatibility](docs/reference/compatibility.md) statement**: while the version is
  0.x, no aliases, an upgrade note each. Downstream projects pin linecaster and need to know what to change.

## Releases

- **The maintainer decides each release, and the agent asks unprompted when one is due**, by
  [versions and releases](docs/reference/compatibility.md#versions-and-releases); it never releases on its own and
  never at the end of each piece of work. Finished work is merged into `main` and collects under Unreleased in
  CHANGELOG.md, and patches are the rule. A release is due when the latest one is wrong or incomplete where its users
  meet it (a wrong entry of the catalog, a bug in released code), when a user or downstream project needs what only `main` has, or
  when Unreleased holds a finished piece of work; the agent then asks at the end of that task, naming what Unreleased
  holds and the version it would get. A version that moves with every change tells downstream projects nothing, and one that
  lags leaves them on known bugs.
- **Breaking changes wait on a branch and go out together as one minor**; the agent asks when the branch's work is
  finished, and `main` carries only patch-level changes. A minor names in its upgrade notes what users must change.
  The version should move slowly.
- **Never 1.0.0 without the maintainer's word.** It is a promise of deprecation periods.

## Working style

- **Small commits with plain messages.** They are easy to review and to revert.
- **Record measurements and anything that cannot be validated on the machines at hand in NOTES.md instead of
  guessing**, describing hardware generically (an aarch64 machine with a GB10 GPU), never by a machine's name. A
  guess written down looks like a fact later.
- **This repository is public: no costs, credentials, private dataset revisions or contents, personal data or machine
  addresses in files or commit messages.** Everything committed is published.
