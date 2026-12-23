# Changelog

All notable changes to linecaster. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/);
each release lists upgrade notes first, then additions, changes, deprecations, removals and fixes. Versions follow
the tags; the first is `v0.1.0`.

## 0.22.0 (2026-12-23)

hOCR and PAGE-XML hold tables, and hOCR holds formulas as MathML: a region's table or formula is written in place of
its lines, as documents and scores read it. A changed shape of two file formats, so a minor release. No hash
changes, and no score changes; `latex2mathml` is a new core dependency.

### Upgrade notes

- **hOCR and PAGE-XML hold a region's table now, in place of its lines.** A reader of linecaster's hOCR that took
  a table region's text from its `ocr_line`s finds them inside the table's cells, or, where a line lies outside
  every cell (or the cells have no boxes), finds the cells' text and no lines. In PAGE-XML the table is a `TableRegion` of
  cell `TextRegion`s. A formula region with LaTeX holds MathML in hOCR, and nothing in PAGE-XML, not its lines.

### Changed outputs

- `to_hocr` (`--formats hocr`) writes a region's table as a `table` in its `ocr_table`: a row per `tr`, a cell per
  `td` (`th` for a column header, with its spans and box), each holding the region's lines that lie in it, else its
  text. The region's other lines are left out, as documents and scores leave them out, so no text of a table is
  written twice. `from_hocr` reads a cell's own `bbox` before its lines' and linecaster's extension of a cell.
- `to_hocr` writes a region's formula as MathML in its `ocr_math`, as hOCR 1.2 asks (it wrote an empty paragraph):
  a `math` element with the LaTeX as `alttext` and as a TeX `annotation`, around its presentation MathML, in place
  of the region's lines. `from_hocr` reads an `ocr_math`'s MathML as the region's formula.
- `to_page` (`--formats page`) writes a region's table as a `TableRegion` (`rows`, `columns`) of cells, each a
  `TextRegion` with its `TableCellRole` (row, column, spans, header), its box and the region's lines that lie in it,
  else its text; a formula region without its lines (PAGE has no place for LaTeX). `from_page` reads such cells as
  the region's table, from linecaster's files and other software's, instead of as regions of their own.

### Changed

- A new core dependency, `latex2mathml` (pure Python, no dependencies of its own), converts a formula's LaTeX to
  the presentation MathML hOCR holds; LaTeX it cannot convert gets an empty presentation, and its annotation keeps
  the LaTeX exactly.

## 0.21.2 (2026-12-22)

The OmniDocBench export writes every table of a prediction as a table. The suites' table scores change where a
model's table was not a data table by `table_kind`.

### Upgrade notes

- **Score with `omnidocbench-suite` again** where tables matter: its `table_*` rates (TEDS, TEDS structure-only, the
  table edit distance) change on pages where a prediction's table was a contents list or a layout table by
  `table_kind`, written as text before, a table now. No hash changes; the ground truth is written as before.

### Fixed

- `export` (`linecaster ground-truth export omnidocbench`, and the export of `omnidocbench-suite` and
  `omnidocbench-cdm-suite`) wrote a prediction's tables by the ground truth's rule (`--tables data`), so OmniDocBench
  could not pair such a table with the ground truth's. The ground truth's kinds alone decide which tables are scored.

## 0.21.1 (2026-12-22)

A ground-truth table is scored against any table of the output, whatever kind the output's table has. TEDS and the
other measures of tables and elements change where an output table was not a data table by `table_kind`.

### Upgrade notes

- **Score tables again.** Rows of the `table` slot (`pubtabnet-teds`, `pubtabnet-teds-structure`) and of the
  `element` slot change on pages where the output writes a table that `table_kind` takes for a contents list or a
  layout table: such a table was the output's text, so the ground truth's data table had no partner and scored 0;
  it is now its partner. The page summary's `tables_output` counts every output table. No hash changes; page texts,
  page rates and the OmniDocBench suites are not affected.

### Fixed

- The output's elements were cut by the ground truth's rule for tables (`table_kind`): a list of entries the output
  writes with leaders (`Karl . . . . . | 207`) counts as a contents list by its words, and the ground truth's data
  table (`Karl | 207`) was then scored 0. Only the ground truth's kinds decide which tables are scored, as in
  OmniDocBench, which sorts no prediction table.

## 0.21.0 (2026-12-22)

The preset `deepseek-ocr-2-markdown` is removed. No number changes.

### Upgrade notes

- **The preset `deepseek-ocr-2-markdown` is removed** (a removed catalog id, so a breaking change). A pipeline,
  recipe or run that names it no longer resolves; use `deepseek-ocr-2`.

### Removed

- Preset `deepseek-ocr-2-markdown` (DeepSeek-OCR-2 with the card's document prompt without `<|grounding|>`, added in
  0.18.1).

## 0.20.1 (2026-12-21)

The formula toolchain installs again: micromamba is pinned as its conda-forge package. No number changes.

### Upgrade notes

- **`texlive-imagemagick-ghostscript` and `omnidocbench-cdm-suite` have another hash**, and so does every benchmark
  or recipe that names `omnidocbench-cdm-suite`. Their records from 0.20.0 and from 0.20.1 name different hashes for
  the same program: the micromamba that runs is byte for byte the one 0.20.0 pinned, and scores are the same.
  An installed toolchain of 0.20.0 is installed again under the new hash (`linecaster toolchains install
  texlive-imagemagick-ghostscript`).

### Fixed

- **`linecaster toolchains install texlive-imagemagick-ghostscript` refused its micromamba on every machine**
  ("its sha256 is …, the pin is …"). The files of micromamba's GitHub release 2.10.0-0 were uploaded again under
  the same release, with another install prefix written into the program, so the pinned file no longer downloads.
  The entry now pins conda-forge's package `micromamba-2.10.0-0.tar.bz2` for each platform (the SHA-256 the
  channel's index states) and takes only `bin/micromamba` from it, the program the old pins named. A GitHub
  release file is no longer pinned (the toolchain's card).

## 0.20.0 (2026-12-21)

Swappable scoring decisions: what linecaster decides in a scoring (the texts compared, the matching of elements,
each measure's pooling, the bootstrap's unit) is named in every benchmark and evidence record, the texts and the
matching as catalog entries. Every number of 0.19.2 stays as it was (`tests/evaluation/test_frozen_0_19.py`: rows,
rates, intervals, slices, strata, scorer and lane hashes, page measures), and a record of 0.19 stays comparable with
one of 0.20 that scored alike.

### Upgrade notes

- **Benchmarks are `linecaster.benchmark/5`**, and every benchmark's hash (`sha256`) changes with the format. A
  measure is `{scorer, pooling}` (`cer: {scorer: ocrd-cer, pooling: micro}`; `cer: ocrd-cer` is refused); `texts` and
  `lanes` are required unless the scoring recipe names them, `bootstrap.over` (`items` or `clusters`) is required, and
  `elements.matching` is required where a measure of the `element`, `table`, `formula` or `order` slot is named
  (unless the scoring recipe names it). `/1` to `/4` files are read, with a `BenchmarkWarning`, naming what 0.19
  scored with: each measure `micro`, the texts `full` and `body` and the lane `diplomatic` where the file names none,
  the matching `ngram-containment`, the bootstrap over `items`. Write `linecaster benchmark init` again, or add these
  fields. `Benchmark.sha256_4` is the hash the definition had as a `benchmark/4` (`None` where that format cannot say
  it).
- **Evidence records are `linecaster.evidence/5`**: `scoring.texts` (by id and hash), each measure's `pooling` (and
  its own `texts` and `lanes` where it has them), `scoring.elements.matching`, `scoring.aggregation` with `over` and
  `cluster` in place of `pooling`, and `benchmark.sha256_4`. `/4` records are read naming 0.19's choices (the texts
  their rates name, else `full` for the measures of the suite's recipes, else `full` and `body`; `micro`,
  `ngram-containment`, items; `sha256_4` their benchmark hash). `comparable()` compares by `sha256_4` where both
  records have one, so an upgraded 0.19 record and a 0.20 record of the same definition are comparable.
  `schemas/benchmark-4.json` is removed and `benchmark-5.json`, `evidence-5.json` added.
- **Page measures are `linecaster.page-measures/3`**: the furniture-neutral columns are named by the scored text,
  `cer_furniture-neutral_alnum` (was `cer_neutral_alnum`); `/2` and `/1` tables are read, upgraded, where their
  furniture-neutral comparison was made with the entry's settings (4 lines, 2/3); one made with other
  `--furniture-lines` or `--furniture-share` is refused (no entry names them): make its page measures again. The
  metadata's `furniture` is `computed` (the scored text computed from the texts export and its lanes, by hash). Each
  column names its measure's `pooling`, and `sample report` pools by it (a `macro` measure's rate is the mean of the
  pages' rates, as in the evidence); `report.report(..., pooling=)` (column -> pooling, `report.poolings(meta)`) is
  required.
- **`linecaster sample report --text ID`** (default `furniture-neutral`) replaces `--furniture-lines` and
  `--furniture-share`; `report.page_measures(text=)` replaces `furniture=`. The furniture rule's settings (4 lines,
  2/3) are the entry `furniture-neutral`'s; another setting is another scored text.
- **Removed, without aliases:** `counts.ILLEGIBLE`, `lanes.REPLACEMENT`, `tokens.REPLACEMENT` (the rule for U+FFFD is
  `linecaster.evaluation.illegible`: `REPLACEMENT`, `STATEMENT`); `render.TEXTS` (the scored texts are catalog
  entries, `render.scored_text(id)`); `report.FURNITURE_LINES`, `FURNITURE_SHARE`, `set_aside`, `neutral` and
  `furniture_lines` (in `render.FurnitureNeutral`); `ElementSettings.matching()` (now `settings()`; the matching is
  the entry `elements.matching` names, `metrics.matcher(ref)`).
- **The scoring recipes name their pooling and matching** (`options.pooling: micro` in all three, `options.matching:
  ngram-containment` in `ocrd-pubtabnet-omnidocbench`), so their hashes change; no number does.
- **No silent defaults in the scoring functions:** `aggregate.rates(..., pooling=, cluster_of=None)` (replacing the
  fixed pooling by item), `metrics.score_page(truth, output, texts=, ...)` and `metrics.score_elements(...,
  matching=)` take them as required keyword arguments; `score_page`'s arguments after `output` are keyword-only. With
  `pooling="macro"`, a rate's `n` is the pages in the mean (those with a denominator). A page summary holds its
  `cluster` and the `task` that scored it. Page summaries written before 0.20 have no `cluster`: a bootstrap over
  clusters refuses them (score again).

### Added

- **The catalog kind scored text** (`scored-texts/<id>.yaml`, `linecaster.scored-text`): `full`, `body` (0.19's texts,
  hashed as they were scored) and `furniture-neutral` (the ground truth's body against the output with the page's
  furniture set aside, `render.FurnitureNeutral`, for the `text` slot), which a benchmark can now score (`texts:
  [full, furniture-neutral]`) as well as a report computes it.
- **The catalog kind matching** (`matchings/<id>.yaml`, `linecaster.matching`) and its entry `ngram-containment`: the
  matching of elements 0.19 did, its settings the unit (`grapheme`) and the lane bare elements are matched in again
  (`bare_lane: diplomatic`, which was a hidden default); its `differs` states where the OmniDocBench suite's matching
  departs. `ELEMENTS_VERSION` covers the cutting of elements only.
- **Pooling per measure** (`micro`, `macro`: the mean of the pages' rates) and **the bootstrap over clusters**
  (`bootstrap: {over: clusters, cluster: metadata.title}`), refusing a page without a value and an item split over two
  clusters.
- **A measure's own texts and lanes** (`measures: {cer: {scorer: ocrd-cer, pooling: micro, texts: [body], lanes:
  [alnum]}}`), not for the `formula`, `order` and `page` slots; every text and lane is still scored once.
- **The lane `omnidocbench-text`** (normalizations `omnidocbench-textcircled`, `omnidocbench-circled`,
  `omnidocbench-controls`, `omnidocbench-word-characters`): a text as the OmniDocBench suite compares it, tested
  against the suite's own `normalized_text` in the package's environment. It keeps U+FFFD (linecaster's rule) and
  leaves out the suite's conversion of inline LaTeX, as its `differs` states; strategies take an optional `differs`.
- **The scorer `omnidocbench-edit-text`**: the suite's normalized edit distance of texts (Levenshtein in code points
  over the longer length), an optimization tested equal to the suite's `call_Edit_dist`.
- **`report.ways(folder, column, quick, suite)`**: a scorer in linecaster's process and the suite it stands for as two
  page-measure parts of one column, whose paired difference the report computes; the metadata `ways` names both.
- **A page slot's export in shards**: where several tasks scored the pages, `prepared/<export>/task-<rank>/` per task
  (and `lacking/`), the suite run once per shard, one shard at a time, the rows put together in the pages' order and
  each shard's timeouts recorded in the work folder's `shards.json`. Tested equal to one run, with the OmniDocBench
  suite too. Suites are not run side by side in this release: under load a table's TEDS can exceed its timeout (120
  seconds) and score 0, which changes a number.
- **`ScorerTimeoutWarning`**: any timeout a reference scorer's rows count (`teds_timeouts`) is warned of, naming the
  scorer, the shard and the count.

### Changed

- `linecaster benchmark init` writes every choice the format requires: each measure `pooling: micro`, `texts: [full,
  body]`, `lanes: [diplomatic, reading]`, `bootstrap: {over: items}`, and `elements.matching: ngram-containment` where
  a measure compares elements.

### Changed outputs

- Every benchmark hash, and so the `benchmark.sha256` of every evidence record scored from now on (`sha256_4` keeps
  0.19's); the hashes of the scoring recipes `ocrd-pubtabnet-omnidocbench`, `omnidocbench-suite` and
  `omnidocbench-suite-cdm` (they name their pooling and matching). No rate, interval or row changes.

## 0.19.2 (2026-12-21)

OXR-1.0 without its makers' image: `oxr-1.0` runs the makers' page pipeline in an engine package of its own
(`linecaster-oxr`), attached to a vLLM server that linecaster starts on a free port, so it runs on any machine and
image with uv and names no port. A run of `oxr-1.0` is another run than before (*Changed outputs*). Tried on an x86_64 machine with one 20 GB GPU, one
task at a time, against the makers' image on the same GPU (NOTES.md); not tried on an aarch64 machine, on Ray, on
Hugging Face Jobs, or with two tasks on one GPU.

### Upgrade notes

- **`oxr-1.0` no longer needs the makers' image, and no longer starts its entrypoint.** Each task builds vLLM
  0.25.1 with the model's plugin in an environment of its own (uv, once per machine) wherever it runs. The machine
  must reach github.com when the engine first loads (the makers' layout code, fetched once per machine) and
  huggingface.co for the plugin (when the server environment is built), with the `git` command on the machine
  (uv installs the plugin from its git repository).
- **`--recognition oxr-1.0 --recognition-endpoint URL` now names a vLLM server** that serves the pin with the
  model's plugin under the name `SoMarkAI/OXR-1.0` (`http://HOST:PORT/v1`), not the makers' API on port 8000. For
  the makers' service that runs already, a preset of one's own keeps the engine `oxr.recognition.v1`
  (`linecaster-services`), which no preset of the catalog names any more.
- **`--gpu-memory-utilization` now also applies to a page engine's vLLM** (`surya-ocr-2.5`, `glm-ocr-doclayoutv3`,
  `paddleocr-vl-1.8-doclayoutv4`, `oxr-1.0`), in the place of the share the preset names. It was ignored there; a
  command line that passes it with one of these presets now starts vLLM with that share.
- **vLLM's share of the GPU's memory does not bound its process**: it starts at its share and about 2 GB more and
  grows into what is free (13 to 14 GB at shares 0.35 to 0.5 on a 20 GB GPU). Where tasks share a GPU, bound it in
  the run's environment, which the server inherits: `PYTORCH_CUDA_ALLOC_CONF=per_process_memory_fraction:0.48` held
  vLLM at 9.6 GB at a share of 0.30 (NOTES.md). linecaster sets no such bound itself.
- The OXR License (Apache-2.0 with additional terms that take precedence) covers the makers' pipeline code and the
  model's plugin as well as the weights; the engine installs and fetches them and holds none of them.

### Added

- **The engine package `linecaster-oxr` and its engine `oxr.recognition.v2`**: OXR's page pipeline as its makers'
  code runs it (`somark-oxr`, installed from the makers' repository at the commit the preset names). Their D-FINE
  layout service runs inside the engine's process, called by their own client over an in-process transport, and
  the OXR model behind the vLLM server the task starts; no port is fixed. The layout service's code, which the
  repository holds outside its installable package, is fetched from the same commit when the engine loads and used
  only if its git tree id is the pinned one. Its environment (`environments/linecaster-oxr.py`) pins torch 2.11.0
  and the makers' OpenCV (through the stub `stubs/opencv-python`, the headless build).
- **A page engine's vLLM can carry a model's own plugin**: `VendorServer` installs a preset's
  `serve.server_packages` into its vLLM, which uv then builds in an environment of its own (never the vLLM on
  `PATH`; `--server-env path` with such a preset is a `ServerError`), `{repo}` and `{revision}` being the model's,
  and `{model}` in a flag is the fetched pin's folder (`--chat-template {model}/chat_template.jinja`).
- `VendorServer(gpu_memory_utilization=...)`, which `linecaster transcribe --gpu-memory-utilization` sets: the
  share of the GPU's memory a page engine's vLLM takes, over the preset's.

### Changed outputs

- `oxr-1.0` is the engine `oxr.recognition.v2` (was `oxr.recognition.v1`, the client of the makers' API in their
  Docker image): the same weights, layout model, pipeline code, prompts, sampling and vLLM release (0.25.1 with the
  model's plugin and the makers' flags), served by linecaster. What differs from the image is in the preset's card
  (no picture files are written, numpy 2 and a newer pydantic, `VLLM_USE_FLASHINFER_SAMPLER=0`). The page record
  keeps its fields (`oxr__blocks_json`, `oxr__warnings`, `oxr__processing_ms`, the picture regions); its annotator
  names the new engine, the pipeline's commit and the layout model in the place of the API's route. NOTES.md has
  the comparison with the image.

### Fixed

- **A page engine's service that exits during a run now stops its task** (`ServerError`), checked as each page
  passes `VendorServer`. Before, every later page of the task failed as a page the model could not read, and the run
  went on.

## 0.19.1 (2026-12-21)

A task that is killed no longer leaves its vLLM server running; nothing else changes.

### Fixed

- **The vLLM a page engine attaches to ends with its task, however the task ends** (`surya-ocr-2.5`,
  `glm-ocr-doclayoutv3`, `paddleocr-vl-1.8-doclayoutv4`; and a vendor's image service, `falcon-ocr`, `oxr-1.0`).
  `VendorServer` started its service outside `linecaster.guard`, so a task killed without running its cleanup (a
  signal, a Job or a Ray worker stopped) left the service holding its GPU memory and port. It runs under the guard
  now, as every other server a task starts: the service ends when the task's process is gone. The guard also kept a
  thread inside `sys.stdin`'s buffered read, and the interpreter aborted at exit when it could not take that lock:
  the guarded command's exit code was lost. It reads the descriptor now and exits with the command's code.

## 0.19.0 (2026-12-21)

Scoring names what it measures exactly: every scorer's id says who defines the measure, a benchmark binds names of
its own (measures) to those ids, and every record names the measure, the scorer and its hash. Numbers do not change,
but for the grapheme cut of Myanmar, Khmer and Balinese text below.

### Upgrade notes

- **Every scorer has a new id**, definition first, and the old ids are refused (no aliases):

  | 0.18 | now | | 0.18 | now |
  |---|---|---|---|---|
  | `cer` | `ocrd-cer` | | `ned` | `omnidocbench-edit-element` |
  | `cer-codepoint` | `ocrd-cer-codepoint` | | `formula-ned` | `omnidocbench-edit-formula` |
  | `bag-of-words` | `ocrd-bag-of-words` | | `order-edit` | `omnidocbench-edit-order` |
  | `element-cer` | `ocrd-cer-element` | | `order-kendall` | `kendall-tau-order` |
  | `formula-cer` | `ocrd-cer-formula` | | `teds`, `teds-structure` | `pubtabnet-teds`, `pubtabnet-teds-structure` |
  | `dinglehopper-cer` | `ocrd-cer-dinglehopper` | | `omnidocbench`, `omnidocbench-cdm` | `omnidocbench-suite`, `omnidocbench-cdm-suite` |
  | `dinglehopper-wer` | `ocrd-wer-dinglehopper` | | `recall`, `over-extraction` | `bhl-ocr-eval-recall`, `bhl-ocr-eval-over-extraction` |

  Files written by 0.18 are read as before (below); a command line, a script or a new file names the new ids.
- **A benchmark names measures, not scorers** (`linecaster.benchmark/4`): `measures: {cer: ocrd-cer, teds:
  pubtabnet-teds}` in place of `scorers: [cer, teds]`, and `linecaster benchmark init --measure cer=ocrd-cer` in
  place of `--scorer cer`. A measure's name names its columns. A `benchmark/3` file is read with each scorer under
  the measure that keeps its columns' names (`cer: ocrd-cer`, `teds_s: pubtabnet-teds-structure`, `element_ned:
  omnidocbench-edit-element`, ...; `linecaster.evaluation.benchmark.SCORERS_0_18`), with a warning; to keep the file,
  write it again in the new form. Its hash changes: a benchmark's hash now covers its measures' names.
- **The scoring recipe `cer-wer-bow-teds-order` is gone.** linecaster's standard scoring is the recipe
  `ocrd-pubtabnet-omnidocbench` (`cer: ocrd-cer`, `wer: ocrd-wer`, `bag_of_words: ocrd-bag-of-words`, `teds:
  pubtabnet-teds`, `teds_s: pubtabnet-teds-structure`, `formula_ned: omnidocbench-edit-formula`; texts `full`,
  `body`; lanes `diplomatic`, `reading`). It is no default: a benchmark names it. Its WER is OCR-D's (`ocrd-wer`),
  not dinglehopper's, and it has no reading order. A `benchmark/3` that names the old recipe is read with that
  recipe's scorers, texts and lanes as before.
- **New formats of the files a scoring writes**, each read in its older form: score records `linecaster.score/3`
  (`measure` beside `scorer`; a `score/2` row is read with the new id, the measure, and its recorded hash); evidence
  `linecaster.evidence/4` (`scoring.measures` as `{name, id, sha256}` in place of `scoring.scorers`, `unit` gone,
  `words` only with the summary `role_words`; added: `illegible`, `aggregation`, `software`); page measures
  `linecaster.page-measures/2` (each column's measure, rate and hash). A reader of the files filters rows by
  `measure`, not by `scorer`.
- **Evidence of 0.18 and of this release are not comparable** (`linecaster evidence compare`): `ocrd-cer`'s hash is
  not `cer`'s (it has a second rate), the suites' rates were renamed, and a record of 0.18 states no illegible
  character's rule, no aggregation and no library versions. Score again to compare. Records are now comparable only
  with the same versions of `regex`, `rapidfuzz` and `uniseg` and the same main rate of each measure; the order of
  the measures no longer matters.
- **Score records are summarized only by the scorer that computed them**: `linecaster score` refuses rows of a
  measure that another scorer, or the same scorer with another hash, computed (such as rows of 0.18 among new ones),
  and `linecaster sample report` a folder whose rows another scorer computed than its evidence binds. Score again.
- **A benchmark refuses measures whose columns collide** with another measure's or with the columns a scoring writes
  besides them (`role_precision_…`, `role_recall_…`, `furniture_written_…`, `…_neutral_…`); a `benchmark/3` that
  names both scorers and a scoring recipe is refused when it is read, as 0.18 refused it.
- **Columns added**, none renamed: `cer_normalized_<text>_<lane>` beside every `cer_<text>_<lane>`; in page measures,
  the furniture-neutral comparison of every text measure whose scorer runs in linecaster's process (and each of its
  rates: `cer_neutral_<lane>`, `cer_normalized_neutral_<lane>`, `bag_of_words_neutral_<lane>`, ...), where 0.18 had
  `cer_neutral_<lane>` alone, named by the hash of the scorer that computes it now. The column names 0.18 wrote are
  written the same under the measures named as above, but one: a folder whose benchmark has no text measure scored
  in linecaster's process (only tables, formulas or a hosted scorer) gets no furniture-neutral column, where 0.18
  wrote `cer_neutral_<lane>` by a CER of its own.
- **The OmniDocBench suites' rates lost their prefix** in the entries (`text_edit`, `cdm`, `cdm_sample`); the measure
  `omnidocbench` gives the columns their old names (`omnidocbench_text_edit`), `omnidocbench_formula` the CDM's
  (`omnidocbench_formula_cdm`).
- **Character counts of Myanmar, Khmer and Balinese text can change.** Grapheme clusters are now cut by `regex`
  (see Changed), which joins a consonant stacked with a virama or coeng to the next consonant (one cluster where
  uniseg 0.10 cuts two). Scores of text without such stacks are the same.

### Added

- **Measures**: a benchmark or a scoring recipe binds names to exact scorer ids; rows, rates and columns are named by
  the measure, and every record names the measure, the scorer and the scorer's hash. A scorer entry may name its
  main rate (`main`), whose column is the measure's name alone; its other rates are `<measure>_<rate>`. Rate names
  are the entry's own and need no longer be unique across the catalog.
- **`ocrd-wer`**, OCR-D's word error rate, of the kind `definition`: the Levenshtein distance in words over the
  reference's words (`wer`, the main rate) and, as `normalized`, the formula the specification gives (errors over
  errors and correct words). Its words are the specification's: the runs between whitespace without leading and
  trailing punctuation (the new tokenizer `ocrd`), so `e-mail` is one word; a word of the ground truth with a U+FFFD
  is neither an error nor a word.
- **`ocrd-wer-uax29`**: `ocrd-wer` with the words of `ocrd-bag-of-words` (UAX #29), so that a WER and a bag-of-words
  error count the same words (`e-mail` is two).
- **`ocrd-cer` has OCR-D's normalized CER** as a second rate (`normalized`: errors over errors and correct
  characters); `cer` stays the main rate.
- **Evidence states what a scoring decides**: the rule for an illegible character (`scoring.illegible`), the
  aggregation (`scoring.aggregation`: micro pooling, a percentile bootstrap over items), and the versions of
  `regex`, `rapidfuzz` and `uniseg` (`scoring.software`).
- **`sources` on normalizations, strategies, rendering policies and comparison policies**, optional and outside
  their hashes; filled for the normalizations and the strategy adopted from Omni Parse Bench's comparison fold. An
  entry without sources is shown as linecaster's own rule.
- **`linecaster scorers list`** marks the main rate and lists each scoring recipe's measures.

### Changed

- **The furniture-neutral comparison is computed by each text measure's own scorer** (`linecaster sample report`'s
  page measures), not by a CER of its own; its columns name the measure, the scorer and its hash, and
  `furniture_written_<lane>` is a summary that names no scorer. For `cer: ocrd-cer` the numbers are 0.18's.
- **`linecaster scorers check`** names each scorer checked by the measure the benchmark binds it to, else by its id
  with underscores.
- **Grapheme clusters are cut by compiled code**: `linecaster.evaluation.counts.units` and the `characters`
  tokenizer use `regex`'s `\X` (already a core dependency) where they used uniseg's pure-Python cutter, which took
  about half of a scoring run's time. uniseg stays for word, sentence and line boundaries.
- **`ocrd-cer` is tied to OCR-D's evaluation specification, not to a tool.** Its entry is of the kind `definition`
  (it was an optimization tested equal to dinglehopper's CER): the specification's formula, and what the
  specification leaves open as `ocrd-cer` decides it (the cluster rule, illegible characters, no normalization in the
  scorer). `ocrd-cer-dinglehopper` and `ocrd-wer-dinglehopper` stay as the scorer package's own measures; `ocrd-cer`
  is no longer held equal to them. `ocrd-cer-element` and `ocrd-cer-formula` equal `ocrd-cer` as before: a chain of
  optimizations may now end at a definition as well as at outside code (`linecaster catalog verify`).

### Changed outputs

- **Catalog index**: every scorer's id; the hash of `ocrd-cer` (a second rate) and of the two OmniDocBench suites
  (their rates' names); `bhl-ocr-eval-recall` and `bhl-ocr-eval-over-extraction` run their code at the tag
  `board-2026-12-15`, which the code's board asks a score to cite (it was `board-2026-12-03`; the scoring code is the
  same, scorer 3.0, norm 2026-11-30a). Every other scorer's hash is 0.18.3's under its new id. Normalizations, strategies and
  policies keep their hashes.

### Removed

- The scoring recipe `cer-wer-bow-teds-order` (see the upgrade notes).
- `scoring.unit` of evidence, which guessed the unit from the scorers' ids.

## 0.18.3 (2026-12-19)

Several tasks of a page engine that attaches to vLLM run on one machine, and a resumed run on Ray ends without an
error when its tasks finish; nothing else changes.

### Upgrade notes

- **Run again what read with several tasks of `surya-ocr-2.5`, `glm-ocr-doclayoutv3` or
  `paddleocr-vl-1.8-doclayoutv4` on one machine** if its tasks failed with connection errors or if its timings
  matter: the tasks shared one port (see Fixed). Page records that were written hold the model's reading. Runs with
  one task a machine are not affected.
- **`VendorServer(port=...)` defaults to `None`** (a free port); it was 8000. A pipeline that lists the component by
  hand and attaches something else to port 8000 names the port: `VendorServer(preset, port=8000)`.

### Fixed

- **Several tasks of a page engine that attaches to vLLM can run on one machine** (`surya-ocr-2.5`,
  `glm-ocr-doclayoutv3`, `paddleocr-vl-1.8-doclayoutv4`). `VendorServer` started every task's vLLM on port 8000;
  vLLM binds with port reuse, so the servers shared the port, each task's requests were spread over all of them,
  and a task that ended took its server away under the others, whose pages then failed with connection errors.
  vLLM now listens on a free loopback port the task reserves (`VendorServer(port=None)`, `reserve()`), and the
  task's engine server starts the engine with that address (`EngineServer.attach`, the engine's `endpoint`).
  Where no engine server of the task hosts the preset, vLLM stays on port 8000 and a second task on the machine
  is refused (`ServerError`) instead of sharing it. A vendor's service image keeps its fixed ports. Runs with one
  task a machine are not affected; texts read by tasks that shared a port came from servers started alike, but
  their timings are not those of one task on one GPU.
- **A resumed run on Ray whose remaining tasks all finish no longer ends with an error** when its folder is on a
  file system that caches listings (a bucket). The launch listed the completion markers when it started and
  counted them again from that cached listing when its tasks, which write theirs from other processes, were done:
  it reported the tasks it had just run as unfinished ("N of M tasks did not finish") and exited 1, though every
  page record and marker was written. The launch now lists anew before it counts (`forget_listings`), and the
  local executor's closing count does too. Nothing was lost: a further launch found every task done.

## 0.18.2 (2026-12-18)

Samples of large collections declared as sampling designs, with draws, estimates and reports of scored runs on them;
judgment tasks that a judge and people answer in one format, with a review tool, agreement and corrected rates;
truth checks that find ground-truth pages to review; and two transcriptions of one edition compared word by word.
Every seeded step shares one default seed.

### Upgrade notes

- **The default seed is 42, for every seeded step** (`linecaster.data.sample.DEFAULT_SEED`); it was 0. A sample
  rule or a benchmark file without `seed`, `run --sample` without `--sample-seed`, `benchmark init`, the splits of
  `ground-truth publish`, `scorers check` and the bootstrap of scored rates now draw with 42. To repeat an earlier
  result, give the old seed: `--seed 0`, `--sample-seed 0`, or `seed: 0` in the file. A file or record that names
  its seed is read as before.
- **Scores in the lane `alnum` change** where a text holds markup tags (see Changed outputs). Score again to
  compare with results of this release.

### Added

- `linecaster sample report`: `--p-value normal` (pairs' p-values from the bootstrap standard error), the margin test
  after Holm (`beyond_noise_holm`), `--fpc` (finite-population correction of a page list), `post-expected:TABLE`
  (post-stratification cells fixed by expected pages), and `--furniture-lines`, `--furniture-share`.
- Sampling designs (`linecaster.data.sampling`, `linecaster.sampling-design/1`, [sampling designs](docs/reference/sampling.md)):
  a sample drawn from a large collection declared as a YAML file, every decision with its `why` (population,
  filters and exclusions, an order by `sha256` of the seed and the page id, strata, sample sets drawn one after
  another from their frames, sizes from a total, cluster limits, what a short set does, tags and halves, an earlier
  draw to contain). `linecaster sample draw DESIGN POPULATION OUT [--total T]` writes a draw record:
  `draw.parquet` (each page with its set, stratum, weighting cell, design weight and inclusion probability),
  `draw.yaml` (the manifest, `linecaster.draw/1`: the design's and the population's hashes, the counts of every
  set, what ran short, what was carried) and the design. A draw does not depend on the table's row order, and the
  same inputs give the same bytes. A nested draw contains the earlier one; pages excluded after the fact are
  replaced from their own set's frame while every other page stays.
- Estimates from a draw record (`linecaster.evaluation.estimates`, `linecaster sample estimate`): a rate for the
  population, a stratum or a set's frame, with design weights or pooled as drawn, a percentile bootstrap interval
  over clusters (or pages, `--resample pages`) within weighting cells (the same resamples for every system), and a sentence saying which pages
  the number speaks for.
- Reports of scored runs on a drawn sample (`linecaster.evaluation.report`, `linecaster sample report RECORD
  SYSTEM=FOLDER... --out OUT`, [sampling designs](docs/reference/sampling.md#reports)): each page's measures
  (`linecaster.page-measures/1`: every scorer's rates per page as the evidence record pools them, and the
  furniture-neutral comparison from the scoring's texts export), rates per system with intervals under named
  weightings (as drawn, design weights, strata summed with censuses counted once, title-balanced, post-stratified
  by cluster to known page counts, or another draw's weighting cells), a page list read as a simple random sample
  in place of a draw record, another column as the clusters (`--cluster-column`), page-mean rates (`<measure>@page`), variants as domains (conditions on the record's columns, a
  page table, a findings table or each system's own flags), pages excluded, paired differences in the same
  resamples with bootstrap p-values and Holm's adjustment, groups of systems no pair separates, a too-few rule, and
  `report.yaml` (`linecaster.report/1`) with every input by `sha256`.
- `linecaster.evaluation.estimates.Estimator`: the resampled values of an estimate, for many systems on one record;
  `estimate` takes a `domain`. Weights `strata` (`sample estimate --weights strata`) sum a target's strata, each
  estimated by itself: a census once per page and never resampled, a sampled stratum post-stratified by its set's
  weighting cells where the set's other strata are censuses. `ClusterMean`: the mean over clusters of each
  cluster's rate.
- One default seed, `linecaster.data.sample.DEFAULT_SEED`, and a `--seed` on every seeded command
  (`sample draw --seed` replaces a design's seed; a design's `seed` is optional).
- `linecaster.errors.SamplingError`.
- Judgments ([judgments](docs/reference/judgments.md)): judgment tasks as catalog entries (`judgments/<id>.yaml`,
  `linecaster.judgment`: target `page`, `region`, `line`, `text`, `pair` or `difference`, a scheme, views, a rubric,
  an order for two sides), answered by a judge and by people in one format. New vocabularies `difference`,
  `block_difference`, `preference`, `error_attribution` and `truth_check`, and tasks `transcription-difference`,
  `transcription-block-difference`, `output-preference`, `error-attribution` and `ground-truth-check`. Vocabularies take the targets `text`, `pair` and `difference` and a `mirror` (the value each
  becomes when A and B change places).
- The judge engine `tagging.judge.v1` and its presets `gemma-4-12b-qat-judge` and `qwen3-vl-8b-judge` (models
  `gemma-4-12b-it-qat-w4a16` and `qwen3-vl-8b-instruct` pinned): a question generated from the task and its
  vocabulary, the reply held to the scheme by structured outputs, the answer's probabilities renormalized over the
  verdicts, every sampling parameter sent (temperature 0, a seed), both orders asked for two sides (inconsistent
  orders are `cannot_tell`), answers cached under the request's hash.
- `linecaster judgments run|sample|export|import|agree|estimate`: verdicts of models and people
  (`linecaster.verdict/1`) on items (`linecaster.judgment-item/1`); a review sample by a generated sampling design
  (strata by the judge's verdict, disagreements first, inclusion probabilities); the review folder (a static review
  tool with blind and check modes, sides in a seeded order, a disagreement filter, a verdict file to download),
  W3C Web Annotation, Label Studio and Argilla exports, and imports of the tool's files and Label Studio exports;
  agreement (raw, Cohen's kappa, Gwet's AC1, Krippendorff's alpha, Fleiss' kappa, confusion tables, cluster
  bootstrap); rates people-only and corrected (stratified PPI++), with intervals.
- **Truth checks**: `linecaster ground-truth check TRUTH --checks ID|FILE.yaml [--reference NAME] [--findings
  OUT.parquet] [--signals OUT.parquet]` applies a check set to a ground truth's pages and reports what each check
  found (`linecaster.evaluation.checks`). A check is data: bounds on the page's signals (a decision tagger's
  probabilities, what the ground truth records, a comparison with a reference transcription such as the delivered
  OCR, patterns, the page's place in its item), the kind of defect it finds (`non_corresponding`, `partial`,
  `structure`, `markup`) and an action (`review` or `exclude`). Findings and signals are written as
  `linecaster.truth-findings/1` and `linecaster.truth-signals/1`, naming the check set and each check by hash.
- A new kind of catalog entry, the check set (`checks/<id>.yaml`, `linecaster.check-set`), and the check set
  `ocr-decision-0.8b-reference` (twenty checks, all for review).
- Preset `ocr-decision-0.8b-truth`: ocr-decision-0.8b's questions about a ground truth's page (`blank`, `has_table`,
  `has_equation`, `has_figure`; `extra`, `omission` with the transcription), asked of flide.
- Property scheme `has_figure` (a page holds a figure, an illustration or a photograph), with its vocabulary.
- `tagging.decision.v1` takes `api: systemone`: a decision server's own route (flide's `/v1/systemone`), the
  questions about the page in one request and those about the transcription in another, with the probability the
  server calibrates; with `states: shared`, all of a page's questions in one request with the transcription in the
  state (faster; what the page holds is then asked with its transcription in view). `chat` (an OpenAI-compatible
  server) stays the default; existing presets are unchanged.
- `linecaster.testing.chat.fake_chat_server(routes=...)`: the POST routes the fake server answers.
- `linecaster transcriptions compare A B OUT` and `linecaster.evaluation.comparison.compare(a, b, policy)`: the
  words of two sequences of pages (page records, or an HTML edition read with its conventions) aligned on unique
  n-gram alignment anchors (their longest increasing chain) with Levenshtein between them; small differences
  classified (`word_substitution`, `word_missing_or_extra` substantive; `page_divided`, `compound`, `join_split` and
  others not), large differences kept apart; the edition test maps B's page breaks onto A's page starts. Writes
  `comparison.json` (the record: policy, strategy and rendering policy with their hashes, each side's sources and
  conventions), `pages.parquet`, `differences.parquet`, `large.parquet`. Needs the `rapidfuzz` extra.
  ([comparison](docs/reference/comparison.md))
- A catalog kind, the comparison policy (`comparisons/<id>.yaml`, schema `linecaster.comparison`), and its entry
  `editions`: the `body` of the new rendering policy `running-text` (footnotes, sidenotes, tables and pictures
  nowhere), the strategy `reading`, 6-word anchors, small differences up to 3 words a side, the edition test at 0.8
  of A's words aligned and 0.7 of at least 5 tested page breaks landing within 2 words of a page start.
- HTML editions with page breaks: the conventions decision `page_break` (a page of the print begins at the element;
  its label from its text or an attribute, `extract` a regular expression whose group is the label; an element
  without a label is read as HTML, so that an anchor inside it may be the page break) and
  `linecaster.formats.edition.read_edition`, which reads a whole book's HTML into one page record per printed page.
  Read as one page (`HtmlConverter`), a page break prints nothing.
- Conventions entries `gutenberg` (a distributor's boilerplate around an ebook's text) and
  `distributed-proofreaders` (extends it: page numbers as page breaks, footnotes and their marks, sidenotes, line
  numbers, transcriber's notes, captions, links added to the table of contents).
- Normalizations for comparison only: `ae-oe` (æ and œ as ae and oe) and `primes` (′ ‵ as ', ″ ‴ ‶ ‷ ⁗ as ").
  `quotes` stays as it is: a prime is no quote, and `typography` already folds primes for its lane.

### Changed outputs

- **The lane `alnum` starts with the new normalization `markup-tags`** (lane hash `sha256:0c6b2f7b…`, was
  `sha256:569a83c5…`). On both sides it removes:
  - comments;
  - a bare tag of any name: `<MERGE>`, `</del>`, `<br/>`;
  - a tag whose every attribute is `name=value` or a known HTML boolean attribute: `<td colspan="2">`;
  - LaTeX `\begin{…}{spec}` / `\end{…}`.

  Inline tags leave no space. Angle brackets around free words stay text, so a stray `<` … `>` in an output still
  counts its words. Before, letters of unknown tags, of tags inside a formula's dollars, and of environment names
  and column specifications survived the lane in some outputs. Scores in the lane `alnum` change where a text holds
  such markup.
- **Draws and resamples without a given seed use 42, not 0** (upgrade notes).

## 0.18.1 (2026-12-17)

0.18.0 left the engine and scorer packages at `linecaster>=0.17,<0.18`, so its environments did not resolve and
`transcribe` and the other pipeline commands failed when installed from the tag. They take `linecaster>=0.18,<0.19`
now; nothing else changes. Use 0.18.1, not 0.18.0.

## 0.18.0 (2026-12-17)

Runs on rented machines through SkyPilot (`--on sky-jobs`), with a ledger and a required cap, and task ranges that
let several machines share one run. Tables and formulas that models wrote but the scorers did not read are read now,
three readers no longer put what is not the page's text into its lines, and three page presets read differently
(GLM-OCR's footnotes, Falcon OCR's loops, a DeepSeek-OCR 2 preset without grounding). Tried end to end on one GPU
against a stand-in for a cloud's API.

### Upgrade notes

- **Scores of stored transcriptions change** (the element rule's version is 3). Score again to compare with
  results of this release. Re-read the stored raw outputs of `chandra-ocr-2`, `surya-ocr-2.5` and
  `olmocr-2-7b-1025-fp8` to get the fixed readings. Transcriptions of `glm-ocr-doclayoutv3` and `falcon-ocr-1.5`
  change at reading time, so their pages have to be read again.
- **`--on sky-jobs` needs SkyPilot installed on its own** (it is not a dependency or an extra) and its API server
  running. `--gpu`, `--max-hourly` and `--max-dollars` are required.

### Added

- `--on sky-jobs`: a pipeline's tasks as SkyPilot managed jobs, one single-GPU machine per job (`--tasks-per-job`
  tasks each) in the run's image, on the infrastructure `--infra` names (Vast by default, datacenter hosts only
  unless `--any-host`), with GPU types in order of preference (`--gpu`), machines at once (`--machines`), disk,
  a time limit per job (`--timeout`), SkyPilot's restarts (`--max-restarts`) and config overrides
  (`--sky-config`). The launching command keeps a ledger (`logs/sky-ledger.jsonl`) and holds the run to a cap:
  `--max-hourly` and `--max-dollars` are required. `linecaster sky-jobs status|stop OUT`. `--dry-run` prints the
  jobs, task ranges, hours and dollars at most without SkyPilot. SkyPilot is not a dependency: it is called through
  its own installation and API server. The run record names the machines asked for (`machines`).
- Preset `deepseek-ocr-2-markdown`: DeepSeek-OCR-2 with the card's document prompt without `<|grounding|>`. With
  grounding the model often stops before a page's footnotes; without it, it writes them, but its tables come out as
  LaTeX arrays (read as formulas) and it marks no regions. `deepseek-ocr-2` stays as it is.
- Task ranges of a local run: `--local-tasks M --local-rank-offset K` (datatrove's `local_tasks` and
  `local_rank_offset`) run some of a run's `--tasks` on this machine, so several machines share one run folder.
  Each range keeps its own stats, executor file and run record; the last one merges `logs/stats.json`.

### Changed outputs

- **`glm-ocr-doclayoutv3` reads footnotes, side notes and references.** The SDK abandons its `footnote`,
  `aside_text` and `reference` regions as it ships; on book pages the footnotes were then missing wherever the
  layout model classed them as footnotes. The engine's new option `read_labels` moves abandoned region types to the
  SDK's text task; the preset reads these three. Running heads and feet and page numbers stay left out.
- **`falcon-ocr-1.5` has a no-repeat n-gram guard** (`no_repeat_ngram_size` 35, `no_repeat_window` 128, the values of
  `ovisocr3` and `qianfan-ocr`): the rule of vLLM's guard for OCR models on the library's greedy decoding. Without it
  the model went round a loop until its 8,192 tokens were used. The page's measurements count the guard's bans
  (`no_repeat_bans`).
- **OTSL tables are tables.** A region reader stores each region's completion as its one line; a completion in OTSL
  (`<fcel>…<nl>`) is now read as a table by the element rule (TEDS) and written as an HTML table by the OmniDocBench
  export, and the `markup` normalization removes OTSL tokens from text (they counted as words before).
  New: `linecaster.formats.otsl`.
- **A region whose whole text is one display formula is a formula** (`\[…\]`, `$$…$$`, with an equation number
  dropped) for the element rule, as the OmniDocBench export already read it.
- **Lines outside every region are read as Markdown.** On a page whose model marked only its pictures as regions, its
  Markdown tables and display formulas outside them were text; they are tables and formulas now.
- **LaTeX inside `<math>`** (no `alttext`, no MathML children) is the formula, in the HTML importer: Chandra OCR 2
  writes its formulas so, and they were lost.
- **Chandra OCR 2: what it writes about an image, figure or diagram is a description**, not text of the page.
- **Surya: a block whose HTML is one table is also a table**, whatever its label (contents lists, lists).
- **olmOCR 2: the YAML front matter is no line of the page** (it stays in the raw output and in
  `olmocr__front_matter`); it was about 97 characters of every page's text.
- **The repair pass never keeps an empty answer over one with text** (`kept_pass`): a repair that finished empty
  replaced a first answer cut off at its cap.

## 0.17.5 (2026-12-16)

`granite-docling-v2-2b` runs on HF Jobs; nothing else changes.

### Fixed

- **`granite-docling-v2-2b` runs on HF Jobs.** In a Job's vLLM image, `--server-env auto` took the image's vLLM (the
  preset's release) and installed the preset's server packages (a vLLM nightly, transformers 5.23.0) with
  `--python python3`, which inside `uv run` is the pipeline's own environment: they replaced 16 of its packages while
  it ran, Pillow 12.3.0 with 13.0.0 among them, after which a WebP page no longer decoded (`UnidentifiedImageError`),
  and huggingface_hub 1.16.1 with 2.4.0 (an `ImportError` while writing to a bucket). Granite Docling's
  adapter now declares that it installs into its server (`setup_installs`), so its server is always built by uv, as
  its card says and as it does on a machine without vLLM. No other preset changes.

## 0.17.4 (2026-12-16)

`nemotron-3.5-parse` runs on HF Jobs; nothing else changes.

### Fixed

- **`nemotron-3.5-parse` runs on HF Jobs.** In a Job's vLLM image, `--server-env auto` took the image's vLLM (the
  preset's release) and installed NVIDIA's plugin into the image's Python, where NVIDIA's constraints (torch 2.11.0
  and NCCL 2.28.9) conflict with the image's uv override (NCCL 2.30.7): vLLM did not start. A preset whose setup
  script installs into its server (the adapter's `setup_installs`, only Nemotron's) now always gets a server
  environment built by uv, as it does on a machine without vLLM, and that build and the setup script run without
  uv's settings that change a resolve (`UV_OVERRIDE`, `UV_CONSTRAINT`, index settings), which an image may set. No
  other preset's server changes.

## 0.17.3 (2026-12-16)

`falcon-ocr-1.5` fits a 24 GB GPU; its text is unchanged. `dots-mocr`, `oxr-1.0` and `surya-ocr-2.5` fit one as they
are (NOTES.md).

### Changed

- **`falcon-ocr-1.5` fits a 24 GB GPU (an L4)**: its KV cache is 256 pages of 128 tokens (5.5 GiB) instead of the
  library's 1,536 (33 GiB, which it allocated at start-up and which ran out of memory on an L4). A page needs at
  most 64. The text is unchanged: identical on 56 pages with both sizes. Its entry's hash changes.

## 0.17.2 (2026-12-16)

Three page presets on the CPU (Indra OCR 1.2, Indra Tiny, LiteParse with OCRia-nano), MiniCPM-OCR with its makers'
layout step, and every vLLM server started without FlashInfer's sampler. No existing preset's settings change.
Tried on an aarch64 and an x86_64 machine (NOTES.md).

### Added

- **Three page presets on the CPU, each as its makers' package runs it:**
  - `indra-ocr-1.2` and `indra-tiny`: `indra-ocr` 1.3.1 (its latest release) with its two model sets, Indra OCR 1.2
    (`datalab-to/indra-ocr` at `v1.2.0`) and Indra Tiny (`datalab-to/indra-tiny` at `v1`), through the new engine
    `indra.recognition.v2` in the new package `linecaster-indra2`. The preset `indra-ocr` stays on `indra-ocr` 1.1.2
    in `linecaster-indra`, unchanged.
  - `liteparse-ocria-nano`: LiteParse 2.24.0 with its OCRia-nano models 1.5.1 (the release LiteParse is built for),
    rendering the page as Markdown, through the new engine `liteparse.recognition.v1` in the new package
    `linecaster-liteparse`.
  - The models `indra-tiny` and `ocria-nano`, and a pin of `indra-ocr` at `v1.2.0`, are in the catalog.
- **The recipe `minicpm-ocr-1.0-doclayoutv3`**: MiniCPM-OCR 1.0 with the layout step its makers' SDK runs before it
  (PP-DocLayoutV3, the preset `pp-doclayoutv3`), the region preset `minicpm-ocr-1.0` unchanged. Its serving
  settings fit a 24 GB GPU (an L4) as they are.

### Fixed

- **A page engine's vLLM server starts with `VLLM_USE_FLASHINFER_SAMPLER=0`**, as a chat preset's always has
  (`VendorServer`, the presets `surya-ocr-2.5`, `paddleocr-vl-1.8-doclayoutv4` and `glm-ocr-doclayoutv3`). Without
  it vLLM's warm-up compiles FlashInfer's sampler, which needs a CUDA compiler that a Job's image may not have, and
  the server did not start. A value set already wins. Greedy decoding is not affected.

## 0.17.1 (2026-12-15)

Raw Tesseract as tesserocr runs it by default, on tesserocr 2.13.0, and Nemotron 3.5 Parse on Ada GPUs. Tried on an
aarch64 and an x86_64 machine (NOTES.md).

### Changed outputs

- **`linecaster-tesseract` runs tesserocr 2.13.0 (Tesseract 5.5.4) in place of 2.12.0 (5.5.3).** The line presets
  (`tesseract-best-*`, `tesseract-fast-*`) read the same text as before on linecaster's test pages (NOTES.md).
- **`tesseract-fast-eng-page` is `legacy`**, kept for runs that named it: the same setup as `tesseract-eng-page` but
  with tessdata_fast. The page engine now hands Tesseract the image file as tesserocr's README does (decoded by the
  wheel's own Leptonica) instead of pixels decoded by linecaster, so its text changes a little.
- **`nemotron-3.5-parse` runs on vLLM's default attention backend, no longer on FlashAttention 3**, so it runs on Ada
  GPUs (L4) as well as Hopper. The maintainer's rule: what shapes the text comes from the model's makers (prompt,
  decoding, image size, the plugin and its MTP, all unchanged); the attention kernel is a serving choice. On
  linecaster's test pages the text differs from the Hopper setup by about as much as two runs on one GPU differ
  (NOTES.md).

### Added

- **The preset `tesseract-eng-page`: Tesseract on the whole page as tesserocr runs it by default** (the
  maintainer's decision for raw Tesseract, in place of a rebuild of a digitization service's setup). tesserocr 2.13.0
  with its bundled Tesseract 5.5.4, `PyTessBaseAPI`'s defaults (`eng`, page segmentation mode 3, the default engine
  mode, nothing else set), the image handed over as tesserocr's README does, and the standard tessdata repository's
  language data, pinned as the new model `tessdata`. The page engine takes `data: standard` and makes it its default.

### Fixed

- `linecaster catalog pin --github` takes a repository whose README has no front matter.

## 0.17.0 (2026-12-15)

The systems of a panel as their makers ship them: Tesseract and kraken on the whole page with their own
segmentation, GLM-OCR's document pipeline through its makers' SDK, and Unlimited-OCR-2 on vLLM. kraken is upstream's
7.3 from PyPI at full precision, seven page presets read their models' own markup into regions, three presets get a
no-repeat guard, and SGLang's server code is gone. Tried on an aarch64 and an x86_64 machine (NOTES.md).

### Upgrade notes

- **SGLang is no longer a server linecaster starts.** A preset's `serve.server` takes `vllm`, `linecaster` or
  `vendor`; `sglang` is refused, and so are the serve fields only SGLang used (`revision_flag`, `pin_ignore`). No
  preset of the catalog used it any more (`unlimited-ocr-2` runs on vLLM). A preset of your own on SGLang has to move
  to vLLM, or its server has to run outside linecaster and be named with `--recognition-endpoint`.
- **The kraken recognizer's `precision` takes only `32-true`** (kraken applies no other precision at inference): a
  run or a preset of your own that sets `auto`, `bf16-mixed` or another value is refused; drop the setting.

### Changed outputs

- **Seven page presets no longer leave the model's own markup in the text.** The raw output stays verbatim; what
  changes is what is read from it:
  - `deepseek-ocr` and `deepseek-ocr-2`: each grounded block (`<|ref|>label<|/ref|><|det|>[[…]]<|/det|>`) is a
    region with the model's label, a content role and its box on the page image; its content is the region's lines,
    a table's HTML also its table, an equation also its formula.
  - `nemotron-3.5-parse`: each block of the stream (`<x_…><y_…>…<x_…><y_…><class_…>`) is a region in the same way;
    a table's LaTeX `tabular` is also read into its table, and what the model reads off a chart is a description of
    the chart region, not text.
  - `surya-ocr-2.5`: each block of the package's result is a region with its box, and its HTML is read as HTML
    (paragraphs, line breaks and table rows as lines, character references decoded, inline markup as the reading's
    formatting). What the model wrote about a picture is a description, not text. The preset no longer says it
    produces `html`.
  - `ovisocr2`, `ovisocr3` and `qianfan-ocr`: the placeholders the models write for pictures and charts are picture
    and chart regions with their boxes and are not in the text.
  - `paddleocr-vl-1.8-doclayoutv4`: a block PaddleX centres for display is its content, and a picture's `<img>`
    placeholder is a picture region.
  - `oxr-1.0`: the links the service writes for the crops of its pictures are picture regions, with the box of the
    block that holds the link, and are not in the text.

  The presets that now add picture regions say so in what they produce (`regions`).

  A score of these presets' text no longer counts markup as text. The presets' catalog hashes do not change (the
  hash covers a preset's settings, and these are its engine's reading of the answer); records written before keep
  their raw output, from which the new reading can be made again.
- **`unlimited-ocr-2` is served by vLLM 0.35.0, no longer by its makers' SGLang build** (the maintainer's
  decision: every vision-language preset then runs on one kind of server; vLLM has the model from 0.34.0 on). The
  request is the card's, with vLLM's page-count guard and the card's no-repeat n-gram guard (n-gram 35, window
  128), which linecaster brings to the server as a custom logits processor
  (`linecaster.engines.chat.vllm_no_repeat_ngram`), since vLLM 0.35 ships none. On 56 pages read through both
  servers the text was the same on 37 and a character or a few apart on 16 (NOTES.md); expect small differences
  from earlier runs. No preset of the catalog uses SGLang any more; the server kind `sglang` itself stays for now.
- **`ovisocr3` and `qianfan-ocr` get a no-repeat n-gram guard** (vLLM's, n-gram 35, window 128). It is linecaster's
  addition, not their cards': without it a page of dot leaders was cut off by the repetition detection, with the
  rest of the page lost. Each preset's card says why and what the values are from.
- **`unlimited-ocr-2`: a title that names its level is read.** The model writes such a heading as
  `<BLOCK>title<LEVEL1>[…]`, and the reader took only `<BLOCK>title[…]`, so these headings were missing from the
  text. They are headings now, at the level named. The raw output always held them.
- **kraken is upstream's release 7.3 from PyPI, no longer a patched 7.1** (the maintainer's decision), and the
  presets `kraken-ppocrv6-tiny`, `-small` and `-medium` say `precision: 32-true` in place of `auto`. Two things
  change the recognizer's text, and with it every recipe that uses it:
  - kraken 7.3 itself: its fix of the PP-OCRv6 recognizer's dependence on the batch size (masked pooling and padding
    at inference), which kraken's release notes list as a breaking change;
  - the precision: upstream kraken computes in 32-bit floats at inference whatever precision is asked for, so the
    presets no longer run in bf16-mixed on CUDA. The option takes only `32-true` now: another value is an error, not
    a setting without effect.

  On linecaster's test pages about one line in thirteen reads differently, mostly by one character, and
  recognition on a GPU takes about 1.6 times as long (NOTES.md). kraken's default segmentation model is the one the
  mirror `small-models-for-glam/kraken-blla-base` holds from 7.2 on.

### Added

- **GLM-OCR as its makers ship it for documents: the engine `glmocr.recognition.v1` (package
  `linecaster-glmocr`) and the preset `glm-ocr-doclayoutv3`.** The makers' SDK (`glmocr` 0.1.5) runs its whole
  pipeline, PP-DocLayoutV3 for the regions and GLM-OCR on each one, with its own configuration, attached to the vLLM
  server the task starts; the layout model is pinned in the catalog (`pp-doclayoutv3-safetensors`). The SDK leaves
  running heads and feet, page numbers and footnotes out of a page, as it ships. The preset `glm-ocr`, the model alone
  on the whole page, stays.
- **`linecaster.engines.blocks`**, for an engine whose model answers with labelled blocks or its own markup:
  `add_blocks` (blocks as regions with their lines), `html_lines` (a block of HTML as lines of text) and
  `picture_placeholders`; engine packages get them through `linecaster.engines.api`.
- **Tesseract on the whole page: the engine `tesseract.recognition.page.v1` and the preset
  `tesseract-fast-eng-page`.** Tesseract reads the page image with its own page segmentation (mode 3, default
  engine mode and binarization, no resolution passed, nothing else set), the way the Internet Archive documents its
  OCR of scanned books; the preset's card says what of that is documented and what is assumed. Tesseract's hOCR is
  the raw output, and its blocks, lines and words are read from it. Until now Tesseract was only a recognizer for
  the lines another model found. `linecaster.engines.api` gains `from_hocr` for engines whose library answers with
  hOCR.
- **kraken on the whole page: the engine `kraken.recognition.page.v1` and the preset
  `kraken-ppocrv6-medium-blla`.** kraken's own baseline segmenter (its default model, pinned as `kraken-blla`)
  finds the lines and their order and the PP-OCRv6 medium recognizer reads them, as the recognizer's card runs it
  (`kraken -i image.png output.txt segment -bl ocr -m medium.safetensors`), with the command line's defaults. No
  layout, line or table model of another maker takes part. Until now kraken was only a recognizer for the lines
  another model found.

### Changed

- **SGLang's server code is removed**: `VLMServer` starts vLLM only, the uv-built server environments are vLLM's,
  and `ChatAdapter.sglang_args`, `VLMServer.server_python` and the default-branch check that only SGLang presets
  needed are gone.
- `linecaster-kraken` depends on `kraken==7.3` and declares no source for it; no package of the repository needs
  git on a Job any more.

### Fixed

- **A Job in an image without git installs the pipeline's dependencies.** The MediaWiki importer
  (`linecaster-mediawiki`) names its parser by the repository's archive URL at the pinned commit instead of a
  `git+https` URL, which a Job in a server's image (uv but no git) could not install. `execution.jobs.dependencies`
  also spells a script's own git source on GitHub at a full commit as GitHub's source archive of that commit.

## 0.16.5 (2026-12-15)

The hOCR reader reads tables and words as other software writes them. Tried on an aarch64 and an x86_64 machine
(NOTES.md).

### Fixed

- **`from_hocr` reads a table.** A `table` with rows and cells in an `ocr_table`, the lines inside the cells (as a
  converter of a recognizer's XML writes it), is read as the region's table with its rows and cells, so such an
  output gets a table score. Before, the region had its lines and no table. The lines stay the region's lines.
- **`from_hocr` reads a word without the whitespace around it** in a file other software wrote. A writer that ends
  each word's span with the space that follows it gave lines with two spaces between words. A span of whitespace
  only is no longer a word. Scores stay as they are (the lanes collapse whitespace); the literal text changes.

## 0.16.4 (2026-12-14)

Footnotes can be compared where a page prints them, a worker slot is held by one process, and the first request
through a proxy keeps its turn. Tried on an aarch64 and an x86_64 machine (NOTES.md).

### Added

- **The policy `page-layers-footnotes-last`** puts footnotes and their continuations in the notes layer, and a
  benchmark's texts and elements hold the notes layer after the body's last line, where a page prints its
  footnotes. A ground truth that lists a footnote beside the passage that refers to it is then compared with an
  output that has it at the foot of the page without counting the position as errors. A benchmark opts in by naming
  the policy; the scores of every other benchmark stay as they are.

### Fixed

- **Two processes could take the same worker slot.** A slot went to the lease with the earliest name, and a name is
  the claimant's clock read before its write: a process held up between the two could write the earlier name after
  another had listed and won, and both were the same worker, sharing its heartbeat and its proxies and sending
  twice the rate through them. A slot's claim is now decided by the storage: it wins only when every other
  process's lease on the slot was written strictly later, by the modification times the storage lists, and is
  still a claim (a renewed lease is a won one). Leases listed at the same time are settled by their names after
  short pauses. The broker's layout and records are unchanged.
- **The first request through a proxy left after its turn.** A proxy's client is made when its first request has
  its turn, and each client made its own TLS contexts (tens of milliseconds), so that request and the next one
  through the proxy reached the host that much closer together than the rate limit allows. A fetcher's clients now
  share one TLS context.

### Changed

- **A slot claim that competes with another reads the other lease's record and may pause** (0.01 to 1 s,
  `SLOT_SETTLE_PAUSES`) before it is decided; a claim that cannot be decided is lost and the process takes the next
  slot, so a slot number can stay free. Processes with distinct worker indexes claim as before, with four listings
  and one write.

### Changed outputs

- **The texts `full` and `body` and the elements include the notes layer**, after the body. Nothing shipped put
  anything there, so only a benchmark with a policy of its own that sends content to `notes` scores differently:
  that content was left out of the texts and is now compared.

## 0.16.3 (2026-12-14)

CUDA's compatibility libraries become a toolchain that a preset requires, and a wait for a proxy that stayed open
is closed. Tried on an aarch64 and an x86_64 machine (NOTES.md).

### Added

- **Toolchains may hold shared libraries**: the part kind `deb` (a publisher's Debian package, checked and unpacked
  by linecaster, never run), `lib` folders that go first on `LD_LIBRARY_PATH`, `libraries` that `check` looks for,
  `applies` (a condition under which a toolchain is applied) and `terms` (the license of what is installed, shown
  before anything is downloaded).
- **A preset names the toolchains its server needs** (`requires`). Its hash covers theirs, and a run stops with the
  install command before the server is built where one applies and is missing. A run record names the toolchains
  its presets require, with whether each was applied and why.
- **The toolchain `cuda-compat-13.2`**: NVIDIA's CUDA 13.2 compatibility libraries from NVIDIA's own repository,
  applied only where the machine's driver is older than CUDA 13.2 and takes them.

### Changed

- **`granite-docling-v2-2b` requires the toolchain `cuda-compat-13.2`** instead of libraries set on
  `LD_LIBRARY_PATH` by hand: on a machine whose NVIDIA driver is older than CUDA 13.2, run
  `linecaster toolchains install cuda-compat-13.2` once. Its hash changes; what it reads does not.

### Fixed

- **A wait for a usable proxy ended only when its last request was cancelled during a pause.** Cancelled while it
  looked for a proxy to claim, between two pauses, the wait stayed open: its time was never added to the host's
  total, and the next wait at that host logged no warning.

## 0.16.2 (2026-12-14)

Scoring is outsourced, and says so: every scorer's entry states where its number comes from, in an order of
preference, and the word scores a public OCR leaderboard reports are computed by that leaderboard's own code. No
score changes. Tried on an aarch64 machine; not tried on an x86_64 machine (NOTES.md).

### Upgrade notes

- **Every scorer's hash changes once, and with it every benchmark's**: a scorer's hash now covers what computes the
  number (the code, its settings, its rates) and no longer how the entry is labelled. The numbers are the same as
  in 0.16.1. *Who:* anyone who compares evidence made by 0.16.1 with evidence made by this release. *What to do:*
  `linecaster evidence compare` refuses the pair; score both with one release, or compare the numbers knowing they
  are computed alike.

### Added

- **`recall` and `over-extraction`**, two scorers of the `page` slot hosted by the scorer package
  `linecaster-wordrecall`: the ground truth's body words found in the output, and the output's words that are not
  in the ground truth's full text, computed by a public OCR leaderboard's scoring code at one of its dated tags
  (named in the entries). The code normalizes by itself, so a benchmark's lanes do not apply; linecaster hands over
  the page's texts as rendered (the export `texts`). The numbers are that measure on linecaster's texts, not the
  leaderboard's published numbers, which follow a post-processing of each model's output.
- **Tests that hold linecaster's own scorers against outside code** (`tests/test_scorer_references.py`):
  `cer-codepoint` against jiwer's character alignment; `ned`, `formula-ned` and `order-edit` against the edit
  distance a document-parsing suite calls; `order-kendall` against SciPy's Kendall tau where the output ties
  nothing. And in the core tests: the bag-of-words error on its specification's worked example, and `element-cer`
  and `formula-cer` against `cer`.

### Changed

- **The kinds of implementation are the four steps of the rule "scoring is outsourced"** (CLAUDE.md, Scoring):
  `reference` (the outside code run as it is), `library` (its measuring part imported), `optimization`
  (linecaster's own faster version, with `equal_to`, the `test` that shows it and every difference; it was
  `native`) and `definition` (a paper's or specification's formula where no code exists, with its `formula` and
  the test of its worked examples). Every shipped entry is relabelled: `cer`, `cer-codepoint`, `element-cer`,
  `formula-cer`, `teds`, `teds-structure`, `ned`, `formula-ned` and `order-edit` are optimizations; `bag-of-words`
  and `order-kendall` are definitions. `catalog verify` checks that a chain of optimizations ends at outside code
  and that a named test is in the repository.
- **Docs**: the glossary defines rate, value and summary; a benchmark is "the lanes and the scorers"; a public
  source is no longer named as an example outside its conventions entry.

## 0.16.1 (2026-12-14)

What linecaster prepares for a scorer no longer depends on how an output writes the same content: display formulas
in any delimiters, formulas and elements with nothing in the matching lane, tables with empty cells left out, pipe
tables, tags inside words and character references. Found by a downstream evaluation that scored its own ground
truth in several written forms; each case is now a test on pages written for it, and a probe of `linecaster
scorers check`. Scores change; nothing in a benchmark file or a command needs changing. Tried on an aarch64
machine; not tried on an x86_64 machine (NOTES.md).

### Upgrade notes

- **Scores of elements, tables and formulas change where an output wrote something another way** (below, under
  *Changed outputs*), and the lanes `reading`, `alnum`, `ascii-alnum` and `typographic` have other hashes, so every
  benchmark that names one has another hash. *Who:* everyone with evidence made by 0.16.0 or before. *What to do:*
  score again; evidence made before is not comparable with evidence made after. Nothing in a benchmark file needs
  changing.
- **`linecaster score` ends with the exit code 1 for a run that lacks pages of the benchmark** (it was 0, a fault:
  the command reported success for a result it called not eligible). The
  pages are still scored as empty, everything is still written and "NOT eligible" still printed
  (`linecaster.errors.NotEligible`). *Who:* scripts that score runs known to be incomplete and go on. *What to do:*
  accept the exit code 1 there; 2 still means that nothing was scored.

### Added

- **`linecaster scorers check` probes four more outputs**: the ground truth written as text (Markdown), each table
  in four forms (compact HTML, a tag a line, with `thead` and `th`, a pipe table), each display formula in the four
  delimiter forms, and a paragraph of 2,000 dots appended to each page, with the rates that see it
  (`linecaster.testing.scorers`: `table_form`, `formula_form`).
- **The normalization `html-entities`** (the rule `entities: decode`): each HTML character reference that ends in a
  semicolon as its character.

### Changed

- **The compatibility statement keeps the interface and the results apart**
  ([compatibility](docs/reference/compatibility.md#the-interface-and-the-results)): the version number describes
  the interface, hashes describe results. A release that changes only what is computed, or corrects a fault, is a
  patch with its changed outputs named; a minor changes the interface. This release is the first under that
  wording.

### Changed outputs

- **Display formulas of a text-only output** are read in all four delimiter forms: `$…$` and `\(…\)` filling a
  line are formulas now, as `$$…$$` and `\[…\]` were. A correct formula written that way scored as entirely wrong.
  A `$$…$$` followed on its line by more than an equation number is text, and a block that is never closed no
  longer takes the lines after it.
- **An equation number is no part of its formula**: one on a line of its own at a display formula's end, or a
  `\tag`, is left out on both sides, as a number after the formula on its line was.
- **A formula goes through the lanes as LaTeX between delimiters**, on one line. A formula of Greek letters and
  signs was never matched, not even to itself (nothing of it was left in the matching lane), and a formula's text
  in the `reading` lane was its LaTeX with the markup removed, not what it prints.
- **Elements with nothing in the matching lane** (a row of asterisks, a rule of dashes) are matched among themselves
  by their text as written. Identical on both sides, each counted as missed and as extra.
- **`teds`, `teds_s`: both grids are filled before they are compared.** A position no cell covers is an empty cell,
  so a table that writes its empty cells and one that leaves them out score 1 against each other. The reference
  implementation scores such tables lower; the scorers' entries say so, and the equality test gives the reference
  the filled table.
- **Pipe tables**: a bar a backslash escapes stays in its cell (it divided the cell), and character references in
  cells are decoded as an HTML table's are.
- **The lanes `reading`, `alnum` and `typographic` remove the HTML tags inside a word without a space** (`sub`,
  `sup`, `b`, `i`, `em`, `strong`, `span`, `a`, `code`, `font` and the like), so `185<sup>mm</sup>` is one word; the
  other tags still divide. They, and `ascii-alnum`, decode character references (`&amp;` was the word `amp`).
  `diplomatic` compares as written, as before.
- **A table's cells in the page's text** (the `text` slot) are written with their whitespace collapsed whether the
  table has spanning cells or not: one table stored with other spacing scores the same.
- `ELEMENTS_VERSION` is 2.

## 0.16.0 (2026-12-14)

Scorers in slots: linecaster prescribes no metric any more. A measure is a scorer, a catalog entry with a published
definition, an implementation and its hash; a benchmark names its scorers or a scoring recipe, and every score
record and evidence record names each scorer. Reference implementations run in their own environments
(dinglehopper's CER and WER, OmniDocBench's end-to-end evaluation), and the programs one of them needs are a pinned
toolchain. Several things to change: see the upgrade notes. Tried on an aarch64 and on an x86_64 machine; not
tried on Hugging Face Jobs or a cluster (NOTES.md).

### Upgrade notes

- **A benchmark names its scorers: `linecaster.benchmark/3`.** `metrics`, `unit` and `words` give way to `scorers`
  (ids) or `scoring` (a scoring recipe), one of which is required; `role_words` and `confusion` are `summaries`.
  *Who:* everyone with a benchmark file. *What to do:* nothing to read an old file: `/1` and `/2` are upgraded on
  load to the scorers that give the same numbers (`cer` → `cer`, or `cer-codepoint` with `unit: codepoint`;
  `elements` → `element-cer`, `ned`; `tables` → `teds`, `teds-structure` (whose denominator changed, below); `formulas` → `formula-cer`, `formula-ned`;
  `reading_order` → `order-kendall`, `order-edit`), with a warning for what changed its name. To write the new
  format, replace the three fields by `scorers: [...]`. A benchmark's hash is another one in any case: it now
  covers each scorer's hash, so evidence made with 0.16 is not comparable with evidence made before.
- **`token_recall` and `over_extraction` are no rates any more; `bag_of_words` is.** The scorer `bag-of-words`
  reports OCR-D's bag-of-words error from the same three word counts, which stay in its rows (`words_true`,
  `words_output`, `words_both`). *Who:* anyone who reads those two rates from evidence or scores. *What to do:*
  read `bag_of_words_<text>_<lane>`, or compute the two from the counts: `words_both / words_true` and
  `(words_output - words_both) / words_output`.
- **TEDS divides as its reference implementation does.** `teds` and `teds_s` divide the tree edit distance by the
  nodes below the table (rows and cells), not by the tree's nodes with the table node. Every table that is not
  scored 1 scores a little lower (a 3×2 table missing a row: 2/3, before 7/10). *Who:* anyone who compares table
  scores across versions. *What to do:* score again with 0.16; scores made before are not comparable with it.
- **`table_recall` and `table_precision` are no rates any more.** No published measure corresponds to them. A
  table's row still says whether it was output as a table (`as_table`), and a missed table still scores 0 in
  `teds`. *What to do:* count `as_table` in the rows of the scorer `teds` where the share is needed.
- **No default metrics.** `linecaster benchmark init` needs `--scoring RECIPE` or `--scorer ID` (repeatable) and
  refuses without; `score_page` and `score_elements` score nothing unless given `scorers`. *What to do:* name them;
  `linecaster scorers list` shows the scorers and the scoring recipes.
- **Score records are `linecaster.score/2`: one row per scorer.** A row names its `scorer` (the catalog id) with
  `scorer_sha256` and its `slot`, and holds that scorer's values; the linecaster release that scored is in
  `linecaster` (it was in `scorer`). `unit` and `words` are gone from the rows (they are settings of the scorers),
  a formula's counts are `s d i h n m` in the rows of `formula-cer` and `formula-ned` (they were `latex_*`), and
  the reading order's counts are rows of `order-edit` and `order-kendall` (they were in the page summaries).
  *Who:* anyone who reads `scores.parquet` or `elements.parquet`. *What to do:* filter by `scorer`. Score files
  of `score/1` are read as rows of the native scorers (`linecaster.evaluation.run.upgrade_scores`), except the
  reading order's, which need the pages scored again.
- **Python API:** `linecaster.evaluation.RATES` is gone (`aggregate.spec(scorer, rate)` gives a rate's numerator and
  denominator from the catalog; `rates(records, spec(...))`); `score_page` and `score_elements` take `scorers` and
  no `unit`; `Benchmark` has no `metrics`, `unit`, `words`.
- **The scoring with `unit: codepoint`** keeps its page CER (`cer-codepoint`); elements, tables and formulas are
  counted and matched in grapheme clusters, whatever an old benchmark's unit.
- **Engine packages** need `linecaster>=0.16,<0.17`: kraken, surya, indra, tesseract 0.2.8; paddlex, services,
  falcon 0.2.9; mediawiki 0.2.6.

### Added

- **Scorers** as catalog entries (`scorers/<id>.yaml`, `linecaster scorers list|show`), each with its measure's
  definition and sources, its implementation and kind (`reference`, `library`, `native`), its settings and how its
  values become rates; hashed and listed in `catalog.index`.
- **Slots**: a scorer compares what linecaster prepares for its slot (`text`, `element`, `table`, `formula`,
  `order`, `page`; `linecaster.evaluation.api`).
- **Evidence names every scorer with its hash** (`scoring.scorers`), beside the lanes; two records are comparable
  only with the same scorers.
- **Scorer packages**, as engine packages host engines: `linecaster-dinglehopper` (`dinglehopper-cer`,
  `dinglehopper-wer`: dinglehopper 0.11.0's own functions on two strings) and `linecaster-omnidocbench`
  (`omnidocbench`: the suite's end-to-end evaluation at a pinned commit, run in an environment of its own, its
  scores read back per page, with the table pairs it timed out on, formulas by edit distance; and
  `omnidocbench-cdm`: its formula score by CDM, the one its leaderboard reports, a scorer of its own because it
  renders formulas with a toolchain (below), which it requires and never replaces by edit distance). Each has an environment
  (`environments/linecaster-<name>.py`); `linecaster score` prepares what they compare once (`OUT/prepared`), runs
  them there (`linecaster scorers run`) and merges their rows (`OUT/outside`). They need a local scores folder.
- **Toolchains**, a catalog kind for programs a machine may lack: an entry pins them file by file for Linux on
  aarch64 and x86_64, `linecaster toolchains install|check|path|list` installs and finds them in linecaster's cache
  without root, and a scorer names the ones it needs (`requires`), with their hashes in its own. Every file comes
  from its publisher; linecaster hosts none. The first, `texlive-imagemagick-ghostscript` (TeX Live 2025 from its
  frozen repository, ImageMagick 7.1.2 and Ghostscript 10.08 from conda-forge), is what `omnidocbench-cdm` renders
  formulas with: the scorer requires it, uses no other TeX or ImageMagick, and a scoring stops with the install
  command where it is missing.
- **Native scorers**: `cer`, `cer-codepoint`, `bag-of-words`, `ned`, `element-cer`, `teds`, `teds-structure`,
  `formula-cer`, `formula-ned`, `order-edit`, `order-kendall`, each naming the reference it is tested equal to or
  why there is none. `cer` is tested equal to dinglehopper's CER (the scorer package's tests), `teds` and
  `teds-structure` to the TEDS paper's reference code (`tests/test_teds_reference.py`), with the differences
  pinned and stated in the entries.
- **Scoring recipes** (recipes of the pipeline `score.v1`): `cer-wer-bow-teds-order` (CER, dinglehopper's WER, the
  bag-of-words error, TEDS with its structure-only form and the reading order's edit distance, for printed
  historical text), `omnidocbench-suite` (the suite alone) and `omnidocbench-suite-cdm` (the suite with its formulas
  scored by CDM too).
- **`linecaster.testing.check_scorer`** and **`linecaster scorers check`**: that a scorer follows the API and its
  entry, and how scorers behave on a ground truth (the ground truth as output, digits changed, tables rewritten,
  a page left out).

### Changed outputs

- **`teds`, `teds_s`** (the scorers `teds` and `teds-structure`): the denominator is the reference
  implementation's, the nodes below the table. The native score then equals the TEDS paper's code on a table
  written as plain rows and cells (`tests/test_teds_reference.py`). Every other rate that keeps its name gives the
  numbers it gave.

### Fixed

- **`linecaster score RUN TRUTH --tasks N`** (and `--workers`, `--on`) from a checkout stopped with "argument --pages:
  expected one argument": the command turned its arguments into the pipeline's twice when it re-started itself in
  the pipelines' environment.

## 0.15.3 (2026-12-14)

The table score is many times faster and gives the same numbers. Nothing to change. Tried on an aarch64 machine;
not tried on an x86_64 machine (NOTES.md).

### Changed

- **The table score is faster and gives the same numbers.** TEDS cuts each cell's text into its units once and
  computes the edit distances of all cell pairs of two tables in one call; element scoring computes the structure
  score once per table pair, and the content score once where two lanes write the cells alike. A text that is
  ASCII without a carriage return is cut into its characters without the grapheme library. No score changes.

## 0.15.2 (2026-12-14)

The page profile counts letters of another script against the page's language, and `ground-truth profile` says
which language each page was profiled with. One thing to know: `other_script_characters` gives other values on a
ground truth that records languages on passages. Tried on an aarch64 machine, on 150,941 pages of a wiki's
transcriptions; not tried on an x86_64 machine (NOTES.md).

### Upgrade notes

- **The page profile's `other_script_characters` is judged against the page's language, not the passage's.** A
  letter counts when its script is not one the page's language is written in (the language recorded for the page,
  else the one given), whatever language its own passage records. *Who:* anyone who drew a sample or reported
  rates by `other_script_characters` (a strata rule, `profile.other_script_characters`) on a ground truth that
  marks passages in other languages. *What to do:* compute the profile again; a benchmark written by
  `benchmark init --strata` lists its page ids and keeps them, but its rule now selects other pages from the same
  ground truth, so write it again if the rule should hold. A ground truth without languages on passages gives the
  values it gave.

### Added

- **`linecaster ground-truth profile` says which language each page was profiled with**: the columns `language`,
  `language_source` (`recorded` on the page, `given` or `none`) and `passage_languages`, and their totals under
  the table (`page_language`, `passage_languages` in `linecaster.evaluation.profile`).

### Changed outputs

- **`other_script_characters`** (`linecaster.evaluation.profile`): a marked passage in another script (a quotation
  recorded as Greek on an English page) now counts; before, the language recorded for the passage made its script
  the passage's own, and a ground truth with careful language tags showed almost no mixed pages.
  `long_tail_characters` is unchanged: each letter is still judged in its passage's language.

## 0.15.1 (2026-12-14)

The page profile and ordered strata rules for samples: a benchmark's pages can be drawn by what their ground truth
holds, with each stratum's counts recorded. Nothing to change: every addition is optional, and existing sample rules
and benchmarks keep their selections and hashes. Tried on an aarch64 machine; not tried on an x86_64 machine
(NOTES.md).

### Added

- **The page profile** (`linecaster.evaluation.profile`): eight values computed from one page's ground truth that
  mean the same in any language, script and source: `blank`, `picture_only`, `data_tables`, `formulas`,
  `footnotes`, `digit_share`, `other_script_characters` and `long_tail_characters`
  ([evaluation](docs/reference/evaluation.md#the-page-profile)). It is computed when asked and never stored in a
  page record. `linecaster ground-truth profile TRUTH [--language TAG] [--out FILE.parquet]` prints the totals by
  dimension and writes a row per page.
- **Profile dimensions as page values**: `--stratify profile.<dimension>` and a benchmark's
  `strata: [profile.<dimension>]` report rates by them (`yes`, `no`; for `digit_share` the tenth it lies in). A scored
  page's summary holds its profile beside its slices.
- **Strata rules in the sample rule**: `SampleRule(strata=[{name, where, take}, ...])`, ordered rules over the page
  profile: the first rule a page meets is its stratum, a condition is `true`, `false` or `{min, max}`, `take` is a
  number or `all` ([evaluation](docs/reference/evaluation.md#samples-strata-and-splits-linecasterdatasample)). A
  sample records each stratum's pages in the listing and in the sample (`stratum_counts`) and the pages in no
  stratum (`no_stratum`). `linecaster benchmark init --strata FILE.yaml [--profile-language TAG]` writes a
  benchmark whose page set is drawn that way, with the rules, the counts and the language, and reports rates by
  `stratum`. A rule without `strata` selects, and is written and hashed, as before (`linecaster.sample/1`); the
  benchmark and run-record formats gain optional fields only, and a benchmark without them keeps its hash.
- **Unicode CLDR's exemplar characters and scripts of a language** (`linecaster.text.cldr`), from an extract of
  CLDR 49 shipped as package data under the Unicode License v3 (`tools/cldr_extract.py` writes it). No new
  dependency.

## 0.15.0 (2026-12-07)

Recipes are named after their components, an imported text gets the steps after recognition, English Wikisource is
read closer to the printed page, run records say more, and a decision model answers yes/no questions about a page
and its transcription. One thing to change: the recipe `squiddle` is now `kraken-ppocrv6-medium-doclayoutv3`. Engine
packages need `linecaster>=0.15,<0.16` (kraken, tesseract, surya, indra 0.2.7; paddlex, services, falcon 0.2.8;
mediawiki 0.2.5). Tried on an aarch64 machine with one GPU, on a 60-page sample of historical book scans and on
150,941 Wikisource pages read from a dump; not tried on an x86_64 machine or on Hugging Face Jobs (NOTES.md).

### Upgrade notes

- **The recipe `squiddle` is `kraken-ppocrv6-medium-doclayoutv3`.** A recipe is named after its components, the recognizer and the layout
  model. *Who:* runs and scripts that name `--recipe squiddle`. *What to do:* name
  `--recipe kraken-ppocrv6-medium-doclayoutv3`. Its presets and options are the same and it reads the same text; its
  `pipeline_sha256` is another one, since a page record names the recipe.
- **Engine packages**: install the versions above; their range is `linecaster>=0.15,<0.16`.

### Added

- **Recipes** `kraken-ppocrv6-medium-doclayoutv4` (the recipe above with PP-DocLayoutV4 as its layout model) and
  `tesseract-best-eng-doclayoutv4` (that one with Tesseract's English model as its recognizer).
- **The steps after recognition on any page records**: `linecaster transcribe OUT --pages DIR` without
  `--recognition` runs `--hierarchy`, `--paragraphs` and `--document` and writes the files and item texts, with no
  model, no server and no image read; `--transcription NAME` names the records' transcription (an import's). An
  imported plain text (`text-import`) gets the paragraphs, the resolved division marks and the flowed text of a new
  reading ([running](docs/reference/running.md#the-steps-after-recognition-on-any-text)).
- **A decision model as a tagger**: the engine `tagging.decision.v1` and the presets `ocr-decision-0.8b` (`blank`,
  `has_table`, `has_equation`, of a page) and `ocr-decision-0.8b-check` (`extra`, `omission`, `loop`, of a page's
  transcription), on `davanstrien/ocr-decision-0.8b` behind an OpenAI-compatible server (vLLM 0.30.0 serves it).
  The probability of yes, from the two answer letters' log-probabilities at the model's calibration temperature, is
  the classification's `confidence` (the probability of the value recorded) and in the page's raw output. The six
  schemes are property schemes of the data model (`linecaster.data.PROPERTIES`), each with its vocabulary.
- **The OmniDocBench export writes every scheme a ground-truth page records on the page** (a classification of
  the page itself: a tagger's `blank`, its `language`) as a page attribute, next to `tables` and `formulas`, so that
  OmniDocBench's `filter` selects by it.
- **Conventions' decision `text`**: something that is no text in the source and stands for text on the page (an
  initial set as a picture) is read as the text an attribute holds (`alt`).
- **Run records**: a chat step (a vision-language model on pages or regions) records when its request was built
  (`datetime`); `paddlex.recognition.paddleocr-vl.v1` records its `prompt_tokens`, its `regions` and the time from
  the page's first request to its last answer (`model_seconds`, a new measurement: the model's share of the step's
  `seconds`), and its raw output its prompt tokens. Every panel preset then has `finish_reason`, `prompt_tokens`,
  `completion_tokens` and its steps' times; a line recognizer's steps have times and no tokens.
- `linecaster-mediawiki intake --siteinfo` reads the file a dump ships (`<wiki>-<date>-siteinfo-namespaces.json.gz`:
  gzipped, in the API's first format).

### Changed outputs

- **`unicode-paragraphs` on a text without geometry** (an imported plain text, a model's page read as lines): a
  line without text, a blank line, ends a paragraph (the break `gap`); such a page was one paragraph. Pages with
  line boxes read as before.
- **`linked-document` on a page without regions and without paragraphs** composes the page from its lines, a
  block for each run of lines between blank ones; it composed an empty document, and `--document` alone wrote
  empty Markdown and text files for a whole-page model's output.
- **The HTML importer** (`html-import`, and `import.mediawiki.v1` through it):
  - a heading (`h1` to `h6`, the ARIA role `heading`), a caption and a list item keep their role when their text
    is in a paragraph of its own inside them; they were read as paragraphs (in a page's header and footer the text
    stays furniture);
  - the strings a CSS `::before` or `::after` rule's `content` generates are text (a dash after a run-in heading,
    the dots a style sheet prints in an empty cell); counters, list markers and leaders are not generated;
  - what the conventions declare of the source's transcription is checked on each page: a normalization of
    characters the page's text does not embody is left out of that page's `source.normalized` and counted in the
    importer's new measurement `not_normalized` (a page with ſ under conventions that say `long-s`).
- **The MediaWiki importer** (`linecaster-mediawiki` 0.2.5):
  - the letters right after a link are text (`[[dog]]s` reads "dogs"), after a link that prints nothing too: the
    rest of a word after a template's category link was lost (`{{dropinitial|F|fl="}}AREWELL!` read `"F!`);
  - the style sheet of a page's Index (`Index:<file>/styles.css`) applies to the page, as ProofreadPage applies it;
  - an unframed, unaligned picture inside an inline element is an `img` in its line, with its `alt`.
- **The conventions `enwikisource`** (another `conventions_sha256`): the caption of `{{class figure}}` is a
  caption (`class-figure-captions`), and an initial set as a picture is its letter (`initial-pictures`). On 150,941
  pages of 730 scanned books read from the dump of 2026-11-01, against the same pages read with 0.14.2: the text
  changes on 2,258 pages of 119 books (about 24,400 characters change case, by their book's style sheet, and about
  5,100 are added: letters after initials, dashes, the dots of empty cells); 4,307 more regions are headings,
  3,094 more captions, 19,431 list items, 455 fewer pictures; 123 pages no longer declare `long-s` and 119 no
  longer `ligatures` (NOTES.md).

### Fixed

- `linecaster-mediawiki intake` read a namespace's `subpages` and `content` flags as false from a siteinfo in the
  API's first format, where a flag is a key with an empty string.

## 0.14.2 (2026-12-07)

Falcon OCR v1.5 without the vendor's image: `falcon-ocr-1.5` runs on the inference engine the model's makers publish,
in an environment of its own, on aarch64 and x86_64. Nothing to change in code that runs on 0.14.1; a run of
`falcon-ocr-1.5` is another run than before (*Changed outputs*). New engine package: `linecaster-falcon` 0.2.7. Tried
on an aarch64 machine with one GPU, on a 60-page sample (NOTES.md); not tried on an x86_64 machine or on Hugging
Face Jobs.

### Added

- The engine package `linecaster-falcon` and its engine `falcon-perception.recognition.v1`: Falcon OCR on a whole
  page through TII's `falcon-perception` library (Apache-2.0, pinned at the commit that released Falcon OCR v1.5),
  in its end-to-end mode. The library loads the catalog's pin itself (no code of the model repository runs) and the
  engine runs behind `linecaster serve`, with no service and no port of its own. Its environment
  (`environments/linecaster-falcon.py`) pins torch 2.11.0, the release the library compiles on.
- An engine may read several pages at once: an engine with the attribute `max_in_flight` above 1 is called by
  `linecaster serve` from that many threads, one page per request, where the engine batches the pages in flight
  itself (the engine API, `linecaster.engines.api`). `falcon-perception.recognition.v1` does, with the library's
  continuous batching: `--set recognition.max_in_flight=16` reads a long run several times faster; the preset's
  default stays one page at a time, so that a page's text depends only on the page.

### Changed outputs

- `falcon-ocr-1.5` is the engine `falcon-perception.recognition.v1` (was `falcon.recognition.v1`, the client of the
  vendor's service in its Docker image): the same weights and the same mode (the whole page, no layout), read by
  the makers' open inference engine with the page at most 1,024 px on its longer side and at most 8,192 output
  tokens. On the sample its text is the vendor service's on 46 of 60 pages, and the same page ends at the token cap.
  The page record has the request's `prompt_tokens` and no `falcon__regions_json`. `falcon-ocr` (the earlier weights,
  the layout route) still runs the vendor's image.

## 0.14.1 (2026-12-07)

Presets for four more models: PaddleOCR-VL-1.8 as its makers' two-stage pipeline with PP-DocLayoutV4,
PP-DocLayoutV4 as a layout step, Granite Docling V2 2B, and Falcon OCR v1.5. Nothing to change in code that runs on
0.14.0. The scorer, the ground-truth exchange and the rendering policy are as in 0.14.0. Engine packages:
`linecaster-paddlex` and `linecaster-services` 0.2.7. Tried on an aarch64 machine with one GPU, on a 60-page sample
(NOTES.md): `paddleocr-vl-1.8-doclayoutv4` and `granite-docling-v2-2b` read it as their reference runs did. Not
tried: Falcon OCR v1.5 (its image is for x86_64), an x86_64 machine, Hugging Face Jobs. The Granite Docling preset's
server did not start on that machine by itself (its build's attention kernels against the machine's driver); the
preset's card says how the pages were read.

### Added

- **PaddleOCR-VL-1.8**: the model entry `paddleocr-vl-1.8` and the preset `paddleocr-vl-1.8-doclayoutv4`, the page
  as the model's makers read it: PaddleX's own pipeline `PaddleOCR-VL-1.8` (PP-DocLayoutV4, then the VLM on every
  region, PaddleX's Markdown), with footnotes and side notes kept in the Markdown, following the uv-scripts recipe
  `paddleocr-vl-1.8.py`. There is no preset of the VLM alone on a whole page, which its makers do not advise
  (NOTES.md).
- The page engine `paddlex.recognition.paddleocr-vl.v1` (`linecaster-paddlex`) behind that preset: it runs PaddleX's
  pipeline and reimplements none of it, with the layout model a pin of the catalog on ONNX Runtime (the preset's
  `submodels`) and the VLM behind the vLLM server `VendorServer` starts on the preset's model pin. The page's
  Markdown is the text; PaddleX's parsed blocks, the page's requests, their tokens and the regions cut off at the
  token cap are kept next to it (`paddleocr_vl__blocks`, `paddleocr_vl__requests`, `paddleocr_vl__capped_regions`).
- **PP-DocLayoutV4** as a layout preset, `pp-doclayoutv4` (model entry `pp-doclayoutv4-onnx`): `paddlex.layout.v1`
  takes the model's quadrilateral as a region's polygon and PaddleX's list as the reading order, with
  PaddleOCR-VL-1.8's post-processing (the settings of `pp-doclayoutv3`).
- **Granite Docling V2 2B**: the model entry and preset `granite-docling-v2-2b`, and the chat adapter
  `granite-docling`. The request follows the model card and the uv-scripts recipe `granite-docling-v2-saturate.py`
  (the page scaled down to 2,048 px, the prompt `<doclang>`, temperature 0, at most 16,384 tokens). The adapter
  reads the DocLang answer with docling-core into regions with their roles and boxes, lines, tables with their
  cells, formulas (inline ones on their spans) and pictures with the class the model gave; a completion cut off
  inside an element is read up to its last complete elements. Its server is a vLLM build no release has yet
  (`0.34.1rc1.dev394`, with `transformers==5.23.0`), which the preset installs into a uv-built environment of vLLM
  0.34.0. The 500M model of the family has no preset: its makers choose a page's vision tokens with a model in the
  client, which linecaster's pipeline does not run (NOTES.md).
- **Falcon OCR v1.5**: a second pin of the model entry `falcon-ocr` (the commit that released the v1.5 weights) and
  the preset `falcon-ocr-1.5`: the vendor image that ships those weights, on its direct route (`skip_layout`), which
  the v1.5 card recommends. `falcon-ocr` stays the earlier weights on the layout route.
- `falcon.recognition.v1`: the option `token_cap` (the output tokens the service gives a page at most; a page that
  used them all is recorded with the finish reason `length`; `falcon-ocr-1.5` sets the image's 8,192).
- docling-core in the pipeline environment (`environments/linecaster-pipeline.py`), where the chat adapters of the
  Docling models read their answers.

### Changed

- The PaddleX environment holds PaddleX 3.8.0 (was 3.7.2), the first release with PP-DocLayoutV4 and the
  PaddleOCR-VL-1.8 pipeline, and its `genai-client` extra (the `openai` package). No other package of the
  environment moved. `pp-doclayoutv3` and `pp-doclayout-plus-l` gave the same regions on ten pages before and after
  (NOTES.md), so the `squiddle` recipe's presets read as they did.
- The `docling` extra needs docling-core 2.109 (was 2.95; the lock had 2.105.0): the release that reads DocLang as
  Granite Docling's makers do.

### Changed outputs

- `falcon-ocr`: its hash changes because the preset states the new option `token_cap` (none); what it does is
  unchanged.
- `smoldocling-256m-preview` in a pipeline run: the extension field `smoldocling__markdown` is now filled, since the
  pipeline environment has docling-core (it was empty there, with the error recorded). The page's text, the DocTags
  as the model wrote them, is unchanged.
- A DoclingDocument read with `docling-import`, and SmolDocling's Markdown field, are made by docling-core 2.109.0
  where a lock had 2.105.0.

### Fixed

- `falcon.recognition.v1`: an answer without any text whose `json_result` names a failed request (the pipeline's own
  request to its vLLM failed, and the service answered 200) is the page's error, not a page without text. A page
  with text is kept as the service delivered it.

## 0.14.0 (2026-12-03)

One command line and every model behind a server. `linecaster transcribe`, `harvest`, `convert`, `bind`, `import`
and `score` replace the pipeline scripts, the recipe scripts and `launch.py`; every engine of an engine package runs
behind a server its task starts, in the package's own environment and on a port of its own, so presets of any
packages combine in one run. The `squiddle` recipe writes the same page files as in 0.13.1 (two pages compared).
Engine packages need `linecaster>=0.14,<0.15` (kraken, paddlex, tesseract, surya, indra, services 0.2.6; mediawiki
0.2.4). Tried on an aarch64 and an x86_64 machine with one GPU each, on a Ray cluster of one node and on Hugging
Face Jobs with one Job; not tried on a machine with several GPUs or a Ray cluster of several nodes (NOTES.md).

### Upgrade notes

`python tools/codemod_0_14.py PATH` rewrites the commands, templates and pipeline ids below in scripts, YAML and
Markdown, and lists the lines that need a decision (`launch.py`, `pipelines/score.py`, fixed ports).

- **`uv run pipelines/<script>.py` is `linecaster <verb>`.** `transcribe_modular.py`, `transcribe_vlm.py` and
  `transcribe_page.py` are `linecaster transcribe` (what `--recognition` names decides: a vision-language model, a
  page engine, or a line recognizer with `--layout` and `--lines`); `harvest.py`, `convert.py` and `bind.py` are
  the verbs of their names; `import_transcriptions.py` is `linecaster import`; `score.py` is `linecaster score RUN
  TRUTH --benchmark B` with `--on`, `--tasks` or `--workers`. *Who:* everyone who runs a pipeline. *What to do:*
  install the command (`uv tool install --python 3.12 git+https://github.com/storytracer/linecaster`; in a clone
  `uv tool install --editable .`, or `uv run linecaster ...` inside it) and replace the command; the options are
  the same.
- **`uv run launch.py NAME IN OUT` and `uv run recipes/<id>.py IN OUT` are gone.** A recipe is
  `linecaster transcribe IN OUT --recipe <id>`, a page preset `linecaster transcribe IN OUT --recognition <id>`.
  A recipe script no longer runs from its URL. *Who:* runs of `squiddle` and of page presets. *What to do:* use the
  commands above.
- **`--backend` is gone: engines of engine packages always run behind servers.** A task starts one
  `linecaster serve` for each engine package its presets need. Built-in engines (the rule-based steps, the
  single-region layout, importers) stay in the pipeline's process. *Who:* runs that passed `--backend in-process` or
  `--backend served`. *What to do:* drop the option.
- **A preset id in Python is a served backend.** `LineRecognizer("kraken-ppocrv6-medium")` builds a `Served`
  backend whose server the pipeline starts (`Pipeline` adds it; `Pipeline(servers=[])` adds none). A script then
  installs `linecaster` alone. *Who:* code that built components from preset ids and relied on the engine running in
  its own process. *What to do:* nothing to keep running; `InProcess.from_preset(id)` keeps an engine in the
  process where its package is installed.
- **No fixed ports.** `EngineServer` and `VLMServer` take `port=None` (a free port, reserved when the task starts),
  `Served` and `Chat` take `endpoint=None` (the task's own server), and the constants `ENGINE_PORT`, `VLM_PORT` and
  `CHAT_PORT` and `linecaster.execution.jobs.point_to_gpu` are gone. A run record names an endpoint only where the
  run was given one. *Who:* code that built pipelines with `http://127.0.0.1:8100/v1` or `:8000/v1`, or read those
  from a run record. *What to do:* build the backends without an endpoint, or name the endpoint of a server that
  runs already.
- **Commands renamed.** `linecaster presets` is `linecaster presets list`; `linecaster sample` is `linecaster
  sample write`; `linecaster export` is `linecaster ground-truth export`; `linecaster page IMAGE OUT` is
  `linecaster transcribe --page IMAGE OUT`; a pipeline script's
  `serve` is `linecaster server start --preset NAME=ID ...`, and its `ray` is `linecaster ray`. *Who:* scripts that
  call these. *What to do:* rename.
- **Pipeline ids.** `transcribe_modular.v1`, `transcribe_vlm.v1` and `transcribe_page.v1` are `transcribe.v1`; the
  earlier ids stay registered, so recipes and run records that name them still find their pipeline.
  `linecaster.templates.transcribe_modular`, `transcribe_vlm` and `transcribe_page` are
  `linecaster.templates.transcribe`; `linecaster.execution.run.recipe` and `linecaster.catalog.code.recipe_scripts`,
  `script_dependencies` and `linecaster.cli.page_command` are gone. *Who:* downstream scripts that import these
  templates. *What to do:* import `transcribe`.

### Added

- A vision-language model's server from its own image: `--server-env docker` runs the preset's image (vLLM's
  `vllm/vllm-openai:v<release>` unless the preset names another) in a container of the task's, on a port the task
  reserved, removed with its task. `--server-env auto`, the default, takes it where the machine has Docker with the
  NVIDIA runtime and the preset installs nothing into its server, and builds the server with uv elsewhere. On such
  a machine a run that used a uv-built server until now pulls the image on its first run. What a server compiles
  as it starts is kept on the machine, a folder per image.
- `--on ray` without a cluster: Ray is started on the machine for the run (loopback, no dashboard, every CPU and
  GPU) and ends with it, so a machine with several GPUs gives each a task. A task there reserves an equal share
  of the machine by default. A cluster named by `--address` or `RAY_ADDRESS` that does not answer is a message
  that says so, not a traceback.

- `linecaster transcribe` writes page files for a vision-language model and a page engine too (`--files DIR
  --formats md`: the model's Markdown as it gave it), and takes the rule-based steps after them where the model
  gives regions and lines.
- `environments/linecaster-<package>.py` with locks: one environment for each engine package and one for the
  pipelines (`linecaster-pipeline.py`). A machine without a checkout gets an environment as a generated script
  (`linecaster.execution.environments.script_text`), which a Job's tasks build.
- An installation without the repository builds its environments itself: the package carries each environment's
  pinned versions (`linecaster catalog environments` writes them from the locks), and the command generates the
  environment's script from them, with linecaster and its engine packages at the commit it was installed from.
  It also carries the engine packages' engines (class and capabilities), so a preset finds its package's
  environment without the package's source; `--on ray` starts its workers in the generated pipelines' environment,
  and `--on hf-jobs` installs the commit it came from. Its run records name that commit.
- `linecaster --help` names the verbs.
- `tools/codemod_0_14.py` (see the upgrade notes).
- `linecaster.guard`: a server ends with the task that started it, also when the task is killed. A server that does
  not start stops the run with the last lines it wrote.
- `linecaster serve --socket-fd FD`: the server listens on a socket the task bound.
- Formulas in every `transcribe` run: the PaddleX environment has the torch and torchvision builds its formula
  model needs (`--formulas` did not run in `transcribe_modular.py`).

### Changed

- `--on ray`: a worker runs in the folder the job was launched in where the machine has it, so relative paths
  (`scans/ out/`) name the same folders in every task. They were looked up in Ray's own folder for the worker, where
  a run found no page.
- `--on ray` with a named cluster that does not answer: the error says that a cluster guarded by Ray's token
  answers a named address only with `RAY_AUTH_MODE=token`.
- `--on ray` without a cluster: a task's share of the machine's memory is rounded down. Rounded up it could be
  more than the machine has, and the launch stopped with no node fitting a task.
- Several runs, or several tasks of one run, share a machine: their servers no longer meet on ports 8000 and 8100.
- `linecaster traces` prints tables (with rich, a new dependency of the core): aligned columns that fit the
  terminal, no symbols, the components that take next to no time per page in one line, the trace id in a column of
  its own. `--json` is unchanged.

### Changed outputs

- Tesseract presets run with Pillow 12.3.0, the version the `squiddle` recipe's lock holds, where
  `transcribe_modular.py` had 13.0.0; PaddleX presets outside the recipe run with ONNX Runtime 1.29.0 and
  transformers 5.12.1 (were 1.32.0 and 5.23.0 in `transcribe_modular.py`). The recipe's own versions are unchanged.

## 0.13.4 (2026-11-23)

A fix for resource harvests from APIs that label their answers with a `+json` or `+xml` content type. Nothing to
change in code that runs on 0.13.3.

### Fixed

- A resource served with a content type that ends in `+json` or `+xml` (`application/hal+json`,
  `application/problem+json`, `application/atom+xml`) is kept with the extension `.json` or `.xml`. It was kept as
  `.bin` unless its kind or URL named the format, so the pages of a paged answer (`--follow`) from a HAL API were
  `<name>_00001.bin`. Its record's `ext` says the same; copies already written keep their names.

## 0.13.3 (2026-11-23)

Paged answers in a resource harvest, and two settings of an HTTP policy for hosts that ask for one request at a
time. Nothing to change in code that runs on 0.13.2.

### Added

- Paged answers in a resource harvest: `pipelines/harvest.py --items ... --follow KIND=PATH` (`ResourceReader`'s
  `follow`) fetches a resource of that kind page after page, reading each next page's URL from the page itself at
  the JSON path given (`search=_links.next.href` for HAL links, a cursor or scroll link alike), until a page names
  none. Every page is kept as served, with a record that says its page number and the page that named it. With
  `--reuse` an answer that broke off goes on from the pages already there, and starts again from its first page
  when the server's cursor has run out.
- `max_in_flight` in an HTTP policy (and `HTTPFetcher`): the most requests to a host under way at once, per
  worker. The rate limits only space the moments requests go out; with `max_in_flight: 1` they go out strictly one
  after the other, and one that is being retried holds the next back.
- `retry_jitter` in an HTTP policy: a random share added to each wait between attempts. The default stays none.

## 0.13.2 (2026-11-19)

Fixes for the servers of vision-language models, found by starting every vLLM preset on one machine: five did not
start, and one changed the server environment of the others. Nothing to change in code that runs on 0.13.1. On a
machine where `nemotron-3.5-parse` ran with a server built by uv, delete `~/.cache/linecaster/servers/vllm-0.30.0-*`
once (see Fixed).

### Changed

- The README states the problem linecaster solves, lists what it does from harvest to scoring, and gives its
  examples from simple to flexible: a vision-language model, a model for each step, a recipe. Its diagram is a
  static image (`docs/pipeline.svg`), and its examples write Markdown and HTML.
- The tutorials follow the same order: [Run a vision-language model](docs/start/vlm.md) comes first and stands on
  its own, and "Your first pipeline" is [Combine models step by step](docs/start/first-run.md).

### Changed outputs

- vLLM starts with `VLLM_USE_FLASHINFER_SAMPLER=0` on every machine (before: only where there was no CUDA
  toolkit). FlashInfer's sampler draws tokens differently from vLLM's own, so a preset with a temperature above 0
  (the LightOnOCR presets, `dots-mocr`, `glm-ocr`, `olmocr-2-7b-1025-fp8`, `minicpm-ocr-1.0`) could read a page
  differently on a machine with a toolkit, and with a toolkit older than FlashInfer needs the server did not start.
  Texts from a machine that used FlashInfer's sampler may differ from those it writes now. Setting the variable
  yourself still wins.
- `deepseek-ocr`, `deepseek-ocr-2` and `unlimited-ocr` run on vLLM 0.29.0 (was linecaster's 0.30.0, on which their
  server does not start: vLLM's DeepEncoder kernel fails in Triton from 0.30.0 on). Not measured on ground truth
  against the earlier runs.
- `minicpm-ocr-1.0` runs on vLLM 0.34.0 (was 0.33.0, on which a server built from PyPI could not load the model:
  it requires a transformers older than the one that knows the model type). Not measured on ground truth.

### Fixed

- A preset whose server runs a setup script (`nemotron-3.5-parse`, which installs NVIDIA's vLLM plugin under NVIDIA's
  constraints) gets a server environment of its own when uv builds it. Before, the script installed into the
  environment every vLLM preset of that release shares and replaced torch, transformers and the CUDA libraries in
  it for all of them. An environment it changed is not repaired: delete `~/.cache/linecaster/servers/vllm-0.30.0-*`
  once, and the next run builds it again.
- A vLLM or SGLang server that uv built no longer picks up parts of a cuDNN installed on the machine: a newer one
  there stopped the first convolution (`CUDNN_STATUS_SUBLIBRARY_VERSION_MISMATCH`, met with `paddleocr-vl-1.6`).
- A server that compiles kernels as it starts (FlashInfer's, for the DeepSeek-OCR models) runs as many compilers
  at once as the machine's free memory allows (`MAX_JOBS`, one per 10 GB), not one per core, which could take all
  of a machine's memory. Setting `MAX_JOBS` yourself still wins.
- A recipe's server started by a task loaded each model twice: the recipe's models were added to those the task
  named. This affected `--backend served` runs of a recipe script, and Ray runs of one.

## 0.13.1 (2026-11-17)

The README and the tutorials start from combining models, on the command line and in Python; recipes come after.
No output changes, and nothing to change in code that runs on 0.13.0.

### Added

- Tutorials [Your first pipeline](docs/start/first-run.md) (a preset for each step on the command line, one model
  swapped, steps added, then a recipe; it replaces "Run a recipe") and
  [A pipeline in Python](docs/start/python.md) (the same as a uv script, with `check()`, `draw()` and `to_dict()`).
- [Running at scale](docs/reference/running.md) says where a run runs (a model server that stays up, Ray and
  Kubernetes, Hugging Face Jobs, Slurm) and how a large collection is fetched, transcribed and bound; these were
  sections of the README.

### Changed

- The README is rewritten as a front page: what linecaster does, a quick start with the modular pipeline, combining
  models, the same pipeline in Python with presets by their ids, vision-language models, recipes, input and output,
  and where each topic is in the docs. Its Python example is a uv script that runs as written.
- The reference has a page [Running at scale](docs/reference/running.md): samples, tasks, workers and rate limits,
  the console, secrets and the HF Jobs helpers, which were sections of the pipelines page. Links to those sections
  point to the new page.
- The docs call the engine a by-script engine sends a script's decisions to a per-script engine, not a strategy; a
  strategy is the catalog's.
- The console, the logs and the builder's messages name components as their classes do: `hierarchy`, `paragraphs`
  and `document` (were `typographer`, `recomposer`, `composer`), `item assembler` and `item splitter` (were
  `binder`, `splitter`), `engine server`, `VLM server` and `vendor server` (were `model server`, `chat model
  server`, `service server`). datatrove's stats files are keyed by these names.

### Fixed

- The reference named two normalizations wrongly: the catalog's `typography` normalization was written `hierarchy`
  in [catalog](docs/reference/catalog.md) and [evaluation](docs/reference/evaluation.md). `Contract`'s field is
  `kind` in [pipelines](docs/reference/pipelines.md), and the data model's tables name the steps `hierarchy` and
  `paragraphs`.
- The help of `transcribe_modular.py` and `bind.py` gave `--set composition.sections=true`; the option is
  `--set document.sections=true`. The help no longer shows `--formulas pp-formulanet-plus-l` with
  `transcribe_modular.py`, whose environment has no torch for that model; a recipe's script that installs torch
  runs it.

## 0.13.0 (2026-11-17)

A pipeline is a thing of its own, and the packages are layers. `Pipeline` checks, draws, runs and records a list of
components; a component and a backend come back from what they recorded; `linecaster` exports the four names most
code starts from; and a test holds every package to importing only from its own layer or below. No output changes
(the golden test of 0.12 holds). Engine packages need `linecaster>=0.13,<0.14` (kraken, paddlex, tesseract, surya,
indra, services 0.2.5; mediawiki 0.2.3).

### Upgrade notes

`python tools/codemod_0_13.py PATH` moves the imports below; code written for 0.11 goes through
`tools/codemod_0_12.py` first.

- **Modules that moved to their layer.** `linecaster.execution.secrets` is `linecaster.secrets` (`EnvVar`);
  `linecaster.execution.observers` is `linecaster.core.observers`; the rules of the hierarchy and paragraphs steps
  are `linecaster.text.hierarchy` and `linecaster.text.paragraphs` (0.12 had put them under
  `linecaster.engines.hierarchy.rules` and `linecaster.engines.paragraphs.rules`, above the document builder that
  uses them), and their engines `linecaster.engines.hierarchy` and `linecaster.engines.paragraphs`;
  `linecaster.formats.omnidocbench` is `linecaster.evaluation.omnidocbench`; `linecaster.catalog.docs` is
  `linecaster.docs.catalog`. *Who:* imports of these modules. *What to do:* run the codemod.
- **Evidence formats and the format registry left the catalog's schema.** `Evidence`, `Evidence2`, `Evidence3`,
  `read_evidence` and `upgrade_evidence_2` are in `linecaster.evaluation.evidence_format` (were in
  `linecaster.catalog.schema`; `linecaster.catalog` no longer exports `Evidence`); `FORMATS`, `json_schemas` and
  `write_schemas` are in `linecaster.schemas`. *Who:* evaluations that validate evidence records with these models.
  *What to do:* import them from their new modules.
- **Tests that patch the pipelines' command line.** `linecaster.execution.run` is four modules: `options` (the
  parser and its checks), `wiring` (the reader, the backends and servers, `--set`), `allocation` (tasks and
  workers) and `run` (records, executors, recipes, `main`). `run` still gives every name (`run.reader`,
  `run.main`, ...), but a function is looked up in the module that defines it. *Who:* tests that
  `monkeypatch.setattr(run, "available_cpus", ...)` and the like. *What to do:* patch `allocation` (or `wiring`,
  `options`) instead.

### Added

- `linecaster.Pipeline`: `Pipeline(components, servers=[...])` with `check()` (the plan, or every problem),
  `draw()` (the graph as Mermaid), `run(out)` (datatrove's local executor, stage after stage), `run_pages(docs)`,
  `plan(**options)` for any other executor, and `to_dict()` / `from_dict()`. Servers are named apart from the
  components and put last, where datatrove needs them.
- `Component.from_dict` and `linecaster.backends.backend_from_dict`: a component and a backend rebuilt from their
  `to_dict()`, secrets as `EnvVar` by name. Every public component is tested to come back as it described itself.
- `from linecaster import Pipeline, Component, Page, Transcription`, loaded when first used.
- The layers of the packages, in [architecture](docs/reference/architecture.md), with
  `tests/test_import_rule.py::test_packages_import_downward`.

### Changed

- The README's and the docs' example pipeline is a `Pipeline`.

## 0.12.0 (2026-11-17)

One vocabulary. linecaster's words had grown several meanings each ("block" five, "step" four), and its packages no
longer said what they held. This release renames; it changes no output: a golden test holds the page records, page
files, documents and texts of the sample pages to what 0.11.0 wrote, apart from the names below. The docs have
tutorials and concept pages, and a glossary half the size. Engine packages need `linecaster>=0.12,<0.13` (kraken,
paddlex, tesseract, surya, indra, services 0.2.4; mediawiki 0.2.2).

### Upgrade notes

`python tools/codemod_0_12.py PATH` rewrites code, scripts, YAML and Markdown written for 0.11 (imports, class
names, step ids, flags); `--dry-run` lists the files. Read its diff: it renames whole words, and prose that used a
word in another sense needs a look.

- **Blocks are components.** A pipeline's unit was a "block", which in OCR is a text block and in linecaster also a
  document's `Block`. `linecaster.blocks` is `linecaster.components`, its base classes are in `linecaster.core`
  (`Block` is `Component`, `PageBlock` `PageComponent`, `ModelBlock` `ModelComponent`, `RuleBlock`
  `RuleComponent`), `linecaster.testing.check_block` is `check_component`. A document's `Block` keeps its name.
  *Who:* everyone who imports components or writes one. *What to do:* run the codemod.
- **Component packages follow the steps, one class per module.** `blocks.composition`, `blocks.conversion`,
  `blocks.binding` and `blocks.recognition.recognizers` are divided: `components.hierarchy`, `components.paragraphs`,
  `components.document`, `components.images`, `components.importers`, `components.items`, `components.tables`,
  `components.formulas`. *Who:* imports from those packages. *What to do:* run the codemod; it splits the imports.
- **Descriptive names for the print-shop components and their steps.** `Typographer` is `HierarchyDetector`,
  `Recomposer` `ParagraphBuilder`, `Composer` `DocumentComposer`, `Binder` `ItemAssembler`, `Splitter`
  `ItemSplitter`. Their steps are `hierarchy`, `paragraphs` and `document` (were `typography`, `recomposition`,
  `composition`): the flags `--hierarchy`, `--paragraphs`, `--document`, the `--set paragraphs.OPTION=VALUE` keys,
  a recipe's `presets:` keys and a preset's `step:`. The engines are `hierarchy.ratios.v1`, `paragraphs.unicode.v1`,
  `paragraphs.by-script.v1` and `document.linked.v1`; the presets `unicode-recomposition` and `linked-composition`
  are `unicode-paragraphs` and `linked-document` (the old ids resolve with a warning). The normalization
  `typography` keeps its name. *Who:* command lines, recipes and presets that name these steps. *What to do:* run
  the codemod over scripts and YAML; change command lines by hand.
- **Server components say what they start.** `ModelServer` is `EngineServer`, `ChatModelServer` `VLMServer`,
  `ServiceServer` `VendorServer`. *Who:* pipelines that list them. *What to do:* run the codemod.
- **Packages say what they hold.** `linecaster.runtime` is `linecaster.execution`, `linecaster.pipelines`
  `linecaster.templates` (a "pipeline shape" is a pipeline template; `shapes()` and `shape(id)` are `templates()` and
  `template(id)`), `linecaster.markup` `linecaster.conventions`, `linecaster.scoring` `linecaster.evaluation`,
  `linecaster.adapters` `linecaster.engines.chat`, `linecaster.broker` `linecaster.net.broker`, `linecaster.serve`
  `linecaster.serving`; `linecaster.text.normalize`, `latex` and `formulas` are in `linecaster.normalization`
  (`normalize` is `rules`), and the rules of the hierarchy and paragraphs steps are with their engines
  (`linecaster.engines.hierarchy`, `linecaster.engines.paragraphs`). *Who:* every import of these. *What to do:* run
  the codemod.
- **A contract's role is its kind.** `Contract.role` and a component's class attribute `role` (`"reader"`,
  `"writer"`, `"model"`, ...) are `kind`. "Role" now only means a content role. *Who:* components that set `role`,
  and code that reads `contract().role`. *What to do:* rename the attribute.
- **Commands and options.** `linecaster models` is `linecaster presets`; `linecaster truth` is `linecaster
  ground-truth`; `--truth` is `--ground-truth` (`linecaster export`, `pipelines/score.py`) and
  `--truth-transcription` `--ground-truth-transcription`; `--trace-sample` is `--trace-share`. *Who:* command
  lines. *What to do:* change them.
- **`SourceDocument` is `SourceFile`**, and the conventions decision `block` is `text_block` (its class
  `TextBlock`). *Who:* importers, and conventions entries that decide `block`. *What to do:* run the codemod; change
  `decision: block` to `decision: text_block`.
- **Page records are `linecaster.page/6`, run records `linecaster.run-record/2`.** page/6 names the annotators of
  the renamed steps by their new ids; page/5 and earlier are upgraded on load. A page's error entries name their
  `component` (was `block`). A run record's entries have `component` (was `block`), a contract's `kind` (was `role`)
  and a composite's `components`. Trace attributes are `linecaster.component*`; `linecaster traces` reads traces
  written by 0.12. *Who:* code that reads these files itself. *What to do:* read the new keys; for traces of earlier
  runs, use the linecaster that wrote them.
- **Hashes change, outputs do not.** Every recipe's pipeline hash and the hashes of the renamed presets and of the
  conventions entry differ from 0.11's, because they hold the names. A run started with 0.11 is not resumed by 0.12.
  *Who:* evaluations comparing hashes across the two releases. *What to do:* compare by output, or score again.
- **The docs' addresses.** The generated component pages are under `components/` (were `blocks/`), by the new
  package names.

### Added

- Tutorials (`docs/start/`): run a recipe, run a vision-language model, score a run against ground truth. Concept
  pages (`docs/concepts/`): an overview with diagrams, components and pipelines, models, engines and presets, page
  records, text and normalization, evaluation. The site's navigation is by purpose: Get started, Concepts, Reference,
  Operations, Contributing.
- `tests/test_vocabulary.py`: retired terms stay out of code, catalog and docs, and the glossary defines each term
  once. `tests/golden/`: the sample pages' outputs are held to a stored copy.
- Conventions for words and prose ([conventions](docs/reference/conventions.md)).

### Changed

- The glossary has one meaning per word and no "not" column; the terms of fetching, tracing, vision-language
  models, ground-truth sources and contributing have sections of their own.
- Imports inside the package are absolute.

### Fixed

- The generated pages of `LayoutDetector`, `LineDetector`, `LineRecognizer`, `TableRecognizer`, `FormulaRecognizer`
  and `ModularTranscriber` show their contract again. They said "not built" since catalog references lost their
  edition in 0.10; a test now fails when a component's page does not build.
- Help texts and docstrings no longer speak of preset, recipe and policy editions or of `id@edition`.
- The engine packages' catalog tests (`tests/test_engines_catalog.py`, `tests/test_page_engines_catalog.py`) pass
  again: they read a preset's edition, which 0.10 removed.
- `linecaster serve`'s docs name the protocol it speaks, the current page record format.
- `aiohttp`, which `linecaster serve` imports, is a declared dependency (it was installed through saturate).
- The reference lists every pipeline script (`import_transcriptions.py` and `score.py` were missing).

## 0.11.0 (2026-11-17)

linecaster reads, keeps, writes and scores texts in any writing system: languages, scripts and writing directions
are recorded where a source or a step says them, ordering follows the writing direction, and the word metrics count
words in scripts with combining marks and without spaces. Runs are scored element by element by default, as
OmniDocBench does, but in any script and with extra text counted; classification schemes have vocabularies with
prose definitions, and a tagging step labels pages by rules or by a panel of models; ground truths are checked,
sampled, published and turned into benchmark definitions by linecaster's own commands. External benchmarks are
exports: linecaster runs none of their code. English outputs are as before, except where their source records a
language and where *Changed outputs* says. Engine packages need `linecaster>=0.11,<0.12` (kraken, paddlex,
tesseract, surya, indra, services 0.2.3; mediawiki 0.2.1).

### Upgrade notes

- **linecaster runs no external benchmark's code: OmniDocBench is an export.** The pipeline `harness.v1`
  (`pipelines/harness.py`), `linecaster harness`, the blocks `OmniDocBenchScorer` and `OmniDocBenchWriter`,
  `linecaster.scoring.omnidocbench`, `linecaster.scoring.harness` and the extra `omnidocbench` (all 0.10.5) are gone.
  *Who:* anyone scoring runs with OmniDocBench through linecaster. *What to do:* `linecaster export omnidocbench OUT
  --truth TRUTH --pages RUN` and OmniDocBench's own evaluation on `OUT` (its `README.md` says how), in OmniDocBench's
  environment.
- **Benchmarks score elements by default.** A benchmark that names no `metrics` now scores the element metrics
  (`elements`, `tables`, `formulas`, and `reading_order` where its ground truth supports reading order) beside the
  page metrics, so its hash changes; a benchmark that names `metrics` keeps its hash. A run's scores get
  `elements.parquet` beside the score records, and its result and evidence the element rates and strata. *Who:*
  evaluations whose benchmarks name no metrics, and code reading every Parquet file of a `scores/` folder. *What to
  do:* name `metrics: [cer, token_recall, over_extraction]` for 0.10's metrics and hash, or score again; read
  `scores.parquet` by name.
- **Words are Unicode's words (`uax29`) by default.** A benchmark that names no tokenizer counts words by UAX #29's
  word boundaries: a word keeps its apostrophe (`note's` one word, was two) and its number punctuation (`1,887.5`),
  and Chinese and Japanese count by character instead of a line as one word. *Who:* anyone comparing word recall or
  over-extraction with earlier scores. *What to do:* score again, or name `words: whitespace` in the benchmark for
  the earlier cut (with marks kept, below).
- **Word metrics keep combining marks and joiners.** 0.10's word metrics cut words at every combining mark and
  format character, so Devanagari, vocalized Arabic, pointed Hebrew and Thai words fell apart; they are whole now
  (version 2 of the word metrics' rules). *Who:* anyone comparing word metrics of such texts with earlier scores.
  *What to do:* score again; evidence records name the rules' version (`scoring.words`), and records written before
  are not comparable with new ones (`Evidence3.comparable`).
- **`language`, `script` and `direction` classifications are checked** where they are made: a language must be a
  well-formed BCP 47 tag, a script an ISO 15924 code (four letters, the first a capital), a direction one of
  `horizontal-lr`, `horizontal-rl`, `vertical-rl`, `vertical-lr`; anything else is a `ValueError`. Importers make a
  source's language value a tag where it is one (`en_US` as `en-US`) and leave out what is none. *Who:* code that
  recorded free-form languages or scripts. *What to do:* record tags and codes.
- **A benchmark refuses an output strategy that changes structure** (`divided-words`, `flow`: their rules join rows
  or words across lines). Scoring compares line by line, so such a strategy failed only when the first page was
  scored; it now fails when the benchmark is read.

### Added

- **Element-level scoring, after OmniDocBench's methodology** (`linecaster.scoring.elements`, `.matching`, `.teds`,
  `.order`, `metrics.score_elements`): each side cut into elements (regions' runs of lines, tables, formulas; a
  region-less output by its Markdown and HTML blocks), the ground truth's matched to the output's by grapheme
  n-grams and local containment into match groups (one, split, merge, many, missed, extra), each group compared as a
  whole and its edits attributed to its elements (`counts.edit_counts_by`). Rates `element_cer`, `element_ned`,
  `teds` and `teds_s` (tree edit distance from the tables' cells, Zhang–Shasha, no dependency), `table_recall`,
  `table_precision`, `formula_cer`, `formula_ned`, `order_kendall` and `order_edit`. Unlike OmniDocBench's
  evaluation, extra text and unmatched output tables are counted, and text is compared by the benchmark's lanes in
  any script. A benchmark's `elements` sets the matching lane (`alnum` by default) and thresholds; evidence records the scorer's rules'
  version and matching lane (`scoring.elements`, `linecaster.scoring.ELEMENTS_VERSION`) and compares by them.
- **Normalizations for comparing international typography**, adopted from Omni Parse Bench's comparison fold
  (Apache-2.0; NOTES.md): `typography` (low quotes, guillemets, primes, TeX's quotes, the minus sign and other
  dash-likes, special spaces, arrow families, the fraction slash, `…`, a decimal middle dot, ≦, ♢),
  `cjk-punctuation` (CJK and full-width punctuation as ASCII), `checkboxes` (☒ and ☐), `footnote-markers` (`[1]`,
  `[^a]` as their label), `bullets`, `leaders`, `superscript-digits`. Also `romanian-comma-below` (`ro`; output and
  comparison) and `line-end-hyphens` (a line-end hyphen joined before a lowercase letter; comparison only, in no
  shipped strategy).
- **The lane `typographic`**: `reading` plus those normalizations, except `line-end-hyphens` and
  `romanian-comma-below`, which a lane names to opt in (`typographic+line-end-hyphens`).
- **A normalization pattern may set `engine: regex`** (the `regex` package: Unicode properties such as `\p{Ll}`,
  variable-width lookbehind); the default `re` is left out of the hash, so every existing normalization keeps its
  hash.
- **The rendering policy `page-layers-described`**: `page-layers` with descriptions (a picture's description, alt
  text) in the body, after their region, in the scored texts, the elements and documents (a `paragraph` block with
  the role `description`); `RenderingPolicy.described`, and `RenderingPolicy.layer_of` takes a `motivation`.
- **Vocabularies**, a catalog entry type (`vocabularies/<scheme>.yaml`, `linecaster.vocabulary`): each value of a
  classification scheme with its definition, what counts and what does not; a property scheme's also names its
  answers. The catalog ships `role` (every content role), `status` (with its reasons), `production` and the
  property schemes `degraded`, `tiny`, `rotated`, `multi_column` and `form` (definitions adapted from Omni Parse
  Bench, Apache-2.0); hashed in `catalog.index` (`vocabularies`), checked against the data model by `catalog
  verify`, each with a generated page.
- **Property schemes** (`linecaster.data.PROPERTIES`, in `SCHEMES`): values `yes` and `no` only
  (`Transcription.classify` refuses others).
- **The `tagging` step**, with the part `tags` and the measurements `tagged`, `undecided`, `body_line_height`,
  `asked`, `cached`, `agreed` and `settled`: `tagging.geometry.v1` (preset `geometry-tags`, experimental) tags
  `rotated` and `tiny` lines and `multi_column` regions by rules on geometry, its evidence a raw output;
  `tagging.chat.v1` asks a panel of two vision-language models, and a third on splits, behind OpenAI-compatible
  servers, with questions generated from the vocabularies, answers cached under a hash of everything shown
  (`~/.cache/linecaster/tagging`) and undecided items written for review (`linecaster.tagging-review/1`); no preset
  of it yet. The block `Tagger` (`linecaster.blocks.tagging`) runs either.
- **Strata** (`linecaster.scoring.strata`): element rates by role and kind always, and by a benchmark's `strata`:
  `layer`, `match`, `table_kind`, a recorded `language`, `script` or `direction`, any classification (a tag), and
  for page rates `slice` and the page's recorded values; `unrecorded` where nothing is recorded. Evidence records
  them (`strata`).
- **`linecaster export omnidocbench`** (`linecaster.formats.omnidocbench.export`): a ground truth and a run as the
  folder OmniDocBench's own evaluation reads (`truth.json`, `predictions/`), with `export.yaml` and a `README.md`;
  `--strategy` applies an output strategy (`nfc`) to both sides; a run's tables follow the ground truth's rule
  (`--tables`).
- **`linecaster truth check`** (`linecaster.scoring.truth`): what a ground truth's page records hold, per page and
  in total: lines with and without text, boxes outside the image, reading order (none, partial, complete),
  conventions' coverage, illegible characters, recorded languages, scripts and directions, duplicate pages, roles,
  statuses, tables by kind, formulas, notes and continuations; a report, or JSON (`--json`,
  `linecaster.truth-check/1`).
- **`linecaster benchmark init`**: a `linecaster.benchmark/2` definition from a ground truth's data: `supports` from
  the data, the page ids with their hash (every page, or a sample, stratified or of one split), the lanes
  `diplomatic` and `reading`, and a comment per recorded script.
- **Stratified samples and item-level splits** (`linecaster.data.sample`): `SampleRule(stratify=…, per_stratum=…)`
  by page values the caller gives, and `splits`/`split` with every page of an item in one split (`split_of`); rules
  without them select and hash as before. A benchmark's sample rule now chooses its pages where it lists no ids
  (`wanted_pages`), stratified by the pages' recorded values.
- **OmniDocBench ground truth is read** (`linecaster.formats.omnidocbench.from_omnidocbench`, `entries`,
  `import.omnidocbench.v1`, preset `omnidocbench-import`), so models are scored on its pages by linecaster's scorer.
- **`linecaster truth publish`** (`linecaster.scoring.publish`): a ground truth as Hub-ready Parquet (a row per page
  with its image, text and page record) and a generated dataset card (sources and licenses, conventions with their
  hashes, languages and scripts with counts, what it supports, normalizations embodied, splits).
- **Tokenizers for the word metrics**: `uax29` (Unicode's word boundaries, the default: Chinese and Japanese by
  character, Katakana runs whole), `whitespace` and `characters` (grapheme clusters), `linecaster.scoring.tokens`. A
  benchmark names its tokenizer (`words`; a benchmark that names the default keeps its hash), score rows name it
  (`words`), and evidence records it with the rules' version (`scoring.words`).
- **Role word counts as the texts count them**: `role_words` writes each region's text by the output strategy and
  leaves out illegible spans, as the text metrics do.
- **Writing directions**: the classification scheme `direction` (`linecaster.data.writing`), and
  `Transcription.language()`, `.script()` and `.direction()`, which resolve a target's value from the nearest
  enclosing target that records one (a word or span, its line, its region and the regions around it, the page).
- **What a text says about its writing system**, on request only: `linecaster.text.scripts` (`dominant_script`,
  `first_strong_direction` by Unicode's bidirectional algorithm, `scripts`, `script_of`, `default_direction`).
- **Reading order in any writing direction**: XY-cut, XY-Cut++, the line assigner's rows, slotting unordered
  regions, the recomposition's margins and drop capitals order right-to-left text from the right and vertical text
  by columns (from the right for `vertical-rl`, from the left for `vertical-lr`), by a `direction` option of the line
  assigner, the modular transcriber (`transcribe_modular --direction`) and the PaddleX layout engine, else the
  recorded direction (`linecaster.data.geometry.frames`).
- **Normalizations for other writing traditions**: `arabic-tatweel`, `arabic-marks`, `arabic-letters`,
  `persian-arabic-letters`, `hebrew-points`, `greek-monotonic` (after `nfc`), `cyrillic-prereform` and
  `japanese-iteration-marks`; the folds of marks, letter forms and iteration marks are for comparison only.
- **Script samples** for tests: `linecaster.testing.scripts` lays out pages in twelve writing systems and all four
  writing directions, with their language, script and direction recorded.
- **Languages, scripts and directions in the file formats.** PAGE-XML reads and writes `primaryLanguage`,
  `primaryScript`, `readingDirection` and `textLineOrder` on pages, regions, lines and words (`language` on words),
  its English language names mapped to BCP 47 tags by a table generated from the PAGE schema and ISO 639-3
  (`linecaster.formats._languages`); ALTO `LANG` (with `OTHERLANGS` read) and `BASEDIRECTION`; hOCR `lang`, `dir`
  and `writing-mode` on every element. Each value is kept on the narrowest target that states it, and what a format
  cannot hold is kept in linecaster's extension.
- **The HTML importer keeps languages and directions**: `lang` and `xml:lang` on any element (notes, cells and
  furniture included), `dir`, `<bdi>`, `<bdo>` and CSS `writing-mode`.
- **Documents state their language and direction** (`Document.language`, `.direction`, and a block's or a span's
  where it differs): HTML writes them as `lang`, `dir` and `writing-mode`; absent from the JSON where nothing records
  one, so documents stay `linecaster.document/2`.
- **IIIF annotation pages are read** (`linecaster.formats.iiif.from_annotation_page`, `import.iiif.v1`, preset
  `iiif-import`, and `auto-import`): linecaster's own and other software's, with media fragments in pixels or
  percent, fragment and SVG selectors and the bodies' languages. The bodies written carry each line's and word's own
  language.
- **TEI is read** (`linecaster.formats.tei.from_tei`, `import.tei.v1`, preset `tei-import`, and `auto-import` by the
  TEI namespace): one page of a TEI P5 document, a `sourceDoc` surface with its zones and lines, a text with its
  `facsimile` zones, or a text without geometry; `choice` as the source's edits, `unclear` and `gap` as statuses,
  `@rend` as formatting, `fw` and `note` as furniture and notes, `lb[@break='no']` as divided words, `xml:lang` as
  languages.
- **Line-level ground truth**: `text-import`'s option `line_image` reads the text of an image of one line as a page
  whose one line is the whole image, and a source's context (`language`, `script`, `direction`, as columns of a
  dataset: `import_transcriptions --context-key language`) states the page's writing system for every importer.
  `import_transcriptions --read-images` reads the page images for their size.
- The HTML importer counts language values that are no BCP 47 tag (the measurement `ill_formed_languages`).
- **Tesseract presets for other scripts** (experimental): `tesseract-best-fraktur`, `-greek`, `-cyrillic`, `-arabic`,
  `-hebrew`, `-devanagari`, `-thai`, `-hangul`, `-han-simplified`, `-han-traditional`, `-japanese`,
  `-han-traditional-vertical` and `-japanese-vertical`, tessdata_best's script models (added to the `tessdata-best`
  pin). `tesseract.recognition.v1` reads a line recorded as vertical in
  page segmentation mode 5 and takes the option `preserve_interword_spaces` (set by the Thai, Hangul, Chinese and
  Japanese presets: without it Tesseract spaces their letters; NOTES.md).
- `linecaster.formats.omnidocbench.reading_blocks`: a page's blocks in reading order (was private).

### Changed outputs

- A source's language is written back where it is recorded: an hOCR page with `<html lang="en">` gives PAGE-XML
  `primaryLanguage="English"`, ALTO `LANG="en"`, a document `"language": "en"` and HTML `<html lang="en">`.
- Languages are recorded as BCP 47 tags in their canonical form: ALTO's and hOCR's three-letter codes as the
  two-letter code where ISO 639-1 has one (`eng` as `en`, `ger` and `deu` as `de`).
- An HTML page whose root states a language records it once for the page, no longer on every span of text; spans
  of another language are merged into one per run.
- Run records list the line assigner's new parameter `direction` (`null` unless it is set).
- A document's HTML writes a run of one language as one `span lang`, where formatting inside it made one span per
  formatted piece.
- `tesseract.recognition.v1` writes a line's text as Tesseract writes it (its line text, in logical order), no
  longer its words joined by spaces, and its words as the words of that text: right-to-left lines had each word's
  letters reversed, and Thai, Chinese, Japanese and Korean lines spaces between letters (and a word per
  letter). On the English and Latin-script lines tried, the text is the same (NOTES.md). The hashes of
  `tesseract-best-eng` and `tesseract-best-latin` change with the `tessdata-best` pin's added files, not what they
  do.
- An IIIF annotation page's edit of a span targets those characters of the line's annotation (a
  `TextPositionSelector`), and an edit of a word the word's annotation; they targeted the whole line's annotation,
  so the span was lost (an ALTO page's divided words, for example).
- **Table kinds read contents lists in any script** (`linecaster.scoring.tables`): a reference may be in any script's
  digits and follow any abbreviation of up to four letters with its period (`S. 12`, `стр. 5`, `Vol. 3`) or be
  written `第12頁`; in a script written without spaces an entry's words are counted as Unicode's words. More German,
  Russian, Arabic or Chinese contents lists are `contents`, no longer `data`, in the `tables` slice and the
  OmniDocBench export; English counts of words are unchanged.
- **The OmniDocBench export writes only data tables as tables** (`--tables data`, the default; `--tables all` as
  before), on both sides alike: a table is `data` (printed as a table: at least two rows and two columns of filled
  cells, text or numbers alike), `contents` (a table of contents or an index laid out as a table: titles or entries
  with page, chapter or section references) or `layout` (one row, one column or one cell, a table that is one column
  in practice, a brace grouping lines), by `linecaster.scoring.tables.table_kind`, computed from the table alone. A
  contents or layout table is exported as its text, so its words are still scored as text. On English Wikisource's
  ground truth: 3,028 data, 1,466 contents and 16,924 layout tables of 21,418.
- **The slice `tables`** counts only data tables, and the slice `table-heavy` is gone (also as an OmniDocBench page
  attribute): a table is a data table, wherever it is on the page. `page_slices(gt)` takes the ground truth alone.

### Fixed

- The HTML importer and `from_hocr` (tag-soup hOCR) parse HTML given as text (not bytes) as the UTF-8 it is
  encoded in; a page without a declared charset had its non-ASCII text garbled.
- `divided-words` pairs a first half that ends with `¬`, `⸗` or `=` (ALTO's division marks besides the hyphens), as
  it paired one ending with a hyphen; such words stayed divided.
## 0.10.5 (2026-11-16)

### Added

- **OmniDocBench's own evaluation on any linecaster ground truth** (`pipelines/harness.py`, `harness.v1`;
  `linecaster.scoring.omnidocbench`): OmniDocBench's code at a pinned commit (`7ddb8df`), imported and run in
  linecaster's process on pages in memory: its matching per page, its metric classes (text, tables by TEDS and
  TEDS-S, display formulas, reading order) per task, its aggregation at the end, into `OUT/result.json` and
  `OUT/harness.yaml`. Blocks `OmniDocBenchScorer` and `OmniDocBenchWriter`; formats in
  `linecaster.formats.omnidocbench`; the extra `omnidocbench` (what its code imports). `linecaster harness` runs the
  pinned harness itself, unchanged, in its own environment: the reference to check the in-process scoring
  against (not yet done on real pages). Checked: a ground truth scored against itself gives text and formula edit
  distance 0 and TEDS 1, and the results do not depend on how pages are grouped into tasks.

## 0.10.4 (2026-11-16)

### Upgrade notes

- **LightOnOCR-3 runs in grounding mode by default.** Who is affected: anyone running `lightonocr-3-0.8b` or
  `lightonocr-3-4b`, by id or by the model's Hugging Face id. What to do: nothing to get grounding mode, which
  labels furniture, headings and footnotes and keeps figure descriptions out of the text; for the card's plain
  transcription call (the page as Markdown) name `lightonocr-3-0.8b-plain` or `lightonocr-3-4b-plain`. Records name
  the preset with its hash, so a run of 0.10.3 or earlier that names `lightonocr-3-0.8b` ran the plain mode (hash
  `sha256:86ddce22…`, now `-plain`'s).

### Changed outputs

- **`lightonocr-3-0.8b`, `lightonocr-3-4b`**: now grounding mode, the presets `lightonocr-3-0.8b-grounding` and
  `lightonocr-3-4b-grounding` were (same settings, same hashes). The plain mode they ran until 0.10.3 is
  `lightonocr-3-0.8b-plain` and `lightonocr-3-4b-plain`, with the hashes the bare ids had. The `-grounding` ids
  resolve to the bare ones with a warning (`RenamedWarning`); `lightonocr-3-0.8b@N` from before 0.10 resolves to
  `lightonocr-3-0.8b-plain`, the mode it ran.
- **The lanes `reading` and `alnum`** start with the new normalization `latex-text`: each LaTeX formula (`$…$`,
  `$$…$$`, `\(…\)`, `\[…\]`) as the characters it prints, so a formula compares equal to the same text typed
  (`$\frac{1}{2}$` and `½`, `$\alpha$` and `α`, `$x^{2}$` and `x²` once NFKC folds them; `$5 or $10` stays text).
  Without a formula both lanes are as before. `diplomatic` is unchanged: a formula there is compared as written.
- **The scored text of a formula region** is its LaTeX, `$LaTeX$` as a ground truth writes a formula, in place of
  what the line recogniser read there (squiddle's display formulas were scored as their line text, or not at all
  when the region had no lines). A table or formula region without lines takes its place in the regions' reading
  order. On the 836 Wikisource pages with formulas, squiddle's CER (full page, `diplomatic`) goes from 16.9 % to
  13.8 %.

### Added

- **Page slices in the evidence** (`linecaster.scoring.slices`): each page is in the slices its ground truth
  meets: `plain` (no table, no formula), `tables`, `table-heavy` (a table of at least 2 x 2 with 6 cells or more,
  its cells at least 30 % of the page's full text) and `formulas`; the evidence record's `slices` give each
  slice's definition, pages and CER and word recall on them, with intervals (an added field: `evidence/3`
  stays). The page summaries name their slices.

### Changed

- **LightOnOCR-3's grounding mode reads its tables and inline formulas**: a `table` block's HTML is also a
  `Table` of its region (`linecaster.formats.html_table.table_from_html`: cells on the grid with their spans, `th`
  a header), so the page's text and the scorer render it as every other table; an inline formula in a text line
  (`$ q_1 $`, `\(…\)`) is a `Formula` on its span, delimiters included, as a ground truth marks one (`$5 or $10`
  stays text). The lines keep the completion as written. On the 141,461 stored grounding pages of 2026-11-13 every
  one of the 3,592 table blocks is read, and 29,628 inline formulas are marked.
- **On Ray, a run without engines runs every task at once by default** (`--workers`): Ray's reservations
  (`--cpus-per-task`) decide how many fit, not the CPUs of the machine the driver runs on (a driver on a 16-CPU pod
  ran a 32-task scoring job 16 at a time). Rate limits and proxy lists keep their own rules.
- **More tasks than page-record files**: `PageRecordReader` shares each file among the tasks it falls to, each
  keeping every k-th record, so every task has work (scoring a run written by 32 tasks over 100 cores); with as many
  tasks as files or fewer, each file is read whole by one task, as before.

## 0.10.3 (2026-11-16)

### Added

- **Scoring as a pipeline** (`pipelines/score.py`, `score.v1`): a run scored over many tasks, here or on Ray, like
  every other pipeline: `PageScorer` and `ScoreWriter` per task (each task's ground truth read in one pass, only its
  pages' lines decoded), then `linecaster.scoring.run.aggregate` on the driver (missing pages, rates, intervals,
  conventions) into `scores.parquet` and `evidence.yaml`, the same records as `linecaster score`. `score_run` is now
  `score_pair` per page and `summarize`; score and evidence files can be written to object storage. A pipeline's
  build can give `run()` an `after` step, run once every task is done.
- **The server here, else built by uv** (`--server-env auto`, the default): a preset is served by the server on
  `PATH` or in the image when it is the preset's release (vLLM's image at linecaster's pin serves every preset on
  it), else by one uv builds (`--server-env uv` always; `path` the one there, whatever it is;
  `linecaster.blocks.servers.provision`):
  `ChatModelServer` and `ServiceServer` install the server a preset names at its release (vLLM: linecaster's; SGLang:
  its `serve.version` with the preset's `server_packages`) into an environment of its own, once per machine
  (`LINECASTER_SERVER_ENVS`, else `~/.cache/linecaster/servers`), resolved as of the day after the release was
  uploaded to PyPI. SGLang's environment also gets a CUDA toolkit from PyPI (the compiler, headers and runtime at
  torch's `cuda-toolkit` release, laid out as a toolkit) for the kernels it compiles as it starts, as `CUDA_HOME`;
  so does vLLM's (some warm-ups compile), and each server gets its environment's CUDA libraries on `LD_LIBRARY_PATH`.
  `--server-env path` keeps the server on `PATH` or in the image.
- **Each Ray job's workers run its script's own environment** (`--worker-env script`, the default): the job uploads
  its checkout and starts every worker as `uv run --locked <script> python ...` (the scripts' new `python`
  pass-through), built on each node the first time. One cluster of nodes with uv and linecaster's Ray then runs any
  pipeline script's jobs, from any commit. `--worker-env node` keeps the node's Python.

### Changed

- **One vLLM for every preset: linecaster's, 0.30.0** (`linecaster.catalog.schema.VLLM_VERSION`). A vLLM `serve`
  block that names no `version` runs on it, and its `image` defaults to that release's `vllm/vllm-openai` image. Every
  preset's own vLLM version and image are gone (0.26.0 for most, 0.25.1 for Surya OCR 2.5, a 0.32.1rc1 nightly in
  its own image for MiniCPM-OCR 1.0); a preset names another version only where linecaster's fails it. Each preset's
  page records the version it was validated on. By the maintainer's decision.
  *Who:* anyone running a vLLM preset, on HF Jobs (the image) or with a pinned server environment.
  *What to do:* run vLLM 0.30.0; to reproduce a run on an earlier version, name it in the preset's `serve`.
- **One Ray for every environment: 2.59.0**, the `ray` extra's exact pin (was `>=2.40`, which resolved 2.59.0 in
  some scripts' locks and 2.60.0 in others). Every lock resolves it (`tests/test_locks.py`), so one cluster runs
  every pipeline script's jobs. *Who:* environments with another Ray. *What to do:* run Ray 2.59.0.

### Changed outputs

- **Presets that name their own vLLM**, where linecaster's 0.30.0 fails them (2026-11-16, A40s):
  `lightonocr-2-1b` and `lightonocr-2-1b-regions` on 0.26.0 (0.30.0's LightOnOCR model imports a class transformers
  5.17 removed), `minicpm-ocr-1.0` on 0.33.0 (the first release after its validated nightly; 0.30.0 has no
  `--trust-request-mm-kwargs`).
- **unlimited-ocr-2**: the completion's layout blocks (`<BLOCK>label[box]<FORK>text`) are read into regions and text
  by the HTML importer (`read_blocks`; running head and foot, page numbers, footnotes by their labels), where the
  page's text was the completion's lines, markup included. Runs read again from their stored completions.
- Presets (the resolved `serve.version` and `serve.image`): chandra-ocr-2, deepseek-ocr, deepseek-ocr-2, dots-mocr,
  dots-ocr, glm-ocr, lightonocr-2-1b, lightonocr-2-1b-regions, minicpm-ocr-1.0, nemotron-3.5-parse,
  olmocr-2-7b-1025-fp8, ovisocr2, ovisocr3, paddleocr-vl-1.6, qianfan-ocr, qwen3.5-9b, smoldocling-256m-preview,
  surya-ocr-2.5, unlimited-ocr. The LightOnOCR-3 presets already ran on 0.30.0.

### Fixed

- **The served backend on a Ray worker in the script's environment**: `linecaster serve` was started from the
  script's path on the job's driver, which a worker does not have (it runs Ray's copy of the job's code): every
  task of a `--backend served` job failed to start its model server (`can't open file`). The job now tells its
  workers where its code was (`LINECASTER_CODE_ROOT`), and a worker runs the same file in its copy
  (`linecaster.runtime.run.here`).

### Not yet run on a GPU

The server-environment fixes for olmOCR-2 (the CUDA libraries on `LD_LIBRARY_PATH`) and Surya (vLLM with a CUDA
toolkit), and the vLLM fallbacks of `lightonocr-2-1b` (0.26.0) and `minicpm-ocr-1.0` (0.33.0), are tested only in
unit tests; the Ray worker environments ran LightOnOCR-3-0.8B and squiddle (in-process).

## 0.10.2 (2026-11-15)

### Changed

- **The default lane is `diplomatic`** (`DEFAULT_LANE`; was `alnum`): NFC and whitespace only, the comparison with the
  fewest assumptions (two encodings of the same text, and a text in printed lines against one in paragraphs, compare
  equal; case, punctuation, ſ, ligatures, diacritics and markup count). Every other lane adds decisions: `reading`
  folds case, ſ, ligatures, quotes and dashes; `alnum` also drops punctuation. A patch by the maintainer's decision.
  *Who:* a benchmark that names no lanes, and code calling `score_page`, `words` or `role_words` without a lane.
  *What to do:* name `lanes: [alnum]` (or pass `lane="alnum"`) to keep the old numbers.

### Changed outputs

- **`chandra-ocr-2`**: the adapter reads the model's layout HTML (`<div data-bbox data-label>` blocks) with
  linecaster's HTML importer: regions with roles and their text (running head and foot as furniture, footnotes as
  notes), the completion still kept verbatim as the raw output. Before, the HTML itself was the page's text, so a
  score counted the markup and the boxes' numbers. Stored runs can be read again from their raw outputs.

## 0.10.1 (2026-11-15)

### Fixed

- **`divided-words`** paired a word's halves in the order of the document's blocks, so a first half in a page's
  running foot (where Wikisource's editors sometimes put the last line, with `{{hws}}`) came after the paragraph
  that continues onto the next page and was never paired: the body lost the word's first half (`subject` written
  `ject`). Halves now pair in the order of the pages they stand on.

## 0.10.0 (2026-11-15)

linecaster no longer changes a text unless it is asked to. Records and documents hold the text exactly as read; a
**transcription strategy** (`literal`, or the catalog's normalizations in order) writes a text when it is written.
Nothing is normalized, joined or dehyphenated by default. The catalog is versioned by the release (no editions, no
lock), and the data formats keep versions of their own.

### Upgrade notes

- **Texts are named, not fixed variants.** `verbatim_txt`, `readable_txt` and `readable_md` are gone, and so are
  `bind`'s `--variants`, `--no-texts`, `--no-documents`, `--formats` and `--files`, and `--normalization` of `bind`
  and `transcribe_modular` (whose `--files` and `--formats` still write the page files). *Who:* every run that
  writes item texts. *What to do:* name each text, `--text STRATEGY:FORMAT`, repeatable: `--text literal:txt` for
  the text as read (the item's document, blocks separated by a blank line, the running heads with `--furniture`; no
  NFC, drop capitals not joined), `--text latin-historic+unicode-marks+flow:md` for 0.9's `readable_md` (also
  `squiddle`'s second text). `bind` writes the literal document as JSON unless `--text` names others, one file per
  item and text (`OUT/documents/<strategy>/<item>.<ext>`); `--jsonl` adds the JSON Lines
  (`OUT/texts/<strategy>.<format>/`), whose rows carry `spec`, `strategy`, `strategy_sha256` and `normalizations`
  instead of `variant`, `fidelity`, `flow` and `scope`. `ItemTextWriter` and `ItemDocumentWriter` take
  `texts=("literal:txt", ...)` and read the item's document, so an item-level `Composer` comes before them;
  `PageFileWriter` takes `strategy` (`--strategy`, default `literal`).
- **No dehyphenation by default.** A division mark is resolved only by the source's own marking (`divided-words`:
  Wikisource's `{{hws}}`/`{{hwe}}`, ALTO's `SUBS_CONTENT`) or by a rule a strategy names (`unicode-marks`,
  squiddleocr's rule; `squiddle` names it). Under `flow`, a mark nothing resolved is joined without a space and
  kept (`de-pends`). *Who:* anyone who relied on 0.9's readable texts or reflowed documents being dehyphenated.
  *What to do:* name `unicode-marks` in the strategy where that rule suits your material. (Measured on Wikisource's
  10,067 page-break words: the rule joins 99.7 % of ordinary words rightly but 94.5 % of compounds divided at their
  own hyphen wrongly.)
- **No NFC by default.** A reading stays as the model or source gave it (kraken writes decomposed text). *What to
  do:* name `nfc` (or a strategy that includes it, `latin-historic`) where you need composed text. Scoring is
  unaffected: lanes normalize both sides, and errors count grapheme clusters by default.
- **Page records are `linecaster.page/5`**; older records are upgraded when read. The derived text is dropped:
  `nfc` and `normalized` edits, `Paragraph.text`, `ParagraphRow.charspan`, the decisions on division marks
  (`mark_removed`, `hyphen_kept`) and `Decision.separator`. A drop capital is a `part_of` link to its line (the
  document writes its letter there), no longer a `joined` edit with the region `removed`. *Who:* code that read
  those fields. *What to do:* write the text with a strategy (`linecaster.document.strategy.apply`, or
  `Catalog.strategy(ref).text(s)` for a string).
- **Documents are `linecaster.document/2`**: block text literal (rows as laid out, `Block.wraps` the layout's
  breaks), the source's edits as spans (`Span.edit`, `edit_text`), and `strategy` and `producer` fields. A
  document/1 file is read as it is, its strategy not stated. Markdown writes a wrap as a plain newline and other row
  breaks as hard breaks.
- **Removed:** the NFC step (`UnicodeNormalizer`, `linecaster.text.unicode`), the normalization step
  (`CharacterNormalizer`, the engines `normalization.latin-historic.v1` and `normalization.by-script.v1`, the preset
  `latin-historic`: now a strategy), the block family `text`, `linecaster.text.variants`, `linecaster.data.page.Text`,
  the rendering policy's `edits`, `AS_WRITTEN` (`Transcription.text_of` is the reading), and
  `linecaster_mediawiki.join_divided_words` (`link_pages` links only; `divided-words` pairs the halves).
- **The catalog has no editions and no lock.** Entries are referred to by id; `id@N` from before resolves to the
  release's entry with an `EditionWarning`. `catalog.lock`, `linecaster catalog release` and catalog migrations
  are gone; `linecaster catalog index` writes `catalog.index` (every entry's hash), which `verify` checks. Catalog
  file formats are unversioned (`linecaster.preset`, `schemas/preset.json`). *Who:* derivatives with catalog
  entries of their own. *What to do:* drop `edition` from your YAML and `@N` from references; run `catalog index`.
- **Scoring:** lanes are the catalog's comparison strategies: `alnum` (0.9's `alnum@2`, the default), `alnum-nonmark`
  (`alnum@1`), `diplomatic`, `reading` (without `reading@1`'s hyphen join), `ascii-alnum`; old names resolve with a
  warning. A character error counts a grapheme cluster by default (`unit: codepoint` for 0.9's counts, identical
  numbers). Benchmarks are `linecaster.benchmark/2` (output strategy, lanes, unit), evidence `linecaster.evidence/3`
  (lanes and output by hash); older files are upgraded when read, and evidence/2 is comparable to none written since.
- **Engine packages** need `linecaster>=0.10,<0.11`: linecaster-kraken, -paddlex, -tesseract, -surya, -indra and
  -services 0.2.2 (no code change), linecaster-mediawiki 0.2.0 (`join_divided_words` removed).

### Added

- **Normalizations and strategies**, two kinds of catalog entry: 23 normalizations (`nfc`, `nfkc`, `long-s`,
  `ligatures`, `r-rotunda`, `superscript-e`, `quotes`, `dashes`, `invisible`, `whitespace`, `casefold`,
  `lowercase`, `markup`, `html-tags`, `letters-digits`, `letters-marks-digits`, `ascii-letters-digits`,
  `editors-corrections`, `editors-expansions`, `editors-regularizations`, `divided-words`, `unicode-marks`, `flow`)
  and the strategies `latin-historic` (output) and `diplomatic`, `reading`, `alnum`, `alnum-nonmark`, `ascii-alnum`
  (comparison); `a+b+c` names an unnamed one. `linecaster.text.normalize`, `linecaster.document.strategy`,
  `linecaster.text.offsets`, `linecaster.text.page`.
- **Conventions declare what their source's text already is** (`transcription`): importers copy it into
  `Source.normalized`; `mediawiki` declares `nfc`, `enwikisource` `nfc`, `long-s`, `ligatures`, `r-rotunda`,
  `divided-words` (from Wikisource's style guides). Scoring checks each lane against it: a score record names what
  the lane does not apply (`conventions`), and the run warns (`ConventionsWarning`).
- **ALTO** divided words: `SUBS_TYPE`/`SUBS_CONTENT` read as each half's `joined` edit and written back.
- Run records list every catalog entry the run used, with its settings and hash (`catalog`), the strategies its
  texts were written by among them. Every data file names the linecaster that wrote it (`Annotator.linecaster`, a
  document's `producer`, Parquet metadata). JSON schemas for page records and documents.

### Changed

- The `Recomposer` finds paragraphs and changes no text; the `DocumentBuilder` writes literal blocks (a line without
  a row of its own in the order, or without geometry, is a row of its own; a continuation after a division mark is
  a wrap even in verse).
- Markdown escapes a row that would start a Markdown block (`#`, `-`, `1.`, a setext underline).
- Word recall and role words follow the lane scored; rate keys keep the lane's full id; the scorer is named by the
  linecaster that scored.

### Changed outputs

Entries whose hash in `catalog.index` changed: `squiddle` (no normalization slot; its texts `literal:txt` and
`latin-historic+unicode-marks+flow:md`), `page-layers` (no `edits`), `mediawiki` and `enwikisource`
(`transcription`); `latin-historic` moved from presets to strategies. Entries whose files are the same but whose
engines write differently: `unicode-recomposition` (paragraphs without text or mark decisions), `ratios` (a drop
capital is a `part_of` link), `linked-composition` (literal documents), and every lane (0.9's names, now strategies).

## 0.9.3 (2026-11-15)

### Fixed

- **linecaster-mediawiki 0.1.2**: `join_divided_words` compares a half with the whole word in Unicode's
  compatibility form (a half printed with a ligature, `{{hws|ﬂush|flushed}}`, was left
  unpaired) and pairs halves on one page too (a transcription that keeps the print's lines).

## 0.9.2 (2026-11-15)

### Fixed

- The document builder kept no formatting, languages or inline formulas of a line edited as a whole (a `joined`
  edit whose text differs in length from the reading): with 0.9.1's divided words, every paragraph of an item that
  holds a word joined across a page break lost its italics and formulas. The spans now move with the text they cover;
  a span on removed text goes, one on a half written as the whole word covers the word.

## 0.9.1 (2026-11-15)

### Added

- **`enwikisource@4`**: words divided across a page break (`{{hws}}`/`{{hwe}}`, `{{hyphenated word start}}`/`end`):
  each half is read as printed, with a `joined` edit giving the whole word from the span's `title`. The conventions'
  `edit` decision takes the kind `joined`.
- **linecaster-mediawiki 0.1.1**: `join_divided_words` (called by `link_pages`) pairs an item's halves and gives each
  line a `joined` edit of the whole line, the first half left out and the second written as the whole word, as the
  wiki's main namespace writes it, a compound divided at its own hyphen keeping it (`inter-crossing`); the document
  builder writes these edits, so an item's document has the word whole where a plate, caption or table stands
  between the halves, and no division mark rule decides it. The reader marks a template call inside a line too when
  a rule of the conventions names its template (`[data-mw-template=...]`), outside links and tags, and an inline
  element a call writes first carries the call's attributes.

## 0.9.0 (2026-11-15)

Ground truth from any source: importers (a new step), conventions of public sources in the catalog, an HTML importer,
and anchors into the source text. And linecaster's own document in place of Docling's: pages and items are composed
into `linecaster.document` and written as HTML, Markdown, text and JSON by linecaster; docling-core is an optional
extra. The decisions are in NOTES.md (2026-11-14).

### Upgrade notes

- **Engine packages accept `linecaster>=0.8,<0.10`** (`linecaster-kraken`, `-paddlex`, `-tesseract`, `-indra`,
  `-surya`, `-services` 0.2.1; their engines are unchanged). `linecaster-mediawiki` 0.1.0, the first release,
  requires `linecaster>=0.9,<0.10` (the import step).
- **Docling is no longer linecaster's document.** A page's or an item's document is `linecaster.document.Document`
  (`linecaster.document/1`: pages and blocks, each with its kind, role, layer, text, formatting spans, section and
  origins), built by `linecaster.document.DocumentBuilder` / `build_document` and written by `to_html`,
  `to_markdown`, `to_text`, `to_json` / `export` (formats `md`, `txt`, `html`, `json`; `from_json` reads the JSON
  back). What to change: `linecaster.formats.docling.build_docling`, `compose`, `DocumentBuilder`, `to_markdown`,
  `to_text`, `to_html`, `to_json`, `export`, `load_docling`, `EXPORT_FORMATS` → their names in `linecaster.document`
  (`build_docling` → `build_document`; `compose` returns the document alone); `to_markdown(..., region_of=...)` →
  `to_markdown(..., dividers=True)` (each block's origins name its regions); `docling_dict(doc)` →
  `doc.model_dump(by_alias=True)`. Removed with no replacement: the DocLang export (`doclang`, `to_doclang`) and
  `table_data`. The `Composer` puts the document into `doc.metadata["document"]` (was `["docling"]`) and its
  transcription into `["document_transcription"]` (was `["docling_transcription"]`); `["region_of"]` is gone. The
  files differ: the HTML is linecaster's (HTML5, DPUB-ARIA roles for notes and furniture, formatting kept), the
  Markdown linecaster's by the policy's `MarkdownRules`, the JSON a `linecaster.document/1` document.
- **docling-core is the extra `docling`** (`linecaster[docling]`), used only by the Docling importer
  (`import.docling.v1`, `linecaster.formats.docling.from_docling`) and the SmolDocling adapter; without it they raise
  an `ImportError` that names the extra. `wcwidth` is no longer a dependency.
- **Catalog: a one-time exception to "released editions never change".** `docling-composition@1`, `squiddle@1` and
  the recipe `item-texts@1` (with `recipes/item-texts.py`) are removed from the catalog and its lock, not kept as
  legacy: their engine is gone. Run records that name them no longer resolve with this version (linecaster 0.8.x
  does). Use `linked-composition@1` (engine `composition.linked.v1`, `LinkedCompositionEngine`, was
  `composition.docling.v1`, `DoclingCompositionEngine`) and `squiddle@2`; the item stage names its presets
  (`pipelines/bind.py --recomposition unicode-recomposition --normalization latin-historic --composition
  linked-composition`). `squiddle@2` differs from `squiddle@1` only in the composition: the transcriptions are the
  same, the document files are linecaster's.
- **Region labels are linecaster's** (the strings are the same, so no layout preset changes): `docling_label` →
  `region_label`, `DOCLING_ROLES` → `LABEL_ROLES` (`linecaster.data.policy`), `_xml.DOCLING_TO_PAGE_TEXT`,
  `DOCLING_TO_PAGE_ELEMENT`, `PAGE_ELEMENT_TO_DOCLING`, `RAW_TO_DOCLING`, `docling_from_raw` → `LABEL_TO_PAGE_TEXT`,
  `LABEL_TO_PAGE_ELEMENT`, `PAGE_ELEMENT_TO_LABEL`, `RAW_TO_LABEL`, `label_from_raw`; `TEXT_LABELS` moved from
  `linecaster.formats.docling` to `linecaster.data.policy`.

- **Page records are `linecaster.page/4`.** page/4 only adds fields (`Zone.anchor`, `Source.revision`,
  `Classification.reason`, `Annotator.conventions` and `conventions_sha256`, `Formula.source`); `PageRecordReader` and
  `linecaster score` read page/3 rows as they are. A server and its clients must run the same version.
- **`TranscriptionConverter` is `TranscriptionImporter`**, and takes an importer: a preset of the new step `import`
  (`auto-import@1`, `alto-import@1`, `page-xml-import@1`, `hocr-import@1`, `text-import@1`, `docling-import@1`,
  `html-import@1`) or an engine spec. `format=...` becomes the preset; `ground_truth=True` becomes the option
  `ground_truth`, which is now the default (`options={"ground_truth": False}` for a library's own OCR); the default
  transcription is `ground_truth`. The builder and `pipelines/harvest.py` insert
  `TranscriptionImporter("auto-import@1", transcription="ocr_original", options={"ground_truth": False})`. The stat
  `pages_without_file` is `pages_without_document`.
- `sniff` and `from_text` moved from `linecaster.blocks.conversion.transcriptions` to `linecaster.formats.text`.
- The upgrade of stored rows is one chain in `linecaster.data.upgrade` (`upgrade(row)`); `page_2_to_3` takes only
  page/2 rows.

### Added

- **`linecaster.document`**: a page's or an item's document, its model (`Document`, `Block`, `Origin`, `Span`,
  `Grid`, `Page`), its builder (`DocumentBuilder`, `build_document`, `block_kind`) and its serializers (HTML,
  Markdown, text, JSON). A block keeps what the Docling document lost: formatting, languages and inline formulas
  as spans (`Span.formula`), a picture's image (`file`), the region of every origin; a block's lines are hard line
  breaks in Markdown. A table cell keeps its formulas too (`Cell.formulas` in the data model: their spans in the
  cell's text, where the source marks them), so that a printed `$` in a cell is no formula. A text region that continues another (its `continues` link,
  a transcription without recomposition, as an imported ground truth) is one block with it; regions and lines
  without geometry make blocks without boxes; origins are clamped to the page.
- **`linked-composition@1`** (engine `composition.linked.v1`) composes it, and **`squiddle@2`** uses it.
- **Rendering policies' table and Markdown rules** (`TableRules`: one cell as text, one column as lines, a one-row
  table after a table of its width that table's next row, holes filled; `MarkdownRules`: tables as HTML or pipe
  tables, escaping, the image placeholder, scripts as HTML, a dollar that is no formula as `\$` (`escape_dollar`), a
  displayed formula between `$$` or `$` (`formula_display`), a line break as a backslash or two spaces
  (`line_break`)), applied by the builder and the Markdown writer.
- **The pipeline `import_transcriptions.v1`** (`pipelines/import_transcriptions.py`, shape
  `linecaster.pipelines.import_transcriptions`): a source's documents into page records by an importer;
  `ImageParquetReader(read_images=False)` reads a table without images.
- **The `import` step and its engines, the importers** (`linecaster.engines.importers`): a source document
  (`linecaster.data.SourceDocument`: content, format, URI, record, revision, dataset, the page image's size, context)
  in, a transcription out, a ground truth by default. Built in: `import.alto.v1`, `import.page.v1`, `import.hocr.v1`,
  `import.text.v1`, `import.docling.v1`, `import.html.v1`, `import.auto.v1`, with a preset each. The engine check
  (`check_engine`, `source=`) covers importers.
- **Conventions** (`linecaster.markup`, the catalog kind `conventions`, `linecaster.conventions/1`): what a public
  source's markup means, declaratively: rules of a match (`tree`: a CSS selector with text, style and ancestor
  conditions; `json`: a JSONPath, RFC 9535, extra `jsonpath-rfc9535`; `text`: a regular expression) and a decision
  in the data model's vocabulary (`remove` with a reason, `invisible`, `unwrap`, `block`, `cell`, `picture`,
  `caption`, `note`, `edit`, `language`, `format`, `break`, `describe`; engine packages may add more through the
  entry points `linecaster.decisions`). An entry extends at most one other at a pinned edition (replace by rule id,
  `disable`, `before`/`after`); `Catalog.conventions(ref)` resolves the chain with its hash. Released like policies;
  `verify` checks them (resolvable, decisions applied by their importer, prose and its headings, and across a
  parent's children: promotion, redundant overrides, lagging editions). The catalog's first entries: `mediawiki` and
  `enwikisource` (format `html`). Docs pages for conventions entries and for rendering policies.
- **`linecaster.formats.html.HtmlConverter`**: HTML into a transcription by HTML's semantics (blocks, headings,
  lists, tables with spans, figures, MathML formulas with their LaTeX, formatting, `lang`), ARIA and DPUB-ARIA roles
  (`heading`, `doc-pageheader`, `doc-pagefooter`, `doc-footnote`, `doc-noteref`), the page's CSS cascaded
  (`display: none`, `visibility: hidden`, `text-transform`, from style sheets and inline styles), and a source's
  conventions; its coverage (what no rule matched) and whether the page's last paragraph runs on. Each line of the
  source is a line of its own (verse keeps its lines); a row of cells without a role is the running head at the top
  of the body and body text below its text or a picture (a plate's caption).
- **Anchors**: `Zone.anchor` (characters `[start, end)` of the source text at `Source.revision`) and
  `linecaster.markup.anchors.SourceMap`, which anchors an importer's lines by aligning them with what its processor
  saw (verbatim pieces and opaque calls).
- **Status reasons** (`linecaster.data.REASONS`): why something present in a source is no text of the page, on a
  `status` classification (`hidden`, `invisible`, `generated`, `editorial`, `error`, `metadata`, `apparatus`,
  `elsewhere`, `layout`).
- `linecaster.text.formulas`: LaTeX without its presentation commands (a formula's content), for importers.
- Measurements `rules_matched`, `unmapped`, `anchored`, `ends_paragraph`, `starts_paragraph`, `table_continues`,
  `table_runs_on`, `unexpanded`, `wikidata`, `texvc_rejected`.
- **`linecaster-mediawiki`** (`engines/mediawiki`, 0.1.0): `import.mediawiki.v1` reads a ProofreadPage `Page:` page's
  wikitext through wikitextprocessor (pinned to a commit) in the wiki's own context (its templates, Lua modules and
  style sheets, taken in from a dump by `linecaster-mediawiki intake`), builds HTML by MediaWiki's rules (Cite's
  notes, Math, Poem, Gallery, TemplateStyles, the page's header and footer as DPUB-ARIA furniture) and reads it with
  the HTML converter under the wiki's conventions; every line and region anchored in the revision. It reads no
  network: the interwiki map is the siteinfo's, and Wikidata is never asked (a well-formed id exists, nothing about
  it is known), so a Wikidata link prints only the text its call brings; the ids asked about are recorded
  (measurement `wikidata`). Formulas are LaTeX as MediaWiki's TeX checker writes it (texvcjs, pinned, installed
  by `intake` into the site folder and run in Node: MediaWiki's own commands as standard LaTeX, every argument in
  braces), the TeX as written their `source`; what texvc rejects stays as written (measurement `texvc_rejected`).
  `link_pages` links an item's pages where a paragraph runs on or a footnote continues (Cite's
  `<ref follow=...>`): as ProofreadPage joins a main-namespace page's pages, only from text into text (the importer's
  `ends_paragraph` and `starts_paragraph`, from the page's first and last body blocks, seeing through a block the page
  leaves open, a block across its parts, and its frame). A table one page leaves to the next (the footer closes it, the next
  page's header reopens it: `table_runs_on`, `table_continues`) is linked too, and where the header ends inside a cell,
  that cell; the document builder makes one table of them, the continued row joining the last by column. The reader records each top-level template call on the
  first element it writes (`data-mw-template`, `data-mw-param-<name>`, as Parsoid's `data-mw`), for conventions to
  match what a page's HTML does not say; tags the parser left as text print nothing. Two faults of wikitextprocessor
  are mended in the site's context: a Lua module's `mw.html` result prints its HTML (it printed "table"), and an
  attribute's character references are decoded, as MediaWiki's sanitizer does (`{{SIC}}`'s tooltip
  `[sic]&#32;'the'`).
- **The decisions `continues` and `runs_on`**: a page's first block continues the previous page's last, its last runs
  on into the next, though a block would end there; the page reads as it is, an item joins them. `enwikisource@3`
  uses them for `{{ppoem}}`'s stanzas across a page break (`start=follow`, `end=follow`).

### Changed

- The catalog's kinds of entry are one table (`linecaster.catalog.registry.KINDS`): loading, ids, the lock tables and
  the prose rule are the same code for every kind; `Directory.entries`/`bodies`/`paths` by kind, `Catalog.index`.
- The steps are defined once (`STEPS`); a preset's `step` is derived from them.
- linecaster's scope (CLAUDE.md) includes reading, preparing and scoring ground truth; declarative conventions of
  public sources are the one kind of entry that names a source.
- The docs site uses the window's full width (`docs/stylesheets/layout.css`); the theme capped its page grid at
  61rem, which squeezed the wide tables of the reference.

## 0.8.2 (2026-11-14)

### Changed

- The docs site is built by Zensical (`zensical==0.1.1`, reading `mkdocs.yml`) instead of Material for MkDocs, which
  reaches its end of life in May 2027; versions are published with Zensical's fork of mike, as before one folder per
  release on `gh-pages`. The `docs` dependency group changes accordingly; preview with `uv run --group docs zensical
  serve`.

### Fixed

- A `|` inside code in a generated table (a type such as `dict[str, Any] | None` on a block's page) no longer shows
  its escaping backslash.

## 0.8.1 (2026-11-14)

### Upgrade notes

- **The default lane is `alnum@2`** (`DEFAULT_LANE`): a benchmark that names no `lanes`, and `score_page` called
  without them, now score `alnum@2` instead of `diplomatic@1`. Evidence of such a benchmark from 0.8.0 is not scored
  like the new one (the lanes differ); name `lanes: [diplomatic@1]` to keep the old scoring.

### Changed

- **Item texts flow regions without paragraphs.** The readable variants (`body_blocks`) took a page's text only
  from the recomposition's paragraphs, so a transcription without one (a ground truth, an imported ALTO, PAGE or
  Docling file, whose regions are its paragraphs) contributed only its tables and formulas to the item's text. A
  region with lines and no paragraph is now a paragraph of its own: its lines flowed, its `runs_into` and
  `continues` links (the latest of each, by any annotator) joining it across page breaks with a space. Regions with
  paragraphs are read as before.

### Added

- **Lane `alnum@2`**, letters and digits of any script: `reading@1`'s markup removed, NFKC, invisible characters
  removed, casefolded and NFKC again, letters, combining marks and digits (Unicode L, M, N) kept. Unlike `alnum@1`
  a combining mark stays in its word (Devanagari vowel signs, decomposed accents), a long s or a ligature matches
  its plain letters, and HTML tags and LaTeX macros are not counted as words. `alnum@1` and `ascii-alnum@1` are
  unchanged.

## 0.8.0 (2026-11-13)

### Upgrade notes

- **Page records are `linecaster.page/3`, the annotation model** ([data model](docs/reference/data-model.md)).
  `PageRecordReader` reads `linecaster.page/2` records and upgrades them (`linecaster.data.upgrade.page_2_to_3`; every
  page/2 field has its place, the rest is kept as extension fields `page2__<key>`); what page/2 had already lost
  cannot come back (text before the `unicode` step, labels before typography). Code that reads or builds
  transcriptions changes:
  - `StepInfo` is `Annotator` (with `kind`: `model`, `rule`, `file`, `human`, and `run`); `Transcription.steps` is
    `annotators`. An engine call appends one annotator first and its annotations name it by index
    (`t.add_annotator`; rule engines `RuleEngine.annotate`, `step_info()` is `annotator()`).
  - `Region.label` is the annotator's own label (page/2's `raw_label`); the Docling label is `t.label(region_id)`,
    resolved from the region's `role` classification (content roles: [data model](docs/reference/data-model.md#content-roles);
    `linecaster.data.policy.classify_label` reads a Docling label as a role). `score` is `confidence`, `bbox` is `box`.
  - `Line.region_id` is `Line.region` (set once; read with `t.region_of(line)`); `Line.text`, `confidence`, `words`,
    `alternatives` are on `Line.reading` (`t.read(...)`); the as-written text is `t.text_of(line)` (NFC and a drop
    capital joined, as edits); `Line.normalized` and `Paragraph.normalized` are `normalized` edits
    (`t.edit(target, ("normalized",))`); the reading order and rows are `ReadingOrder` annotations
    (`t.ordered_regions()`, `t.ordered_lines()`, `t.rows()`).
  - A region's table, formula and generated description are `Table` (docling-core's cell model, lean), `Formula` and
    `Description` annotations; other `extra` keys are namespaced extension fields (`lighton__continuation`,
    `olmocr__front_matter`, `smoldocling__markdown`, `falcon__*`, `oxr__*`, `indra__*`, `surya__*`, `source.ocr__file`).
  - A VLM's completions are raw outputs (`t.outputs`: one per request, `pass`, `kept`, its settings, finish reason
    and tokens), no longer `extra["raw"]`, `["passes"]`, `["kept"]`.
  - Paragraphs are `Paragraph` ranges (`t.paragraphs`: the latest recomposition's), their rows' `start`/`end` a
    `charspan`; `continues`/`continues_from` are links (`runs_into`, `continues`; `t.link(id, kind)`).
  - Typography no longer changes or drops regions: it adds classifications (roles, heading levels, `status`
    `removed`), a `joined` edit for a drop capital, `part_of` links for a split headline, a reading order.
  - The line assigner sets a line's region only where it has none, classifies duplicates (`status` `duplicate`)
    instead of dropping them, and keeps the lines' ids.
  - `Transcription.docling` is gone: the `Composer` puts its document on the datatrove document
    (`doc.metadata["docling"]`, transient) and adds no annotator; writers render one when none was composed. Page
    files (ALTO, PAGE-XML, hOCR) therefore no longer list composition as a processing step; their content is
    unchanged.
  - Engines skip lines that already have a reading and add regions and lines next to existing ones instead of
    replacing them.
- **Engine packages require `linecaster>=0.8,<0.9`** (`linecaster-kraken`, `-paddlex`, `-tesseract`, `-indra`, `-surya`,
  `-services` 0.2.0), since their engines build the new model.
- **`linecaster serve` speaks protocol `linecaster.page/3`**: `/health` reports it, and a client refuses a server that
  reports another or none (an older server): restart servers with this release.
- The run record has a `run_id` (stamped on every annotator the run adds, by the page record writers) and
  `hardware`; `run-record-1.json` gained both.
- LightOnOCR-3's grounding mode records content roles: `aside_text` is `marginalia` (rendered as body text by the
  default policy, so the texts are unchanged), `page_number` is `page_number`, `title` is `heading` with its level.
- The recipes `squiddle@1` and `item-texts@1` have their expanded pipelines recorded anew (a catalog migration:
  their rendering blocks take a `policy` parameter, default `page-layers@1`, which renders as before).

### Added

- **The annotation data model** (`linecaster.data`): annotation sets and transcriptions with annotators and raw
  outputs; zones (regions, lines), readings with words and glyphs, tables, formulas, classifications, descriptions,
  edits, links, reading orders, ranges (document ranges, paragraphs); references (`linecaster.data.refs`); namespaced
  extension fields; `Page.annotations` for sets without text; content roles from PAGE-XML's region types. Nothing is
  overwritten: `linecaster.testing.check_engine` and `check_block` refuse an engine or block that changes an
  annotation that was there.
- **Rendering policies**: a catalog kind `policy` (`policies/<id>.yaml`, `linecaster.policy/1`), released like
  presets; `page-layers@1`, the default, renders as 0.7.4 did. The `Composer`, `PageFileWriter` and `ItemTextWriter`
  take `policy`, and `pipelines/transcribe_modular.py` and `bind.py` take `--policy`.
- **Evaluation** ([evaluation](docs/reference/evaluation.md)): `linecaster.scoring` (import-light; the extra
  `linecaster[rapidfuzz]`): texts rendered under a policy (`full`, `body`), versioned lanes (`diplomatic@1`,
  `reading@1`, `alnum@1`, `ascii-alnum@1`), codepoint edit counts with U+FFFD as an illegible character, word
  recall and over-extraction, words per content role, a role confusion of regions matched by IoU, corpus rates with
  a percentile bootstrap over items; score records (`linecaster.score/1`, Parquet); the benchmark format
  (`linecaster.benchmark/1`); evidence records `linecaster.evidence/2` (the run, the benchmark, the scoring, metrics
  with intervals, structured hardware; `evidence/1` still read); `linecaster score` and `linecaster evidence
  check|compare` (only records scored the same way side by side). Checked against two existing evaluations: the same
  counts on every page (NOTES.md).
- **Ground truth import**: `from_alto`, `from_page` and `from_hocr` take `ground_truth=True` (`source.kind`
  `ground_truth`, people as annotator); `TranscriptionConverter(ground_truth=True)`; `formats.docling.from_docling`
  reads a DoclingDocument; `Source` has `sha256`, `dataset` and `record`.
- `formats.iiif.to_annotation_page`: a transcription as an IIIF Presentation 3 annotation page (validated against the
  IIIF JSON Schema in the tests); `formats.docling.table_data` and `from_table_data` (lossless).
- `to_alto`, `to_page` and `to_hocr` take a `policy`: regions it puts nowhere are left out.

### Changed

- Page records are smaller: 39 % as JSON and 17 % as Parquet for a page of the `squiddle` recipe (the Docling document
  is no longer stored, defaults are left out; NOTES.md).

## 0.7.4 (2026-11-13)

### Upgrade notes

- Grounding records written by 0.7.3 (`lightonocr-3-*-grounding@1`) have no text on most pages: re-parse them from
  their raw completion with `linecaster.adapters.lighton_grounding.reground(transcription, width, height)` (the page
  image's size), which keeps their steps and repair passes, or run the pages again.

### Fixed

- The grounding parser takes a block's content on the same line as its placeholder (`![title](349,206,594,227) #
  CHAPTER I.`), as LightOnOCR-3 writes nearly every block (97.5 % of 951,891 blocks in an evaluation of 141,461
  pages), not only on the line after it as the model card shows. 0.7.3 took such lines for malformed placeholders and
  wrote no text for 128,509 of those pages (the raw completions were complete). A malformed placeholder's line keeps
  what follows its closing parenthesis, as a line without a region.

## 0.7.3 (2026-11-13)

### Added

- LightOnOCR-3's grounding mode: presets `lightonocr-3-0.8b-grounding@1` and `lightonocr-3-4b-grounding@1` (otherwise
  `lightonocr-3-0.8b@3` and `lightonocr-3-4b@1`: revision, image, sampling at the card's 4096 tokens, repairs, serve
  flags), adapter `lighton-ocr-3-grounding` (`linecaster.adapters.lighton_grounding`). The request is the card's
  grounding call (the image, then the text `grounding`); each block of the completion (`![label](x1,y1,x2,y2)`, boxes in
  0-1000) becomes a region in the order emitted, its box scaled to the page image's full size by `PageRecognizer`
  (`ChatAdapter.place`). Labels map to Docling's: `header`/`footer` -> `page_header`/`page_footer`, `page_number` ->
  either by position (the top 15 %: `page_header`, as PP-DocLayout's page numbers), `aside_text` -> `text` (body),
  `title` -> `section_header` at its `#` level; the model's label stays `raw_label`. A `+` block is linked to the one
  it continues (`extra["continues"]`). So `verbatim_txt` keeps the furniture and `readable_txt`/`readable_md` leave it
  out, as for the `squiddle` recipe's layout. Image descriptions and chart data, which the model writes, are kept on
  the region (`extra["generated"]`, `printed: false`) and in no text. Lines get the block's box split into rows
  (`extra["box"] = "estimated"`). Faults are kept and counted, never guessed: unknown labels, malformed placeholders,
  text before the first placeholder, a completion without placeholders, a block cut off at `max_tokens` (stats
  `grounding_*`; the repair passes apply). Not measured on a GPU yet. A model's Hugging Face id still names its
  transcription preset.

## 0.7.2 (2026-11-13)

### Fixed

- A pipeline whose tasks start a VLM's server (`ChatModelServer`: `pipelines/transcribe_vlm.py` with a page preset,
  which lists no engines) counts as one that runs models when `--tasks` and `--workers` are left open: on Ray one task
  per GPU of the cluster, all at once, instead of the reader's task count with at most one task per CPU of the
  launching machine at once (with `ray job submit`, the head's: 4 GPUs busy on a cluster of more), each task starting
  vLLM again; locally one task, since two servers would take the same port (`run.starts_vlm_server`). Pipelines with
  engines keep 4 tasks per GPU on Ray.

## 0.7.1 (2026-11-13)

### Changed

- `linecaster serve` decodes a page once for all its steps: the decoded pages are kept by the file's content (Python's
  hash of the bytes and an equality check), not by the bytes object, which every request brings anew, and a server
  keeps up to 4 GB of them (`linecaster serve --decoded-gb`), since the requests of many pages come in between a
  page's layout, lines and recognition requests. A served pipeline (the `squiddle` recipe: three served steps a page)
  decoded each page once per step before. In a pipeline's process the same rule applies, so pages with identical
  files are decoded once. `linecaster.images.pixels.keep` sets the limits (pages, bytes), `clear` forgets the kept
  pages. Not measured yet.
- A page record read from an earlier run (`--after`, `--pages`) adds the new run's time to its
  `page.measurements.seconds` and keeps the first run's `datetime`, instead of replacing both: the page's time over
  all the runs that worked on it.

### Added

- `RegionRecognizer` records `request_seconds` on its step: from the page's first region request being built to its
  last answer.

## 0.7.0 (2026-11-13)

### Upgrade notes

- The engine packages (`linecaster-kraken`, `-paddlex`, `-tesseract`, `-surya`, `-indra`, `-services`, 0.1.6)
  accept linecaster `<0.8`.
- **vLLM's repetition detection is on by default** for every chat preset served by vLLM 0.17.0 or later (all of them
  but `unlimited-ocr-2`, on SGLang): a completion that loops now ends early with `finish_reason` `repetition` instead
  of running to `max_tokens` (and through the repair passes). The presets' editions stay the same (the maintainer's
  decision: a default of linecaster's, not of each preset), so a run of the same edition can write a different text
  for a page that loops, and rarely for one with a long run of one repeated token; the setting in effect is in each
  step's settings and in `pipeline_sha256`, so runs before and after differ there.
  `pipelines/transcribe_vlm.py --no-repetition-detection` (`--set recognition.repetition_detection=false`,
  `Chat(..., overrides={"repetition_detection": False})`) gives the earlier requests.

### Added

- vLLM's repetition detection as a chat option, `repetition_detection` (`linecaster.adapters.RepetitionDetection`;
  `--set recognition.repetition_detection=false` turns it off, one field with
  `--set recognition.repetition_detection.min_count=12`): sent with every request of a page, repairs included, as
  vLLM's own field. A completion that loops then ends early with `finish_reason` `repetition` (a new value of
  `FINISH_REASONS`), stored as returned, counted (stat `finish_repetition`) and never repaired. Defaults: patterns of
  8 to 100 tokens repeated 16 times. Evidence (NOTES.md, 2026-11-12): simulated over 5,010 LightOnOCR-3-0.8B
  completions, they stopped all 15 loops (median 211 tokens) and no completion that finished; on a server they ended
  a looping page after 188 tokens in 1.5 s instead of about 85 s, ended no page of 998 that finishes, changed no more
  text than run-to-run sampling does and cost no measurable throughput; 4 to 100 tokens 10 times had stopped a list
  of illustrations inside a dot leader. On by default where the preset's server is vLLM 0.17.0 or later
  (`ChatAdapter.takes_repetition_detection`); asking for it on another server is refused (older vLLM and other
  servers ignore an unknown field silently). The setting in effect is in the step's settings and, while on, in the
  adapter's record and `pipeline_sha256`.

### Fixed

- The `ChatAdapter` docstring said a repair pass makes no third request; with a list of caps
  (`lightonocr-3-0.8b@3`: `[8192, 12288]`) it does.

## 0.6.1 (2026-11-12)

### Added

- Every page record carries the page's time in the run: `page.measurements.seconds`, the wall time from the reader
  handing the page over to its first writer (the blocks between, waiting in served windows and queues included), and
  `page.measurements.datetime`, when it started (`Page.measurements`, a new optional field;
  `linecaster.runtime.observers.PageTiming`, which the builder installs on every page stage that writes pages). The
  steps' own times stay on their step records.
- Served steps record their times beyond the model call: `request_seconds` (from the request being built to its last
  answer: the client's window, the HTTP round trip, the server's queue, decoding and model call) and, from
  `linecaster serve`, `queue_seconds` and `decode_seconds`.

### Changed

- The line assigner records its step (`assignment`, with its settings, `seconds` and `datetime`; OCR-D
  `layout/segmentation/line` in METS agents), and the `unicode` step its `seconds` and `datetime`: every step that
  works on a page now has its time on the page record.

## 0.6.0 (2026-11-12)

### Upgrade notes

- The engine packages (`linecaster-kraken`, `-paddlex`, `-tesseract`, `-surya`, `-indra`, `-services`, 0.1.5)
  accept linecaster `<0.7`.
- Model blocks decode page images on an NVIDIA GPU where the machine has one and `linecaster[nvimgcodec]` is
  installed (`--image-decode auto`, the default): JPEG, JPEG 2000 and TIFF in 8-bit gray or RGB, for in-process
  engines, for chat adapters' requests and region crops, and in `linecaster serve`. A GPU rounds a lossy image's
  pixels differently from Pillow (on test images up to 1 step of 255 for lossy JPEG 2000 and 3 for JPEG; lossless
  JPEG 2000 is exact), so a page's text can differ slightly from a run that decoded with Pillow; each step names its
  decoder (measurement `decoder`). `--image-decode cpu` (`build(..., image_decode="cpu")`) keeps Pillow's pixels
  everywhere, as before; without nvImageCodec nothing changes. The transcription pipeline scripts install
  `linecaster[nvimgcodec]`. Evidence (NOTES.md, 2026-11-12): `squiddle` over 500 lossy JPEG 2000 pages on 8 RTX
  A6000 ran in 66 s instead of 110 s; the text changed on 57 of the 452 pages the GPU decoded (similarity 0.994 on
  those), none on the 48 it refused.
- `linecaster.blocks.base.page.DECODED_KEPT` is gone: the decoded pages are kept by `linecaster.images.pixels`
  (`KEPT`). `decode_rgb(data, accel=None)` takes the decoding as an optional second argument.

### Added

- `linecaster.images.pixels`: page images as engines receive them, plain RGB (`convert("RGB")`, no colour handling)
  decoded once per process, on the GPU where it can (`decode_pixels` with the decoder and any GPU fallback,
  `decode_rgb`, `rgb_image` for code that resizes or encodes the page, `set_decoding` for the process's choice and
  device). Model blocks set it from `image_decode` (`--image-decode`), on the worker's GPU, and count `gpu_decoded`,
  `cpu_decoded`, `gpu_decode_refused` and `gpu_decode_errors`.
- `linecaster serve` takes `image_decode` with a request (served blocks send theirs) and records the decoder on the
  step it returns.
- Measurement `decoder`: what decoded the page image a step read; served blocks count `gpu_decoded`/`cpu_decoded` from
  the server's.

### Changed

- Chat adapters and `RegionRecognizer` build their requests from the shared pixels instead of decoding the file
  again: a page an in-process block before them decoded is not decoded twice.
- `linecaster.images.accel.gpu_available` asks the driver only where nvImageCodec is installed: no CUDA call without
  it.

## 0.5.13 (2026-11-12)

### Upgrade notes

- `webp-lossy-q80` resolves to edition 3: libwebp's method 4 again (libwebp's and Pillow's default) instead of
  edition 2's method 0. The default output changes: files about 20 % smaller, conversions slower. `--set
  image.method=0` gives the old speed, `--preset webp-lossy-q80@2` reproduces earlier runs (@1 and @2 stay
  resolvable).

### Changed

- On Ray a pipeline with engines and no `--tasks` gets 4 tasks per GPU of the cluster (`RAY_TASKS_PER_GPU`, at most
  what its reader can split the input into) instead of one: a worker that is done takes the next task, so a task that
  holds slow pages (a run of JPEG 2000 files, say) no longer holds the run up. Each task loads its models again (a
  Ray task is a new process); `--tasks` still decides.
- A page's image is decoded once per process for all its in-process model blocks (`decode_rgb` keeps the last four
  pages' pixels by the bytes object they came from), not once per block: a JPEG 2000 page went through Pillow's decoder
  for layout, lines and recognition alike (about 0.7 s each on the x86_64 machine). The pixels are the same as before
  (Pillow, `convert("RGB")`, read-only as they were); each model block counts `image_decoded` or `image_shared`, and
  `linecaster.blocks.base.page.decodes()` the files decoded.
- The PNGs a VLM request sends (whole pages, region crops) are encoded at zlib level 1 instead of Pillow's default 6:
  lossless either way, so the server decodes the same pixels and no edition changes; a 2,048-px page encodes 4.3
  times faster (147 against 637 ms) for about 10 % more bytes (`linecaster.adapters.PNG_LEVEL`).
- `webp-lossy-q80@3`: method 4. Evidence (NOTES.md, 2026-11-12): a whole conversion of 10,000 lossy JPEG 2000 page
  scans (GPU decoding, 8 RTX A6000, 124 vCPUs, network mount) ran at 100 pages/s with method 4 against 133-138 with
  methods 1-2, for median files of 402 KB against 415-485 KB and the best PSNR (41.61 dB); on 40 pages method 0 gave
  files 27 % larger than method 4 at the same PSNR. Edition 2's evidence (4.4 times faster encoding) timed the encoder
  alone, which a whole run does not show.

## 0.5.12 (2026-11-12)

### Added

- `harvest.py --reuse-from DIR` for page-image harvests too (`--parquet`, `--manifests`; not with `--existing-ocr`,
  whose OCR files would need fetching anyway). Page records can be large and many, so each launch reads the earlier
  folders' records once (`DIR/pages/**/*.jsonl.gz`) into an index in the run's folder (`OUT/logs/reuse-from.parquet`:
  source URL, the copy under `DIR/images`, `sha256`, sorted by URL; a record with errors gives nothing; the newest
  folder holding a URL wins, by its run records' `created`), and each task (with `--manifests` each item) reads only
  the index's row groups its URLs fall in (`linecaster.blocks.readers.earlier`). A copy is checked against its
  `sha256` (else fetched: `reuse_from_mismatch`, `reuse_from_unreadable`), read after OUT's own copy (`--reuse`) and
  before a fetch, and written into OUT under its current item and page id; its record says
  `image.extra.reused_from` and `reused_from_uri`, and the console counts it per folder as for resources. The key is
  the URL a record names, the one that was fetched: a page that came through a redirect or its fallback URL is
  fetched again. `ImageParquetReader` and `ManifestReader` take `reuse_index`, an operational parameter.

## 0.5.11 (2026-11-12)

### Fixed

- nvImageCodec prints nothing for an image its GPU decoder rejects: linecaster sets `PYNVIMGCODEC_VERBOSITY=0` before
  importing it (a value in the environment wins, e.g. 2 for its errors and warnings). nvJPEG2000 logs each rejection
  at ERROR severity (`[nvjpeg2k_decoder] Could not decode jpeg2k code stream - nvjpeg2k error #4 (Jpeg not
  supported)`, `[pynvimgcodec] Something went wrong during decoding image #0`), so only 0 silences it; the rejection
  stays recorded and counted by linecaster (`gpu_fallback`, `gpu_decode_refused`). A GPU decoder or encoder that did
  not load is said once by linecaster (its formats go to the CPU), and a failing GPU is logged once per kind of
  failure and counted, not logged per page.
- Ctrl-C: after the summary and the cleanup (workers ended, unfinished tasks reported), a run prints no traceback and
  ends by SIGINT (`run.main`), so a shell loop around `python pipelines/<script>.py ...` stops; a second Ctrl-C ends
  it at once. A pool's worker processes ignore SIGINT from their first task on (the terminal sends it to all of them;
  one waiting for its next task printed a traceback of its own): the main process ends them, as before. Under `uv run` the loop still goes on: uv turns the signal into exit code 130 (astral-sh/uv#11886);
  `trap 'exit 130' INT` before the loop stops it.

## 0.5.10 (2026-11-12)

### Added

- `harvest.py --items --reuse-from DIR` (repeatable; `ResourceReader(reuse_from=...)`): a harvest into a new folder
  takes the files earlier harvests' folders already hold and fetches only the rest, so a changed list gets one
  complete folder instead of a resume whose tasks no longer fit it. The key is the source URL (an item and a name can
  change between versions of a list): from each folder's records (`DIR/resources/*.jsonl.gz`, read once per worker
  process; its file folders are never listed) the newest record without `error` and with a copy, across the folders.
  The copy, found at its `<kind>/<item>/<file>` in DIR, must match its record's `sha256` (else, or when it cannot be
  read, the resource is fetched: stats `reuse_from_mismatch`, `reuse_from_unreadable`) and passes the same check as a
  download; `ResourceFilesWriter` writes it into OUT under its current item and name. Its record keeps the earlier
  fetch's `fetched`, `final_uri`, `status`, `content_type`, `etag`, `last_modified` and `attempts`, and adds
  `reused_from` (DIR) and `reused_from_uri` (the earlier copy). Order: OUT's own copy (`--reuse`), then the earlier
  folders, then a fetch. `reuse_from` is operational: a resume with other folders keeps the run's fingerprint. The
  console counts these files apart (stat `reused_from`) and the summary names how many came from each folder.

## 0.5.9 (2026-11-12)

### Changed

- `webp-lossy-q80@2`: libwebp's method 0 instead of 4 (Pillow's default): speed over size. Evidence (NOTES.md,
  2026-11-12): on 100 lossy JPEG 2000 page scans at quality 80, method 0 encoded in 0.086 s a page against 0.376 s
  (4.4 times faster) at the same PSNR to the source (40.2 against 40.3 dB), the files 15 % larger. Edition 1 stays
  resolvable.

### Fixed

- Whatever keeps a GPU from an image, the CPU does it (`accel` `auto`): a file its decoder or encoder rejects (as
  before), and now also a failing GPU (an error, too little memory, a codec that does not start), which failed the
  pages of its batch. Each image records it (`gpu_fallback`: `{"decode": "refused" or "error: ..."}`, the same for
  `encode`); `ImageConverter` counts both (`gpu_decode_refused`, `gpu_decode_errors`, `gpu_encode_...`) and logs the
  failures as a WARNING. `accel` `gpu` makes either an error. nvJPEG2000, for one, rejects code streams with the
  vertically causal context (code-block style 0x08).
- On the CPU, Pillow decodes one JPEG 2000 image at a time per process: its decoder reads through Python and holds the
  GIL for the whole decode (`pulls_fd`; it sets no OpenJPEG threads), so parallel decodes in one process gained
  nothing and allocated OpenJPEG's buffers early. Other formats and the GPU are not held; processes decode in parallel
  as before.

## 0.5.8 (2026-11-12)

### Added

- Image conversion: page images (any format Pillow reads) to JPEG, JPEG 2000, PNG or WebP at full resolution, 8-bit
  sRGB, with the working image's colour handling, size limit and image warnings: engine `image.convert.v1`
  (`linecaster.images.transcode`), presets `webp-lossy-q80`, `jpeg-q90`, `jp2-lossless` and `png`, pipeline
  `pipelines/convert.py` (`convert.v1`, `--preset`).
- GPU acceleration where the machine has it (`linecaster.images.accel`, extra `nvimgcodec`: nvImageCodec's CUDA 13
  wheels, aarch64 and x86_64): JPEG, JPEG 2000 and TIFF decoded on an NVIDIA GPU, JPEG and JPEG 2000 encoded there;
  everything else with Pillow. Found out per machine (`auto`), forced with `accel` `gpu` or `cpu`; each image records
  its decoder and encoder. `linecaster images compare` measures how a GPU decode differs from Pillow's.
- `ImageConverter` runs its pages through four stages, fetching, decoding, encoding and writing, each with a window
  saturate's controller adapts (`window`, `initial_window`; `max_window` for decoding and encoding, `max_io_window`
  for fetching and writing), a page keeping its place in one stage until it has one in the next, a GPU per worker
  process; it writes under a temporary name and renames (on object storage directly), uploads to a Hugging Face
  bucket in batches (`HfApi.batch_bucket_files`), skips files that are there already (`skip_existing`), and keeps
  the input's order.
- `ImageFolderReader(read_images=False)` (`run.reader(read_images=False)`): pages carry only their images'
  addresses, for a block that reads the files itself.

### Changed

- `--cpus-per-task` (Ray) defaults to 12 or a pipeline's own share: `convert.py` reserves one GPU per task
  (`RayGPUExecutor`, since Ray hides the GPUs from a task that reserved none) and the launching machine's CPUs
  divided by its GPUs, where it has GPUs.
- `ImageConverter`'s display name is `🖼️ image converter` (was `🖼️ image converter (lossless WebP)`); the working
  image is written as before.

## 0.5.7 (2026-11-12)

### Fixed

- Image warnings: a fault an image is read around no longer fails it. A PNG whose optional (ancillary) chunk fails its
  checksum (e.g. a damaged ICC profile, `iCCP`) is read without that chunk, as libpng and browsers read it; Pillow
  alone refused the whole file, so the harvest failed such files as `not image: UnidentifiedImageError` and they
  counted toward the host's breaker. Such faults, what Pillow warns about while reading (e.g. corrupt EXIF), EXIF
  that cannot be read and an ICC profile that cannot be applied are now image warnings
  (`linecaster.images.image_warnings`): the harvest keeps the file unchanged and records them in its fetch record
  (`warnings`), the conversion in the page image's `extra` (`warnings`, stat `image_warnings`), both logged as a
  WARNING. Every place that decodes image bytes reads through `linecaster.images.open_image`, and the chat adapters
  that pass a page's bytes on unchanged send them without the damaged chunks; engine packages get
  `drop_damaged_png_chunks` from the engine API. A fault that keeps the pixels from being read still fails.

## 0.5.6 (2026-11-12)

### Fixed

- Shared proxies keep a host's rate limit when they change hands. A worker that gave a proxy back (its fair share, a
  swap, a block) forgot its next turns there, and the worker that claimed it could send at once, up to an interval
  earlier than the limit allows, while the old owner's requests already on their way still went out. The old owner
  now marks the proxy's next free turn at each host in the broker (scope `turn-<host>`, ending at that turn), and the
  new owner starts there no earlier. `linecaster broker status` and the count of available proxies at a launch leave
  these marks out.
- A recipe script run from its URL is recorded as `recipes/<id>.py` (the run record's `script.path`, and the
  console's title) instead of the name of uv's temporary copy (`squiddleXXXXXX.py`). In a checkout its path there
  is recorded, as before.

## 0.5.5 (2026-11-12)

### Changed

- Repair passes escalate: `repair_max_tokens` takes a list of rising caps, one repair pass each (a number stays one
  pass). A repair that stops at its cap is sent again with the next cap; the page keeps the first completion that
  finished (`stop`), else its first, and `extra["kept"]` numbers the kept pass from 1. `lightonocr-3-0.8b@3` now
  repairs at `[8192, 12288]` (twice and three times its 4096): its edition 3, released in 0.5.4 with one repair at
  12,288, was replaced in place (the 0.5.4 release of it was incomplete); its run records' hash changes.
  `StepInfo.settings["repair"]["max_tokens"]` is now always a list.
  The second repair deviates from the reference script (uv-scripts/ocr `lighton-ocr3-saturate.py` at e2b0aa5: one
  repair, 8192 suggested; its temperatures, 0.2 and 0.1 for the repair, are kept). Evidence (NOTES.md, 2026-11-12):
  on a 33-page trial of table and formula pages, one RTX A6000, vLLM 0.30.0, 5 to 6 pages stopped at 4096; a single
  repair at 8192 finished 4 of 5 in one run and 3 of 5 in another, the dense table stopping at 8192 both times; it
  finished after 8,958 tokens with a cap of 12,288, and with `[8192, 12288]` every page finished.

## 0.5.4 (2026-11-12)

### Changed

- `lightonocr-3-0.8b@3` turns the repair pass on at 12,288 tokens (`settings.repair.max_tokens`), otherwise as `@2`: a
  page whose completion stopped at 4096 tokens is sent once more, only then and only once. `lightonocr-3-0.8b` without
  an edition now resolves to `@3`, so its runs write a second pass for truncated pages and get a new
  `pipeline_sha256`; `--recognition lightonocr-3-0.8b@2` (or `--set recognition.repair_max_tokens=0`) keeps the
  former behavior, and a resume into a run of `@2` needs the edition named.

## 0.5.3 (2026-11-12)

### Added

- `--uri-map PREFIX=REPLACEMENT` (repeatable) for `--pages`: image URIs in page records rewritten before reading, for
  images that moved since the records were written (`PageRecordReader`'s `uri_map`).
- The repair pass for chat page presets: with `repair_max_tokens` set, `PageRecognizer` sends a page whose
  completion stopped at `max_tokens` (`finish_reason` `length`) once more, at once and into the same window: the same
  request (image, prompt, `top_p`) with `max_tokens` raised to `repair_max_tokens` (at most the served context minus
  the page's prompt tokens; the context from the server's `/models` `max_model_len`, else the preset's
  `--max-model-len`) and temperature `repair_temperature` (0.1). The page keeps the second completion where it
  finished, else the first; there is no third request. The procedure is the reference script uv-scripts/ocr
  `lighton-ocr3-saturate.py` at e2b0aa5's, which repairs at the end of a run. Where the context leaves no more room
  than the first request had, no repair is sent (`repair_skipped`); a run warns at the start when `repair_max_tokens`
  and a page's largest prompt do not fit the context. Stats `repair_sent`, `repair_stop`, `repair_length`,
  `repair_kept`, `repair_skipped`, `repair_errors` next to `finish_length` (first requests).
- A repaired page's transcription records every request in `extra["passes"]` (`raw`, `finish_reason`, tokens, the
  `max_tokens`, `temperature` and `top_p` it was sent with, `preset`) and the one it holds in `extra["kept"]`;
  `extra["raw"]` and `extra["finish_reason"]` are the kept one's. The step sums the tokens and lists them per request
  (new measurements `pass_prompt_tokens`, `pass_completion_tokens`) and has `repair` in its settings.
- `PageRecognizer(repair_only=True)` and `pipelines/transcribe_vlm.py --pages OUT/pages --repair-only`: the repair
  pass over page records written earlier, also by earlier releases (`finish_reason` in `extra`, no `passes`); only
  the pages that stopped at `max_tokens` and have no repair yet get a request, every other page is written unchanged
  (`repair_not_needed`).
- The chat engine's options (`ChatAdapter.Options`: `max_tokens`, `temperature`, `top_p`, `repair_max_tokens`,
  `repair_temperature`) over a preset's settings: `Chat(..., overrides={...})`, `chat_model(..., overrides=...)` and
  `pipelines/transcribe_vlm.py --set recognition.<option>=<value>` (`--set layout.<option>=...` for the layout
  model). The values that differ from the preset's are recorded with the adapter (`overrides`) and change
  `pipeline_sha256`. `repair_max_tokens` must be larger than `max_tokens`.
- Chat presets may state `settings.repair` (`max_tokens`, `temperature`).
- `lightonocr-3-0.8b@2`: `--max-model-len 18000` (LightOn's README), otherwise as `@1`, with the repair settings
  stated (off). `@1` stays resolvable. `LightOnOCR3Adapter.max_prompt_tokens()` (4,160 tokens at 2048 px).
- `ChatModelServer` starts vLLM with `VLLM_USE_FLASHINFER_SAMPLER=0` on a machine without a CUDA toolkit (no `nvcc`
  on the server's `PATH`, neither `CUDA_HOME` nor `CUDA_PATH`) unless the variable is set: FlashInfer's sampler
  compiles its kernels at first use and fails there ("Could not find nvcc"). Logged once.
- `fake_chat_server(models=[...])` answers `GET /v1/models`.
- `Block.unhashed_defaults`: parameters added to a released block whose default keeps the old behavior;
  `pipeline_sha256` leaves them out at that default.
- Samples: `--sample N`, `--sample-per-item K`, `--sample-items M` and `--sample-seed S` (default 0) read a fixed
  sample of the input, for IMAGES (`--item-from-parent` for items), `--parquet`, `--manifests` and `--pages`. Items
  are ranked by `H(f"{seed}\t{item_id}")`, pages within an item by `H(f"{seed}\t{item_id}\t{page_id}")` (`H`: the
  first 8 bytes of SHA-256, unsigned big-endian; ties by id), and the pages in (item rank, page rank) order are cut
  after M items, K pages per item and N pages (`linecaster.sample/1`). The sample comes from the ids alone before any
  image is read (Parquet: the id columns only; manifests: the manifests of the items the rule reaches, saved to
  `OUT/manifests/` with an index and read back by the tasks), is the same whatever `--tasks`, and is recorded in
  the run record's new `sample` section and in `OUT/sample.parquet`. A resume with another sample is refused.
- `linecaster.data.sample` (standard library only): `SampleRule`, `select`, `sample_pairs`, `item_hash`,
  `page_hash` and the listing and sample hashes, for derivatives that recompute a sample.
- The readers' `sample` parameter (`ImageFolderReader`, `ImageParquetReader`, `ManifestReader`,
  `PageRecordReader`) and `sampled()`.
- `linecaster sample [IMAGES] OUT ...`: the sample of an input without a run (`OUT/sample.parquet`).

### Changed

- `lightonocr-3-0.8b` (without an edition) now means `@2`.
- `ModelBlock`'s served loop lets a finished request ask for a second one (`_second_request`, `_second_done`).
- The glossary's "sample" of tracing is now the "trace sample"; "sample", "item rank" and "page rank" are the run's
  sample. `--trace-sample` is unchanged.
- Parquet slices of one row group are read with one read of the row group.

### Fixed

- The chat recognizers' docstring said a completion cut off at `max_tokens` is "on page OCR nearly always a
  repetition loop"; a dense table often only needs more tokens and finishes with more room.


## 0.5.2 (2026-11-11)

### Upgrade notes

- The recipes run in their own scripts, `recipes/<id>.py`. Who is affected: anyone who ran the `squiddle` recipe with
  `pipelines/transcribe_modular.py --recipe squiddle` (since 0.5.0 that stopped with "needs engine
  'kraken.recognition.v1', which is not installed", or needed `--backend served --endpoint`), and anyone who ran
  `item-texts` with `pipelines/bind.py --recipe item-texts`, which still works. What to do: run
  `uv run recipes/squiddle.py IMAGES OUT` (or `uv run launch.py squiddle IMAGES OUT`, which now starts that script),
  or without a checkout `uv run https://raw.githubusercontent.com/storytracer/linecaster/main/recipes/squiddle.py
  IMAGES OUT`. The options are the same; slots on top of the recipe are still recorded as overrides.

### Added

- A uv script per catalog recipe, `recipes/squiddle.py` and `recipes/item-texts.py`: a PEP 723 block with
  `linecaster[ray]` and exactly the engine packages the recipe's presets need (`squiddle`: `linecaster-kraken`,
  `linecaster-paddlex`; `item-texts`: none), its lock, and a body that calls `linecaster.runtime.run.recipe`. The
  scripts take linecaster from its `main` branch on GitHub, so they run from their raw URL with no checkout, as from
  one; locally, on Ray (`ray`), as a server (`serve`) and on HF Jobs (no `--commit` needed). The recipes stay YAML in
  the catalog, with their editions and hashes.
- `linecaster.runtime.run.recipe(script, recipe_id)`: a recipe script's body. It runs the recipe through its pipeline
  shape; an edition of the same recipe (`--recipe squiddle@1`) may be given, another recipe may not.
- `linecaster.catalog.code.recipe_scripts` and `recipe_packages` (recipe → presets → engines → packages).
  `tests/test_scripts.py` checks that every recipe has its script, that the script lists exactly those packages, and
  that its lock is current.

### Changed

- `uv run launch.py <recipe> ...` starts `recipes/<recipe>.py` instead of the pipeline script the recipe names.
- A missing engine's error names the recipe script that installs it when no pipeline script does (kraken:
  `recipes/squiddle.py`).
- `linecaster.runtime.jobs.needs_commit`: a script in the checkout that takes linecaster from git (a recipe script)
  needs no `--commit`; one that takes it by path (a pipeline script) still does.
- The generated recipe pages show the recipe's script and its URL.

## 0.5.1 (2026-11-11)

### Fixed

- `ResourceReader` takes DjVu files: a response served as `image/vnd.djvu` (or `image/x-djvu`) was checked as an
  image, which an image library cannot open, so every DjVu resource failed. A DjVu response is now checked by its
  signature (`AT&TFORM`) and kept as `.djvu`; a resource kind or URL naming `djvu` expects the format, so an HTML page
  in its place still fails as `UnexpectedHTML`. A DjVu file served as `text/html` is no longer taken for an HTML page
  (`linecaster.net.http.DATA_MAGIC`).
- A fresh pause counts exactly its wait toward `max_pause` (`Pause.hit`): it was computed as `now + wait - now`,
  which floating point can make a hair shorter on a machine whose clock reads high.

## 0.5.0 (2026-11-11)

### Upgrade notes

- The `pybookget` extra is gone: linecaster reads IIIF Presentation and METS/MODS manifests itself
  (`linecaster.formats.manifests`, on lxml) and fetches over http(s) with its own HTTP layer (`linecaster.net`: httpx
  with HTTP/2 and fake-useragent, both core dependencies now). Who is affected: anything that asks for
  `linecaster[pybookget]` (a derivative's script or project, `uv sync --extra pybookget`, which fails; uv warns about
  the unknown extra). What to do: drop the extra (`linecaster[ray,pybookget]` becomes `linecaster[ray]`) and relock;
  a derivative that imports pybookget itself lists it as its own dependency. The relocked environments lose
  pybookget, pyrate-limiter and tenacity, and those that had no http(s) before (`bind.py`, `launch.py`, the test
  scripts) gain httpx's HTTP/2 packages (h2, hpack, hyperframe) and fake-useragent; torch is unchanged everywhere.
- A reader's `http` settings (and `HTTPFetcher(**config)`) are the fields of `linecaster.net.http.HTTPConfig`, with
  the same defaults as before (`HTTP_DEFAULTS`), instead of any field of pybookget's `Config`. Who is affected: code
  that passes a pybookget-only field (`show_progress`, `retry_multiplier`, `cookie_file`, `header_file`, ...): it is
  now a `TypeError`. What to do: leave the field out. The wait after the n-th failed attempt is
  `retry_wait_min * 2**(n-1)` seconds, at most `retry_wait_max`, on the direct path as through proxies; with the
  defaults (`retry_wait_min` 2) that is the wait it was, and only a changed `retry_wait_min` waits otherwise.
- The HTTP policy has a new schema, in three levels ([http](docs/reference/http.md)): every request at the root, the
  proxy path's own section `proxies:`, and `hosts:`. What blocks is declared once for both paths (`block_on`, default
  `[429]`, statuses and `html`): direct a block pauses the worker's requests to the host, through proxies it leaves
  the proxy out there. Who is affected: every policy file with `pause_on`, `blacklist_on`, `blacklist_ttl`,
  `blacklist_threshold`, `proxies_per_worker` or `proxies` as a plain path: the run stops at startup with a
  `PipelineConfigError` that names the line to write. What to do: `pause_on: [429, 503]` becomes `block_on: [429,
  503]`; `blacklist_on: [403]` becomes `block_on: [429, 403]` (the statuses of both in one list);
  `proxies: proxies.txt` becomes `proxies: {file: proxies.txt}`; `proxies_per_worker: 1`, `blacklist_ttl: 72h` and
  `blacklist_threshold: 2` become `proxies: {per_worker: 1, block_ttl: 72h, broken_after: 2}`. `pause_on: []` (429s
  retried on the direct path) becomes `block_on: []`, which now also leaves 429s through proxies to the retries; keep
  `block_on: [429]` and set `max_retries` if a 429 should only block through proxies.
- A 429 through proxies blocks the proxy only while 429 is in `block_on`. Who is affected: a policy whose `block_on`
  leaves 429 out (it blocked the proxy whatever `blacklist_on` said). What to do: add 429 to `block_on` to leave the
  proxy out on a 429; without it a 429 is a retryable status, retried after the backoff through the next proxy.
- Unexpected HTML (a 2xx response with an HTML page where an image, XML, JSON or a manifest was expected) is a failed
  attempt on both paths: it counts, is retried after the backoff, is traced `200-html`, and after the last attempt
  the fetch fails with `linecaster.net.http.UnexpectedHTML` (through proxies as `MaxRetriesExceeded`'s cause), which
  names the expected format and the content type. HTML is told by the body's first bytes (after a byte order mark,
  whitespace and comments): an HTML document, whatever its label; under `text/html` also an HTML element, plain text
  or nothing. Data a server mislabels as `text/html` (JSON, XML with or without a declaration, an image) still
  passes, in `ResourceReader` too.
  Before, through proxies it blocked the proxy for an hour without
  using up an attempt; on a direct connection an image failed at once as an unreadable image and a resource failed at
  once. `ManifestReader` now says what it expects too (the manifest, the page images, ALTO files), so an HTML page
  there is retried and fails as `UnexpectedHTML` instead of passing as a manifest or image that does not parse. Who is
  affected: runs whose hosts answer a block or a soft 404 with HTML and 200. What to do: for a host whose HTML pages
  are a block (a CDN's challenge), `block_on: [429, html]` at that host leaves the proxy out again (direct: the worker
  pauses); `stop_on: [html]` stops the run as before; `max_retries: 0` fails such a page after one attempt.
- A block without `Retry-After` lasts 60 s at first and twice as long on each repeat (for that host, and through
  proxies for that proxy, until a successful response there; `linecaster.net.http.block_wait`), at most the host's
  `block_ttl` through proxies (default 3600 s) and `max_pause` direct (default 6 h). Before, a blocked proxy was left
  out for `blacklist_ttl` (3600 s) at once, and a direct pause doubled from 60 s up to an hour. With `Retry-After`
  nothing changes. Who is affected: runs through proxies whose hosts send 429s without `Retry-After` (their proxies
  come back sooner and are retried there), and direct runs with long pauses (a single pause may now pass an hour).
  What to do: nothing to keep a polite run; no setting restores the flat hour through proxies, and `block_ttl` is the
  ceiling of the doubling (`proxies: {block_ttl: 72h}` for a host whose block lasts three days); `max_pause` bounds
  the pauses direct.
- The doubling of a proxy's blocks (and of a broken proxy's time out) travels with the proxy through the broker: each
  mark records its last wait without `Retry-After` (`last_wait`) and is kept that long past its end (`keep`), so a
  worker that claims a released proxy continues the doubling (60, 120, 240 s across workers) instead of starting at
  60 s; before, each worker kept its own and a proxy that changed hands started again. The doubling starts again after
  a successful response through the proxy from that host (its ended marks are deleted then), or when the next block
  comes more than the last wait after the last one ended (a quiet period; also on the direct path, per host,
  `linecaster.net.http.doubling`). The broker's layout, file names and format (`linecaster.broker/1`) are unchanged.
  Who is affected: runs through proxies whose hosts block without `Retry-After` (their proxies stay out longer when
  they change hands), and workers of 0.4.0 and of this version sharing a broker: 0.4.0 reads the new marks' ends as
  before, ignores the new fields and deletes a mark at its end (the doubling then starts again), and this version
  reads 0.4.0's marks and starts their doubling at 60 s. `linecaster broker clean` keeps a mark during its `keep`
  (`status` no longer counts it expired); `clean --marks` removes it, and the doubling starts again. What to do:
  nothing; `proxies: {block_ttl: ...}` remains the ceiling.
- A broken proxy (a proxy error, no connection to it) is left out after 3 such errors in a row (`broken_after`; it
  was 1), first for 300 s (`broken_ttl`; it was 3600 s), doubling each time it breaks again before it carries an
  answer, at most `block_ttl`. Who is affected: runs through proxy lists with unreliable proxies (each costs up to
  three attempts before it is left out, and comes back sooner). What to do: `proxies: {broken_after: 1, broken_ttl:
  3600}` restores leaving it out at its first error for an hour.
- `max_pause` is one count on both paths, per worker and host ([http](docs/reference/http.md#max_pause),
  `linecaster.net.http.PauseTotal`): the time the worker's requests to the host have waited since the host's last
  successful response, direct in pauses, through proxies for a usable proxy; once the next wait would pass it, the run
  stops (`StopRequests`). Before, through proxies it limited each wait for a proxy alone and started again whenever one
  became usable, so a host that turned every proxy away over and over (a page that is always HTML under `block_on:
  [429, html]`) never ended the run. Who is affected: runs through proxies whose hosts block again and again without
  a successful response: they now stop after `max_pause` of waiting. What to do: raise `max_pause` for a host whose
  blocks may last longer in all (`hosts: {images.example.org: {max_pause: 24h}}`).
- On the direct path a block pauses only the requests to the host that sent it (`Pause` per host,
  `HTTPFetcher.pause_for(host)`, `HTTPFetcher.pauses()`); before, it paused every request of the fetcher, whichever host
  it went to (one fetcher serves every host without an HTTP policy, e.g. a manifest server and an image server). Who is
  affected: runs whose readers fetch from several hosts directly; code that used `HTTPFetcher.pause` (gone). What to
  do: nothing for runs; code uses `pause_for(host)`.
- The HTTP settings of a reader (`http`) and of `HTTPFetcher` are renamed with the policy: `proxy_blacklist_threshold`
  is `broken_after`, `proxy_blacklist_ttl` is `block_ttl`, `proxy_blacklist_on` and `pause_on` are `block_on` (which
  includes 429 by default rather than adding to it), `proxies_per_worker` is `per_worker`, `pause_wait` is
  `first_wait`, and `pause_max_wait` is gone (the doubling stops at `max_pause`); `broken_ttl` is new; `stop_on` and
  `block_on` take `html`. In `linecaster.net.http`, `PAUSE_ON`, `PAUSE_FIRST_WAIT`, `PROXY_BLACKLIST_THRESHOLD` and
  `PROXY_BLACKLIST_TTL` are `BLOCK_ON`, `BLOCK_FIRST_WAIT`, `BROKEN_AFTER` (3) and `BLOCK_TTL`, with `BROKEN_TTL` new;
  `PAUSE_MAX_WAIT` and `ProxyBlocked` are gone; `Pause` takes `first_wait` and `max_total` (no `max_wait`);
  `pause_left()` gives what began the pause in words (`HTTP 429`, `an HTML page`) instead of the status;
  `ProxyPool.block` takes the `Retry-After` seconds or None (the doubling) with `cap` and `first`, `ProxyPool.broken`
  takes `after`, `first` and `cap`; each is now `note_block`/`note_broken` (in memory, at once: the fetcher calls them
  on its event loop) followed by `publish` (the broker's mark and release, which the fetcher runs in a thread). `HTTPPolicy.stops_on_html` is gone (the fetcher stops on `html` itself), and
  `HTTPPolicy.describe()` takes no options (the run's options are the policy's `base`) and states every rule that holds
  per host and path, defaults and opt-ins alike. Who is affected: code that builds fetchers or readers with these
  settings, or uses these names. What to do: rename as above; `http={"broken_after": 1, "broken_ttl": 3600}` and
  `http={"block_on": [429, "html"]}` restore the earlier proxy behavior.

- `--http-policy` holds for every input fetched over http(s): `--manifests` (the manifests, their images and OCR
  files) and `--pages` (the images it fetches again) take it too, as `--items` and `--parquet` did
  (`ManifestReader(http_policy=...)`, `PageRecordReader(http_policy=...)`; every reader goes through
  `linecaster.net.policy.Fetchers`, one fetcher per host's settings). Who is affected: runs with `--manifests` or
  `--pages` and a policy (refused at startup before) and their workers (with proxies in the policy, the default worker
  count follows them, as for the other inputs); `ManifestReader` now has one fetcher per host's settings and takes a
  random User-Agent per task and fetcher. The recipe `item-texts@1`'s expanded pipeline gains `http_policy: null` (a
  catalog migration; its behavior is unchanged). What to do: nothing; a derivative that pinned the old pipeline hash
  of `item-texts@1` reads the new one from the lock.

### Added

- `docs/reference/http.md`: the defaults, blocks on both paths, unexpected HTML, retries and deadlines, the trace
  entries and the HTTP policy's schema with its inheritance, and an example for a CDN-protected host.
- `HTTPFetcher` takes `clock`, `wall_clock` and `sleep`, so tests check its waits without sleeping.

### Changed

- The engine packages (`linecaster-kraken`, `-paddlex`, `-tesseract`, `-surya`, `-indra`, `-services`) 0.1.4 accept
  linecaster `>=0.1,<0.6`.
- The direct path and the path through proxies are one retry loop (`HTTPFetcher._attempts`), with the counts,
  waits, `Retry-After`, deadline per attempt, 404 fallback, trace entries and errors each had before; the rate
  limits are linecaster's own sliding windows (`linecaster.net.limits.RateLimiter`).
- `--proxies` says how a blocked and a broken proxy are left out now, and `--http-policy` lists the new fields.

### Fixed

- A status in `stop_on` is traced as that status (it was `no-response`).
- The console's progress line could fail with a `TypeError` when a pause or the breaker ended while it read them
  (`Pause.remaining`, `Breaker.next_try` read their end once).
- A blocked or broken proxy's marks are written to the broker in a thread, no longer in the fetcher's event loop,
  where a slow store (object storage) held up all of its requests.
- A `Retry-After` of `inf` or `nan` is no `Retry-After`, and one beyond about three years, in seconds or as an
  HTTP-date, is that long; such a value
  made a proxy's block mark fail to be written.

## 0.4.0 (2026-11-10)

### Upgrade notes

- `linecaster.runtime.jobs.dependencies(commit, script)` returns `Dependencies` (`requirements`, `constraints`,
  `overrides`) instead of a list of requirements, and HF Jobs resolve the versions of the script's lock instead of
  the newest ones allowed. Who is affected: code that calls `dependencies()` itself (a derivative's launcher) and
  Jobs that relied on getting newer versions than the lock's. What to do: pass the result to `JobsExecutor` or
  `GPUJobsExecutor` as it is (the pins apply), or its `.requirements` where a list is needed (datatrove's
  `JobsPipelineExecutor`, which then installs unpinned); relock a script to move its Jobs' versions.
- linecaster's `s3fs` extra is gone: the core installs `datatrove[io,s3]` (datatrove's `s3` extra is s3fs), so
  `s3://` paths work in every environment. Who is affected: anything that asks for `linecaster[s3fs]` (a derivative's
  script, `uv sync --extra s3fs`): `uv sync --extra s3fs` fails, and uv warns about `linecaster[s3fs]`. What to do: drop the extra
  (`linecaster[ray,pybookget,s3fs]` becomes `linecaster[ray,pybookget]`) and relock. Environments that had no S3
  before (`bind.py`, `launch.py`, the test scripts) now have s3fs, aiobotocore and botocore, and botocore's
  `python-dateutil<3` moves python-dateutil from 4.0.0 to 2.9.0.post0 there.
- `pipelines/transcribe_modular.py` no longer installs kraken (`linecaster-kraken`, the kraken fork, torch): it has
  PaddleX and Tesseract only. Who is affected: anyone running a kraken preset (`kraken-ppocrv6-{tiny,small,medium}`)
  or the `squiddle` recipe with that script or with `uv run launch.py squiddle`, in-process or with `--backend served`
  without `--endpoint`, and HF Jobs of that script with kraken presets. The run now stops before it starts with a
  `CatalogError` that says where kraken is. What to do: run the chain in an environment that adds kraken
  (your own script running `transcribe_modular.v1` with `linecaster-kraken`), or keep this script and pass
  `--backend served --endpoint URL` with a server started from such an environment (that script's `serve`). An existing script environment keeps kraken installed until
  `uv sync --script pipelines/transcribe_modular.py` removes it.
- `--namespace` has no default and is required with `--on hf-jobs`. Who is affected:
  every launch on Hugging Face Jobs that left it out. What to do: pass `--namespace NS`, the user or organization the
  Jobs run under and are billed to; it is not taken from the logged-in account.
- `pipelines/transcribe_modular.py`: `--naming squiddleocr` is gone; `--naming flat` writes the per-page files in one
  folder and `--suffix SUFFIX` adds to each file's stem (with either naming). Who is affected: runs with
  `--naming squiddleocr`. What to do: `--naming flat --suffix .paddle` writes the same `<page>.paddle.<ext>` files.
- The catalog holds no evidence records: linecaster is not a data repository. `src/linecaster/catalog/data/evidence/`
  is gone, the catalog no longer reads or verifies an `evidence/` folder (`Directory.evidence` is gone, and
  `linecaster catalog verify` no longer checks that evidence names a known edition), the generated preset and recipe
  pages have no Evidence table, the catalog index no CER column, and the docs and the presets' prose quote no
  measurements. The evidence format stays (`linecaster.evidence/1`,
  `linecaster.catalog.Evidence`, `schemas/evidence-1.json`) without the source `board`. Who is affected: code that
  read the shipped records or a catalog folder's (`Catalog().dirs[0].evidence`) or the numbers on the generated pages, and evidence
  records with `source: board`. What to do: keep evidence records in the evaluation's own repository and validate them
  with `Evidence`; give a leaderboard's numbers `source: vendor-benchmark` or `card-claim` (a claim), or measure
  them yourself (`own-run`). The measurements made so far stay in NOTES.md.
- `linecaster.runtime.jobs` no longer has `WheelJobsExecutor`, `wheel_volume`, `build_wheel`, `upload_wheel`,
  `bucket_parts`, `WHEEL_MOUNT` or `ENGINE_SCRIPT`. They served derivatives that are retired. A derivative's
  pipeline gets its Jobs' dependencies from its own script: `dependencies(commit, "<its script>.py")`.

### Changed

- The engine packages (`linecaster-kraken`, `-paddlex`, `-tesseract`, `-surya`, `-indra`, `-services`) 0.1.3 accept
  linecaster `>=0.1,<0.5`.
- linecaster is stated as a generalist tool (CLAUDE.md, the architecture reference): it depends on no collection,
  site, institution or project, and names none. Help texts and docs use `example.org`, the tests `library.test` and
  `example.org`; docstrings, comments, NOTES.md and this changelog describe behavior and hardware instead of a
  derivative, a leaderboard or a machine.
- The presets', recipes' and models' prose and provenance cite the model card or the vendor's documentation, with a
  departure from the card labelled linecaster's choice, and make no unmeasured claims (nothing "validated against a
  reference implementation's outputs", run on a sample or compared there). No functional field changed: every
  edition and hash stays.
- The User-Agent stays datatrove's `HF-Research/1.0`, now stated as a decision (CLAUDE.md, `USER_AGENT`, the
  pipelines reference).
- With `--endpoint` a pipeline no longer needs the served engines installed in its own environment: they run in the
  server's. `pipelines/transcribe_modular.py --recipe squiddle --endpoint URL` runs against a kraken server.
- A source is declared by the package that needs it: `linecaster-kraken` declares the kraken fork,
  `linecaster-paddlex` lists `opencv-contrib-python` and points it at the stub. `uv lock` applies the sources of path
  and git dependencies, so the pipeline scripts no longer list `pybookget`, `kraken`, `opencv-contrib-python` or
  `s3fs` themselves; the locks keep every version.
- `linecaster.runtime.jobs.dependencies` takes the installed packages' own sources from the script's lock (pybookget,
  the kraken fork at its locked commit, the OpenCV stub), so a Job gets them whether or not the script lists them.
- Only `linecaster-kraken` pins torch; `pipelines/transcribe_page.py` drops its `torch==2.14.0` override (surya-ocr
  allows `>=2.7,<3`; the lock keeps 2.14.0). `tests/test_scripts.py` fixes each lock's torch.
- The [compatibility](docs/reference/compatibility.md#versions-and-releases) reference states the versioning policy:
  while 0.x, a breaking change is a minor release (0.3 → 0.4), everything else a patch.

- HF Jobs are reproducible: `jobs.dependencies` pins every package the script's lock takes from an index
  (`name==version`) as a constraint and carries the script's `[tool.uv] override-dependencies`; `JobsExecutor` runs
  each Job as a uv script whose inline metadata holds them (`Dependencies.script`), since `uv run --with` ignores
  constraints and overrides. `--dry-run` prints the three lists, and the run record keeps the new `constraints` and
  `overrides` next to `dependencies`.
- `--commit` is optional with `--on hf-jobs` for a script outside the linecaster checkout that takes linecaster from
  a git tag, branch or rev (its Jobs install what its sources name); it stays required for linecaster's own scripts
  (`jobs.needs_commit`).

### Removed

- The evidence records in the catalog, the Evidence tables of the generated pages and the CER column of the catalog
  index; the evidence source `board` (upgrade notes).
- `linecaster.runtime.jobs`: `WheelJobsExecutor`, `wheel_volume`, `build_wheel`, `upload_wheel`, `bucket_parts`,
  `WHEEL_MOUNT` and `ENGINE_SCRIPT` (upgrade notes).

### Fixed

- `linecaster.runtime.jobs.dependencies` reads git sources with a `tag` or `branch` (it raised `KeyError: 'rev'`) and
  keeps their `subdirectory` (`git+URL@REF#subdirectory=DIR`), so a derivative's script pinned by tag runs on HF
  Jobs. A `path` source outside the linecaster checkout is a
  `PipelineConfigError` instead of a path relative to the checkout; markers are kept.

## 0.3.2 (2026-11-10)

### Upgrade notes

- The scripts no longer pin the numerically relevant versions (`constraint-dependencies`: ONNX Runtime, the CUDA
  libraries, cuDNN, transformers, tokenizers, Lightning, Pillow, SciPy, scikit-image). The locks still hold the same
  versions; a relock with `--upgrade` now moves them. HF Jobs (`linecaster.runtime.jobs.dependencies`) no longer add
  those pins to `uv run --with`, so a Job resolves their newest versions. torch stays at 2.14 (linecaster-kraken's pin).

### Removed

- A derivative's goldens as the reference for the squiddle combination: `tests/parity/compare_goldens.py`,
  `tests/parity/compare_exports.py` and the `parity` pytest marker. They served the migration from that derivative;
  the last comparison is in NOTES.md.

## 0.3.1 (2026-11-10)

### Upgrade notes

- A Ray launch (`--on ray`) now stops with a `PipelineConfigError` before it submits a task if no live node has what
  a task reserves (CPUs, memory, a GPU for a stage with models). Ray used to keep such tasks waiting without an error.
  A cluster that adds nodes on demand passes `--no-fit-check` (`RayExecutor(check_fit=False)`).
- Worker counts derived "one per CPU", and the broker's random start among worker slots, count the CPUs the process
  may use (`linecaster.runtime.cpus.available_cpus`: a Ray task's CPUs, else the cgroup's CPU quota, else the
  affinity) instead of `os.cpu_count()`. In a container with a CPU limit they are now that limit, not the machine's
  CPUs.

### Added

- `--mem-per-task-gb` (`RayExecutor(mem_per_task_gb=...)`): the memory a Ray task reserves, whatever its CPUs;
  `--mem-per-cpu-gb` per CPU stays the default. `--cpus-per-task` and `--mem-per-cpu-gb` have help texts.
- `RayExecutor.check_cluster(nodes)` and `--no-fit-check`: the launch check, which also logs how many tasks fit at
  once and warns when fewer than the run's tasks at once do.
- `linecaster.runtime.cpus`: `available_cpus()`, `cgroup_cpu_quota()`, `ray_task_cpus()` and `limit_threads(n)`. Each
  Ray task sizes OpenMP, BLAS, OpenCV and torch thread pools to its CPUs (variables already set are kept; the servers
  a task starts inherit them).
- The README's Ray section says what a task reserves, how to start workers for it, and how to run on Kubernetes.

### Fixed

- The harvest's help and the pipelines reference say that `--retry-failed` fetches only the failed pages of a book
  with `--reuse`, and every page of it without (since `--reuse` is off by default).

## 0.3.0 (2026-11-10)

### Upgrade notes

- The pipeline scripts' code moved into the package: each script in `pipelines/` runs the pipeline shape of its name
  in `linecaster.pipelines` (`harvest`, `transcribe_modular`, `transcribe_vlm`, `transcribe_page`, `bind`). Their
  command lines, help texts and `pipeline_sha256` are unchanged; the run record's `script` hash changes with the
  script file. Code that loaded a script as a module imports its shape instead
  (`from linecaster.pipelines import transcribe_modular`).
- `linecaster.runtime.run.describe_script(script, argv)` and `load_script(script)` are gone: `run.describe(shape,
  argv, c=None, script=None)` builds a shape in the describe mode. `describe_recipe` finds the recipe's shape by its
  pipeline id (`linecaster.pipelines.shape`), so it no longer needs the repository checkout.
- `linecaster.catalog.code.pipelines()` imports the shapes instead of reading the scripts: a `Pipeline`'s `source`
  is its script in the checkout (`None` without one) and its new field `shape` the shape's source file.

- `pipelines/transcribe_modular.py --files` writes no per-page files for a page a block failed on (it was written
  with what the blocks before the failure made of it: lines without text, an empty md); `OUT/rejects/` lists the
  page and the page records keep it with its errors, as before. The pipeline's hash changes with `--files`
  (`--new-pipeline` to resume into an OUT of an earlier launch), not without. Item texts (`--item-texts`) still
  include such pages, with whatever text they have.
- `PageFileWriter` has a new parameter `skip_failed` (default `False`: failed pages are written as before). Its
  recorded parameters gain the key, so the `pipeline_sha256` of every pipeline with a `PageFileWriter` changes;
  resuming into an OUT of an earlier launch needs `--new-pipeline`.

### Added

- `PageFileWriter(skip_failed=True)`: no files for a page that carries errors; counted as `skipped_failed`.
- `linecaster.pipelines`: the pipeline shapes as library code, with `shapes()` and `shape(pipeline_id)`; a
  derivative's script imports one and runs it with `run.main` in its own environment, with its own defaults.

### Changed

- The engine packages (`linecaster-kraken`, `-paddlex`, `-tesseract`, `-surya`, `-indra`, `-services`) 0.1.2 accept
  linecaster `>=0.1,<0.4`.

## 0.2.0 (2026-11-09)

### Upgrade notes

- The generated docs (the block and catalog pages, `docs/index.md`, `docs/changelog.md`, `docs/llms*.txt`) are no
  longer in git: `linecaster docs` writes them when the site is built, and git ignores them. Run `linecaster docs`
  before `mkdocs serve` or `mkdocs build`. `linecaster docs --check` and `linecaster.docs.check` are gone (nothing to
  compare against), and so are the README's generated preset and block tables with their markers
  (`linecaster.catalog.docs.readme_tables`, `readme_section`, `MARK_START`/`MARK_END`,
  `linecaster.docs.blocks.readme_table`, and `linecaster.catalog.docs.write`'s `readme`): the README links to the
  site's catalog and blocks pages instead.
  A derivative that called `linecaster docs --check` drops the call; none of the known derivatives does.
- `pipelines/harvest.py` no longer lists each item's folder in OUT for images to reuse unless `--reuse` is given. On some
  object storage the listing took over a minute even for empty folders, so every item waited before its pages were
  fetched; only the items a stopped launch was in have anything to reuse. Without `--reuse` their pages are fetched
  again and the files overwritten. The flag changes the pipeline's hash: a resume into an OUT of an earlier launch
  needs `--new-pipeline`.
- How many proxies of a list a worker holds is the new HTTP-policy key `proxies_per_worker` (per host or at the root;
  also `HTTPFetcher`'s and `ProxyPool`'s parameter): `share` (the default) a fair share of the free ones, rebalanced
  as before, except that a worker claims at most 2 when it looks for proxies and grows to its share only by
  rebalancing, so the first workers no longer take the proxies of those still starting; `1` one proxy per worker, which
  sends every request through it and, when it is blocked or broken, releases it and claims another free one at once
  (useful with output on local disk or few proxies, with a worker per proxy); or a whole number `N`, up to N per
  worker, claimed one by one. Hosts that use one proxy list must set the same value. The default was `1` on main for a
  few hours and is `share` again: with one proxy per worker, using 250 proxies took 250 workers, and 250 workers
  writing to object storage hung in their listings of `OUT/images` (below); a run that wants one proxy per worker
  sets `proxies_per_worker: 1`.
- The default worker count of a pipeline without engines whose rate-limited hosts all go through proxies, on a local
  or Ray run, follows the proxies available (those in the file, less those blocked or broken in the broker for the
  run's hosts and those held by another run's live workers), at most one per task: sharing them fairly (`share`, the
  default) one worker per available proxy and at most one per CPU, where such a run kept one worker; with
  `proxies_per_worker` 1 or N one per available proxy divided by N (`ceil(available / N)`), not capped by the CPUs.
  With OUT on object storage (any fsspec protocol but a local one: `s3://`, `gs://`, `hf://`, `az://`, ...) the count
  stops at 64 (`linecaster.runtime.run.OBJECT_STORAGE_WORKERS`) in both modes: in one setup 250 workers writing to
  S3-compatible object storage hung where 64 ran cleanly. Give `--workers` for another count. The run states the
  count and why (`250 proxies available, OUT on object storage → 64 workers, a fair share each`). A host with rate
  limits and no proxy list keeps one worker; HF Jobs keep their rule (a worker is a Job).
- `linecaster.runtime.local.LocalExecutor`'s `note` may be a list of lines; `linecaster.runtime.run.rate_note`
  counts the proxies in use (`1 of 2 proxies in use (1 proxy per worker)`) when the workers hold fewer than the list.
- A worker process no longer claims the lowest free worker slot of its machine: it takes a handed-over slot first,
  then the k-th free slot (one without a valid slot lease claimed more than a minute before, so a stopped run's
  slots are passed over and its peers' are not), k its executor's worker index
  (`linecaster.broker.set_worker_index`, set by `LocalExecutor`, `RayExecutor` and `JobsExecutor`; else random), and
  probes upward from there, so slot numbers no longer say in which order the processes came. Code that starts brokers
  itself and expects `<machine>-0` first passes `Broker(..., worker_index=(0, 1))`.
- A broker's renew logs a lost claim race (two claims at once both believed they won) at INFO, `worker X lost a claim
  race for proxies/<id> to Y; it takes another`; the WARNING `... lease on proxies/<id> expired (no renew within the
  lease time); it gives it up` is only for a lease that really expired (its file gone or older than the lease time),
  which the worker now also gives up when nobody else has claimed the resource.
- Proxies are shared through the broker (`linecaster.broker`, [broker](docs/reference/broker.md)): `--proxy-blocks
  FOLDER` and an HTTP policy's root key `proxy_blocks` are gone; use `--broker PATH` and the root key `broker` (default
  `OUT/logs/broker`; runs pointed at one path share the proxies and their blocks). The old folder of block markers is
  not read; blocks found before are found again at the first request through each proxy. There is no alias.
- With a proxy list the rate limits (`--rate-limit`, an HTTP policy's `rate_limits` for a host through proxies) hold
  per proxy, not per worker: each proxy is used by one worker at a time, which spaces its requests through the proxy
  by the strictest limit. A server sees up to the proxies times the limits, whatever the worker count, so a limit
  meant for all proxies together is now too high by the proxy count: give the limit one IP may send. Direct
  connections keep the limits per worker.
- A host whose proxies are all blocked (or broken) no longer stops the run at once: its requests wait until a block
  ends or another worker gives a proxy back, up to the host's `max_pause` (6 h by default), and stop the run only when
  the first block ends later than that. A 429's `Retry-After` sets how long its proxy is blocked at the host, also
  when it is longer than `blacklist_ttl` (it was capped there).
- The extra `resilient-httpx` is gone: a proxy list needs only `linecaster[pybookget]`. Scripts that list
  `linecaster[...,resilient-httpx]` drop it (`pipelines/harvest.py` does), or their install fails on the unknown
  extra. `HTTPFetcher.proxies_in_rotation()` and `linecaster.net.http.proxy_rotation()` are
  `HTTPFetcher.proxy_counts()` and `proxy_counts()` (held, blocked, free); `HTTPFetcher`'s `proxy_blocks` and
  `default_proxy_blocks` are `broker` and `default_broker`; a request through proxies that used up its attempts raises
  `linecaster.net.http.MaxRetriesExceeded` (was resilient-httpx's, of the same name).
- A 429 pauses the worker that got it instead of stopping the run or failing the page: an HTTP policy has a new
  per-host key `pause_on` (statuses that pause the worker's requests to the host until the response's `Retry-After`
  has passed, then retry the request; default `[429]`) and `max_pause` (default 6 h in all since the host's last
  successful response; beyond it the run stops). A policy with `429` in `stop_on` is refused (`429 both in stop_on and
  pause_on`): move it to `pause_on` (`catalog.example.org: {direct: true, stop_on: [429, html]}` becomes
  `{direct: true, pause_on: [429], stop_on: [html]}`), or keep it in `stop_on` with `pause_on: []` to still stop the
  run on it; there is no alias. Without a policy the default applies as well: on a direct connection a 429 used to be
  retried per request by pybookget (each retry after the longer of its backoff and the `Retry-After`, at most 300 s,
  up to `max_retries`), the other requests going on meanwhile, and the page or resource failed with
  `HTTPStatusError` once its retries were used up; now the worker's requests to the host wait out the `Retry-After`
  (a minute doubling to an hour without one), the request is tried again without using up a retry, and the page does
  not fail. `http={"pause_on": []}` keeps the old behavior. Through a proxy list nothing changes: a 429 leaves that
  proxy out.
- `max_retries` (`http={"max_retries": ...}`, an HTTP policy's) counts retries after the first attempt, as its name
  says, where it counted attempts: `max_retries: n` now makes `n + 1` attempts, and `0` is a single attempt. The
  default is 4 (still 5 attempts). A setting written for the old meaning gets one attempt more; lower it by one to keep
  the old count. linecaster pins pybookget 1.2.0 (`45814da`), which counts this way too.
- `pp-doclayout-plus-l` without an edition resolves to edition 2, which orders the regions with XY-Cut++ instead of
  plain XY-cut. A run that must keep the old order names `pp-doclayout-plus-l@1`.
- `pipeline_sha256` leaves an in-process engine's `endpoint` and `timeout` options out (`ENGINE_OPERATIONAL`: where
  its service is). A derivative's run whose engine has an option of either name gets another hash: a resume into its
  folder needs `--new-pipeline`. No released recipe is affected.
- `linecaster.testing.check_engine` calls a page engine (recognition, unit `page`) with an empty transcription
  (no regions, no lines), not the sample layout's regions.
- `--rate-limit` holds per worker (process), not per task: the tasks a worker runs one after the other share one
  fetcher and its limits (`HTTPFetcher.shared`), where each task started its limits afresh. A server sees the workers
  running at once times the limits, as before; the run now states it before it starts (`run.rate_note`).
- `--tasks` and `--workers` default to an automatic choice (`linecaster.runtime.run.allocate`): a pipeline without
  engines (`pipelines/harvest.py`) runs tasks of about 1,000 pages (or 5 items) from its input, one worker with
  `--rate-limit`, one per CPU without; a pipeline with engines keeps one task, every task at once. Resuming a run
  started with the old default (`--tasks 1`) needs `--tasks 1`.
- http(s) requests have a deadline per attempt (`HTTP_DEFAULTS`: pybookget's `attempt_timeout=15` and
  `attempt_min_rate=50_000`, i.e. 15 s plus 1 s per 50 kB of Content-Length, counted after the rate limits): an
  attempt past it is cut and retried. A server that needs longer for a response without Content-Length needs
  `http={"attempt_timeout": None}` (or a longer one). linecaster pins pybookget `bf8eee1`, which has the setting.
- `--prefetch` and the readers' `prefetch=` argument are gone: `ManifestReader` and `ImageParquetReader` request
  `http(s)://` pages ahead in a window that sizes itself; drop the option. `linecaster.net.prefetched` takes
  `(entries, submit, cancel, future=, fetcher=)`.
- `ImageParquetReader` and `ManifestReader` item tables divide rows, not files, over the tasks; `ImageParquetReader`
  no longer splits a task's rows by datatrove's `ParquetReader.read_files_shard`, so `limit` and `skip` apply before
  anything is fetched, and no Parquet file is a `PipelineConfigError` (was datatrove's `RuntimeError`). A table
  no longer needs splitting into one file per task.

### Added

- Worker slots are claimed fast: processes started together (a local run's pool, Ray tasks, a multi-GPU Job's
  tasks) each take a different free slot (the k-th, k their `linecaster.broker.set_worker_index`), so they register
  in one claim each instead of racing for slot 0, then slot 1, ..., also when relaunched while a stopped run's slot
  leases are still valid; a run's first minutes no longer see early workers
  computing their share against the few registered so far. `linecaster.broker.survey_kind` lists who holds the
  resources of a kind (with their runs) and their live marks, from one listing.
- An extra `s3fs` for `s3://` paths in the `linecaster` command and code run in the project's environment (`uv sync --extra s3fs`, or `--all-extras`); the pipeline scripts bring their own. `linecaster broker` names a missing filesystem package in one line instead of a traceback.
- The broker (`linecaster.broker`, [broker](docs/reference/broker.md)): a shared folder, any `DataFolder`, through
  which workers across tasks, runs and machines agree on who holds which shared resource (leases, renewed within
  180 s, claims decided by listing) and what is unavailable until when (marks per scope). A worker is a slot of its
  machine that outlives its processes: on Ray the next task on a machine takes over the slot the last one handed over,
  with its leases. Proxies are its first kind (`linecaster.net.proxies.ProxyPool`): each proxy has one worker at a
  time, each worker its fair share (rebalanced as workers join and leave), a block is a mark seen by whoever claims
  the proxy next, without the 30-s polling of the proxy-blocks folder it replaces, and the rate limits hold per proxy.
  The console shows the proxies held, blocked and free.
- `linecaster broker status PATH [--json]`, `clean PATH [--leases] [--marks]` and `purge PATH`
  ([broker](docs/reference/broker.md#the-command)): what a broker's folder holds (workers, slots, per kind the
  resources held, free, blocked per scope, broken); removing what has expired (safe beside running workers), after a
  hard kill every heartbeat and lease (`--leases`: a relaunch gets slot 0 and the proxies at once instead of waiting
  up to 3 min for them to expire), every mark (`--marks`), or the whole layout (`purge`). Removing live files asks on
  a terminal and is refused without one (`--yes`, `--dry-run`). In code: `linecaster.broker.survey_all`, `clean` and
  `purge`.
- XY-Cut++ reading order (Liu, Li and Wei, arXiv:2504.10258) for layout models without one:
  `linecaster.data.geometry.xy_cut_plus_plus.xy_cut_plus_plus_order(boxes, labels, page_size)`, pure and
  deterministic, the paper's β, θ_v, τ_overlap, centering tolerance and edge weights as keyword arguments, its
  ambiguities resolved by the authors' Apache-2.0 implementation (NOTES.md, 2026-11-07). `paddlex.layout.v1` takes it
  with the new option `reading_order: xy-cut++` (default `xy-cut`, the plain XY-cut as before), and the new edition
  `pp-doclayout-plus-l@2` sets it. `place_unordered` keeps plain XY-cut.
- Nothing to size for a harvest: `pipelines/harvest.py --parquet TABLE ... OUT --rate-limit 150/60` reads any page
  table as it is, in tasks of about 1,000 pages, with one worker that keeps the rate limits busy.
  `linecaster.blocks.readers.tables` divides Parquet tables over tasks by rows in equal shards (by row group);
  `ImageParquetReader.auto_tasks()` and `ManifestReader.auto_tasks()` suggest a task count from the input.
- `ImageParquetReader` requests `http(s)://` images ahead, pages in the rows' order. `linecaster.net.prefetched`, the
  window both readers use, grows while the first request is out and none waits for the rate limits
  (`HTTPFetcher.waiting`), up to `MAX_AHEAD`, so one task keeps any rate limit busy.
- `HTTPFetcher.shared(**config)`: one fetcher per process and configuration, which the readers use, so the rate
  limits (and the window learned) hold across the tasks a worker runs one after the other; `close_shared()`.
- `--parquet` takes one `.parquet` file as well as a folder.
- Resources: `pipelines/harvest.py --items TABLE --item-key COL` fetches items' remote files as served
  (`ResourceReader`, `ResourceFilesWriter`, `ResourceRecordWriter`), from URL templates (`--resource KIND=URL` with
  `{item}`) or a resource table (`--url-key`, `--kind-key`, `--name-key`): raw copies at
  `OUT/<kind>/<item>/<name>.<ext>`, a fetch record each in `OUT/resources/<rank>.jsonl.gz`, one item per task,
  `--max-items`, reuse, rejects, `--retry-failed`. Each response is checked (XML, JSON, images; an HTML page where
  another format was expected fails and counts toward the breaker).
- The HTTP policy: `--http-policy FILE` (`linecaster.net.policy.HTTPPolicy`) gives the run's requests their settings
  from one YAML file, for every host at its root and per host under `hosts:` (an entry replaces the root's fields it
  names; the run's own options go between the two): rate limits, proxies or a direct connection, User-Agent, deadline,
  retries (`max_retries`), the proxy blocks folder (root only) and `stop_on` statuses (and `html`) that stop the run
  without a retry; each host's settings their own fetcher. Readers take it as `http_policy=`. For `--items` and `--parquet`. `RejectWriter` takes any unit.
- A failed fetch says what failed: retries used up through proxies raise `MaxRetriesExceeded` naming the last error
  (`after 5 attempts: HTTP 520`, `... ReadTimeout (no message)`), an empty pool `AllProxiesExhausted` with a message,
  and httpx's silent timeouts get one; and the fetch's record (attempts, `tries`, waits) goes with the exception into
  the failed page's trace (`linecaster.net.http.failed_fetch`), where it was dropped.
- Outages are waited out: each fetcher has a breaker (`linecaster.net.http.Breaker`), which also opens after as many
  server errors in a row as a request has retries; a request whose retries ran out in a pause waits it out and tries
  again (at most `BREAKER_WAITS` times), so a request alone no longer fails before the breaker sees the outage. When at least half of the
  attempts in the last minute (20 at least) got a server error (5xx), requests pause; a probe goes out after a minute,
  then after waits that double up to ten minutes, and the first answer that is not a server error ends the pause. The
  pages wait instead of failing, and the progress line says `paused: server errors`. Cloudflare's 520-524 are retried
  like 502-504 (pybookget `91d39e4`).
- With `--proxies` a server error is retried through another proxy without blacklisting the one it came through
  (resilient-httpx `blacklist_on={429}`, storytracer's fork 1.5.0 at `f706598`): only a 429, a timeout or a connection
  or proxy error counts against a proxy, so an outage no longer empties the pool.
- With `--proxies` (or a host's `proxies`), an HTML page where another format was expected is that proxy's block:
  the proxy is left out and the item goes on through the next one (`linecaster.net.http.ProxyBlocked`;
  `HTTPFetcher.submit(..., expect=)`), with no breaker pause. Without proxies such a page fails as before. The HTTP
  policy sets how long a blocked proxy is left out and after how many failures (`blacklist_ttl: 72h`,
  `blacklist_threshold`; durations in s, m, h or d). A host with no proxy left stops the run (`StopRequests`, a
  `ServerError`) naming when the first returns, where every following item failed with `AllProxiesExhausted`.
- The HTTP policy can name statuses besides 429 that leave the proxy they came through out (`blacklist_on: [403]`,
  resilient-httpx's `blacklist_on`); they are retried through the next proxy instead of failing the item.
- Proxy blocks are shared through a folder of markers (`--proxy-blocks FOLDER` or the HTTP policy's `proxy_blocks`,
  default `OUT/logs/proxy-blocks`;
  `linecaster.net.proxy_blocks`), as datatrove shares finished tasks: each block is a marker written once and never
  changed, and every fetcher reads a host's markers at its first request there and every 30 s after. Every worker in
  every deployment mode, and every later run pointed at the same folder, leaves the blocked proxies out; a restarted
  run no longer sends requests into the blocks it found. linecaster pins resilient-httpx 1.6.0 (storytracer's fork,
  `cdebe7d`, `block_proxy`).
- Through proxies, only a proxy's own failures leave it out: a block (a 429, a status in `blacklist_on`, an HTML block
  page) or a broken proxy (`PROXY_ERRORS`: a proxy error, no connection to it). A timeout, mostly a slow server, is
  retried through another proxy and leaves this one in, where it was left out for an hour (or a host's
  `blacklist_ttl`). A block no longer uses up one of the request's attempts, and the next proxy is tried without a
  backoff wait; the pool bounds the blocks. linecaster pins resilient-httpx 1.7.0 (storytracer's fork, `bc9de0a`:
  `blocks_count_as_attempts`, `block_exceptions`, `blacklist_on_exception`).
- `--on ray`: a pipeline without engines (`pipelines/harvest.py`) runs on datatrove's `RayPipelineExecutor`, so on
  CPU-only Ray workers (`--cpus-per-task`, `--mem-per-cpu-gb`); every single-stage pipeline asked for a GPU per task.
- A Ray run stops as a local one does (`linecaster.runtime.ray.RayExecutor`, also under `RayGPUExecutor`): an error
  that is not the pages' (a host's `stop_on`, a server, the configuration) in one task writes a stop marker to the
  logging folder (`stopped.json`), every later task ends before its pipeline starts, and the launch fails with that
  error. datatrove only ended the task and started the next, whose first request went straight into the block
  (a JSON API run sent about 990 requests into a host's 429 block that way). A launch with unfinished tasks fails too,
  where the Ray job ended as succeeded with "Only 8/1000 tasks completed".
- `--address` joins the Ray cluster it names (`linecaster.runtime.run.connect_ray`: `auto`, `HOST:6379`,
  `ray://HOST:10001`); it was read but not used, so a run only found a cluster started on its own machine.
- A task that fails no longer stops a local run with several workers (datatrove's pool stopped at the first
  exception, and the launch then hung): it is logged, the others go on, it runs again on the next launch, and the
  summary counts the unfinished tasks. Configuration, catalog and server errors, and 20 failed tasks in a row in one
  worker, still stop the run. `kill -USR1 <pid>` writes every thread's stack to the terminal.
- `--retry-failed` (local): finished tasks that left rejects run again; with `harvest.py` their images that are there
  are read back and only the failed pages fetched, and the task's rejects file is written anew.
- A proxy answered with a 429 or 503 whose `Retry-After` is shorter than the blacklist TTL (3600 s) is left out only
  that long (resilient-httpx's `blacklist_ttl_from_retry_after`, from storytracer's fork, pinned at `238582e` as
  resilient-httpx 1.4.0); everything else keeps 3600 s.
- `pipelines/harvest.py` runs one item per task (`task_per_item` of `ImageParquetReader` and `ManifestReader`): every
  item whole in its task, a task that fails costs one item. Items are grouped by their `--item-key` value, so a table
  whose item rows are apart still gives one task per item (`tables.item_runs`). Other pipelines keep their task
  sizes. A harvest run folder started with the 1,000-page tasks has another task count: run into a new folder.
- A resumed harvest does not fetch images again that an earlier launch wrote: `ImageParquetReader` and
  `ManifestReader` take `reuse_folder` (`harvest.py`: `OUT/images`), list an item's folder once when they reach it
  (`linecaster.blocks.readers.existing.ExistingImages`; names and sizes) and read a page whose file is there from
  the storage instead of fetching it from the source. Only pages of items whose task was interrupted are read back
  (with one item per task, at most one item per worker and restart), so storage egress stays small. Its record is
  complete (`sha256`, width, height) and says `image.extra.reused`; `ImageFilesWriter` leaves the file as it is; the
  reader counts it in `pages`, `media_size` (the bytes it read) and `reused`; the console counts it as done, apart
  from the downloads and their rate. Not with `--existing-ocr`. `ImageFilesWriter` writes local files as
  `<name>.part` and renames them when whole.
- The console's size on a restart starts with the finished tasks' images: their readers' `media_size` from
  datatrove's stats files (`linecaster.runtime.local.size_before`), read in batches in the background while the run
  starts (`size …` until then).
- `--proxies FILE`: http(s) requests through a list of proxies (one per line: a URL, or `host:port[:user:pass]` as
  Webshare lists them), with resilient-httpx (the extra `resilient-httpx`): each attempt through the next proxy, a
  proxy that fails an attempt left out for an hour (`PROXY_BLACKLIST_THRESHOLD` 1, `PROXY_BLACKLIST_TTL` 3600 s), the
  attempt retried through another. Each proxy's client is pybookget's, so the rate limits (shared by all proxies),
  the deadline per attempt and the trace records hold as without; retries follow pybookget's counts and waits, without
  `Retry-After`. The progress line shows the proxies in rotation; credentials are never logged, and the run record
  keeps the file's name, not its lines.
- `--user-agent TEXT` and `--random-user-agent` (a random browser User-Agent from pybookget's fake-useragent, a new
  one for each task, `HTTPFetcher.new_user_agent`) for every http(s) request. The default User-Agent is datatrove's,
  `HF-Research/1.0` (`linecaster.net.http.USER_AGENT`), where it was `linecaster (+https://github.com/storytracer/linecaster)`.
- The console of a local run (`linecaster.runtime.console`, `linecaster.runtime.local.LocalExecutor`): one line
  naming the pipeline, a live progress line for the whole run (pages of the total, rate, size, failed pages, task,
  time left), a line per finished task and a summary, in human units; a progress log line every 30 s off a terminal.
  datatrove's pipeline listing (with the builder's boundary steps) and stats blocks go only to the task logs. The
  completion markers are listed once per launch instead of looked up task by task. With several workers the worker
  processes report their counts to the console (a `multiprocess` manager's dict), and every worker's task lines show.
  On a terminal the progress line is pinned to the top row and everything else scrolls below it (a scroll region,
  `console.Pinned`), so log lines and output from worker processes or libraries never break it.
- `ImageParquetReader` and `ManifestReader` pass pages on as their http(s) requests finish, not in row order, so a
  slow or retried request delays only its own page (`prefetched(..., ordered=False)`); pages read without a request
  keep their order. Requests in flight are capped at the rate limits times the deadline per attempt
  (`HTTPFetcher.max_ahead`). In a 2,000-page smoke run the oldest request, being retried, held the window full
  of finished pages for minutes (94 pages/min against 150).
- Fetch records and traces carry each attempt's outcome (`tries`, the span attribute `http.tries`): a status for a
  response read whole, `<status>-cut` for one the deadline cut, `no-response` for a timeout or a connection error.
- `--max-pages N` (`--parquet`, IMAGES; `max_pages` of `ImageParquetReader` and `ImageFolderReader`): the first N pages
  of the input for the whole run, in the same automatic tasks, so a smoke test is the real setup stopped early
  (`--limit` counts per task).
- A response that trickles no longer holds a task: the deadline per attempt (above) cuts it and fetches it again,
  usually through another proxy exit. In a smoke run one such response took 150 s while the 199 pages behind it
  waited; the trace shows a cut attempt as `http.attempts` 2.

- Four more page readers, each run on a 60-page sample (NOTES.md): model entries `surya-ocr-2.5`, `indra-ocr`, `oxr-1.0`, `falcon-ocr` (Falcon OCR pinned at
  the revision its vendor image ships) and their presets `surya-ocr-2.5@1`, `indra-ocr@1`, `oxr-1.0@1`,
  `falcon-ocr@1` (step `recognition`, unit `page`).
- Page engines: `PageRecognizer` runs an engine whose unit is the page on the `InProcess` or `Served` backend (or a
  page engine's preset by name), besides a chat VLM on `Chat`. Engine packages `linecaster-indra`
  (`indra.recognition.v1`: the `indra-ocr` package on the CPU), `linecaster-surya` (`surya.recognition.v1`: the
  `surya-ocr` package's full-page path attached to vLLM) and `linecaster-services` (`falcon.recognition.v1`,
  `oxr.recognition.v1`: clients of Falcon-OCR's and OXR's page pipelines behind their own HTTP APIs).
- `ServiceServer` (servers): starts the service a page preset's `serve` block names, last in the pipeline: `vllm
  serve` on the fetched model pin, or a vendor image's entrypoint (`serve.server: vendor` with `command`, `health`,
  `weights_dir`, new optional fields of the preset schema), ready once its health URLs answer.
- `pipelines/transcribe_page.py` (`transcribe_page.v1`): a page engine per page, with the service its preset names
  unless `--recognition-endpoint` names a running one; `launch.py` runs a page engine's preset there.
- `linecaster.testing`: `FakePageEngine` (`fake.recognition.page.v1`) and `fake_service()`, an HTTP service on
  loopback answering given routes. `tests/test_page_engines_catalog.py` checks the page engines in the environment
  of `pipelines/transcribe_page.py`.
- Versioned docs: the docs workflow publishes the site with mike to the `gh-pages` branch, served by GitHub Pages:
  every release tag as version `<major>.<minor>` (`latest` the newest release, the default); `mike` joins the
  dependency group `docs`.
- `pytest-xdist` joins the dependency group `dev`: `uv run pytest -n auto` runs the tests on every core, as CI does;
  a plain `uv run pytest` stays serial. CI keeps uv's cache between runs.

### Changed

- The engine packages (`linecaster-kraken`, `-paddlex`, `-tesseract`, `-surya`, `-indra`, `-services`) 0.1.1 accept
  linecaster `>=0.1,<0.3`; the engine API only gained the optional `image_input`.
- The docs site publishes releases only; the reference for `main` is built in a checkout (`linecaster docs`, then
  `mkdocs serve`).

### Fixed

- The run's description of its HTTP policy includes the run's own `--rate-limit`, `--proxies` and
  `--random-user-agent`, which hold between the file's root and its hosts' entries; before, a file without rate limits
  read "no rate limit" although the options' limits applied.
- A blocked or broken proxy is marked in the broker and logged once per block: the requests already on their way
  through it come back blocked too and go on through another proxy without a mark, a message or a failure of their own
  (before, each rewrote the mark and logged the block again).
- `ServiceServer` notices a service that exits while it boots at once, instead of at its next look at the health
  URLs (every 2 s).
- A resumed harvest's listing of an item's folder in `OUT/images` (the images already written, to reuse) could hang
  forever on object storage, and with it the worker: with 250 workers writing to S3-compatible storage only 28 got
  to fetch. The readers now wait at most `linecaster.blocks.readers.existing.LISTING_TIMEOUT` (60 s) for it (fsspec
  is given the timeout too, so it cancels the listing on its IO loop); one that times out or fails is a WARNING
  (`listing <folder> for files to reuse took over 60 s; its pages are fetched again`) and a stat
  (`reuse_listing_timeouts`, `reuse_listing_errors`), and the item's pages are fetched again (their files are
  overwritten, which is safe).
- A page could fail with HTTP 520 during an outage the breaker had seen: when the request's last server error opened
  the breaker and another request's probe was answered (closing it) before that error got back to the fetch, the fetch
  found the breaker closed and gave up. It now tries again whenever the breaker opened during its attempts
  (`Breaker.openings`).
- The rate limits started afresh with every task (each made its own fetcher), so a worker's next task could
  send a whole window's requests at once; and `ImageParquetReader` never closed its fetcher, leaving a thread per
  task. The readers share one fetcher per process and configuration (`HTTPFetcher.shared`).
- `ImageParquetReader`: an image that cannot be read (an `http(s)` error after the retries, a missing file, bytes
  that are not an image) no longer fails the task. The page comes without image and with the error in
  `doc.metadata["errors"]` (`field` `image`, `raw_value` its URI), so the page records and rejects keep it and a
  rerun of the task does not fail on the same dead link again; the reader has an error budget (`max_page_errors`,
  set by `--max-page-errors`), so a server that is down still fails the task. `ImageFilesWriter` passes a page that
  carries errors and no image through without writing a file. A row with neither image bytes nor a path still fails
  the task.

## 0.1.0 (2026-11-06)

### Upgrade notes

The first release, after the refactoring of November 2026 in six phases; each phase's renames are listed
here, and all of them in one table at the end of these notes. There are no compatibility aliases: old imports, flags
and ids fail.

**Phase 1: layout and names**

- Packages: `linecaster.transcription`, `linecaster.page` → `linecaster.data` (data model) and `linecaster.formats`
  (ALTO, PAGE, hOCR; `formats.docling` was `linecaster.document`); `text.py`, `unicode.py`, `reflow.py`,
  `retyper.py` → `linecaster.text.variants`, `.unicode`, `.recomposition`, `.typography`; `images.py`, `plots.py` →
  `linecaster.images`; `run`, `jobs`, `ray_executor`, `provenance` → `linecaster.runtime.*` (`run.rows()` →
  `run.pages()`); `linecaster.models` → `linecaster.adapters`; `blocks/http.py` → `linecaster.net`; blocks by
  family under `linecaster.blocks.<family>` (old modules `filters`, `media`, `models`, `serve`, `texts`,
  `document`, `readers`, `writers` are gone); `specs/` → `docs/reference/`.
- Blocks: `PageStep` → `PageBlock`, `ModelStep` → `ModelBlock`, `WorkingImages` → `ImageConverter`, `AttachImage`
  → `ImageFetcher`, `LayoutStep` → `LayoutDetector`, `LinesStep` → `LineDetector`, `AssignLinesToRegions` →
  `LineAssigner`, `RecognitionStep` → `LineRecognizer`, `ChatRegionStep` → `RegionRecognizer`, `ChatPageStep` →
  `PageRecognizer`, `TablesStep` → `TableRecognizer`, `FormulasStep` → `FormulaRecognizer`, `NormalizeUnicode` →
  `UnicodeNormalizer`, `Typography` → `Typographer`, `ComposePage` → `Composer`, `ValidatePages` → `PageValidator`,
  `RejectSink` → `RejectWriter`, `RecipeStamp` → `RecipeStamper`, `ServeModels` → `ModelServer`, `ServeChatModel`
  → `ChatModelServer`, `PageRowReader` → `PageRecordReader`; writers: `PageFilesWriter` + `PageExportsWriter` →
  `PageFileWriter` (`text_fallback=False` is the old `PageExportsWriter`), `ItemExportsWriter` →
  `ItemDocumentWriter`, `ItemTextJsonlWriter` + `ItemTextFilesWriter` → `ItemTextWriter(format=...)`. Datatrove
  display names changed with them (stats and logs).
- Engines: `…Model` → `…Engine` (`KrakenRecognitionEngine`, `PaddleLayoutEngine`, ...); ids unchanged. Adapters:
  `ChatModel` → `ChatAdapter`, each VLM adapter `X` → `XAdapter`.
- Pipeline scripts: `transcribe_chain.py` → `transcribe_modular.py`; ids `chain.v1` → `transcribe_modular.v1`,
  `vlm.v1` → `transcribe_vlm.v1`, new `harvest.v1`, `bind.v1`.
- Flags: `--recognizer` → `--recognition`; `--vlm`, `--vlm-endpoint` → `--recognition`, `--recognition-endpoint`;
  `--texts` → `--item-texts`; `--exports DIR` → `--files DIR --formats md,txt,json --naming flat
  --suffix .paddle --furniture` (in today's terms); `--rows` → `--pages`.
- Stored output: the default transcription `ocr` → `ocr_new`; page records in `OUT/rows/` → `OUT/pages/`; item text
  fidelity `normalised` → `normalized`; typography measurement `levelled` → `leveled`. Page records written before
  phase 1 keep `ocr`; read them with `transcription="ocr"`.
- Catalog: no step `page` (page presets are step `recognition`, unit `page`, under `presets/recognition/`); entries
  are `<id>.yaml` with prose in `<id>.md`; YAML is read as YAML 1.2 with `ruamel.yaml` (replaces PyYAML); lock format
  `linecaster.lock/2`. Edition numbers are unchanged; 20 hashes were recomputed (the page presets and `squiddle@1`),
  so files stamped by a recipe carry the new hash; old hashes still resolve (`previous_sha256`).
- American spelling throughout (e.g. `normalize`, `NORMALIZE_MAP`, `quantize_confidence`, `COLORS`).

**Phase 2: contracts and the builder**

- Pipeline scripts check their pipeline before they launch: a pipeline whose contracts do not fit exits with code 2
  and lists every problem. Own blocks without a `contract()` pass unchecked.
- With `--tasks` over 1, a binder after the page blocks (`--item-texts`) cuts the run into two stages: page records
  in item shards (`OUT/pages/<shard>/`), then the item stage; their logs are `OUT/logs/pages/` and
  `OUT/logs/items/`. One stage logs to `OUT/logs/` as before.
- `--dry-run` prints the plan under `plan` and the Mermaid graph after the JSON.
- A page an in-process block fails on no longer fails the task: it carries the error (`doc.metadata["errors"]`:
  `block`, `step`, `preset`, `type`, `error`; served failures in the same shape, no longer `{step, error}`), later
  model blocks pass it on at once, and it is written to `OUT/rejects/<rank>.jsonl` and kept in the page records.
  More failures than `--max-page-errors` (1 % of a task's pages, counting at least 100) fail the task.
- `ImageConverter(output_folder, rejects_folder, ...)` → `ImageConverter(output_folder, ...)` and
  `PageValidator(rejects_folder, required, prefix)` → `PageValidator(required)`: they record why on the page and
  pass it on (no longer dropped); the `RejectWriter` (now a writer block, `RejectWriter(output_folder, prefix="")`,
  which the builder puts before the first writer of a run) writes the rejects. A derivative that used either adds
  a `RejectWriter` where it wants the file, or lets the builder add one.
- Library code raises `linecaster.errors` (`PipelineConfigError`, `CatalogError`, `PageError`, `ServerError`)
  instead of `SystemExit`, `ValueError`, `KeyError`, `RuntimeError` and `TypeError` for configuration, catalog,
  page and server errors (e.g. an unknown preset is a `CatalogError`, an unknown block option a
  `PipelineConfigError`); pipeline scripts raise `PipelineConfigError` from `pipeline()`.
- `runtime.jobs.dependencies(commit)` without a script raises; give the pipeline's script,
  `runtime.jobs.ENGINE_SCRIPT` (the modular pipeline's engines) or `engines=False` (linecaster alone).
- The run record's schema is `linecaster.run-record/1` (was `linecaster.run/1`): `pipeline` lists the stages with
  every block's `to_dict()` and contract (was a list of block entries; the separate `stages` is gone), and
  `pipeline_sha256` is new. A run into an OUT whose record has another `pipeline_sha256` (or none: a record from
  before) is refused unless `--new-pipeline`; another `--tasks` always is.
- Page records carry `schema: linecaster.page/1` in their row. Records without one (written before phase 1) are read
  with `ocr` as `ocr_new`, and a `pages/` folder without records is read from its sibling `rows/`: no
  `transcription="ocr"` needed any more.
- Engines load in `warm_up()` before the first page, not on it: a page's measured `seconds` no longer include
  loading; the load time is the block's `warm_up_seconds` stat. `ModelServer` and `ChatModelServer` start their
  servers in `warm_up()` (stat `warm_up_seconds`, was the `boot` time stat).
- `engine_spec(ref)` and `preset_models(models)` take `installed=True`; tests that replace `engine_spec` accept it.
- On HF Jobs the tasks log JSON lines (`LINECASTER_LOG_JSON=1`, `runtime.jobs.JobsExecutor`; the run record's
  executor is `JobsExecutor`).
- Every run is traced (OpenTelemetry, a new required dependency: `opentelemetry-api`, `-sdk`,
  `-exporter-otlp-proto-http`): `OUT/traces/` appears in every run folder, and a sampled page's record carries
  `metadata.trace_id`. Every stage with a run folder now has observers, so its pipeline has boundary steps.
- Observers: `on_task_end(error=None)` (was `on_task_end()`; an own observer adds the parameter), and new hooks
  `on_task_event`, `on_leave`, `environment()`. Stream blocks notify `request` (with a `carrier`) after `prepare`,
  and `done` with tokens and `finish_reason`; `PageRecognizer` notifies `prepare` once (was twice).

**Phase 3: rule-based steps, recomposition, binding**

- Text without geometry (lines without boxes, e.g. a delivered plain text): a paragraph now continues across a page
  break only after a division mark; before, the simple line flow joined such pages whenever the text did not end a
  sentence.
- `linecaster.blocks.writers.item_texts(doc, variants, transcription, token_counter)` renders an item record's text
  variants as datatrove documents, for derivatives writing them in a format of their own; `ItemTextWriter` uses it.
- `linecaster.catalog.schema.RULE_STEPS` lists the rule-based steps, to tell a recipe's rule-based slots from its
  model slots.
- Data model: `ModelInfo` → `StepInfo` (new field `engine`, the engine's code id, filled by the model blocks,
  `linecaster serve` and the chat adapters), `Transcription.model` → `Transcription.steps`, `ChatAdapter.model_info()`
  → `step_info()`. New: `Transcription.paragraphs` (`Paragraph`, `ParagraphRow`, `ParagraphRef`, `Decision`),
  `Line.normalized`, and the measurements vocabulary `linecaster.data.MEASUREMENTS` (the keys a step writes; an
  engine package in this repository adds a new key there first, a test checks it).
- Page records are `linecaster.page/2` (`steps` instead of `model`, `paragraphs`, `normalized`). `PageRecordReader`
  reads `linecaster.page/1` records and those from before phase 1 as `/2`; code that reads the JSON itself reads
  `steps`.
- The page files' step records (ALTO `processingStepSettings`, PAGE `Labels`, hOCR `linecaster-step-<n>`, METS agents)
  carry `engine` for steps an engine ran.
- Catalog: the steps `image`, `normalization`, `typography`, `recomposition`, `composition` with built-in engines in
  `linecaster.engines`, in-process only (`linecaster serve` refuses them); presets may name `by_script` strategies;
  `capabilities.unit` may be `item` and `produces` names parts (`PARTS`). `preset-1.json` gains them; no released
  hash changes. `engine_spec(ref, installed=True, served=False)` and `preset_models(models, installed=True,
  served=False)`: tests that replace `engine_spec` accept `served`.
- `regex` is a new core dependency (Unicode scripts).
- The rule-based blocks take a preset or an engine spec, with `options` over it: `Typographer()` →
  `Typographer("ratios@1")`; `Composer(text="reflow", sections=..., rtl=...)` → `Recomposer("unicode-recomposition@1",
  options={"rtl": ...})` + `Composer("docling-composition@1", options={"sections": ...})`, and `text="lines"` is a
  `Composer` without a `Recomposer` before it (the document is composed from paragraphs when there are, else from
  lines); `ImageConverter(output_folder, effort=80)` → `ImageConverter(output_folder, "working-image@1",
  options={"effort": 80})`. New blocks `Recomposer` (composition, `unit="page"|"item"`) and `CharacterNormalizer`
  (text); `Composer` also takes `unit="item"`.
- `DocumentBuilder(name, text=..., sections=..., rtl=..., stats=...)` → `DocumentBuilder(name, sections=...)`: it no
  longer recomposes, it composes a page's paragraphs when it has them (`add_page(..., page_id=...)` names the page for
  paragraphs continued across pages); `build_docling(...)` loses `text`, `rtl` and `stats`; `formats.docling.TEXT_MODES`
  is gone. In `linecaster.text.recomposition`, `join_paragraphs` → `join` (the joined text, the separator and the
  decision on the division mark), new `break_reason`, `kept_reason`, `mark_decision`, `Thresholds` (the geometric
  thresholds and the convention marks, parameters of `reflow_rows`, `Margins.of`, `continues`, ...); `Row.bbox` may
  be `None` (text only). `text.typography.retype` takes `ratios` (`Ratios`) and records no step (the engine does);
  `typography.SETTINGS` is gone.
- Page records and page files: with a recomposition (`--recomposition`, the squiddle recipe) the transcription
  carries its `paragraphs` (with their decisions); the typography step is recorded by its engine (name and engine `typography.ratios.v1`, preset
  `ratios@1` and its hash, every option as settings, `seconds` and `datetime`), and the recomposition and
  composition steps have step records of their own. The documents and their exports are unchanged.
- Binding: `BindItem` and `ItemTexts` are removed. `BindItem(text="reflow", sections=S)` → `Binder()` +
  `Recomposer("unicode-recomposition@1", unit="item")` + `Composer("docling-composition@1", unit="item",
  options={"sections": S})` (`text="lines"`: without the `Recomposer`); the item documents are the same, the item
  document's `metadata` is the item record plus `docling`, `region_of`, `item_id` (no `page_ids`, `pages`,
  `text_mode`, `sections`). `ItemTexts(variants=V, token_counter=F)` → `Binder()` + `Recomposer(...,
  unit="item")` + `CharacterNormalizer("latin-historic@1", unit="item")` + `ItemTextWriter(DIR, variants=V,
  token_counter=F)`: the writer renders the variants from the item record (one row per item and variant, the same
  columns). `ItemDocumentWriter` gains `by_format` (`<format>/<item>.<ext>`).
- The readable variants (`readable_txt`, `readable_md`) are made from the item's recomposition and normalization
  (`Paragraph.normalized`) instead of `text.variants`' own line flow, so they change (paragraph breaks, kept hyphens;
  NOTES.md has the comparison). `linecaster.text.variants`: `join_lines`, `page_blocks`, `item_blocks`, `continues`,
  `HYPHENS` and `SENTENCE_END` are gone; `variants(pages, page_ids=None)` needs recomposed, normalized pages;
  `body_blocks` and `Block.normalized` are new. The normalization engines also set each table cell's `normalized`.
- `pipelines/transcribe_modular.py`: `--text lines|reflow` → the slots `--typography`, `--recomposition`,
  `--normalization` and `--composition` (presets; an empty slot leaves the step out: `--text lines` is no
  `--recomposition`). Without a recipe the rule-based steps run only when picked (before: typography and
  composition always). `--item-texts` needs `--recomposition` and `--normalization` (the recipe `squiddle` has them).
  `--set` takes the rule-based steps too (`--set composition.sections=true`).
- `pipelines/bind.py` (`bind.v1`, now with recipes): Binder → item recomposition → normalization → item composition,
  texts in `OUT/texts/<variant>/` (JSONL; `--files` also one file per item there, was `OUT/files/<variant>/`) and
  item documents in `OUT/documents/<format>/`; slots `--recomposition`, `--normalization`, `--composition` (the new
  recipe `item-texts@1` fills them), `--variants`, `--formats`, `--furniture`, `--dividers`, `--no-texts`,
  `--no-documents`, `--set`.
- `squiddle@1` names the rule-based presets (`ratios@1`, `unicode-recomposition@1`, `latin-historic@1`,
  `docling-composition@1`) instead of the option `text: reflow`: a catalog migration, so its hash changed (files
  stamped by it carry the new one) and the lock's `previous_sha256` lists both earlier hashes (`previous_sha256` may
  now be a list, oldest first; `Resolved.previous_sha256` is a tuple).
- The builder carries the parts across a binder and a splitter (an item record holds its pages), apart from `image`
  and the item's `document`; the role `splitter` is new. `Recomposer`'s contract replaces `paragraphs` too (it makes
  them anew). `RecipeStamper` has unit `any` (it stamps the pages of item records).

**Phase 4: backends and families**

- VLMs are the `Chat` backend (`linecaster.backends.Chat(preset, endpoint=None, served_name=None, max_window=32,
  initial_window=4, read_timeout=600.0, api_key=None, headers=None, prefer="page")`): `PageRecognizer(spec,
  Served(endpoint, model=name, max_window=W, ...))` → `PageRecognizer(Chat(spec, endpoint, served_name=name,
  max_window=W, ...))`, the same for `RegionRecognizer(spec, backend, labels=..., pad=...)` →
  `RegionRecognizer(Chat(...), labels=..., pad=...)`; either also takes a chat preset's ref (`PageRecognizer(
  "dots-ocr")`: on the task's `ChatModelServer`, port 8000). The adapter is `block.adapter` (was `block.spec`), the
  served name `Chat.served_name` (was the `Served` backend's `model`). Without an endpoint `Chat` asks
  `http://127.0.0.1:8000/v1`. The page records are unchanged.
- The run record: a chat block's parameters are `backend` (`{"backend": "chat", "adapter", "preset",
  "preset_sha256", "model", "revision", "served_name", "endpoint", ...}`) instead of `spec` and a served `backend`;
  `pipeline_sha256` covers the adapter, preset edition and hash, model and revision (no longer the served name), so
  a run of `transcribe_vlm.py` into an OUT of before is refused unless `--new-pipeline`.
- `ModelBlock` streams for every served block, and a block names its requests with `_rows`, `_unit`, `_request`,
  `_parse` and `_done` (an own served block that overrode `_run_served` or `RegionRecognizer._run_regions` uses
  them). Model blocks also take a preset ref as their backend (`LayoutDetector("pp-doclayoutv3@1")`: in-process).
- `SingleRegionLayout` is removed: `SingleRegionLayout()` → `LayoutDetector("single-region@1")` (the built-in engine
  `layout.single-region.v1`; `label` and `region_id` are its options). The region is the same; the page now
  records a layout step for it (engine, preset, settings, `seconds`, `datetime`), which page files list too, and the
  block reads the page image instead of the record's size. `ModularTranscriber(lines, recognition)` needs its
  layout: `ModularTranscriber(lines, recognition, "single-region@1")`.
- `pipelines/transcribe_modular.py` needs `--layout` like `--lines` and `--recognition`: a run without one is
  `--layout single-region`. Presets of built-in engines stay in-process with `--backend served`
  (`runtime.run.engines`), and the pipelines' `serve` leaves them out.
- `ManifestReader(existing_ocr=True)` only fetches the library's OCR, as a document media with
  `metadata["format"]` (`alto`, `hocr`); its contract adds `transcription_file` (a new page-level part) instead of
  `ocr_original:*`. The `TranscriptionConverter` reads it into `ocr_original`: the builder puts one right after
  such a reader when no block reads the file, and `pipelines/harvest.py` has its own, so `OUT/ocr/` and the page
  records are as before. Its hash changes (a new block), so a harvest into an OUT of before needs `--new-pipeline`.
  A file that cannot be read is now the page's error (it goes to `rejects/`; before, the page went on without it
  and `ocr_failed` counted it); a failed download is still counted as `ocr_failed`. hOCR files that state another
  image size are scaled to the page image (before: read as they were).
- `PARTS` gains `transcription_file` (no released hash changes).
- A new extra, `[pypdfium2]`, for the `PdfReader`; the locks list it.

**Phase 5: docs**

- `linecaster catalog docs [--out docs/catalog] [--readme README.md]` → `linecaster docs [--out docs] [--readme
  README.md] [--check]`: `--out` is now the docs folder (the catalog's pages go to `<out>/catalog/`). It also writes
  the block pages, the README's block table (between `<!-- blocks:start -->` / `<!-- blocks:end -->`), the site's
  `docs/index.md` and `docs/changelog.md`, and `docs/llms.txt` / `docs/llms-full.txt`; `--check` writes nothing and
  exits with 1, naming each file that differs. `linecaster catalog` no longer has the action `docs`.
- Generated pages start with a comment saying so; their links to files outside `docs/` (sources, pipeline scripts,
  model cards) go to GitHub. The evidence tables have two more columns, Hardware and Backend.
- A new dependency group, `docs` (MkDocs and Material), not an extra: `uv run --group docs mkdocs build --strict`.
- `CLAUDE.md` holds rules only; what it described is in `docs/reference/architecture.md`, the data model and
  serialization pages.

**Phase 6: tests and engine hygiene**

- Contracts name the parts a block removes (`Contract.removes`, `parts_removed`; the run record's contracts and
  `schemas/run-record-1.json` have `removes`). `ImageConverter` without `keep_bytes` removes `image`: a pipeline in
  which a later block reads the image (without an `ImageFetcher` in between) no longer passes the builder's check;
  it failed on its first page before.
- `RegionRecognizer(pad=None)`: an explicit `pad` wins over the adapter's `region_pad`, which is the default (else
  8). Callers that passed `pad` with a preset that has a `region_pad` (`minicpm-ocr-1.0`: 0,
  `lightonocr-2-1b-regions`: 8) now get their `pad`. The run record names `pad: null` when none is given, so
  `pipeline_sha256` of a pipeline with a `RegionRecognizer` changes (no released recipe has one): resuming into an
  older run folder needs `--new-pipeline`.
- Engine packages are version 0.1.0 and depend on `linecaster>=0.0.1,<0.2`; they import from linecaster only
  `linecaster.data` and `linecaster.engines.api`. A derivative's own engine package should do the same.
- Tests: pytest runs with `--strict-markers`; `tests/conftest.py`'s `make_transcription` is
  `linecaster.testing.sample_transcription`.

**Every rename, old → new**

**Blocks**

| Old | New | Family | Phase |
|---|---|---|---|
| `PageStep` | `PageBlock` | base | 1 |
| `ModelStep` | `ModelBlock` | base | 1 |
| `WorkingImages` | `ImageConverter` (preset `working-image@1` in phase 3) | conversion | 1 |
| `AttachImage` | `ImageFetcher` | conversion | 1 |
| `LayoutStep` | `LayoutDetector` | layout | 1 |
| `SingleRegionLayout` | `LayoutDetector` with the engine `layout.single-region.v1` | layout | 4 |
| `LinesStep` | `LineDetector` | lines | 1 |
| `AssignLinesToRegions` | `LineAssigner` | lines | 1 |
| `RecognitionStep` | `LineRecognizer` | recognition | 1 |
| `ChatRegionStep` | `RegionRecognizer` (backend `chat` in phase 4) | recognition | 1 |
| `ChatPageStep` | `PageRecognizer` (backend `chat` in phase 4) | recognition | 1 |
| `TablesStep` | `TableRecognizer` | recognition | 1 |
| `FormulasStep` | `FormulaRecognizer` | recognition | 1 |
| — | `TranscriptionConverter` | conversion | 4 |
| `NormalizeUnicode` | `UnicodeNormalizer` | text | 1 |
| (inside `text.py`) | `CharacterNormalizer` | text | 3 |
| `Typography` | `Typographer` | composition | 1 |
| (inside `document.py`, `text.py`) | `Recomposer` | composition | 3 |
| `ComposePage` | `Composer` | composition | 1 |
| `BindItem`, `ItemTexts` | `Binder` (+ `Recomposer`, `Composer` at the item level, + item writers) | binding | 3 |
| — | `Splitter` | binding | 3 |
| `ValidatePages` | `PageValidator` | validation | 1 |
| `RejectSink` | `RejectWriter` | writers | 1 |
| `RecipeStamp` | `RecipeStamper` | validation | 1 |
| `ServeModels` | `ModelServer` | servers | 1 |
| `ServeChatModel` | `ChatModelServer` | servers | 1 |
| `PageFilesWriter`, `PageExportsWriter` | `PageFileWriter` | writers | 1 |
| `ItemExportsWriter` | `ItemDocumentWriter` | writers | 1 |
| `ItemTextJsonlWriter`, `ItemTextFilesWriter` | `ItemTextWriter` | writers | 1 |
| `PageRowReader` | `PageRecordReader` | readers | 1 |
| other readers, `PageJsonlWriter`, `PageParquetWriter`, `ImageFilesWriter` | unchanged | readers, writers | |
| — | `ModularTranscriber` (composite) | composites | 2 |
| — | `PdfReader` (skeleton) | readers | 4 |

**Engines, adapters**

| Old | New |
|---|---|
| `KrakenRecognitionModel`, `PaddleLayoutModel`, `PaddleLineModel`, `PaddleRecognitionModel`, `PaddleTableModel`, `PaddleFormulaModel`, `TesseractRecognitionModel` | `…Engine` (ids unchanged) |
| `linecaster.models` | `linecaster.adapters` |
| `ChatModel`, `ChatPreset` | `ChatAdapter`, `ChatPreset` |
| `ChandraOCR`, `DeepSeekOCR`, `Dots`, … (`ADAPTERS`) | `…Adapter`; `ADAPTERS` stays the one registry |

**Pipeline scripts, ids, slots, flags**

| Old | New |
|---|---|
| `pipelines/transcribe_chain.py`, id `chain.v1` | `pipelines/transcribe_modular.py`, id `transcribe_modular.v1` |
| `pipelines/transcribe_vlm.py`, id `vlm.v1` | id `transcribe_vlm.v1`; slot `vlm` → `recognition` |
| `pipelines/harvest.py`, no id | id `harvest.v1` |
| `pipelines/bind.py`, no id | id `bind.v1` |
| `--recognizer` | `--recognition` |
| `--vlm`, `--vlm-endpoint` | `--recognition`, `--recognition-endpoint` |
| `--text lines\|reflow` | `--recomposition PRESET` |
| `--texts DIR` | `--item-texts DIR` |
| `--files`, `--exports` | `--files` with every per-page format |
| `--rows DIR`, `OUT/rows/` | `--pages DIR`, `OUT/pages/` |

**Catalog**

| Old | New |
|---|---|
| `STEPS = layout, lines, recognition, tables, formulas, page` | `layout, lines, recognition, tables, formulas, image, normalization, typography, recomposition, composition` |
| `presets/page/` | `presets/recognition/` |
| `<id>.md` with YAML front matter | `<id>.yaml` + `<id>.md` |
| `models/<id>/model.md` | `models/<id>/model.yaml` + `model.md` |
| `catalog.lock` | lock format `linecaster.lock/2` |
| "component" (the umbrella word) | "catalog entry" |
| "catalog" | "catalog" |

**Data model**

| Old | New | Phase |
|---|---|---|
| `ModelInfo` | `StepInfo` | 3 |
| `Transcription.model` | `Transcription.steps` | 3 |
| — | `Transcription.paragraphs` (`Paragraph`) | 3 |
| `measurements` (free keys) | a fixed vocabulary | 3 |
| transcription name `ocr` | `ocr_new` | 1 |

**Modules**

| Old | New |
|---|---|
| `transcription/model.py`, `page.py`, `geometry/` | `data/transcription.py`, `data/page.py`, `data/geometry/` |
| `transcription/alto.py`, `pagexml.py`, `hocr.py`, `_xml.py`, `_provenance.py` | `formats/` |
| `document.py` (DoclingDocument building and exports) | `formats/docling.py` (exports); the building moves to `engines/composition.py` (phase 3) |
| `text.py`, `unicode.py`, `reflow.py`, `retyper.py` | `text/variants.py`, `text/unicode.py`, `text/recomposition.py`, `text/typography.py` |
| `images.py`, `plots.py` | `images/convert.py`, `images/plots.py` |
| `blocks/*.py` (17 flat modules) | `blocks/<family>/` |
| `blocks/http.py` | `net/http.py` |
| `backends/` | `backends/in_process.py`, `served.py`, `chat.py` |
| `models/` | `adapters/` |
| `run.py`, `jobs.py`, `ray_executor.py`, `provenance.py` | `runtime/` |
| — | `engines/` (built-in), `tracing/`, `testing/`, `runtime/builder.py` |
| `specs/` | `docs/reference/` |
| `tests/test_*.py` (flat) | `tests/` mirroring `src/linecaster/` |

**Terms in prose**

| Old | New |
|---|---|
| chain, the chain pipeline | the modular pipeline (`transcribe_modular`) |
| document assembly, reflow | composition, recomposition |
| text version | text variant |
| axes | dimensions |
| book (generic) | item |
| page row, record | page record |
| model (for a page preset, an engine class or an adapter) | page preset, engine, adapter |
| connector | reader |
| British spelling | American spelling |

### Added

- `linecaster.testing`: sample pages (`sample_page`, `sample_boxes`, `sample_png`, `sample_layout`,
  `sample_document`, `sample_documents`, `sample_transcription`); fake CPU engines (`FakeLayoutEngine`,
  `FakeLineEngine`, `FakeRecognitionEngine`, `FakeTableEngine`, `FakeFormulaEngine`), registered as
  `fake.<step>.v1` by `register_fakes()` (`catalog.registry.REGISTERED`); `fake_chat_server()` and `completion()`;
  the conformance checks `check_engine` and `check_block` (with `transcription_changes` and `page_changes`); the
  pytest markers and hooks (`linecaster.testing.markers`). Every built-in engine and every public block has a
  conformance test.
- `linecaster.engines.api`: the `Engine` protocol, `Capabilities`, `weights_of`, `hf_file`, `hf_snapshot`,
  `model_entry`.
- Markers `gpu`, `network`, `slow`, `parity`; `gpu` and `network` tests skip where the device or the network is
  missing.
- Tests of each engine package in `engines/<engine>/tests/` (conformance on the CPU, and on CUDA for kraken, and
  units), run with `uv run tests/test_engines_catalog.py engines/<engine>/tests`; the engine READMEs give the install
  and test commands.
- A missing engine's `CatalogError` names the engine package that provides it and the pipeline scripts that install
  it (`catalog.code.install_hint`).
- The CI workflow `.github/workflows/ci.yml` (CPU, no secrets): `uv sync --locked --all-extras`, the tests without `gpu`,
  `network` and `parity`, `linecaster docs --check`, `linecaster catalog verify`, the strict site build.
- `tests/integration/ray_data_spike.py`: the squiddle blocks through Ray Data (NOTES.md, 2026-11-06).

- The block pages (`docs/blocks/`): an index by family and a page per block with its contract, backends, catalog
  step and presets, where it comes in a pipeline, the pipeline scripts that use it, its options, behavior and
  example, all from code; blocks whose constructor needs arguments declare `docs_args` for them.
- The docstring standard (`docs/reference/conventions.md`, "Docstrings") and `tests/test_docstrings.py`: every
  public block, built-in engine, backend, serializer, `build`, `run_pages`, `runtime.run.main` and public catalog
  function has a summary line and `Args:` for its whole signature; examples for the serializers, `build`, `main` and
  the catalog functions.
- `docs/reference/architecture.md`, `docs/reference/compatibility.md` (what counts as a breaking change), READMEs
  for the engine packages, and the docs site (`mkdocs.yml`).
- Tests: the generated docs are current, and the README's "Your own pipeline" builds and checks.

- The `Chat` backend (`linecaster.backends.Chat`) for `PageRecognizer` and `RegionRecognizer`.
- `TranscriptionConverter(format="auto"|"alto"|"page"|"hocr"|"text", source="media"|"uri",
  transcription="ocr_original", uri_key=None)` (conversion): a library's own transcription delivered with the page,
  or named by a URI in its metadata, read at the page image's size.
- The engine `layout.single-region.v1` and its preset `single-region@1`.
- IIIF Collections (a skeleton): `ManifestReader` reads a collection entry as its manifests, one item each, one level
  deep (a collection in a collection raises `NotImplementedError`), with pybookget's `read_collection` (a pybookget
  that has it).
- `PdfReader(data_folder, paths_file=None, glob_pattern="**/*.pdf", dpi=300, ...)` (a skeleton, extra
  `[pypdfium2]`): one item per PDF, its pages rendered as lossless WebP; the text layer (`text_layer=True`) raises
  `NotImplementedError`.
- Block contracts (`contract()`, `Part`, `Contract`, `PARTS`), the builder (`linecaster.runtime.builder`: `build`,
  `Plan`, checks, branches with `when=`/`group=`, composites, stages, `run_pages`), observers
  (`linecaster.runtime.observers`), the composite `ModularTranscriber`, the error classes (`linecaster.errors`),
  partial runs (`--until`, `--after`, `--tap-after`), `--page IMAGE` and `linecaster page`;
  `docs/reference/pipelines.md`.
- `docs/reference/glossary.md` and `docs/reference/conventions.md`.
- `warm_up()` on every block and backend, with the observers' `on_warm_up(block, seconds)`; per-page failures,
  `RejectWriter` as a block, the error budget (`--max-page-errors`, `build(max_page_errors=...)`).
- `to_dict()` on every block, backend and chat adapter; the run record's pydantic model
  (`linecaster.runtime.record.RunRecord`, `schemas/run-record-1.json`); `provenance.functional_pipeline` and
  `pipeline_sha256`; `--new-pipeline`.
- The describe mode (`runtime.run.describe_script`, `describe_recipe`, `load_script`, `parse`); a recipe edition's
  expanded pipeline in the lock (`pipeline`, `pipeline_sha256`), checked by `catalog verify`; `catalog release
  --migrate-pipeline`. `squiddle@1` has its pipeline recorded.
- Secrets as references: `linecaster.runtime.secrets.EnvVar`; `Served(api_key=..., headers=...)`.
- `linecaster.runtime.logs` (JSON-lines task logs), `runtime.jobs.JobsExecutor`.
- Tracing (`linecaster.tracing`, `docs/reference/tracing.md`): task spans, page traces sampled by page id
  (`--trace-sample`, `build(trace_sample=...)`, default 0.01) plus every failed page, `OUT/traces/<rank>.jsonl.gz`
  (OTLP JSON lines) and OTLP/HTTP when the `OTEL_*` variables say so; served blocks send the page's `traceparent`
  in the request body and `linecaster serve` continues it (`--traces FILE`, `LINECASTER_TRACES`);
  `ChatModelServer` starts vLLM with `--otlp-traces-endpoint` when OTLP is configured; fetch spans from
  `net.http.HTTPFetcher` (`fetch_record`); `trace_id` and `span_id` on log records; `linecaster traces OUT [--by
  block|preset|task] [--slowest N] [--json]`.
- Rule-based engines (`linecaster.engines`): `image.webp-lossless.v1`, `normalization.latin-historic.v1`,
  `typography.ratios.v1`, `recomposition.unicode.v1`, `composition.docling.v1`, the engine protocol for page and
  item units, and dispatch by script (`ScriptDispatch`, `linecaster.engines.scripts`, `normalization.by-script.v1`,
  `recomposition.by-script.v1`, a preset's `by_script`); their pages in `docs/catalog/engines/`. Every threshold of
  the typography and the recomposition is an option (today's values the defaults). The recomposition makes
  `Transcription.paragraphs` with their rows and decisions (division marks removed and hyphens kept with the reason,
  paragraph breaks, continuations with their separator), continues paragraphs across regions and, recomposing an
  item, across pages (a page number between them does not close one), grows the item's lexicon page by page, and
  recomposes text-only transcriptions (a region one paragraph); `CharacterNormalizer` fills `Paragraph.normalized`
  too.
- Presets of the rule-based steps, edition 1: `working-image`, `latin-historic`, `ratios`, `unicode-recomposition`,
  `docling-composition`; `pipelines/transcribe_modular.py` runs `ratios@1`, `unicode-recomposition@1` (with `--text
  reflow`) and `docling-composition@1`.
- Item records in a stream (`linecaster.blocks.base.item`: `doc.metadata["item"]`, the pages in order) for the
  item-unit `Recomposer`, `CharacterNormalizer` and `Composer`; `Binder` (pages → item records) and `Splitter` (item
  records → pages, with what the item-level steps added); the recipe `item-texts@1` (`bind.v1`).

### Fixed

- `PageRecordReader(fetch_images=True)`, `ImageFetcher` and `ImageConverter` dropped the fragment of
  `page.image.uri` and fetched the whole file: for a `PdfReader` page (`file.pdf#page=n`) the PDF, for an
  `ImageParquetReader` row with embedded bytes the Parquet file. A PDF page is now rendered as `PdfReader` renders it
  (at the record's `metadata["pdf"]["dpi"]`), a Parquet row's image read (columns `id` and `image`), and any other
  fragment is the page's error (field `image`), never the wrong bytes (`linecaster.blocks.readers.fragments`).
- `ImageConverter` without `keep_bytes` declared only `metadata` replaced although the page leaves without its image
  bytes: its contract now removes `image`, so the builder no longer treats the image as available after it.
- `ImageFilesWriter` rewrites `page.image.uri` and `extra` (to name the copy) without declaring it: its contract now
  replaces `metadata`.
- `RegionRecognizer` replaces the transcription's earlier lines but declared `lines` only as added: its contract now
  replaces `lines` and `text`, so it may follow a line step.
- `RegionRecognizer` ignored an explicit `pad` when the adapter has a `region_pad`.
- `RegionRecognizer` failed the task on a page without image bytes; the page now carries the error (found by
  `check_block`).
- `PageValidator(required=("image",))` declared that it reads the image bytes, although it checks the page record's
  `image` entry: a page field is now read as `metadata`, so the validator may follow an `ImageConverter` that
  removes the bytes.

- `PageParquetWriter` writes a fixed schema: datatrove took a file's columns from its first row, so a page's
  `errors` were dropped when the first page of a file had none. Page records in Parquet now always have an `errors`
  column (null without errors).
- Tracing holds no page documents: a page a block drops no longer stays in memory, with its image, until the task
  ends; its trace ends when the next page enters that block.
- A sampled page's `metadata.trace_id` is derived from the run and the page id, so a rerun of a run writes the same
  page records.
- `runtime.jobs.dependencies()` reads the pipeline script and its lock as they are at the commit the Jobs install,
  not as the checkout holds them (with a warning when the commit is not in the checkout).
