# NOTES

## micromamba from its conda package: its GitHub release files were uploaded again (2026-12-21; an x86_64 machine with 14 cores)

- **What happened**: `linecaster toolchains install texlive-imagemagick-ghostscript` failed on fresh machines: the
  file at micromamba's GitHub release `2.10.0-0` (`micromamba-linux-64`) had another SHA-256 than the entry's pin.
  Every file of that release (all platforms, the `.tar.bz2` and `.sha256` files too) carried a new upload time,
  some weeks after the release was published; size and release name were unchanged.
- **What the new files are**: conda-forge's package `micromamba-2.10.0-0.tar.bz2` (linux-64 and linux-aarch64, the
  SHA-256 its index states, uploaded the day the release was published) holds a `bin/micromamba` whose SHA-256 is
  exactly the old pin on both platforms. The new GitHub files are that program with conda's binary prefix
  replacement applied (the build's placeholder prefix replaced by `/opt/micromamba-unrelocated-prefix` in each
  string that holds it, padded with NULs): doing that replacement on the package's program reproduces the new
  GitHub files byte for byte on both platforms. The old pinned files were the unrelocated program. So the
  re-upload changed only the prefix strings, and nothing else of the program.
- **Decision**: pin the conda package (the channel's index is the publisher's own statement of the hash, and a
  package file is not replaced once uploaded; a new build gets a new build number) and take only `bin/micromamba`
  from it. The program run is the one run before, so no score changes; the toolchain's hash and that of the scorer
  requiring it change because the entry changed.
- **Checked**: the real installation (`LINECASTER_TEST_TOOLCHAIN_INSTALL=1`) from an empty cache on x86_64, the
  tests of the toolchain. Not tried on an aarch64 machine (the aarch64 program was checked byte for byte the same
  way, not installed).

## Scoring names its measures: exact scorer ids, measures, the new formats (2026-12-21; an x86_64 machine with 14 cores)

- **Decided by the maintainer:** ids say who defines a measure first and name the computing code only where it is
  outside code (`ocrd-cer`, `ocrd-cer-dinglehopper`); no entry is called by a bare measure's name. A benchmark binds
  names of its own to exact ids (`measures`), and there is no default scoring: the standard recipe
  (`ocrd-pubtabnet-omnidocbench`) is named or not used. `ocrd-cer` and `ocrd-wer` report the conventional rate
  (errors over the reference's length) as their main rate and OCR-D's normalized form (errors over errors and correct
  units) as `normalized`. The term is "measure".
- **No number changed.** The 500 pages of the profile above, scored by the branch for two systems (a
  vision-language model and an existing OCR imported from hOCR), against the rows linecaster 0.18.3 wrote: 3,500
  page rows and 896 element rows each, every cell equal but the names, versions and the hash of `ocrd-cer`; the
  evidence's 42 shared metrics equal, intervals included; the six `cer_normalized_*` columns added. The benchmark
  was a `benchmark/3` file, read through the upgrade. On fixtures, the frozen tests hold every value, rate and page
  measure of 0.18.3 and the hashes of the one-rate scorers.
- **Time:** 41 s and 44 s for the 500 pages on one core (about 110% CPU, the machine lightly loaded), where 0.18.3
  took 43 and 53 minutes for the 17,248 pages of the full benchmark, mostly in uniseg. Not measured on the full
  benchmark yet.
- **Decided by the maintainer: both word rules.** `ocrd-wer` cuts words as the specification does (the runs between
  whitespace without leading and trailing punctuation; `e-mail` is one word), and `ocrd-wer-uax29` as
  `ocrd-bag-of-words` does (UAX #29; two). The specification names Unicode's word boundaries for the punctuation it
  strips; here punctuation is Unicode's general category P. It gives no worked example of WER.
- **The word recall's code is pinned to the tag its board asks a score to cite** (`board-2026-12-15`), by the
  maintainer's decision; its scoring code is that of the tag pinned before.
- **Chosen without a decision:** one-rate entries keep their rate keys, so their hashes stay; `sources` on rules is
  optional and an entry without it is shown as linecaster's own rule; the versions of `regex`, `rapidfuzz` and
  `uniseg` go into evidence (and its comparability), not into settings.
- **An independent review** of the branch found where a scoring trusted its inputs: colliding columns, rows of
  another scorer summarized as the benchmark's, old ids in current formats, comparability blind to the main rate and
  to the order of measures. Each is refused or keyed now, with a test.

## Grapheme clusters by `regex`, not uniseg (2026-12-21; an x86_64 machine with 14 cores)

Scoring one run of 17,000 pages on one benchmark (five scorers, three lanes, two texts) took 53 minutes on one core.
A profile of 500 of its pages: 59% in uniseg's grapheme and word cutters (49% under `units` for the character error
rate, 10% under the word summaries), 17% in the block matching, 17% in copies of records, 6% in TEDS, under 1% in
the edit distance itself. The ASCII shortcut of `units` rarely applied: a page with one curly quote or dash went
through uniseg whole.

- **Decided by the maintainer: `regex`'s `\X`, and the measure is cited by OCR-D's evaluation specification**
  (a character is a grapheme cluster), not by a tool that implements it. PyICU was considered and left out: ICU is
  the Unicode Consortium's library, but the wrapper has no binary wheels and cuts by the machine's ICU version,
  which a lock file cannot pin. On the text of 3,000 ground-truth pages (4.2 million code
  points, 1,759 pages not pure ASCII) it cut the same clusters as uniseg 0.10.1 on every page, in 1.2 s against
  112 s.
- **The known difference.** A consonant stacked with a virama or coeng in Myanmar, Khmer and Balinese is one
  cluster for `regex` and two for uniseg 0.10.1 (Unicode 16.0.0 data); a Devanagari conjunct is one for both. The
  test pins it. The hosted dinglehopper scorer keeps its own uniseg pin, so `cer` and `dinglehopper-cer` differ
  on such text; on the package's fixtures they give the same counts.
- **Considered:** cutting only the non-ASCII stretches with uniseg (no score can change; needs care at the
  borders, a first sketch got CR LF wrong). Not taken: one cutter is simpler.
- **The catalog follows.** `cer` is a `definition` of the specification; the kind's description and
  `catalog verify` now allow a definition where code exists but the measure is tied to its source by decision, and a
  chain of optimizations (`element-cer`, `formula-cer`) to end at one. The dinglehopper scorer package stays, as
  its own measures and the only word error rate; its test of the two rates on the fixtures is a record of where
  they agree, no requirement.
- **Left as it is:** the `uax29` word tokenizer (uniseg's word boundaries with linecaster's property hook), about
  a tenth of the time.

Measurements, decisions and open questions, newest first.

## OXR-1.0 without its makers' image: their pipeline in an engine, vLLM started by the task (2026-12-21; an x86_64 machine with a 20 GB Ada GPU)

- **Asked by the maintainer**: `oxr-1.0` served as the other page engines are (free ports, any image with uv,
  several tasks to a machine), with everything that shapes the text left the makers'. Until now the preset ran
  the makers' Docker image and its entrypoint, with fixed ports, one task a machine.
- **What the image runs** (`docker/Dockerfile.allinone` and its entrypoint at commit c1a1dcb3), each in a Python
  environment of its own: vLLM 0.25.1 with the model's plugin on port 8080 (`--trust-remote-code`, the model's
  chat template, `--dtype bfloat16`, `--max-model-len 16384`, the Triton attention backend, `--max-num-seqs 16`,
  `--gpu-memory-utilization 0.70`); the D-FINE layout service on 8081 (FP16, a CUDA graph); the pipeline's API on
  8000, which calls the other two.
- **The port.** The pipeline is the makers' package (`somark-oxr`, installed from the repository's archive at the
  commit; it is not on PyPI), called as their API's route calls it for an upload without options. Their layout
  service runs in the engine's process, behind their own client over an in-process HTTP transport. vLLM 0.25.1 is
  built by uv with `transformers==5.13.1` and the plugin from the model pin's `plugins/vllm`, started by the task
  on a free port with the makers' flags. Nothing of the makers' code is patched; three settings are set (the two
  addresses and the served model's name), and one function is replaced: the one that writes a picture's crop to
  `outputs/` and links it, by one that writes the same link and no file.
- **Why the layout code is fetched.** The layout service (`services/layout_analyze/dfine_la`) is outside the
  makers' installable package, and the OXR License adds terms to Apache-2.0 (redistribution carries them), so
  the repository holds none of their code. The engine fetches that folder from the commit's archive when it first
  loads and uses it only if its git tree id is the pinned one.
- **Two of the makers' pins are not kept** in the pipeline's environment: numpy 1.26.4 (linecaster needs 2; the
  lock has 2.5.5) and pydantic 2.11.10 (linecaster's records need 2.12: `exclude_if`; the lock has 2.14.4). The
  layout service's raw answers (300 candidates a page: labels, boxes, scores) from the engine's process and from
  the image's service, on the same GPU, were bit-identical on six pages, and from run to run.
  linecaster's own `pydantic>=2.10` is lower than what its records need; not changed here.
- **The server's environment** as uv builds it against the image's: 193 packages in both, 177 at the same
  version, among them torch 2.11.0, torchvision 0.26.0, transformers 5.13.1, triton 3.6.0, tokenizers and the
  plugin. The 16 others: numpy 2.3.5 for 2.2.6, two CUDA compiler packages, OpenTelemetry and protobuf,
  prometheus-client, sentry-sdk, rich-toolkit, fastapi-cloud-cli. The image also has `flashinfer-jit-cache`;
  linecaster starts vLLM with `VLLM_USE_FLASHINFER_SAMPLER=0`.
- **The check, output against output** (no ground truth): 220 page scans of printed books and journals, chosen
  from the records of an earlier run of the image for their tables (70), formulas (50), pictures (20) and rare
  block types (20), with 40 drawn at random and 20 others. On this machine: the image in a container, read
  through `oxr.recognition.v1`, and the port twice. Every run read all 220 without a failed page.

  | Compared | Scans | Markdown identical | Edit distance, share of characters (pooled) | Boxes, types and order |
  |---|---|---|---|---|
  | image, port (first run) | 220 | 186 | 0.35 % | equal on 220 |
  | image, port (second run) | 220 | 190 | 0.21 % | equal on 220 |
  | port, port | 220 | 190 | 0.27 % | equal on 220 |
  | image, image (another start; a run stopped at 45) | 45 | 34 | 0.40 % | equal on 45 |
  | image here, image on A100 GPUs (the earlier run) | 220 | 162 | 2.01 % | other blocks or moved boxes on 19, no page's boxes exactly equal |
  | port here (second run), the same earlier run | 220 | 159 | 1.96 % | the same |

  The port differs from the image as the image differs from itself. In the second run against the image: tables
  58 of 70 identical, formulas 43 of 50, pictures 19 of 20, rare types 17 of 20, random 38 of 40; of the 30 that
  differ, 24 by less than 1 % of their characters, 5 by 1 to 10 %, one by 10 % (a long table of numbers whose
  cells drift, which differs by 20 % between the port's own two runs). What differs is the model's text inside
  equal boxes: the number of dots in a row of leaders, `\text` for `\mathrm` in a formula, a cell boundary in a
  table, a quotation mark.
- **Why no two runs agree.** vLLM at temperature 0 is not batch-invariant (the entry of 2026-12-18), and the
  pipeline sends a page's regions up to 16 at a time, so the batches differ with timing. One page read three
  times in one unchanged server gave different text on 3 of 6 pages. `VLLM_BATCH_INVARIANT=1` was not tried.
- **Across GPU models the difference is larger**, for the image as for the port: against the A100 run the layout
  model's boxes differ a little on every page, which moves a block over a threshold on some (other
  blocks on 14 of 220, a moved box on 5), and a table found with another box is read as another table (the
  largest difference, 86 % of a page, is one extra text block inside a table).
- **Time.** The pipeline's own time per scan (`oxr__processing_ms`): image mean 4.65 s, median 3.07 s; port
  4.69 s and 3.11 s, both with the machine's CPUs under 30 % busy. The first port run, with the CPUs over 90 %
  busy with other work, took 5.71 s and 4.20 s: decoding, cropping and vLLM's image preprocessing are CPU work.
  The engine's whole call: 5.00 s a scan (image through its API: 5.45 s). On the A100s the same 220 took
  2.88 s. 220 scans in 18 min 50 s with the servers' start (about 1.5 min; the server environment is built in
  17 s once its wheels are cached). Decoding the page takes 0.04 to 0.2 s, the layout 0.1 to 0.5 s, the rest is
  the model.
- **GPU memory: the share does not bound vLLM's process.** At start the process holds the share plus about
  2.2 GB (7.2 GB at 0.24, 8.4 GB at 0.30, 9.4 GB at 0.35). While it reads it grew to 13.0 to 13.9 GB at shares
  0.35, 0.45 and 0.5 alike, in the image as in the port: to what the GPU had free (another process held 5 GB).
  torch's `garbage_collection_threshold` did not hold it. `PYTORCH_CUDA_ALLOC_CONF=per_process_memory_fraction:0.48`
  in the run's environment did: 9.6 GB at share 0.30 over the 220 scans, and 7.8 GB at share 0.24 with 0.38 over
  60 scans, no failed page, the same speed, outputs within the variation above. So the growth is not needed.
  The engine server with the layout model takes 0.6 GB, the pipeline's process 0.16 GB. The smallest share that
  starts on 20 GB is about 0.235 (the cache for one request of 16,384 tokens). linecaster sets no allocator
  limit; whether it should for the servers it starts is open.
- **Two tasks on one GPU: not shown.** A task needs 8.5 GB at the least (7.8 + 0.6 + 0.16), two 17.1 GB, and
  15.4 GB were free. That each task reserves its own two ports and its engine is told its own vLLM is tested
  (`tests/execution/test_gpu_jobs.py`).
- **A killed task left its vLLM running**, with 13 GB of the GPU: `VendorServer` started its server outside
  `linecaster.guard` (every page engine that attaches to vLLM). It starts under the guard now;
  a task ended with SIGTERM took its vLLM and its engine server with it within 15 s. The guard itself aborted at
  exit when its command ended by itself (a thread inside `sys.stdin`'s read), so the command's exit code was
  lost; it reads the descriptor now.
- **torch.** The engine's environment names torch 2.11.0 and torchvision 0.26.0, the builds the makers' layout
  service is pinned to (`TORCH` in `tests/test_scripts.py`).
- **Not validated**: an aarch64 machine; Ray; a Job; two tasks on one GPU; pages of code or chemistry (the sample
  had none); the preset's own share of 0.70 (every run here named a smaller one); a machine that cannot reach
  github.com when the engine first loads.

## Ten tasks of a page engine on one machine shared vLLM's port (2026-12-19; an x86_64 machine with ten 40 GB A100 GPUs)

- **What ran.** Ten tasks at once under Ray, one GPU each, 4,000 pages, linecaster 0.18.1, for each of 18 systems.
  The chat presets, whose `VLMServer` reserves a free port, ran all ten tasks apart. The three page engines that
  attach to vLLM through `VendorServer` did not: every task started `vllm serve --port 8000`.
- **What happened.** No server failed to start: vLLM binds with port reuse, so ten servers listened on one port and
  the kernel spread each task's connections over all ten. While all ran this was invisible, the servers being
  started alike. When the first tasks finished and stopped their servers, requests of the tasks still reading
  met a server that was shutting down (`cannot schedule new futures after shutdown`) or gone (connection
  errors): one of ten PaddleOCR-VL tasks and three of ten Surya tasks ended over the page error budget
  (4 failed pages of about 400 each); GLM-OCR's ten completed.
- **Decision.** `VendorServer` reserves a free port for vLLM like `VLMServer`, and the task's engine server is
  told the address. The timings of those three systems in that run are not used: a task's requests were not
  served by its own GPU.
- **Not validated here.** The same run on an aarch64 machine; a vendor's service image is unchanged (fixed
  ports, one task a machine).
- **A resumed launch reported its own finished tasks as unfinished.** A run of ten tasks with two left, resumed
  into a bucket: both tasks read their pages and wrote their markers, and the launch ended with "2 of 10 tasks
  did not finish". The bucket's file system keeps a folder's listing once read: listed in one process, a file
  added by another, listed again, the first listing came back; after `invalidate_cache()` the new file was there
  (probed with two processes on a bucket folder). The launch now forgets the cached listings before it counts.

## Judgments: decisions behind the judge, the review sample and the estimates (2026-12-18; an x86_64 machine with a 20 GB Ada GPU)

- **Both orders for two sides, inconsistent answers `cannot_tell`.** A judge comparing two texts prefers a
  position; a random order per item only spreads that bias over the rates, asking both orders exposes it, item by
  item, and an answer that changes with the order is no verdict. The cost is two requests per item.
- **Structured outputs and explicit sampling.** The reply is held to the verdicts' numbers by vLLM's
  `structured_outputs` (its older `guided_*` fields are gone); temperature, top-p, top-k, seed and the cap are sent
  with every request, so a server's or a model's `generation_config` defaults never apply.
- **Probabilities over the verdicts only.** The answer token's `top_logprobs` are read for each verdict's number and
  renormalized over them; what the top list does not cover is recorded. vLLM reports log-probabilities before the
  structured-output mask (its default `raw_logprobs` mode), so they are the model's preference, not the mask's.
- **Determinism.** vLLM at temperature 0 is not batch-invariant: the same request can answer differently in another
  batch unless the server runs with `VLLM_BATCH_INVARIANT=1` (slower). The cache by request hash makes a rerun
  return the recorded answers; a fresh run on another server is reproducible only up to that.
- **Strata by the judge's verdict, disagreements first; blind review for estimates.** Correcting the judge needs
  people's verdicts where the judge is likely wrong and in proportion elsewhere: half proportional, half Neyman with
  the judge's confidence as the spread, at least 30 a stratum or all it has (Fisch et al. 2024's stratified PPI;
  the floor follows the usual rule for a stratum's variance estimate). Reviewing in check mode anchors people on the
  verdicts shown, so check mode is triage and blind mode measures.
- **PPI++ per stratum, with lambda per stratum** (Angelopoulos, Duchi and Zrnic 2023), held to [0, 1]; intervals by
  a cluster bootstrap (titles: errors of one book are not independent) beside the design-based normal interval.
  `ppi_py` is not a dependency; the estimate is checked by hand-computed examples and a coverage simulation in the
  tests.
- **Agreement with Gwet's AC1 beside Cohen's kappa.** Kappa falls where one verdict is rare however often the
  annotators agree; AC1's chance term does not. Krippendorff's alpha takes any number of annotators and missing
  verdicts.
- **Formats.** One record for models' and people's verdicts (the data model's annotator kinds), with the semantic
  value and the order shown; W3C Web Annotation for interchange, Label Studio as the editor most annotation teams
  run, Argilla as a lossy export (one suggestion per question).
- **Planned, not built: controls.** Items with a known answer planted in a judge's run (a modernized spelling
  against the print) would measure its fluency bias directly; the format has room for them (`meta`), the sampling
  does not yet treat them apart.

## Truth checks: how they fit, and why (2026-12-18; an x86_64 machine with a 20 GB Ada GPU)

Decisions of the design, each with its reason:

- **Two stages, the model's and the checks'.** The decision model runs as a tagger on the ground truth's
  transcription (the existing `Tagger` and `tagging.decision.v1`, a new preset); its probabilities stay in the page
  record as raw output. The checks are a function of page records only, run by a noun's action, without a model.
  Thresholds then change without asking the model again, and the model's answers are evidence beside the people's
  text, never an edit of it.
- **Every check is bounds on named signals, as data.** One shape covers the model's checks, the rules against a
  reference transcription, the comparison of the model's view of the page with the structure the ground truth
  records, and markup patterns; a downstream project writes its own policy (other thresholds, `exclude` where it
  decides so) as a file of the same format, recorded by hash like the catalog's. The catalog's check set flags for
  review only: what a dataset counts as its ground truth is that project's choice.
- **The rules against the reference are generic.** They name no source: words of the ground truth against words of
  another reading of the page (the delivered OCR), a page at the edge of its item's ground truth. A source's
  conventions would go into a conventions entry; none was needed.
- **The decision server's own route** (`api: systemone`): flide is the server the model's card recommends and
  calibrates the probability itself; a request still carries one page. The questions about the page are asked of
  the page alone, so that what a page holds (a table, a figure) is not judged from its transcription.
- **An extension of `ground-truth check`, not a new verb.** Checking a ground truth is what that command does; the
  checks read page records and write a report and files, as `ground-truth profile` does. The model stage is a
  pipeline with the `Tagger`; the `transcribe` template has no tagging slot yet, so it runs through the Python API.
- **Not yet validated**: an OpenAI-compatible server for `ocr-decision-0.8b-truth` (`api: chat`), and the aarch64
  machine. On the x86_64 machine, the stage's probabilities for `extra` and `omission` match those of the model
  card's own client code against the same server within 0.02 on 1,891 pages of a public wiki's ground truth.

## Handover: HF Jobs fixes for Nemotron 3.5 Parse and Granite Docling (2026-12-16)

- **Branch `nemotron-jobs`**: released as 0.17.4 (merged into `main`, tagged). `nemotron-3.5-parse`'s adapter
  declares that its setup installs into its server (`setup_installs`), so `--server-env auto` builds its server with
  uv everywhere, a Job's image included; that build and the setup script run without uv's resolve settings
  (`UV_OVERRIDE` and the like). Tested as a Job runs it (the pipeline inside the preset's Job image, with the image's
  environment and its own uv on `PATH`, five pages): 0.17.3 reproduced the Job's failure, 0.17.4 read all five
  pages. Suite, every engine package's tests and the strict docs build pass on both architectures.
- **Branch `granite-jobs`** (one commit on 0.17.4, not merged, not released): `granite-docling-v2-2b`'s adapter
  declares `setup_installs` too, so its server packages no longer go into the pipeline's own environment on a Job.
  Only that adapter changes. Tested: the suite on aarch64; on x86_64, as a Job runs it, 0.17.4 reproduced the Job's
  failure (`UnidentifiedImageError`, no page read). **Not tested**: the fix itself as a Job runs it (stopped while its
  server environment was being built, to free the GPU), the engine packages' tests and the docs build on this
  branch, a Job.
- **The cause on Granite** (see the section above): with the image's vLLM, the server packages were installed with
  `--python python3`, which inside `uv run` is the pipeline's environment; they replaced 16 of its locked packages
  while it ran. Pillow 12.3.0 to 13.0.0 makes the next WebP open fail although the bytes are a valid file
  (reproduced); huggingface_hub 1.16.1 to 2.4.0 removes `XetProgressReporter` (the `ImportError` while writing).
  The reader needs no retry: the bytes are fine.
- **Remains**: run the Granite fix as a Job runs it (the preset's image `vllm/vllm-openai:v0.34.0`, five pages),
  then the release checks on both architectures, then 0.17.5 if the maintainer wants it. Open in shared code, for
  the maintainer: `VLMServer`'s path-mode install with `--python python3` would still go into the pipeline's
  environment for any future preset with server packages that does not declare `setup_installs`.

## Nemotron 3.5 Parse in a Job's image, and a preset's server packages on Jobs (2026-12-16; an x86_64 machine with a 20 GB Ada GPU)

- **The failure**: a Job of `nemotron-3.5-parse` in the image `vllm/vllm-openai:v0.30.0` took the image's vLLM
  (`--server-env auto`: the preset's release on `PATH`) and installed NVIDIA's plugin into the image's Python. NVIDIA's
  constraints pin torch 2.11.0 with NCCL 2.28.9; the image's `UV_OVERRIDE` (`/etc/uv-overrides.txt`) pins NCCL 2.30.7
  and its own torch is 2.13.0: no solution, and vLLM died at boot. On machines without vLLM on `PATH` the preset had
  always been built by uv (vLLM 0.30.0 with torch 2.11.0 and NCCL 2.28.9, as NVIDIA's constraints ask), and earlier
  runs on Jobs had asked for `--server-env uv`; it had never run in an image's Python.
- **The check, as a Job runs it**: the pipeline inside the same image, with the image's environment and its uv
  (0.12.17) on `PATH`, five pages. linecaster 0.17.3: the Job's failure, reproduced. With the fix: the server built
  by uv, five pages read, none empty; text similarity to two earlier runs outside an image 0.997 to 1.0, as those two
  runs are to each other.
- **A preset's `server_packages` on a Job (open)**: with the server taken from the image (`path`), they are
  installed with `uv pip install --python python3`, and inside `uv run` that is the pipeline's own environment, not
  the image's Python (shown with `uv pip install -v`). For `granite-docling-v2-2b` this replaces, in the running
  pipeline, huggingface_hub 1.16.1 with 2.4.0 (hf_xet stays 1.8.0): a Job then failed with an ImportError of
  `XetProgressReporter` (in 1.16.1, not in 2.4.0) while writing to a bucket, and with an image read of bytes that did
  not decode. Not changed in 0.17.4.
- **The cause of the unreadable page, reproduced**: the page's bytes are a valid WebP file (`RIFF ... WEBP`, the
  same 829,710 bytes before and after). Read with Pillow 12.3.0 imported, then Pillow 13.0.0 installed into the
  running environment (as Granite's server packages do), the first WebP open fails with `UnidentifiedImageError`; a
  fresh process with 13.0.0 opens it. Swapping huggingface_hub alone (1.16.1 to 2.4.0) did not change the bytes
  read. 16 of the pipeline's 134 locked packages are at other versions among Granite's server packages.

## Four presets on a 24 GB GPU (2026-12-16; an aarch64 machine with a GB10 GPU, an x86_64 machine with a 20 GB Ada GPU)

- **Asked by the maintainer**: can `dots-mocr`, `oxr-1.0`, `surya-ocr-2.5` and `falcon-ocr-1.5` run on an L4
  (24 GB) instead of an A100? Each was run as released on the 20 GB Ada GPU, with nothing else on it.
- **`dots-mocr`**: fits as it is. 56 pages read; at linecaster's default share of memory (0.8) the server keeps a
  KV cache of 212,000 tokens, six requests of the full context at once.
- **`surya-ocr-2.5`**: fits as it is, with the flags of the package's A100 setting (`gpu_type` `a100-80`). 10 pages
  read, none empty; at its share of 0.85 the KV cache holds 1.05 million tokens. The package's own L4 setting
  (32 sequences, 8,192 batched tokens instead of 104 and 16,384) is not needed.
- **`falcon-ocr-1.5`**: as released, it stops at start-up: the library allocates its whole KV cache at once, 1,536
  pages of 128 tokens, 22 MiB a page (22 layers, 16 heads of 64, keys and values, float32), 33 GiB. A page of OCR is
  at most 8,192 tokens, 64 pages. With 256 pages (5.5 GiB) it runs on the Ada GPU at a peak of 8.2 GB; FlexAttention
  needed no smaller kernel blocks there. Text with 256 and with 1,536 pages: identical on all 56 pages (aarch64);
  256 on the two machines: identical on 10 pages.
- **`oxr-1.0`**: fits as it is, run inside its image as a Job runs it. 10 pages read, none empty; its vLLM takes a
  fixed share of 0.7 of the GPU (a KV cache of 103,000 tokens here) and the rest of the service about 6 GB, 19.96 GB
  at the peak on the 20 GB GPU; a 24 GB GPU leaves more room.
- **Not validated**: an L4 itself; a Job.

## Three CPU page presets, MiniCPM with its layout step, and run settings (2026-12-16; aarch64 and x86_64 machines)

- **Asked by the maintainer**: a panel of the newest specialist and classical models, with every run setting in
  linecaster rather than on the command lines that launch the runs.
- **Indra OCR 1.2 and Indra Tiny**: `indra-ocr` 1.3.1 is the latest release; its default model set is
  `datalab-to/indra-ocr` at `v1.2.0`, and it reads the tiny one from `datalab-to/indra-tiny` at `v1` (Apache-2.0),
  where 1.3.0 read a `tiny-v1` tag of the main repository. The repository also has `v3.1` tags that no released
  package uses. The new pins resolve the tags through the Hub's model API (the commit a run downloads); the refs
  listing reports other ids for the same tags. `linecaster-indra` keeps 1.1.2 for the preset `indra-ocr`; only its
  conformance test now names that preset's pin, since the model's newest pin is v1.2.0.
- **LiteParse with OCRia-nano**: LiteParse 2.24.0 checks every file of the model package against its own checksums
  and accepts OCRia-nano 1.5.1 only (1.5.2 refused); installing the package makes it fetch the ONNX Runtime the
  package names (1.31.1), into its model folder in the home directory. Its default output is JSON; the preset asks
  for its Markdown.
- **The check**: each package run by hand as its makers document it (`indra_ocr.load(variant=...).convert(file)`,
  `LiteParse(ocr_backend="ocria-nano", output_format="markdown").parse(file)`) against the preset through
  `linecaster transcribe`, on five pages: identical text on all five, for all three presets, on the aarch64 and on
  the x86_64 machine. Between the two architectures the text differs on some pages (Indra OCR 1.2 on one of five,
  LiteParse on three, Indra Tiny on none), in the makers' own runs as in the presets': ONNX Runtime computes
  differently on the two CPUs.
- **MiniCPM-OCR's layout step**: the SDK's `layout` settings (PP-DocLayoutV3, threshold 0.3, NMS) are the preset
  `pp-doclayoutv3`'s, so the pairing is a recipe. On a 20 GB Ada GPU, at linecaster's default share of memory, the
  region preset's own flags load the model in 3.2 GiB and keep 8 GiB of KV cache (six full-context requests at
  once): an L4 needs no other serving settings.
- **Decoding WebP pages**: with nvImageCodec installed, `--image-decode auto` and `cpu` give identical pixels on all
  56 test pages, by the same decoder (Pillow with libwebp): linecaster's GPU decoder takes JPEG, JPEG 2000 and TIFF
  only.
- **The sampler variable**: a dry run on Jobs showed that every chat preset's server command had
  `VLLM_USE_FLASHINFER_SAMPLER=0` and the page engines' vLLM servers did not; these are the rows whose Jobs failed in
  an image without a CUDA compiler.
- **Not validated**: a Job of any of these (no Job was run); an L4 itself.

## Raw Tesseract as tesserocr runs it by default (2026-12-15; an aarch64 machine)

- **Decided by the maintainer**: raw Tesseract is tesserocr's default setup at its latest release, no longer a
  rebuild of a digitization service's documented setup. Checked from the 2.13.0 wheel and its source package:
  `tesseract_version()` says Tesseract 5.5.4 with Leptonica 1.87.0 (the wheel's `libtesseract` is 5.5.4);
  `PyTessBaseAPI`'s defaults are the language Tesseract initializes with (`eng`), `PSM.AUTO` (3), `OEM.DEFAULT`, no
  configs and no variables; the wheels bring no language data and the README points to `tesseract-ocr/tessdata`,
  whose latest commit is `ced78752` (2024-03-09). Preset `tesseract-eng-page`.
- **How the image goes in matters.** tesserocr's `SetImage` re-encodes a PIL image in its own format (BMP when it has
  none) for Leptonica to read. A page given as linecaster's RGB pixels was read at 70 dpi like the file, but its
  thresholded image differed in 976 of 2.6 million pixels from the file decoded by the wheel's Leptonica (another
  libwebp), and so did the text in places; a PIL image converted to RGB first goes in as a BMP stamped 96 dpi, and
  the page segmentation changed. The engine therefore takes the file's bytes and does what the README does:
  `SetImage(Image.open(file))`. Its hOCR is then identical to tesserocr's default setup run by hand, on all five pages
  tried.
- **tesserocr 2.12.0 to 2.13.0 for the line presets**: `tesseract-best-eng` on 56 pages, 2,782 lines: the same text on
  every line, the same time (107 s).
- **Not validated**: an x86_64 machine's hOCR against the plain run; image formats Leptonica cannot read (tesserocr
  then fails as the engine does); more than five pages for the page preset.
## Nemotron 3.5 Parse without FlashAttention 3 (2026-12-15; an x86_64 machine with a 20 GB Ada GPU)

- **Decided by the maintainer**: the preset moves to an L4; under the rule that serving is linecaster's, the card's
  `--attention-config '{"flash_attn_version": 3}'` (a Hopper kernel) goes, everything that shapes the text stays.
- **What else tied it to Hopper**: nothing. The model repo's plugin patches FlashAttention 3's ahead-of-time
  scheduler (a workaround for a mis-sized schedule in vLLM), which acts only where that backend runs, and turns on
  one-token MTP independently of the attention backend. On the Ada GPU the server started with vLLM 0.30.0 and
  FlashAttention (2), and logged "one-token MTP enabled by default".
- **56 pages against the earlier smoke on an H200 with FlashAttention 3** (same preset otherwise, the same
  completions' raw outputs compared): 10 completions identical; without the box and class tokens, 39 texts
  identical, the other 17 at a median similarity of 0.9986 (lowest 0.9727), mostly a space or a character
  (`x` read as `⨉`); block classes in the same order on 51 pages; every page ended with `stop`.
- **Run to run on the Ada GPU**, the same preset twice: 20 completions identical, 43 texts identical. The change of
  kernel and GPU moves the text about as much as running again does.
- **Speed**: the 56 pages in about 33 s from first to last answer on the Ada GPU, 43 s in the H200 Job (which also
  read its pages from a bucket); per-request times are not comparable (many requests in flight).
- **Not validated**: an L4 itself (the Ada GPU here has 20 GB), a Job, more pages.

## Six page presets left the model's markup in the text (2026-12-15; parsed on an x86_64 machine)

- **Reported from an evaluation**: the text of six page presets held the model's own output format, so a score
  counted markup as text.
- **Decided**: the engine reads the model's format; the raw output stays verbatim, so a record written before can be
  read again. Blocks with a label and a box become regions (`linecaster.engines.blocks`), as LightOnOCR-3's grounding
  mode already did with code of its own (not moved onto the shared code here: its records and tests are settled).
- **Measured by parsing the kept raw outputs of 56 pages per preset again** (no model was run). Share of the
  text's characters that were the model's markup, before, and what the pages hold after:
  - `deepseek-ocr-2`: 0.106 by a pattern of the delimiters alone (the labels and box numbers between them come on
    top); after, none; 501 regions, 3 tables, 1 cut-off block listed as malformed.
  - `nemotron-3.5-parse`: 0.228; after, 8 `<sup>` pairs and 1 `<br>` that are the model's Markdown, not tokens; 644
    regions, 4 tables from `tabular`; 9 tokens of corners the model left without a block listed as malformed.
  - `surya-ocr-2.5`: 0.072 (inline tags and character references); after, none; 462 regions, 7 tables, 9
    descriptions.
  - `ovisocr3`: 0.004, 10 picture regions. `qianfan-ocr`: 0.003, 8 regions (7 pictures, 1 chart).
    `paddleocr-vl-1.8-doclayoutv4`: 0.017, 17 picture regions.
  - `oxr-1.0` (reported later the same day, 56 pages): 12 picture links on 10 pages; after, none in the text, 12
    picture regions, each with the box of its block.
  Every region's box lies on its page image, every record validates, and `evaluation.elements` reads every page.
- **Choices that could be made otherwise**: the text Nemotron reads inside a picture stays the picture region's
  lines (it is printed text; a rendering policy decides whether it counts), while what Surya writes about a picture
  and what either model reads off a chart are descriptions. DeepSeek's box grid is read as 0 to 999, as the
  model's own code divides by 999. A DeepSeek block with several boxes is one region over all of them.
- **Not validated**: no model was run with the change, on either architecture or on Jobs; scores before and after;
  `deepseek-ocr` (the first checkpoint) and `ovisocr2`, which share the adapters, on real outputs; labels the 56
  pages do not hold (the lists of labels are from these pages and the models' cards, others are classified
  `other` and counted); PaddleOCR-VL's blocks are still not read into regions (only the Markdown is cleaned).
## Unlimited-OCR-2 moves to vLLM; a no-repeat guard for two more presets (2026-12-15; maintainer's decisions)

- **`unlimited-ocr-2` is the vLLM preset now** (the entry below, with its guard), and its SGLang settings are gone
  from the catalog. Decided by the maintainer after the comparison on 56 pages below; the reason is one kind of
  server for every vision-language preset.
- **SGLang's server code stays in this release**: removing a server kind changes the preset schema and the
  command line, which is not a patch. It is tested with the old preset as a fixture (`tests/fixtures/sglang`). Its
  removal waits for the next minor.
- **`ovisocr3` and `qianfan-ocr` get vLLM's no-repeat n-gram guard** (n-gram 35, window 128), on the maintainer's
  word, although their cards name none. On 56 pages before, the repetition detection had stopped 1 page of
  `ovisocr3` and 2 of `qianfan-ocr`, each in a run of dot leaders. The values are those of the DeepSeek-OCR and
  Unlimited-OCR cards; none were tuned here.
- **Tried on the four pages any of the three presets had lost** (an x86_64 machine with a 20 GB Ada GPU; vLLM's
  0.30.0 image for the two, a uv-built 0.35.0 for Unlimited-OCR-2): every page of every preset now ends with
  `stop`. What the guard recovers differs. `qianfan-ocr`: one index page went from 1,454 to 3,023 characters; the
  other from 295 to 481, where the model leaves the dots and then ends the page early, so most of it is still
  missing. `ovisocr3`: its one stopped page went from 1,457 to 1,527 characters, also ended early. The pages
  that had not looped stayed within 15 characters of their earlier length. `unlimited-ocr-2`: 2,839, 3,221, 2,497
  and 3,970 characters.
- **Not validated**: the guard on the other pages of a sample (whether any page is worse with it), on a Job; the
  cost in speed; a table with many identical cells in a row, which the guard cannot write out in full.

## Unlimited-OCR-2 on vLLM, and its titles with a level (2026-12-15; an x86_64 machine with a 20 GB Ada GPU)

- **Asked**: whether vLLM serves Unlimited-OCR-2, so that the one SGLang preset could go. vLLM has the model from
  0.34.0 on; the preset `unlimited-ocr-2-vllm` names 0.35.0, set up from vLLM's model code and tests (the card names
  no vLLM settings).
- **Tried**: 8 pages with vLLM's 0.35.0 image through `linecaster transcribe`. The server started (FlashAttention
  chosen by vLLM, about 6.7 GB of GPU memory), and all 8 pages came back with `finish_reason` `stop`, 909 prompt
  tokens and 495 to 769 completion tokens each, 55 layout blocks in all. vLLM logs "Chat template warmup failed"
  at start (its warm-up request has no page marker); requests are not affected. `VLLM_USE_V2_MODEL_RUNNER`, which
  the model's pull request names, is redundant in 0.35.0.
- **Found on the way**: the model writes a title that names its level as `<BLOCK>title<LEVEL1>[…]`, which the
  reader did not take: 3 of the 55 blocks on these pages, and 25 of 884 blocks in 56 pages read through SGLang
  before. Those headings were missing from the text of both; fixed in the shared reader.
- **The no-repeat guard.** An evaluation ran both presets on 56 pages: the same text on 37, a character or a few
  apart on 16, and 3 pages (dot leaders, a formula) that vLLM's repetition detection stopped with most of the page
  lost, where SGLang's no-repeat n-gram guard let the model go on. vLLM 0.35 has a custom logits processor
  interface and no n-gram guard (the one of its DeepSeek-OCR support went with Model Runner V1), so the preset
  brings one of that rule. With it (n-gram 35, window 128) the 3 pages finished with `stop`, at 2,837, 2,497 and
  3,970 characters of text (SGLang's: 2,715, 2,115, 4,000), through a vLLM 0.35.0 environment built by uv. The guard
  reads each request's last tokens back from the GPU at every step; its cost in speed was not measured.
- **vLLM's answers for this model are not the same from run to run**, with or without the guard. The same 8 pages,
  sent together: two runs in vLLM's image without the guard gave the same raw output on 5 pages; two runs in the
  uv-built environment with the guard on all 8; the image against the uv-built environment without the guard on
  none (5 with the same text). The differences are mostly a layout box one to three units apart, on 2 or 3 pages a
  few characters of text. So whether the guard changes a page that does not loop cannot be told from these runs: with
  against without it in the same environment gave the same text on 6 of 8 pages, which is within what two runs
  without it differ by. linecaster's rule that a page's result depends only on the page is not met by this preset
  as far as these runs show; what the result depends on (the requests in flight together, the build) was not
  isolated.
- **Not validated**: the guard on the other 53 pages, on a Job; one request at a time; the same pages through SGLang beside vLLM (text page for page, prompt tokens, speed: SGLang's
  56 pages averaged 821 prompt tokens, on other pages); whether `crop_mode` takes effect as SGLang's
  `images_config` does; the page-count guard on a page that needs it; aarch64; Jobs; more than 8 pages; the
  missing n-gram guard on pages that loop.
## Tesseract on the whole page, rebuilt after a library's documented setup (2026-12-15; aarch64 and x86_64 machines)

- **Asked by the maintainer**: Tesseract "as most people use it", reading the whole page with its own
  segmentation, rebuilt the way the Internet Archive documents its OCR. Its OCR module is not public, so the
  preset `tesseract-fast-eng-page` is built from its documentation and from the hOCR it publishes; the card lists
  what is documented and what is assumed (mode 3, tessdata_fast, the Tesseract release tesserocr bundles: 5.5.3
  against the Archive's 5.2.0 and 5.3.0).
- **Checked against the Archive's own hOCR** of five pages of one book it read with Tesseract 5.2.0 and `-l eng`,
  from its JP2 page images at their own size (1918 x 3074), which is also the size its hOCR pages state:
  - blocks: the same number on every page (45 in all) and every block's box identical;
  - lines: the same number on every page (246 in all), 244 with an identical box;
  - text: 199 of the 246 lines identical; the pages' text is 0.989 to 0.999 similar (a character-level ratio), a
    page 0 or 1 character longer or shorter;
  - both hOCRs say `scan_res 70 70`.
  The x86_64 machine gave the same counts (one page's similarity differs in the fourth decimal).
  So mode 3 reproduces the Archive's layout on these pages, and the text differs in single characters, which fits
  three releases between the two Tesseracts.
- **Other modes**, on three of the pages: mode 1 (with orientation and script detection) gave the same as mode 3;
  mode 4 (a single column) other blocks on one page (3 of 7 boxes); mode 6 (a single block) one block per page.
- **tessdata_best instead of tessdata_fast**, same pages: 124 of 246 lines identical and a similarity of 0.963 to
  0.990, and a block's box differed on three pages. tessdata_fast is the closer one by far, which supports that
  assumption.
- **Not validated**: other items, languages and scripts; pages the Archive read with 5.3.0; the Archive's fallbacks (Sauvola binarization after a timeout, its mode
  for items without a usable language), which are not rebuilt; speed.
## GLM-OCR's document pipeline, as its makers' SDK runs it (2026-12-15; an aarch64 machine with a GB10 GPU)

- **Asked by the maintainer**: GLM-OCR as its makers ship it, with PP-DocLayoutV3, as its card recommends. Built as
  an engine that runs the SDK (`glmocr` 0.1.5 from PyPI) in self-hosted mode against the vLLM server the task starts,
  with nothing of the SDK's configuration changed but where its two models come from.
- **The layout model**: the SDK loads `PaddlePaddle/PP-DocLayoutV3_safetensors` through transformers, at the
  repository's newest revision unless told otherwise; the catalog pins it (`pp-doclayoutv3-safetensors`) and the
  engine passes the pinned folder. The SDK takes such a setting only as a dotted override (`_dotted`); a keyword of
  the same name is ignored without a word.
- **The check**: the SDK run by hand (its Python API, the pinned layout model, the same vLLM 0.30.0 server and
  checkpoint) against the preset through `linecaster transcribe --recognition-endpoint`, on five pages: the Markdown
  and the regions (labels, boxes, content) identical on all five. A second SDK run by hand, with the server given
  another share of memory, differed on one index page by two full stops in a run of dot leaders: the model's
  answers vary a little between server settings, the layout did not.
- **What the SDK leaves out**, as it ships: running heads and feet, page numbers, footnotes, side notes and
  references are not read, pictures and charts not read either. A benchmark that scores footnotes will count them
  missing for this preset.
- **Not validated**: an x86_64 machine; more than five pages; a Job; its speed against the model alone (the five
  pages took 4 to 23 s each on a shared GPU).

## kraken on the whole page, as its recognizer's card runs it (2026-12-15; an aarch64 machine with a GB10 GPU)

- **Asked by the maintainer**: every system as its makers ship it, so raw kraken beside the recipe: kraken's
  bundled baseline segmenter with `kraken-ppocrv6-medium`, as the recognizer's card runs it. Built as one page
  engine (`kraken.recognition.page.v1`, preset `kraken-ppocrv6-medium-blla`) on kraken 7.3.
- **Why a page engine and not a line step**: a first version added kraken's lines in a `lines` step before the
  recognizer's own preset. linecaster's line assigner then orders the lines row by row, and on 2 of 5 pages that
  order was not kraken's (the text of every line was the same). A page engine hands kraken's segmentation to
  kraken's recognizer and keeps kraken's order.
- **The check**: the card's command line, run with the same kraken on each of 56 pages, against the preset's text
  (2,938 lines). With batch size 1, the command's default: every page identical line for line. With batch size 8,
  the recognizer preset's: 53 pages identical; 4 very short lines (a ditto mark, a digit, a letter) are read where
  the command leaves them empty. The preset therefore says 1. The command line gave the same text on the CPU and
  on the GPU (5 pages).
- **Two things of the command line the engine follows**: `kraken ocr` without `--base-dir` passes an unset base
  direction as the reordering switch, so right-to-left text is written in display order (seen in Hebrew and Arabic
  fragments on 3 pages); and it writes one line of text per line found, empty ones included (284 of the 2,938).
- **The segmentation model**: kraken bundles the retrained BLLA base model from 7.2 on, and the catalog pins the
  same file from its mirror (equal sha256). kraken 7.1 bundled the earlier model, so the card's command read other
  lines there.
- **Time**: 56 pages in 2 min 25 s with batch size 1 and 2 min 48 s with 8 (one run each, server start included);
  most of it is the segmenter.
- **Not validated**: an x86_64 machine's text against the command line; other recognizer sizes; right-to-left and
  vertical pages; no score was run.

## kraken 7.3 from upstream, at full precision (2026-12-15; an aarch64 machine with a GB10 GPU)

- **Decided by the maintainer**: upstream kraken 7.3 from PyPI in place of the patched 7.1 (upstream main of
  October plus two patches of ours: the precision applied at inference, and lines prepared on the CPU ahead of the
  GPU), whether or not 7.3 holds the patches; and no preset with a setting that does nothing.
- **7.3 holds neither patch.** Its recognizer and segmenter still run their forward pass outside Fabric's autocast
  context (`kraken/models/ctc.py`, `kraken/lib/vgsl/spred.py`), so `precision` has no effect at inference and
  everything computes in 32-bit floats; kraken's command line says the same of its default ("32-bit
  single-point precision"; batch size 1). The presets therefore say `32-true`, and the engine refuses another
  value. 7.3's own changes to recognition speed (lines cropped before they are sent to worker processes) are not
  the line preparation of our patch.
- **What the release notes of 7.2 and 7.3 hold that matters here**: 7.2 makes the retrained BLLA model the default
  segmentation model (the file the mirror pins; the catalog's `sha256` equals the file 7.3 bundles), speeds
  segmentation up and fixes polygons near the image border, and removes the legacy polygon extractor; 7.3 fixes the
  PP-OCRv6 recognizer's dependence on the batch size (listed as breaking: predictions change, "existing models are
  not repaired"), uses PyTorch's attention function in the recognizer's neck, fixes a reading-order regression for
  touching lines and multi-column right-to-left pages, and makes `medium.safetensors` the default model of
  `kraken ocr`.
- **Measured on 56 pages, 2,782 lines**, the recognizer alone on the same lines (those of the recipe's layout and
  line steps, read from page records), `kraken-ppocrv6-medium`, batch size 8:
  - each setup twice: the same text on every line both times;
  - the patched 7.1 in bf16-mixed against 7.3 in 32-true: 208 lines differ (0.075), on 42 pages, about 535 of
    111,932 characters (0.0048);
  - of that, the precision alone (the patched 7.1, bf16-mixed against 32-true): 56 lines (0.020), about 67
    characters;
  - the release alone (7.1 against 7.3, both 32-true): 214 lines (0.077), about 537 characters;
  - lines without text: 48 before, 67 after. With 7.3, 28 lines read before come back empty, 6 empty ones are read;
    the 28 are short or tiny lines (a ditto mark of about 36 x 36 pixels in 14 of them);
  - recognition time, summed over the pages: 57.9 s before, 94.5 s after (92.2 s for the patched 7.1 in 32-true):
    the loss is the precision's, about 1.6 times.
- **Not validated**: which reading is closer to a ground truth (no score was run); the other two recognizer sizes;
  an x86_64 machine's text and speed; the CPU; whether 7.3's batch-size fix makes a line independent of its batch
  (not tested here, the batch size stayed 8).

## hOCR tables and words as other software writes them (2026-12-15; x86_64 machine)

- **Reported from an evaluation**: `from_hocr` read a `table` in an `ocr_table` as a region with lines and no
  table, so such an output could get no table score; and lines had two spaces between words where a writer ends
  each word's span with the space that follows it.
- **Decided with the maintainer**: the reader reads such a table with its rows and cells. A cell's text is the
  text of the lines inside it, joined by spaces, and the lines stay the region's lines, so texts and line-level
  results are as before. The writer still writes the lines and not the table.
- **Words**: in a file other software wrote, a word is its span's text without the whitespace around it, and a span
  of whitespace only is no word. A file linecaster wrote is read as written (its words may be empty or end in a
  space, and must come back the same). Whitespace within one span stays: it is what the recognizer read.
- **On five hOCR files of 119 to 236 pages** (four converted from a recognizer's XML in two schema generations,
  one written by Tesseract 5.3; 871 pages, 26,571 lines): before, 0 of 15 `ocr_table` elements were read as
  tables and 20,099 lines had double spaces. After, 15 of 15 are tables (2 to 413 cells, 625 in all), every
  table's cell text equals its region's lines word for word, and 17 lines keep double spaces, all inside one
  word's span. Tesseract's file has no table markup and no line changed.
- **Seen about the data**: the cells carry no `rowspan` or `colspan` in these files (the reader reads them where a
  file has them; tried on a fixture only). Of the 15 tables, 8 are table elements under the default
  `tables="data"`; the others are contents lists and layout tables, compared as text as that setting says.
- **Not validated**: a table nested in a cell (read as its cell's lines), hOCR tables of other writers.

## A worker slot held by one process: the claim decided by the storage's times (2026-12-14; aarch64 machine)

- **The race of the slot claim** (the entry on tests that fail now and then, below) is closed for slots; resource
  claims are unchanged, since `renew` settles theirs. A slot's claim wins only if every other holder's lease was
  written strictly later by the listed modification times and its record still says `claimed`; the names take no
  part. Of two claims the one written second lists after both writes and loses.
- **Rejected**: giving a slot up at a later renew (the worker's name would change under its heartbeat and proxy
  leases, and both would send meanwhile), and a fixed settle wait on every claim.
- **Measured** with 16 claims for one slot at once beside 40 busy processes on 20 cores, a local file system:
  before, 4 of 400 rounds ended with a slot held twice (13 of 400 in an earlier run); after, 0 of 2000, and every
  round ended on slots 0 to 15. Of 153,397 claims written, 1,251 paused 10 ms and 2 paused 50 ms before they were
  decided (leases at the same listed time, or a lease file not yet written); none reached the 1 s pause. A first
  version that gave way to a half-written earlier lease left a slot free in 2 of 2000 rounds.
- **Not validated**: object stores, which stamp a write with the second its request began (claims within one
  second are settled by the pauses; a claim whose request began in an earlier second and ended after the other had
  listed can still take a slot twice); shared file systems.
- **`test_two_workers_share_the_proxies_and_their_rate_limits`: one cause found.** A proxy's client was made after
  its first request's turn, with two TLS contexts of its own; under load (40 busy processes, 6 copies of the test
  at once) that request arrived about 80 ms after its turn, later ones about 4 ms, and 22 of 48 runs failed the
  spacing of the first two arrivals. With one TLS context per fetcher: 0 of 120 (one proxy per worker) and 0 of 48
  (fair share), a first request at most 21 ms after its turn. One failure of the fair-share variant in 25 further
  runs of the whole suite (first two arrivals 0.109 s apart) is not explained: it did not come again with the
  turns logged. An unchecked lead: `ProxyPool.pick` reads its clock before it takes the pool's lock.

## Footnotes at the foot of the page: the notes layer in a benchmark's texts (2026-12-14; aarch64 machine)

- **The problem.** A ground truth may list a footnote beside the passage that refers to it, while the page, and
  most outputs, have it at the foot. The page-level texts compare the page as one text, so the position counts as
  errors although every word is right. The scores of elements by role do not have the problem: a footnote is
  matched wherever it stands.
- **Decided with the maintainer**: no separate text of the notes (an output without marked footnotes has nothing to
  separate, and the element scores by role already give a footnote's own score). Instead the notes layer, which
  the policies had and the texts left out, is part of `full` and `body`, after the body's last line, and the policy
  `page-layers-footnotes-last` puts footnotes and their continuations there. Opt-in: a benchmark names the policy.
  Endnotes and marginal notes stay where the reading order has them.
- **On a 200-page fixture** (31 pages with footnotes, 22 of them with a footnote before later body text): under
  the default policy every rate equals that of 0.16.2. On one of those pages, the ground truth as listed against
  an output with the footnotes at the foot gave a character error rate of 0.0848 under the default policy and
  0.0292 under `page-layers-footnotes-last`.
- **Not validated**: a whole run of a model's plain-text output under the policy; a page whose footnotes are
  printed elsewhere than at the foot.

## CUDA's compatibility libraries as a toolchain a preset requires (2026-12-14; aarch64 machine with a GB10 GPU)

- **What it replaces.** `granite-docling-v2-2b` needed NVIDIA's CUDA 13.2 compatibility libraries set on
  `LD_LIBRARY_PATH` by hand (the entry of 2026-12-07 below). It now requires the toolchain `cuda-compat-13.2`:
  NVIDIA's own package `cuda-compat-13-2` (595.112.13), fetched from NVIDIA's repository with its checksum and
  unpacked by linecaster into its cache. Nothing is redistributed, and whoever installs it accepts NVIDIA's driver
  license, which the install command shows first.
- **Source.** NVIDIA's apt repository, pinned from its `Packages` index. A conda package of the same name is
  repackaged by a third party and exists only at a later CUDA; it was not taken.
- **When it is applied** (decided from NVIDIA's documentation: a compatibility package older than the driver is not
  supported, the libraries are meant for some GPUs only, and the system should be asked before they are loaded):
  only where the machine's own `libcuda` reports a CUDA below 13.2 and CUDA initializes with the toolchain's, both
  asked in a process of their own. Elsewhere it is neither applied nor needed, and the log and the run record say
  which. The record's value is the launching machine's; on a remote executor the task's log counts.
- **On the aarch64 machine** (driver 580, CUDA 13.0): installed in 6 s (88 MB downloaded, 415 MB unpacked, byte
  for byte the files of the apt package). The preset read 8 pages with no `LD_LIBRARY_PATH` set; its server's
  processes mapped the toolchain's `libcuda.so.595.112.13` and no other; the text equals that of a run with the
  hand-installed libraries on all 8 pages. With the hand-installed libraries on `LD_LIBRARY_PATH` the same code
  finds CUDA 13.2 and does not apply the toolchain.
- **On an x86_64 machine** (an Ada-generation GPU, driver 615, CUDA 13.4): the x86_64 package installed in 6 s
  (431 MB) and `check` passed. The machine's own driver is newer than the libraries, so the toolchain is not
  applied and is not needed: the preset read the same 8 pages on the machine's libraries without it, and the log
  and the run record say so. 5 of the 8 pages have the same text as on the aarch64 machine.
- **Not validated**: a machine where the libraries are applied on x86_64; a GPU the libraries do not support (in
  tests only); a server in a container; a vendor's service image with a required toolchain; remote executors.

## Tests that fail now and then: what the whole suite run 50 times showed (2026-12-14; aarch64 machine)

Three tests failed once each in about 50 runs of the whole suite, all of the proxy and broker code, none of them
alone:

- **`test_a_wait_for_a_proxy_that_nobody_waits_for_any_more_ends`: a fault of the code, fixed.** A request waiting
  for a proxy alternates between a pause and a look for a proxy to claim; only a cancellation during the pause
  ended the wait. A script that cancels at a random moment left the wait open in 72 of 150 tries before and in 0
  of 150 after.
- **`test_brokers_started_together_claim_distinct_slots_in_one_attempt_each`: a race of the claim, open.** A claim
  writes a lease named by its time, lists, and wins if its lease is the earliest. A process held up between taking
  the time and writing can write the earlier name after the other has listed: both win. For resources `renew`
  finds and settles this; for a machine's slots nothing does, so two processes can be one worker. With 16 claims
  for one slot at once and 40 busy processes beside them, 13 of 400 rounds ended with a slot held twice. Processes
  with a worker index do not claim the same slot, so a run meets it only where processes start at random slots (no
  index) and one is held up. Not changed: it is a change of the broker's protocol.
- **`test_two_workers_share_the_proxies_and_their_rate_limits[1]`: not found.** It failed once in the first 25
  runs, where its message was not kept, and not again in 24 further runs nor in 120 runs alone under load.

## Scoring is outsourced: the rule, the entries relabelled, two word scores from outside code (2026-12-14; aarch64 machine with a GB10 GPU)

**Decided by the maintainer.** linecaster ties every number to an outside reference as closely as it can: run the
outside code as it is; else import the part that computes the measure; keep an own version only as an optimization
with a test of equality; implement a paper's or specification's formula only where no code exists. Three word
scores are reported: the bag-of-words error, and recall and over-extraction as a public OCR leaderboard defines
them, by its own code. `cer` stays the character error rate in grapheme clusters; the lanes keep their names.

**Each scorer against the rule** (checked before anything was built):

| Scorer | Where its number comes from | Shown by |
|---|---|---|
| `dinglehopper-cer`, `dinglehopper-wer`, `omnidocbench`, `omnidocbench-cdm`, `recall`, `over-extraction` | outside code, run as it is | the packages' tests |
| `cer` | an optimization of `dinglehopper-cer` | the dinglehopper package's tests |
| `element-cer`, `formula-cer` | optimizations of `cer`: a chain of two | the same counts on six pairs |
| `cer-codepoint` | an optimization of jiwer 4.0.0's character alignment | the same counts on eleven pairs in six scripts |
| `teds`, `teds-structure` | optimizations of the TEDS paper's code | the reference test |
| `ned`, `formula-ned`, `order-edit` | optimizations of the edit distance a document-parsing suite calls (distance over the longer length) | equal for one element on each side in code points, and on 200 random orders |
| `bag-of-words` | a definition: OCR-D's specification, no code known | its worked example (4 differences among 12 words) |
| `order-kendall` | a definition: Kendall's discordant pairs | (1 − tau) / 2 of SciPy on 300 orders without ties |

**Decisions of mine while applying it:**

- **An optimization may equal another optimization** as long as the chain ends at outside code (`element-cer` and
  `formula-cer` through `cer`); `catalog verify` follows the chain.
- **What an optimization equals may be outside code that is no scorer** (jiwer, the TEDS paper's file, the suite's
  function): the rule's "the outside code stays available as a scorer beside it" holds for `cer` and the two
  OmniDocBench scorers, and not for these. Hosting each as a scorer of its own was weighed and left out: the TEDS
  reference takes 3.8 s for a 20×8 table and 22 s for 40×10 where the optimization takes 0.1 and 0.6 s; the suite's
  edit distance is one line that only runs in the suite's own environment; the suite's and the leaderboard's own
  numbers are already scorers.
- **`order-kendall` is a definition, not an optimization of SciPy**: where the output ties elements, SciPy's public
  function computes tau-b, another quantity. Pinned in the test.
- **The differences each optimization's entry states are pinned with both numbers**: jiwer strips the texts' ends
  and counts an illegible character; the suite's function counts code points and takes a group as one sample.
- **A scorer's hash covers what computes, not how the entry is labelled.** Relabelling every entry would otherwise
  have changed every hash each time a sentence of an entry changed. It changes every scorer's and benchmark's hash
  once, with this release; the numbers are those of 0.16.1.

**Recall and over-extraction through the leaderboard's code.** `linecaster-wordrecall` runs the per-page scorer of
a public repository (named in the entries) at the commit of one of its dated tags; an annotated tag's pin is the
commit it points to, not the tag object. The code is no installable package (its modules import each other by bare
name), so it is fetched into the cache and imported from the checkout; it needs only jiwer, pinned at the version
of the code's own lock.

- **What the code does to words** (run on fixtures): NFKC, case folding, quotation marks and hyphens unified, a
  word divided at a line's end joined, a fixed set of markup removed, punctuation replaced by spaces, words cut at
  whitespace. Long s, ligatures and case do not count. A text without spaces is one word per run between
  punctuation. A combining mark that NFKC leaves beside its letter is no word character for it: pointed Hebrew and
  vocalized Arabic words fall into their letters, and a Greek iota subscript becomes a word of its own.
- **U+FFFD**: a body word with one is no recall target; in over-extraction each such word of the full text takes
  one otherwise unmatched output word of the same length that agrees in every other character.
- **Empty sides**: a body without words has no page recall and adds nothing; an empty output has a page
  over-extraction of 0 and adds nothing to it, but all of its body's words to recall's denominator.
- **On a 20-page fixture** the pooled recall was 0.8575 where linecaster's bag-of-words counts in the reading lane
  give 0.8550 for the body, and over-extraction 0.1474 against 0.1484 for the full text: close, not equal, since
  the two cut and normalize words differently and recall compares the body with the whole output.
- **Not the leaderboard's published numbers**: it post-processes each model's output before scoring; linecaster
  hands over its own rendering of the page.

**Not validated**: an x86_64 machine; `check_scorer` for the page slot (it has no sample export; the packages' own
tests check the same by hand); two entries of one scorer package with different commits in one run.

## What is prepared for a scorer: eight faults found by scoring a ground truth against itself (2026-12-14; aarch64 machine with a GB10 GPU)

A downstream evaluation scored its own ground truth as an output, written in several forms, and found eight
things that scored differently though the content was the same. **Decided by the maintainer**: all eight are
fixed and released together, before that evaluation scores again; the probes that found them become part of
`linecaster scorers check`. Each fault was first reproduced on pages written for it, then fixed; the pages are the
tests of `tests/evaluation/test_prepared.py`.

| Fault, on the page written for it | Before | After |
|---|---|---|
| a correct display formula written as `$…$` or `\(…\)` on its own line | formula error rate 1.0 | 0.0, as in `$$…$$` and `\[…\]` |
| a formula of Greek letters and signs against itself | never matched: error rate 1.0 | 0.0 |
| `* * * * *` and `— — —`, identical on both sides | both missed and extra: element CER .47 | 0.0 |
| an equation number on its own line inside `$$…$$` | counted in the formula: error rate .18 | 0.0 |
| an empty cell written on one side, left out on the other | TEDS .9375 | 1.0 |
| `185<sup>mm</sup>` and three more such words, `reading` lane | 14 words for 9, 5 in common | 9 words, all in common |
| `&amp;` twice in a line of four words, `reading` lane | 6 words, CER 8/25 | 4 words, CER 0 |
| a pipe table with `a\|b` in a cell and `&amp;` in another | TEDS .78 | 1.0 |
| a run that lacks a page, `linecaster score` | exit code 0 | exit code 1 |

**Decisions made while fixing** (mine, where the findings left it open):

- **`diplomatic` still compares as written.** Tags and character references are text there, as Markdown's marks
  are; only the lanes that remove markup (`reading`, `alnum`, `typographic`; `ascii-alnum` for references) treat
  them as markup. A bag of words in the diplomatic lane therefore still counts `amp`.
- **A character reference needs its semicolon and a known name** (`&amp;`, `&#233;`). HTML also reads some names
  without a semicolon, which would turn `&regards` into `®ards`.
- **`$…$` on a line of its own is a formula only as Markdown reads it**: the opening `$` followed and the closing
  one preceded by something other than a space. `$5 and $6` stays text.
- **A formula element is given to the lanes as `\(…\)` on one line.** Its text in the diplomatic lane is then the
  LaTeX between those delimiters on both sides.
- **Elements empty in the matching lane are matched by their text in the diplomatic lane**, with the same rules as
  every match. Other signs (`· · ·` for `* * *`) do not match by chance: they stay missed and extra.
- **The table grid reaches as far as the cells do.** A last row or column of empty cells that one side leaves out
  is not filled in: it is a missing row or column, in the reference too. **A consequence to know**: with filled
  grids a cell with text that the output lacks leaves the structure equal, so `teds_s` is 1 there (the reference:
  8/9 on a 3×2 table), while `teds` still counts the lost text (8/9 in both).
- **One fault more than the eight**, found by the probe `rewritten` on real pages: the page's text wrote a table
  with spanning cells with its cells' whitespace as stored, and a table without spans collapsed. Both collapse
  now, in the scored text only (page files are written as before).
- **The exit code of an incomplete run is an error of its own** (`NotEligible`, exit code 1), raised after
  everything is written; 2 stays "nothing was scored".

**The probes on real pages**: `linecaster scorers check` on 60 pages of a wiki's transcriptions (tables and
formulas among them), eight scorers: every expectation holds. The tables score 1.0 in all four written forms, the
formulas 0.0 in all four delimiter forms, and a paragraph of 2,000 dots is seen by every rate that counts
characters or elements in a lane that keeps punctuation, and by no table score.

**TEDS and the filled grids.** The equality test gives the reference the filled table and holds (53 tests; 300
random pairs, of which most have a filled position on at least one side). New pinned difference: an empty cell
left out on one side is 8/9 to the reference and 1 here.

**Not validated**: an x86_64 machine for this change; what the fixes move on a full evaluation (the downstream
evaluation scores again with the release); tables with overlapping cells against the fill rule; OmniDocBench's own
TEDS will be lower than `teds` wherever one side leaves empty cells out, since the suite does not fill.

## Scorers in slots (0.16; 2026-12-14; aarch64 machine with a GB10 GPU, and an x86_64 machine)

**Decided by the maintainer**: linecaster prescribes no metric. A measure is a scorer, a catalog entry with a
published definition, an implementation at a version and its settings; reference implementations run as their
authors wrote them; measures without a published definition are replaced by published ones, and what has no
counterpart leaves the rates.

**The definitions, and what each native scorer is held against.**

| Scorer | Slot | Definition | Published in | Reference it is tested against |
|---|---|---|---|---|
| `cer`, `cer-codepoint` | text | Levenshtein distance over the reference's length, in grapheme clusters or code points | OCR-D's evaluation specification | `dinglehopper-cer` (the scorer package's tests) |
| `bag-of-words` | text | Σ\|count in reference − count in output\| / (words of both) | OCR-D's evaluation specification | none found (see below) |
| `ned` | element | edit distance over the longer of the two, per matched element | OmniDocBench | none run: the suite's own number is the scorer `omnidocbench` |
| `element-cer` | element | `cer` of a matched group | as `cer` | `cer` (the same counts) |
| `teds`, `teds-structure` | table | 1 − tree edit distance / nodes of the larger tree | Zhong et al. 2020 | PubTabNet's `src/metric.py` (`tests/test_teds_reference.py`) |
| `formula-cer`, `formula-ned` | formula | the two above on cleaned LaTeX | OCR-D; OmniDocBench | `cer`; none run |
| `order-edit` | order | edit distance of the two orders of the matched elements | OmniDocBench | none run |
| `order-kendall` | order | discordant pairs over comparable pairs | Kendall 1938 | none: computed directly |

- **`element-cer` is one scorer more than the plan listed.** The plan's table has `ned` alone in the element slot;
  the rate `element_cer` is CER applied to a matched group, a published measure on linecaster's matching, and
  evaluations report it. It shares its computation with `ned`.
- **`token_recall` and `over_extraction` left the rates**, replaced by `bag_of_words`; the three counts they were
  made of stay in the rows. **`table_recall` and `table_precision` left the rates** with no counterpart.
- **`role_words` and `confusion` are summaries of a page, not scorers** (`summaries` in a benchmark).
- **A setting is a scorer**: the unit is `cer` against `cer-codepoint`. Elements, tables and formulas are counted
  and matched in grapheme clusters; a benchmark of an older format with `unit: codepoint` keeps its page CER and
  is warned about the rest.
- **A rate is a numerator and a denominator of row values, both sums**, stated in the entry. The bag-of-words
  error needs a difference, so its row holds `words_differing` beside the three counts.
- **The slot's word**: "slot" already names the places of a pipeline that presets fill. The scorers' slots are the
  same idea on the scoring side, and the glossary keeps the two apart ("slot (of a scorer)").

**TEDS against its reference implementation.** `tests/test_teds_reference.py` runs the native table score against
the TEDS paper's own code (`src/metric.py` of its repository at commit `7b03ef8`, downloaded at test time and
checked by its hash, apted 1.0.3) on fixtures in four scripts, with spans, missing rows and cells, empty cells and
tables without cells, and on 300 random pairs of tables. The two are equal within 1e-12 (largest difference seen:
2.2e-16, the two algorithms adding the same costs in another order) when the reference is given each table as plain
`<html><body><table><tr><td rowspan colspan>`: the rows directly in `table`, every cell a `td` holding the
whitespace-collapsed text, and linecaster comparing code points. Both divide by the nodes below the table (a 3×2
table missing a row: 2/3 in both).

- **The denominator was decided by the maintainer (2026-12-14): as the reference's.** linecaster divided by the
  tree's nodes with the table node, so its score was a little higher on every imperfect table (the same case:
  7/10). On the 200-page fixture `teds` moves from 0.7838 to 0.7828 and `teds_s` from 0.7977 to 0.7973, every other
  rate that keeps its name staying equal; on a 20-page run scored by both, linecaster's `teds` and the OmniDocBench
  suite's own TEDS by table are then the same number (0.6634, with the same interval; before 0.6644).
- **They differ**, each difference pinned in the test with both numbers: (1) two tables without cells divide by
  zero in the reference and score 1 here; (2) `thead` and `tbody` are nodes of the reference, so on HTML that has
  them it scores higher (the same case in one `tbody`: 7/10; with `thead` and `tbody`: 8/11), and a row moved
  between the two costs it nodes; (3) a `th` is a node without content or spans, so a misread header cell costs
  the reference nothing; (4) tags inside cells are tokens of the content and count among the elements divided by,
  in TEDS-S too; (5) the reference does not collapse whitespace; (6) an empty `tr` for a row that cells span
  entirely is a node; (7) the unit: code points equal the reference on combining marks, grapheme clusters (the
  scorers' setting) do not ("été", "não" read "ete", "nao": 47/60 against 2/3).

Not run: OmniDocBench's own copy of the code with its normalization apart from the suite (that number is the
scorer `omnidocbench`'s).

**dinglehopper as a hosted scorer** (Python 3.12). `linecaster-dinglehopper` runs dinglehopper 0.11.0 from PyPI
with `uniseg==0.10.0` and `multimethod==2.0.2`; the lock holds 143 packages (ocrd and its tree, rapidfuzz, numpy;
no torch).

- **NFC only on strings.** Its string functions normalize both strings to NFC and nothing else (checked by
  running: `e` + U+0301 against `é` is distance 0; a ligature, a long s, surrounding spaces and another dash are
  errors). The substitutions of its file readers are not applied.
- **Counts.** A CRLF is one grapheme cluster; whitespace counts in the length. `distance / n_characters` reproduces
  its own rate on all 20 fixtures with a non-empty reference. For an empty reference it returns infinity (0 when
  the output is empty too): the row holds `null`, and the page adds its distance to the corpus rate and nothing to
  the length.
- **Equal to `cer`.** linecaster's `cer` gives the same distance and reference length on all 20 fixtures (Latin
  with combining marks, Greek, Cyrillic, Chinese, Japanese, Hebrew, Arabic, Devanagari, Thai, Hangul, emoji, CRLF)
  wherever both strings are NFC and the reference has no U+FFFD. The two designed differences are pinned in the
  package's tests: a U+FFFD in the reference (dinglehopper 1 error of 13, linecaster 0 of 12) and text that is not
  NFC (dinglehopper normalizes; linecaster's `cer` does not: the lane has).
- **Clusters.** uniseg 0.10.0 (dinglehopper's pin) and 0.10.1 (linecaster's lock) cut the same grapheme clusters
  on every fixture.
- **Why the pins.** With uniseg 0.10.1 dinglehopper's treatment of Private Use Area characters as letters no longer
  takes effect; multimethod 2.1 makes its word error rate on two strings an ambiguous dispatch. linecaster's
  `uax29` tokenizer needs uniseg 0.10.1 or later, so `bag-of-words` does not run in the dinglehopper environment;
  it never has to, since only reference scorers run there.
- **Weight.** Importing the scorer package loads neither dinglehopper nor numpy; building a scorer imports
  dinglehopper (numpy, lxml, PIL among its imports; 0.05 to 0.2 s warm). `cysignals`, a dependency of ocrd, has no
  Linux aarch64 wheel and is built from source there; the scorers never import it.
- **Words: dinglehopper against linecaster's `uax29` tokenizer** (for `bag-of-words`). Both take UAX #29 segments
  and drop those without content; the tokens are identical on the fixtures in Latin (`3.14`, `can't`, `U.S.A` whole;
  `foo-bar` divided), Greek, Cyrillic, Chinese, Japanese, Hebrew and Arabic with points, Devanagari, Thai, Hangul.
  They differ in three cases: a U+FFFD (a letter to linecaster, which then leaves the word out; a symbol that
  divides the word for dinglehopper), Private Use Area characters (letters for dinglehopper), and a combining mark
  alone (no word for dinglehopper, a token for linecaster).
- **OCR-D's bag-of-words error has no reference implementation** that was found: none in dinglehopper; another
  evaluation tool's measure of the same name uses another formula (the larger of missing and spurious words over
  the reference's). The specification's own illustration keeps punctuation on words, against its word definition.
  `bag-of-words` follows the formula, with UAX #29 words.

**OmniDocBench as a hosted scorer.** The suite has no tags; its versions are branches (`main`, `v1_0`, `v1_5`), so
the scorer `omnidocbench` pins a commit of `main` (`ae0617a6`, 2026-12-07). It needs Python 3.10 or 3.11 (3.10
used: its lxml has no aarch64 wheel for 3.11), is no installable library (its package is named `src`; it writes
`./result` and `./logs` where it is started) and has no lock: its `pyproject.toml` pins its 17 direct dependencies,
and uv resolved 47 further packages freely. The scorer therefore runs
`uv run --project <checkout> --python 3.10 --exclude-newer <date> python <checkout>/pdf_validation.py --config
<work>/config.yaml` in its work folder, the date a setting of the entry (an addition to the plan, to hold the free
packages still), and writes the versions that ran to `environment.txt`. linecaster itself needs Python 3.12, so
the adapter package imports nothing of the suite. uv leaves `.venv` and `uv.lock` in the checkout, untracked; the
scorer checks `HEAD` against the pin and that no tracked file is changed.

- **Result files** (checked by running, on a five-page export written for the test): per-sample scores in
  `<save>_<element>_result.json` (`img_id` is the image's name), per-page edit
  distances in `<save>_<element>_per_page_edit.json`, table pairs in `<save>_table_per_table_TEDS.json`, aggregates
  and `metric_debug.TEDS.timeout_cases` in `<save>_metric_result.json`. There is no per-page file for TEDS or CDM:
  the scorer groups samples by page. `<save>` is the prediction folder's name plus `_quick_match`.
- **Pages and predictions**: a page is named by the file name of `page_info.image_path`, its prediction is that
  name without its last four characters plus `.md`; a missing or empty prediction is an empty page (text edit 1,
  TEDS 0). The suite accepts linecaster's export as it is.
- **Three averages**: the suite averages by page (its leaderboard's numbers), by sample and whole; each is a rate
  of the scorer, and on the test export all 15 of them equal the suite's aggregate file to 1e-12. For its page mean
  of TEDS the suite counts a ground-truth page with a table and no sample as 0; the rows do the same.
- **TEDS timeouts** (120 s a table pair by default) score the pair 0 on both TEDS variants, visible only under
  `metric_debug`; the rows count them (`teds_timeouts`), checked by forcing timeouts.
- **Timings**: 5 pages about 1 s a run with the environment built, about 5 s the first run (fetch and environment,
  wheels cached).
- **CDM is its own scorer, decided by the maintainer (2026-12-14), and validated on aarch64.**
  `omnidocbench-cdm` (`cdm: true`) computes the display formulas' CDM alone (the suite's config names no other
  metric; it still matches every page, and the scores equal those of a full config); `omnidocbench`
  (`cdm: false`) computes everything else and never looks for a toolchain. No setting lets the machine decide.
  The suite's CDM starts `pdflatex` and `magick` (ImageMagick 7, through Ghostscript), each with 30 s; where a
  program or package is missing it does not stop but scores the formula 0, so the scorer proves its toolchain first
  (the programs, every file the suite's templates load, one formula with CJK text rendered). On a six-page export
  written for the test both CDM rates equal the suite's aggregates to 1e-12; a formula with its subscript and
  superscript in the other order scores 1 where its edit distance is 0.25; a formula with CJK text scores 1;
  `{a \over 2}` for `\frac{a}{2}` scores 0.9, the fraction's bar being a token of another name to the suite. On
  the suite's own demo (23 formulas) CDM took about 0.9 s a formula pair on one core, and 13 workers gave the same
  scores. On 15 pages of a wiki's transcriptions with 36 display formulas, the output writing `\frac` as `\dfrac`
  in a third of them, CDM is 1.0 where the suite's edit distance is 0.006.
- **CDM's programs are a pinned toolchain, decided by the maintainer: a general mechanism, nothing hosted.**
  External programs are a catalog kind (`toolchains/<id>.yaml`), declarative, installed by
  `linecaster toolchains install` into the cache without root, every file from its publisher (no archive of
  linecaster's own: the maintainer redistributes no binaries). A package manager with stricter guarantees was
  considered and left out: it needs a store folder that only root can create. `omnidocbench-cdm` requires the
  toolchain `texlive-imagemagick-ghostscript` and takes `pdflatex`, `kpsewhich`, `magick` and `gs` from it alone; it
  no longer looks on the machine. Installed on an aarch64 machine from an empty cache with a `PATH` of the system
  folders only: 45 s, about 300 MB downloaded, 848 MB installed (conda 649, TeX Live 217); the run's record and a
  trace of ImageMagick show the toolchain's Ghostscript 10.08.0 in use where the machine has its own 10.02.1.
  Scores are the same as with another toolchain tried before (TeX Live 2026, ImageMagick 7.1.2-38, Ghostscript
  10.02.1): on the test export, and on all 23 formulas of the suite's demo.
- **Found while building it**: micromamba does not check the hash an explicit list carries, so linecaster checks
  every package itself and micromamba runs offline; a conda prefix and TeX formats hold their path, so an
  installation is written in place and counts from its manifest on, not by a rename; TeX Live's own verification
  of its package database rests on gpg where there is one, so the database's published SHA-512 is pinned in the
  entry and the packages are checked against the checksums it holds. TeX Live 2025 is the latest finished year
  (the current year's repository still moves).
- **On an x86_64 machine** (an RTX 4000 SFF Ada, glibc 2.43), from a copy of the branch: the toolchain's pins for
  that platform, which had only been solved, installed at the first attempt (36 s, 843 MB) and checked complete;
  the OmniDocBench package's tests with the real suite and CDM pass (14), with the same two CDM rates as on
  aarch64; the whole suite (3,420 tests), `catalog verify`, the dinglehopper package's tests (76) and the TEDS
  reference test (52) pass.
- **Not validated**: large page counts with CDM (the suite names about 1 GB of memory for each CDM worker); what a
  formula that does not compile scores (0 without a report, by the code; the rows count the zeros); a glibc older
  than 2.28; a mirror that is down and two installs at once (simulated in tests only); a container job without
  root. Observed and not explained: a page with tables, read in the right order, got a reading-order edit distance
  above 0 from the suite (its predicted order was shorter than the ground truth's).

**The same numbers, checked.** A fixture of 200 pages of a wiki's transcriptions (80 with data tables, 50 with
formulas, 70 plain; the output the ground truth with 3 % of characters changed, cells dropped, one table in ten
output as text, a third of the formulas rewritten, three pages missing), scored with 0.15.2 and with this code
through a `benchmark/2` file with its default metrics, two lanes, strata by slice and table kind: every rate that
keeps its name is equal, value and interval (24 rates, 18 rates on slices, 79 on strata); the old word recall and
share of extra words are what the `bag-of-words` rows' counts give, to the last digit; `pages_scored`, `missing`,
`failed`, `eligible` and the role rates are equal. Scoring took 102.5 s with 0.15.2 and 37.4 s with this code.

## The table score, faster (2026-12-14; aarch64 machine with a GB10 GPU, one core)

TEDS spent its time in the rename cost: every call cut both cells into grapheme clusters again, and the tree edit
distance asks for each pair of cells many times. Now a cell is cut once and all pairs of two tables are compared in
one `rapidfuzz.process.cdist` call (a cluster written as one code point); element scoring computes TEDS-S once per
table pair instead of once per text and lane, and TEDS once per distinct writing of the cells.

| Table (rows × columns), 5 % of characters misread | before | after | TEDS-S (unchanged code) |
|---|---|---|---|
| 5 × 3 | 0.045 s | 0.026 s | 0.001 s |
| 10 × 5 | 0.50 s | 0.014 s | 0.007 s |
| 20 × 8 | 4.96 s | 0.10 s | 0.07 s |
| 40 × 10 | 29.2 s | 0.59 s | 0.45 s |

The first row's time is the first call's imports. What is left is the tree edit distance itself, in Python (the
TEDS-S column). Element scoring of 150 pages with data tables of a wiki's transcriptions (the ground truth against
itself with 3 % of characters changed, two texts, two lanes): 171.6 s before, 12.8 s after.

**Unchanged scores, checked**: every one of the 2,800 element rows of those 150 pages is equal, field by field,
floats bit for bit; the synthetic tables' scores are equal; a test compares the score with the earlier computation
on tables in seven alphabets (combining marks, a carriage return with a line feed, a joiner), in both units, with
spans, missing cells and an empty table. The ASCII path of `units()` is tested equal to the grapheme library's cut.

## Letters of another script are judged against the page's language (2026-12-14)

**Decided by the maintainer** after the first profile of a large ground truth: `other_script_characters` compares
every letter with the scripts of the page's language (recorded for the page, else given), not of its passage's. On
150,941 pages of a wiki's transcriptions of English books, profiled with `--language en`, 245 pages had five or more
letters of another script under the first definition and 656 have under this one (920 with any; 11,431 letters
against 4,968). The difference is the passages the source marks with their language, nearly all Ancient Greek:
their letters were in their passage's own script and counted for nothing. The dimension is there to find pages that
mix scripts, and whether a source marks its quotations must not decide that. The other seven dimensions give the
same values on every page; `long_tail_characters` still judges a letter in its passage's language.

**A page wholly in another language than the one given** (a Greek page in a collection profiled as English, its
regions marked Greek and the page itself unmarked) counts all its letters as another script. That is kept: the
reference is the language the page is read as, and such a page is as far from it as a page can be, which is what
a sample by this dimension looks for. A page that records its own language is judged by that one, before the
language given, so a ground truth that marks such pages as wholes decides it itself. A language recorded only on
every region is not taken for the page's.

**A count by Unicode blocks gives slightly more** (on the same pages about 930 and 664): letters of the Latin
script outside the Latin blocks (phonetic letters, ligatures written as one character; 131 pages have some) are
Latin by Unicode's Script property and are not another script here.

## The page profile and strata rules (2026-12-14; aarch64 machine with a GB10 GPU)

**Decisions.**

- **A profile is computed, never stored**, as a table's kind is: the ground truth keeps what the page holds. A
  benchmark that samples by it records the rules, the language given and each stratum's counts, which is what a
  reader needs to draw the same pages or weigh them.
- **Standard characters are CLDR's main and auxiliary exemplar sets together.** On 10,000 pages of English books
  from a wiki's transcriptions, 1,326 pages have a Latin letter outside the main set and 160 one outside both. The
  main set alone counts every `é`, `æ` and `œ` of a borrowed word or a name (the most frequent after the long s:
  `æ` 1,134, `é` 627); with the auxiliary set what is left is the long s (3,622 letters), the ligatures `ﬂ` and
  `ﬁ` written as one character, and a handful of phonetic and turned letters. Historic letterforms are therefore
  long-tail characters, which is what the dimension is for.
- **A tag without a script takes the exemplar sets of every script its language has a locale in** (`zh`: simplified
  and traditional; `sr`: Cyrillic and Latin). The tag does not say which one a text is in, and with one set alone a
  page in the other would be long tail throughout.
- **A language without exemplar characters is not judged.** CLDR 49 has none for Latin, Ancient Greek, Church
  Slavic, Old English and most other historical languages (it has exemplar characters for 293 locales and scripts
  for 811 languages). Such a passage counts for `other_script_characters` (its scripts are listed) and not for
  `long_tail_characters`; a page with no judged letter has no value there (`unrecorded`). No set is invented.
- **`blank` also asks for no formula**, beyond the plan's "no line with text and no picture or chart region": a
  page whose only content is a formula region without lines is not blank.
- **`digit_share` as a page value is the tenth it lies in** (`0.2`: from 0.2 to under 0.3). The plan gave yes and no
  for the booleans and the counts and left the share open; a stratum per value would be one per page.
- **The counts of a benchmark's page set are not part of its hash; the profile language is.** The counts describe
  what the rule did; the language changes which pages it takes.
- **The licence allows shipping the extract**: CLDR's data files are under the Unicode License v3, which permits
  copies and modifications with the notice; the notice is beside the data (`text/data/cldr.LICENSE`). The extract
  is 207 kB.

**A page without reference text in a score.** Checked on three hand-built pages (a blank page read as blank, a blank
page on which the output has 18 characters, a page of text read right). Counts are pooled, so a blank page adds no
reference characters: read as blank it changes no rate, and what an output writes on it enters the pooled CER as
insertions (18 insertions over the 14 reference characters of the third page: 1.29) and over-extraction. On blank
pages alone (a `blank` stratum, `profile.blank: yes`) CER and word recall have no value (`None`, with the pages
counted) and over-extraction is 1.0 as soon as any output has text, whatever its amount. A blank page may be part of
a benchmark, and belongs there if hallucinated text is to cost something; no page rate describes blank pages by
themselves. A measure for them (the share of blank pages left blank, the characters written on them) is later work.

**Tried.** The new tests (each dimension on hand-built transcriptions in Latin with Greek, Japanese, pre-reform
Cyrillic, Chinese with a rare character, Hindi, Hebrew; the rules: first match, `take`, counts, the prefix within a
stratum, a rule without strata written as before) and the whole suite; `ground-truth profile`, `benchmark init
--strata` and `score` end to end on a fixture of six pages, the evidence giving rates by `stratum` and by
`profile.*`. A profile takes 0.75 ms a page on pages of books (5,000 pages, one core).

**Not tried**: an x86_64 machine; `linecaster score` over several tasks or on a cluster with a benchmark that has
strata rules (the page summaries carry the profile through the same code); a sample of a run (`--sample`) by strata
rules, which the command line does not offer: a run's reader has no ground truth to profile.

## Recipes by component, PP-DocLayoutV4 before line detection, imported text, Wikisource's unmapped classes, a decision model (2026-12-07; aarch64 machine with a GB10 GPU)

**Recipes named after their components.** `squiddle` is `kraken-ppocrv6-medium-doclayoutv3`; two more fill the same
pipeline with PP-DocLayoutV4, and with Tesseract. A 60-page sample of historical book scans, one task, scored a public
OCR leaderboard's way (its harness, normalization 2026-11-30a, scorer 3.0) on each page's Markdown file:

| Recipe | CER, all pages | 60 pages took | Recognition a page |
|---|---|---|---|
| `kraken-ppocrv6-medium-doclayoutv3` | 0.0269 | 75 s | 0.74 s |
| `kraken-ppocrv6-medium-doclayoutv4` | 0.0234 | 69 s | 0.72 s |
| `tesseract-best-eng-doclayoutv4` | 0.0485 | 101 s | 1.29 s |
| the same, no GPU (`CUDA_VISIBLE_DEVICES=`) | 0.0485 | 120 s | 1.71 s |

- **PP-DocLayoutV4 before line detection reads the same lines** as PP-DocLayoutV3 (1,628 on the 60 pages: line
  detection is on the whole page) and assigns them otherwise: 422 regions against 449, the same text on 54 pages.
  The page it gains most on is one PP-DocLayoutV3 called a single picture (15 lines dropped, 288 characters read
  now).
- **Empty pages**: on five of the sample's pages without anything printed PP-DocLayoutV4 returns one `text` region
  as large as the page (confidence 0.49 to 0.92), PP-DocLayoutV3 none. No line is found there, so the page has no
  text and its files are empty; the region stays in the record. On two pages with a faint plate it returns nothing
  where PP-DocLayoutV3 returns a picture.
- **Tesseract on the CPU**: the whole recipe without a GPU took 2.0 s a page (20 Arm cores, one task, start-up
  included): layout 0.80 s, line detection 0.68 s, Tesseract 1.71 s a page, steps overlapping between pages. The
  text is the same as with the layout and line models on the GPU. The sample is in French, German, Latin and
  English; the recipe's recognizer is English.

**The steps after recognition on an imported text.** `linecaster transcribe --pages DIR --after BLOCK` did not do
it: it built the whole pipeline (a recognition preset was required, its servers started) and fetched the page
images again. `--pages` without `--recognition` is now the rule-based steps alone. What they do depends on what
the record holds ([running](docs/reference/running.md#the-steps-after-recognition-on-any-text)):

- **A line recognizer's record** (regions, lines with boxes): paragraphs from geometry, the recipes' case.
- **A model's regions** (a region preset, a grounding or document model): a region is a paragraph.
- **A page as text** (most whole-page presets, a page engine, an imported plain text): lines without boxes and no
  regions. `unicode-paragraphs` made such a page one paragraph, and `flow` then joined the whole page, a page
  number included ("— 24 —le tissu"); `linked-document` alone composed an empty document. Now a blank line ends a
  paragraph, and a page without paragraphs is composed from its lines.
- **Decision: a row end inside such a paragraph is taken for a line end of the print.** That is right for a
  library's OCR text (twenty pages of one tried: paragraphs at its blank lines, "dis-/appointed" joined) and wrong
  for a model that writes a table or a list a row each without blank lines: `flow` joins those rows. A whole-page
  model's 60 pages (1,818 newlines, 906 blank lines) came out as their paragraphs.
- **Scoring does not read the paragraphs.** The OmniDocBench export writes a run's page from its regions and
  lines (a page without regions: as the model wrote it) and applies only a strategy of character rules to both
  sides (`nfc`, `latin-historic`); `unicode-marks` and `flow` need a document and are refused there. OmniDocBench's
  text score compares letters and digits only, so a hyphen at a line's end and the line end cost nothing there.

**English Wikisource: what the unmapped classes hold.** 150,941 Page: pages of 730 scanned books, read from the dump
of 2026-11-01 (four `pages-articles` parts; every page is in it at the revision first read). Read again with 0.14.2
the pages give the text they gave under 0.10 on 150,939 of them, and the same 1,870,909 occurrences of 653 classes
no rule names. Each class was then checked with the importer itself: up to 24 pages a class, the page read with
the element and without it; the difference is what the element gives the page's text.

- **518 classes are typography, layout or nothing**: 68 print no text (spacing, rules, anchors), 450 have their
  text in the page text as the HTML has it. The other 135 were looked at: most differ only by the letters' case
  their CSS gives them (as printed), by zero-width characters, by dot leaders the rule `dot-leaders` leaves out,
  or by text a template hides for alignment (`{{ht}}`, `{{0}}`).
- **Found in the importer, not in the classes**:
  - *link trails*: the letters right after a link were dropped. A template that ends in a category link
    (`{{dropinitial|F|fl="}}`) lost the rest of its word: `"F! since never more` for `"FAREWELL!`;
  - *a role lost to a nested paragraph*: Wikisource's heading templates say `role="heading"`, and the builder
    wraps their text in a paragraph, which was read as a paragraph of its own; the same for list items and
    captions;
  - *the Index's style sheet* was taken in and never applied: a book's own uppercase headings and captions, the
    dashes and spaces after its run-in headings;
  - *text CSS generates* (`::after`) was not read at all.
- **Decisions**:
  - *The long s and ligatures stay as the editors wrote them.* 4,798 ſ on 123 pages of 6 books (4,664 through
    `{{ls}}`, the class `typographic-long-s`) and 211 ﬁ and ﬂ on 119 pages of 15 books stand against the wiki's rule
    and against what every page's record declared. The text is the source's; the record now says what the text
    embodies (those pages leave `long-s` or `ligatures` out of `source.normalized`). A strategy or lane with
    `long-s` and `ligatures` writes s, fi and fl on both sides.
  - *An initial set as a picture is its letter* (the picture's `alt`), a new decision `text`: 455 initials on 448
    pages read "N address" for "AN address".
  - *Headings need no rule*: HTML's ARIA role is enough once the nested paragraph keeps it. A heading without
    `aria-level` is level 2, ARIA's default.
  - *A generated leader is no text* (one mark repeated at least four times), as the conventions already leave out
    the templates' dot leaders.
- **What changes in the 150,941 pages** (0.14.2's reading against this release's): the text of 2,258 pages of 119
  books; about 24,400 characters change case and about 5,100 are added (about 1,000 dashes before list
  entries, the dots 620 empty cells print, the letters after initials and links). Roles: headings 937 to 5,244, captions 1,780 to
  4,874, list items 0 to 19,431, pictures 38,190 to 37,735, paragraphs 736,245 to 709,408; header and footer
  regions as before.
- **Not fixed**:
  - *numbered lists' markers* (`wst_olist`, 384 lists on 232 pages, and plain `#` lists): the numbers come from CSS
    counters and `::marker`, which the importer does not generate, so "(a)" or "1." is on the page and not in the
    text;
  - *`{{TOC page listing}}` between a table's rows* loses its label ("PAGE");
  - *12 pages print a template's name* ("Template:fine#", "Template:ts}vbm"): calls of templates that do not exist
    or were left unclosed, as MediaWiki prints them; the text meant there is not on the page;
  - *a space the editors typed after an image initial* stays ("O NCE upon a time": about 70 places).

**A decision model as a tagger** (`davanstrien/ocr-decision-0.8b`, Apache-2.0, Qwen3.5-0.8B). vLLM 0.30.0 serves it
as it is; the card's own server (flide) was not needed. One request a question, one token, `logprobs` with the top
20: both answer letters were always among them. On six sample pages and three questions the probabilities are the
card's own transformers code's within 0.013 (the same 725 to 885 prompt tokens a request); blank pages answer the
card's text question with 0.17 to 0.18 and text pages with 0.79 to 0.84, the calibrated range the card describes.
A whole-page model's stored transcription of the page that loops is `loop` at 0.84 and `extra` at 0.75; its 14
characters for a blank page are `extra` at 0.67 to 0.74.

Not verified: any of this on an x86_64 machine or on HF Jobs; the recipes on more than the 60 pages; the Tesseract
recipe on English pages alone; the decision tagger's answers against ground truth, its thresholds and its
throughput; the paragraphs step on a model that writes line by line; rebuilding a published ground truth from the
new reading.

## Falcon OCR v1.5 on its makers' open inference engine, without the vendor's image (2026-12-07; aarch64 machine with a GB10 GPU)

`falcon-ocr-1.5` ran the vendor's service in its Docker image: an x86_64 image with fixed ports, Python 3.10 and no
uv, so not on an aarch64 machine and not on HF Jobs. Now it runs on `falcon-perception`, the inference engine the
model's makers publish (Apache-2.0; `github.com/tiiuae/Falcon-Perception` at c457916, "Release Falcon OCR v1.5").

What there was to build on:

- **Stock vLLM cannot serve the model**: vLLM 0.30.0 and 0.34.0 do not know its architecture
  (`FalconOCRForCausalLM`). The vendor's image has a vLLM that does; its source is not published.
- **The model repository's own code** (`model.generate` through Transformers, `trust_remote_code`) reads a page on
  torch 2.11.0 and 2.13.0 and fails on 2.14.0 in FlexAttention's block mask (an index out of bounds). Not used: it
  runs code from the model repository, and the library below is the maintained engine.
- **The library** has an OCR engine (`OCRInferenceEngine`: a paged KV cache, continuous batching, CUDA graphs) that
  loads the weights from a folder, a REST server around it, and an MLX backend. Its PyPI release (1.0.0) is older
  than Falcon OCR v1.5, so the package is installed from the repository at the commit.

Decisions:

- **An engine package behind `linecaster serve`** (`linecaster-falcon`, `falcon-perception.recognition.v1`), as for
  every model vLLM does not serve: no third kind of model server, no port, every executor. The alternative was the
  library's REST server as a task's service.
- **The archive of the commit, not git, is the package's source.** A git (or path) dependency applies the
  repository's own uv index for torch, a CUDA 12.8 build; the commit's archive leaves torch to PyPI, whose builds
  are for CUDA 13 on both architectures.
- **torch 2.11.0 in this environment** (with torchvision 0.26.0): the release the library's lock holds. On 2.13.0
  `torch.compile` of the model fails (`InductorError: Exponent must be non-negative`).
- **The page at most 1,024 px on its longer side**, not the library's OCR default of 1,536: on the first three
  sample pages the text at 1,536 px was 99.5 to 99.97 % the vendor service's and on none identical; at 1,024 px it
  was identical on 15 of the first 16. Everything else is the library's default (float32, 8,192 output tokens,
  1,536 KV pages).
- **One page at a time by default.** The engine runs the library server's loop in a thread (`run_one_step` while
  anything waits or runs) and a call hands its page over; with `max_in_flight` above 1 `linecaster serve` calls it
  from that many threads and the library batches the pages. Batched, a few pages read differently (below), so the
  preset keeps `max_in_flight` 1 and a run may raise it.

Runs on the 60-page sample of historical book scans, one task, scored the leaderboard's way (its harness;
post-processing 3, normalization 2026-11-30a, scorer 3.0; a page at the token cap sealed as its consolidation
seals one), next to the leaderboard's own raw outputs for the same pages, which the vendor's service made:

| | CER, all pages | CER reading | text identical to the leaderboard's |
|---|---|---|---|
| `falcon-ocr-1.5`, one page at a time | 0.0280 | 0.0227 | 46 of 60 pages |
| `falcon-ocr-1.5`, `max_in_flight` 16 | 0.0280 | 0.0227 | 45 of 60 pages |
| the leaderboard's output (the vendor's service) | 0.0273 | 0.0221 | - |

- The same page ends at the 8,192-token cap in all three (a loop), and counts as a page without output. Of the
  pages that differ from the leaderboard's, three plates of scattered labels differ by 0.08 to 0.24 page CER, the
  others by at most 0.02. The leaderboard's driver sent the service a JPEG (quality 95) of at most 2,048 px; this
  run gives the library the page as it is. Whether that is the difference was not tried.
- **Time**: a page took 4.1 s (median, one at a time); the engine was loaded, compiled and warmed up in 19 to 27 s.
  The 60 pages took 355 s one at a time and 199 s with 16 in flight; both include the looped page's 8,192 decode
  steps (95 s alone), which a longer run would spread.
- **What batching gives** (the library called directly, 16 pages): 63 s one at a time, 21 s as one batch (1.3 s a
  page), the same text on all 16. Four engines side by side on the GPU, as four tasks would run them: 248 s each
  for their 16 pages, 3.9 s a page over all: no gain over one engine. So on one GPU only the engine's own batching
  is faster.
- **What batching changes**: through `linecaster serve` with 16 in flight, 57 of the 60 pages have the text of the
  one-at-a-time run; three differ in a few characters (one is 19 characters shorter). The scores are the same. A
  second one-at-a-time run gave the first one's text on all 60 pages.

Not verified: an x86_64 machine; HF Jobs; `flex_attn_safe`, which the library asks for on A40, L40 and RTX
3090/4090 GPUs; other values of `max_in_flight`, and its memory; the library's layout mode (not exposed: `falcon-ocr`
on the layout route still runs the vendor's image); the library's `mlx` backend.

## Four more models of a public OCR leaderboard: PaddleOCR-VL-1.8, PP-DocLayoutV4, Granite Docling V2 2B, Falcon OCR v1.5 (2026-12-07; aarch64 machine with a GB10 GPU)

Three leaderboard rows the catalog lacked (PaddleOCR-VL-1.8, Granite Docling V2 2B, Falcon OCR v1.5), as their
drivers ran them. Two more presets were written, run and left out of the catalog (below): the PaddleOCR-VL-1.8 VLM
alone on whole pages, and Granite Docling V2 500M, which the leaderboard does not have. Checked first on the CPU,
against fake servers and against the leaderboard's published outputs (the decisions below), then on the GPU on
the 60-page sample of historical book scans (the runs below). **Falcon OCR v1.5 read no page**: its vendor image is
for x86_64.

Decisions:

- **The leaderboard's PaddleOCR-VL-1.8 row is the two-stage pipeline**, not the VLM alone: its driver (the
  uv-scripts recipe `paddleocr-vl-1.8.py` at fb8cceb) runs `paddleocr`'s `PaddleOCRVL(pipeline_version="v1.8")`
  (PaddleX 3.8.0: PP-DocLayoutV4, then the VLM on each region behind vLLM 0.30.0), with footnotes and side notes
  kept in the Markdown. `paddleocr-vl-1.8-doclayoutv4` is that.
- **No preset of the PaddleOCR-VL-1.8 VLM alone on whole pages** (the request of `paddleocr-vl-1.6` with the 1.8
  weights was tried): the 1.8 card reads pages with the pipeline only and gives the VLM alone for single elements,
  no leaderboard row is run that way, and on the sample it read far worse than the pipeline (the runs below).
- **PaddleX's pipeline is run, not ported** (`paddlex.recognition.paddleocr-vl.v1`), as `surya.recognition.v1` runs
  its package: PaddleX's box filtering, block merging, crops, prompts and Markdown assembly are the pipeline's own
  code. Its two differences from the driver: the layout model is the ONNX export on ONNX Runtime (the driver: the
  Paddle format on Paddle Inference 3.4.0), and one page goes through the pipeline at
  a time (the driver: 64). vLLM's memory share is the recipe's default 0.7; the leaderboard's job set 0.85 on a
  96 GB card.
- **PaddleX 3.8.0 in the PaddleX environment** (was 3.7.2, which does not know PP-DocLayoutV4). Of the PaddleX
  modules these engines run, only the layout module's files differ between the two releases. `pp-doclayoutv3` and
  `pp-doclayout-plus-l` on ten pages of a 60-page sample of historical book scans, CPU provider: the page records'
  regions, polygons, scores and orders identical under both (byte for byte, once dates and timings are left out).
  Lines, tables and formulas were not compared: their PaddleX modules are the same files in both releases.
- **PP-DocLayoutV4 on ONNX Runtime**: PaddleX returns one quadrilateral per box (`quad`), the boxes in reading
  order, and for some boxes (a running head) no order of their own; the engine keeps the list's order, as for
  PP-DocLayoutV3. It also returns the page's deformation estimate, which the layout preset does not use.
- **Granite Docling's DocLang is read with docling-core, at the release the leaderboard's run had** (2.109.0). On
  the leaderboard's 2,165 published completions of the 2B model: docling-core 2.109.0 gives the Markdown the
  leaderboard scored on every page, 2.105.0 (the lock's until now) on 2,133 (it spaces inline formulas otherwise and
  loses one inside a heading). The adapter read all 2,165 without an error: 20,986 regions, 178 tables, 441
  formulas; its body text (furniture left out) equals the leaderboard's Markdown, compared on letters and digits,
  on 2,153 pages. The other 12 are tables with merged cells, whose text the leaderboard's Markdown table repeats in
  every column a cell spans. 14 blocks of 20,986 are text the model put in the furniture layer without calling it
  a running head: the adapter makes them `header` or `footer` by their place on the page.
- **Granite Docling's server**: no vLLM release serves the model (the newest is 0.34.0). The presets install the
  build the reference script pins (`0.34.1rc1.dev394+g74fe4c1b3`, from that commit's wheel index) and
  `transformers==5.23.0` over vLLM 0.34.0 in a uv-built server environment. The environment built on the aarch64
  machine (44 s with warm caches: that build, transformers 5.23.0, torch 2.14.0).
- **No preset of Granite Docling V2 500M.** Its makers choose 64 or 256 tokens a tile per page with the model's
  density router, a pass of its vision encoder in the client. That is a model in the pipeline's process, which
  linecaster does not have; the alternatives are an engine package that hosts the router, or a fixed route. A
  preset with every page on the fine route was tried (the runs below: empty pages loop on it) and left out, since
  a fixed route is not the model as its makers run it. A preset of it waits for the router in an engine package.
- **Falcon OCR v1.5 is pinned at the commit that released its weights** (`d259a7fb`), and served from the vendor
  image the leaderboard's driver ran (`...@sha256:d0b4120b...`), which ships them: the driver checked the image's
  `model.safetensors` against the v1.5 sha256, the pin's. The image's other model files were not compared with the
  repository's (for the earlier pin they were). The route is the direct one (`skip_layout`), the leaderboard's
  choice and the card's advice; the driver's cap of 8,192 output tokens is the image's.

Runs on the 60-page sample, one task, scored the leaderboard's way with a clone of its scoring harness
(`normalize_outputs` post-processing 3, `score_dataset`: normalization 2026-11-30a, scorer 3.0), next to the
leaderboard's own raw outputs for the same pages. CER reading, micro over all pages:

| Preset | linecaster | leaderboard, same 60 pages | text identical to the leaderboard's | leaderboard, 2,165 pages |
|---|---|---|---|---|
| `paddleocr-vl-1.8-doclayoutv4` | 0.0336 | 0.0336 | 50 of 60 pages | 0.0236 |
| `granite-docling-v2-2b` | 0.0218 | 0.0215 | 49 of 60 pages (the raw DocLang: 35) | 0.0302 |
| Granite Docling V2 500M, every page on the fine route (no preset) | 0.0273 | not on the leaderboard | - | - |
| the 500M model on the coarse route (requests sent by hand) | 0.0283 | - | - | - |
| the PaddleOCR-VL-1.8 VLM alone on whole pages (no preset) | 0.1714 | no such row | - | - |

- `paddleocr-vl-1.8-doclayoutv4`: PaddleX's pipeline against vLLM 0.30.0 (uv-built), the layout model on the CUDA
  provider. Of the 52 pages with reference text, 45 have the leaderboard's page CER; the others differ by at most
  0.0012. So the ONNX export on ONNX Runtime and one page at a time read these pages as the driver's Paddle
  Inference and 64 pages at once did. No region stopped at the token cap; the requests' tokens and finish reasons
  are recorded. A page took 1.9 s (median), all its regions in flight; the server was ready after 44 s.
- **The Granite Docling preset's server does not start on this machine as the preset starts it.** The build's
  precompiled FlashAttention kernels fail at the first forward pass: "CUDA error: the provided PTX was compiled
  with an unsupported toolchain" (NVIDIA driver 580.142, CUDA 13.0). The build's kernels (`_vllm_fa2_C`) hold
  machine code for `sm_80` only and PTX of version 9.2 (CUDA 13.2's; vLLM 0.34.0's kernels, which run here: 9.0),
  read with `cuobjdump`; the GB10 is compute capability 12.1, so the driver has to compile the PTX and this one
  cannot. A driver that comes with CUDA 13.2 or later should take it, and a GPU the `sm_80` code runs on as it is
  (the same generation) should not need the PTX at all: neither was tried. **NVIDIA's CUDA 13.2 compatibility
  libraries make the preset run as it is**: the files of `cuda-compat-13-2` (595.91.07; `libcuda`, the PTX
  compiler) unpacked in a folder and named first on `LD_LIBRARY_PATH`, which a task's server inherits. With them
  `linecaster transcribe --recognition granite-docling-v2-2b` started its own server on the build's kernels and
  read the sample: CER reading 0.0219, text identical to the leaderboard's on 50 of 60 pages, every completion
  finished; the package installed from NVIDIA's repository (595.112.13, under `/usr/local/cuda-13.2/compat`) read
  it the same (0.0219, 46 pages identical). Its description says it is meant for data-center cards. Without them,
  both models ran on a server started by hand, the preset's command with `--attention-backend FLASHINFER` (kernels
  compiled on the machine), named with `--recognition-endpoint` (the table's rows). Whether the build's kernels run
  on other GPUs was not tried here; the leaderboard's job ran the same build on an x86_64 machine.
- `granite-docling-v2-2b`: every completion finished (`stop`) and read as DocLang: 507 regions, 15 formulas, the
  boxes placed on the page. One page differs from the leaderboard's by 0.07 page CER (a caption read with other
  boxes and one line twice), the others by at most 0.007. 60 pages in 70 s with the server running.
- Granite Docling V2 500M (the request of `granite-docling-v2-2b` with `mm_processor_kwargs: {fine_route: true}`
  and the server flag `--trust-request-mm-kwargs`): the server honors the route (a page of 7,499 prompt tokens on the fine route has
  1,931 on the coarse one; a request that names none gets the coarse route). On the fine route 4 of the 60 pages,
  all empty or nearly empty, were answered with a counting loop that repetition detection ended; such a completion
  is no DocLang (one element, never closed) and stays the page's text. On the coarse route 3 of these 4 pages got a
  short answer and 1 looped. These pages have no reference text, so the two routes' CER is about the same here;
  the router the model's makers run would be expected to send such pages on the coarse route. 60 pages in 44 s.
- The PaddleOCR-VL-1.8 VLM alone on whole pages: 2 completions ended by repetition detection, 2 at the token cap (scored as
  they are). The model's makers do not read pages this way.
- PP-DocLayoutV4 on the CUDA provider against the CPU provider, ten pages: the same regions and labels, boxes within
  4.1 px on pages of about 2,000 by 3,000 px. It finds a region on an empty page where PP-DocLayoutV3 finds none.

Not verified: any of the four presets on HF Jobs or on an x86_64 machine; Falcon OCR v1.5 at all (its image is for
x86_64); the Granite Docling build's own attention kernels (the preset's default) on any GPU; vLLM's repetition
detection on DocLang tables; `pp-doclayoutv4` followed by line detection and a line recognizer.

Licenses: PaddleOCR-VL-1.8, PP-DocLayoutV4, Granite Docling V2 and Falcon OCR are Apache-2.0.

## The 0.14 branch from GitHub and on Hugging Face Jobs (2026-12-03; aarch64 machine with a GB10 GPU; Jobs on `l40sx1`)

The branch pushed, two sample pages, the `squiddle` recipe.

- **An installation without a clone, from GitHub itself** (`uv tool install --python 3.12 git+<repository>@<branch>`):
  `catalog verify`, the recipe locally (47 s with the environments' first build) and with `--on ray`; the page files
  of the checkout's run, and the run record names the installed commit.
- **`--on hf-jobs`, launched from the checkout and from that installation** (which takes the commit it was
  installed from): one Job each, images and output in a bucket. The Job installed the pipelines' environment, built
  the two engine packages' environments from the commit's archive, started both servers (39 s) and finished in
  1 min 47 s and 1 min 45 s. The page files are those of the local run on the aarch64 machine.
- **Queues**: a Job on `l4x1` waited 12 minutes for hardware and was cancelled; on `l40sx1` the first waited 12
  minutes and the second 31. Nothing reports a flavor's availability (`hf jobs hardware` lists specs only).
- **Found: a cancelled Job is launched again while its launching command runs** (datatrove's executor treats it as
  ended without its task done). Stop the command first; running.md says so.
- **Not validated on Jobs**: several tasks and Jobs at once, a Job with several GPUs, a vision-language model.

## A Ray cluster of one node, started by hand (2026-12-03; x86_64 machine with an RTX 4000 SFF Ada, 20 GB)

`linecaster ray start --head --num-gpus 1`, then the `squiddle` recipe on twelve sample pages against it, with
`--cpus-per-task 12 --mem-per-task-gb 24` (the node has 20 CPUs and 40.7 GiB, so the default of 48 GiB per task is
refused by the fit check, as designed). Ray 2.59.

- **Each run gave the page files of the local run**: `--on ray --tasks 4` (found on the machine; one task at a
  time on the one GPU), the same again (all four tasks already done, nothing run), `--address` naming the
  cluster, the run submitted with `linecaster ray job submit`, and an installation without a clone. The cluster
  was still up after the runs, and `ray stop` left no process.
- **Ray's token.** The head listens on the machine's network address (`--node-ip-address 127.0.0.1` is replaced
  by it), and Ray guards it with the token in `~/.ray/auth_token` when there is one: a run with `--on ray` and
  no cluster had written it here, and by Ray's code `ray start` writes none and then starts unguarded (not run). A run that finds the cluster on its machine sends the token
  by itself; a named address, `ray status` and `ray job submit` only with `RAY_AUTH_MODE=token`. Without it a
  named cluster looked absent ("no Ray cluster answers"); the error names the variable now.
- **Not validated**: tasks on several nodes, a worker joining from another machine, storage shared between
  machines, more than one GPU.

## The 0.14 branch on an x86_64 machine (2026-12-03; x86_64 machine with an RTX 4000 SFF Ada, 20 GB)

The branch with the fixes of the entry below, twelve sample pages, relative paths.

- **The suites pass**: the core suite (3,271 tests), the engine scripts' and engine packages' tests, `catalog
  verify`, the strict docs build. On the first run, right after the environment was built, the two Ctrl-C tests
  (`tests/execution/test_interrupt.py`) failed under `-n auto`; they pass alone and in a second full run.
- **The `squiddle` recipe**: locally (48 s) and with `--on ray` and no cluster, the same page files; no Ray process
  left.
- **The container's home folder (the open point of 2026-11-20): confirmed here.** `lightonocr-3-0.8b-plain` in the
  `vllm/vllm-openai:v0.30.0` image, twice in a row from an empty folder: the server's start took 149 s, then 72 s
  (torch.compile 8.8 s, then 0.7 s); the whole run 169 s, then 86 s. The folder holds 112 MB afterwards, and no
  container was left.
- **An installation without a clone** (from an archive of the commit served on the machine, as below): `catalog
  verify`, and the recipe locally and with `--on ray`, with the page files of the checkout's run.
- **Found here and fixed: a task's share of the machine's memory was rounded up.** With `--on ray` and no cluster a
  task reserves an equal share; on a machine whose Ray memory (40.6 GiB here) is below the default of 48 GiB the
  share is all of it, and rounded to two decimals it was sometimes more than the node has, so no task fit. It is
  rounded down now.
- **Not validated**: more than one GPU, and a Ray cluster of several nodes.

## An installation without a clone, end to end (2026-12-03; aarch64 machine with a GB10 GPU)

`uv tool install --python 3.12 git+<repository>@<branch>` gave the command in seconds (the core is light). Run from
a folder outside any checkout, two sample pages:

- **What did not work, and is fixed.** (1) No preset of an engine package ran: without the packages' source an
  engine id was not mapped to its class, so the preset had no environment and its server was started from the
  command line's own module as a uv script; `catalog verify` reported a stale index for the same reason (the
  recipe's pipeline hash differed). The engines' classes and capabilities are package data now. (2) `--on ray`
  hung: the package's own folder became the workers' working directory, where `secrets.py` hid the standard
  library's. The workers run the generated pipelines' environment. (3) The run record named no commit.
- **Found on the way, in a checkout too: `--on ray` with relative paths read no page** (`scans/ out/` were looked up
  in Ray's folder for the worker; earlier Ray runs here had absolute or bucket paths). Workers now run in the launch
  folder where the machine has it.
- **Validated with the fixes**, the installation made from an archive of the fixed commit served on the machine in
  GitHub's place (the commit was not pushed): the `squiddle` recipe locally and with `--on ray` (kraken's and
  PaddleX's servers, each in its generated environment), with page files byte for byte those of a run from the
  checkout; `lightonocr-2-1b` in vLLM's image; `catalog verify`. The run record names the commit.
- **Not validated**: the same from GitHub itself once the commit is pushed; `--on hf-jobs` from such an
  installation beyond its dry run (the Jobs' packages are the checkout's, at the installed commit); a Ray cluster
  of several nodes, where a node without the launch folder keeps Ray's folder and relative paths mean nothing.
- **Python**: without `--python 3.12` uv installs the command with the newest Python it has (3.13 here). The verbs
  run in their generated environments (3.12) either way; the other commands then run on 3.13, which is untested.

## Containers keep what they compile, Ray starts itself, environments without a clone (2026-11-20; aarch64 machine with a GB10 GPU)

- **Why containers started more slowly (the open point below): confirmed.** A server's container had `/tmp` as its
  home folder, so what vLLM compiles at its start (torch's compiled graphs, Triton's and FlashInfer's kernels) was
  lost with the container. The home folder is now a folder on the machine, one per image. Measured with
  `lightonocr-3-0.8b-plain` in the `vllm/vllm-openai:v0.30.0` image, 33 sample pages, twice in a row from an empty
  folder: the engine's start took 127 s, then 55 s (graph capturing 61 s, then 12 s; compilation 7.6 s, then
  0.4 s); the whole run 250 s, then 168 s. Not measured on the x86_64 machine. Measured there on 2026-12-03, above.
- **`--on ray` with no cluster running**: the same preset and pages. Ray was started on the machine, the task
  reserved 12 CPUs, 48 GiB and the GPU, its server ran in a container, 33 pages in 172 s, and afterwards no Ray
  process and no container was left. Not validated: a machine with more than one GPU (the share of the machine
  per task is tested with numbers only), and a cluster of several nodes.
- **Environments without a clone: built, not validated end to end.** The scripts generated from the package data
  resolve with uv (the pipelines', kraken's, PaddleX's and Surya's, with the repository's packages taken from a
  pushed commit of the last release). An installation of this branch with `uv tool install git+...` needs the
  branch pushed and was not tried; the docs still install from a clone. Without a clone `--on ray` on other nodes
  and `--on hf-jobs` are not expected to work yet: both take the run's code from a checkout. Tried on 2026-12-03, above.
- **Upload progress bars with bucket output**: left as they are. `HF_HUB_DISABLE_PROGRESS_BARS` would also silence
  the model downloads of the servers a task starts, which people watch; switching off only the uploads needs a
  decision by the maintainer.

## Every vLLM preset on an x86_64 machine, built by uv and in containers (2026-11-19; x86_64 machine with an RTX 4000 SFF Ada, 20 GB)

The same 33 sample pages and 22 vLLM presets as on the aarch64 machine below, twice: every server built by uv
(`--server-env uv`), then with `--server-env auto` on the machine with Docker and the NVIDIA runtime installed. Pages
were read from an object-storage bucket and everything written back to it. The machine has no CUDA toolkit and no
cuDNN of its own. No ground truth: this shows that a preset starts and answers.

- **The core suite** passes there (3,243 tests), and the `squiddle` recipe read 7 pages from the bucket in 53 s.
- **Built by uv: 20 of 22 read all pages**, `paddleocr-vl-1.6`, the DeepSeek family on vLLM 0.29.0 (FlashInfer's
  kernels built with the compiler from PyPI, limited by memory) and `minicpm-ocr-1.0` on 0.34.0 among them.
- **In containers: the same 20** (`vllm/vllm-openai` v0.26.0, v0.29.0, v0.30.0, v0.34.0), no container left behind.
- **The two that fail there fail for the GPU, both ways.** `nemotron-3.5-parse`: NVIDIA's flags ask for
  FlashAttention 3, which vLLM refuses on this card ("FA3 is only supported on devices with compute capability
  9.x"); it ran on the GB10. `qwen3.5-9b`: out of memory at load on 20 GB.
- **A fault of the container option, found here and fixed**: the v0.26.0 image (Ubuntu 22.04) has no user with the
  machine's user id, and torch fails when it asks for the user's name (`getpwuid(): uid not found`); the newer
  images happen to have one. The container's environment now names the user.
- **Containers start more slowly.** For `lightonocr-3-0.8b-plain` the first pages came 1.5 min after the start with
  the uv-built server and 3 min in the container (221 s against 115 s in all); for the larger models the two are
  close (dots-ocr 472 s against 496 s). Supposed then: the container loses vLLM's compile caches when it
  ends, since they are inside it (confirmed and fixed, see the entry above).
- **Bucket output floods the terminal** with the Hugging Face library's upload progress bars;
  `HF_HUB_DISABLE_PROGRESS_BARS=1` was set by hand for these runs. Open.
- **A run into a bucket folder that existed and was emptied does not start**: huggingface_hub 2.4.0's file system
  raises `KeyError` from `exists()` there (its listing of the folder comes back empty and is not kept), where a
  folder that never existed answers "no". A file put into the folder gets past it. Guarding one call in linecaster
  moved the failure to the next `exists()`, so nothing was changed: it needs a fix at the file system, or upstream.
- **Not validated**: a Ray cluster, HF Jobs.

## Every vLLM preset on one machine (2026-11-19; aarch64 machine with a GB10 GPU, 33 pages of mixed samples)

All 22 vLLM presets through `linecaster transcribe ... --recognition <preset> --files ... --formats md`, each with
the server uv built for it (vLLM 0.26.0, 0.30.0, 0.33.0). No ground truth: this shows that a preset starts and
answers, not how well it reads. 17 read all 33 pages as they were; 5 did not start. What stopped them:

- **A setup script changed the shared environment (linecaster's fault, fixed).** `nemotron-3.5-parse` installs
  NVIDIA's vLLM plugin under NVIDIA's constraints as its server starts. It installed into the environment all vLLM
  0.30.0 presets share and replaced torch (2.13.0 by 2.11.0), transformers, Hugging Face Hub and the CUDA libraries
  there. A preset with a setup script now has an environment of its own. The presets that ran after it on the
  changed environment were run again on a clean one.
- **`paddleocr-vl-1.6`: the machine's own cuDNN.** The machine has cuDNN 9.21 installed system-wide, the
  environment cuDNN 9.20 from PyPI. The PyPI wheel has no `libcudnn_engines_tensor_ir.so.9`; cuDNN opens it by name,
  finds the machine's, and the first convolution fails (`CUDNN_STATUS_SUBLIBRARY_VERSION_MISMATCH`). With an empty
  file of that name first on `LD_LIBRARY_PATH` the preset read all pages. Set for the whole run, the same variable
  broke ONNX Runtime's cuDNN in the PaddleX layout server, which uses the machine's: a fix belongs to the vLLM
  server's environment alone. Not built.
- **`deepseek-ocr`, `deepseek-ocr-2`, `unlimited-ocr`: a Triton kernel in vLLM.** vLLM's DeepEncoder attention
  kernel reads a plain module-level float, which Triton (3.7.1 with vLLM 0.30.0) refuses ("Cannot access global
  variable LOG2E from within @jit'ed function"). vLLM 0.33.0 has the same code. With
  `TRITON_ALLOW_NON_CONSTEXPR_GLOBALS=1` all three read all pages. Whether vLLM's own image avoids it was not
  established (no Docker here). Not built into the presets.
- **FlashInfer's kernel build takes the machine's memory.** For DeepSeek-OCR's decoder vLLM has FlashInfer compile
  a kernel (`fused_moe`) as the server starts: one CUDA compiler per core, 20 here, each at 8 to 9 GB, 106 GB
  together on a machine with 121 GB. `MAX_JOBS=4` keeps it to four; the build then took most of the run's 856 s,
  once (later presets reused it). linecaster sets no limit: open.
- **`minicpm-ocr-1.0`: no vLLM 0.33.0 that loads it.** vLLM 0.33.0 has the model class but requires transformers
  below 5.21, and the model type is known from 5.21. With transformers 5.21.1 put into the environment, vLLM's
  processor code fails against it (`find_best_resize() missing ... 'downsample_mode'`). On vLLM 0.34.0
  (transformers 5.22.2, torch 2.14.0) the preset read all 33 pages, 237 regions, every answer ended by `stop`. The
  preset still names 0.33.0: the version is the maintainer's decision, and 0.34.0 is not measured on ground truth.
- **FlashInfer's sampler** was off in every run (`VLLM_USE_FLASHINFER_SAMPLER=0`), as on 17 Nov.
- **Decided by the maintainer (19 Nov) and built**: FlashInfer's sampler off on every machine; a server's
  compilers limited by free memory (`MAX_JOBS`, one per 10 GB); a uv-built server shielded from the machine's
  cuDNN; the DeepSeek family on vLLM 0.29.0, as the recipe they follow (not the Triton switch); `minicpm-ocr-1.0` on
  0.34.0; and a server from its image where the machine has Docker with the NVIDIA runtime (`--server-env auto`),
  uv elsewhere, engine packages always uv. Docker-only was considered and not chosen: clusters without Docker would
  lose vision-language models, a Job cannot start containers, and presets that install into their server would
  each need an image of their own.
- **Validated after the change, with no variable set by hand**: `paddleocr-vl-1.6` on the uv-built 0.30.0 with the
  shield (33 pages, 94 s); `deepseek-ocr` on a uv-built 0.29.0 (33 pages, 544 s with the environment's build and
  FlashInfer's kernels at the limited number of compilers); `deepseek-ocr-2` and `unlimited-ocr` in the image
  `vllm/vllm-openai:v0.29.0` (33 pages each; 597 s with the image's download, 228 s without; no container left,
  the cache's files owned by the user). The image has torch 2.13.0 and Triton 3.7.1 at 0.30.0, as the uv-built
  environment: the DeepEncoder fault is vLLM's, not an installation's.
- **A killed task and its container**: a run on the image `vllm/vllm-openai:v0.30.0`, its task ended with
  SIGKILL while the server loaded: the container was gone 3 s later, no guard left, the GPU free. (The guard removes
  the container as soon as the task is gone; waiting for `docker run` to pass the signal on took the whole grace
  period of 30 s in a first attempt.) What does stay behind a killed task is the idle manager process of the
  executor's progress counts (`multiprocess.Manager`), which holds no GPU and no port: open.
- **Not validated**: an x86_64 machine, and vLLM's own images, for every point above.

## One command line, every model behind a server (2026-11-17, decided by the maintainer; aarch64 machine with a GB10 GPU)

The README's rewrite showed that the front door was the mechanism (`uv run pipelines/<script>.py`, `launch.py`,
`recipes/<id>.py`). The maintainer decided, step by step:

- **Decisions**: one `transcribe` pipeline; verbs run pipelines and nouns manage things, with `--on` always the place
  a run runs and `local` its default; every engine of an engine package behind a server, with no in-process choice
  on the command line; servers started by each task, never listed by hand and never on a fixed port; one locked uv
  environment for each engine package, which nobody creates or names; several GPUs on one machine through `--on
  ray`; per-task servers now, Ray Serve (the open item of 2026-11-12, below) later for Ray clusters; installable
  without a clone.
- **Built on the branch `one-transcribe`**: the single template with the earlier pipeline ids registered; free
  ports (a bound socket handed to `linecaster serve`, a reserved port with a lock file for vLLM and SGLang);
  `linecaster.guard`; `environments/linecaster-<package>.py` with locks, and a generated script for a machine
  without a checkout; the wiring that groups a run's models by engine package; the verbs and the `ray`, `server`,
  `presets list` and `sample write` nouns; page engines in `transcribe`; preset ids as served backends in Python.
  Internally a stage's server components are still the last items of its list (datatrove's last generator lives
  longest); the templates and `Pipeline` add them.
- **Kept as it is**: the merged `score` has its one-process form without `--on`, `--tasks` or `--workers`.
- **A fault found on the way**: a recipe script's `serve`, started by a task, got the recipe's models in addition
  to those the task named, and `linecaster serve` loaded every entry, so each model was loaded twice (fixed in
  `run.serve` and `serving.app`). Earlier served timings of recipe scripts include that.
- **Versions**: the environments of kraken and PaddleX were locked from the `squiddle` recipe's lock (torch 2.14.0,
  Pillow 12.3.0, ONNX Runtime 1.29.0, transformers 5.12.1, PaddlePaddle 3.2.2, numpy 2.3.5), and Tesseract's too.
  `pipelines/transcribe_modular.py` had Pillow 13.0.0, ONNX Runtime 1.32.0 and transformers 5.23.0: PaddleX and
  Tesseract presets outside the recipe now run with the recipe's versions. The PaddleX environment names
  `torch==2.14.0` and `torchvision==0.29.0` itself: PP-FormulaNet's transformers engine needs torch, and its image
  processor torchvision; without them the server did not start ("Unrecognized image processor"). These are the
  builds the recipe's environment had through kraken, so formulas read as before; the `TORCH` table names it.
- **Measured** (the `squiddle` recipe, one task): two newspaper pages, page files (Markdown and text) byte-identical
  between 0.13.1's `recipes/squiddle.py` in-process and `linecaster transcribe --recipe squiddle` with a kraken
  server and a PaddleX server. Wall time for 2 pages: 27 s in-process, 35 s with the two servers (their start-up).
  For 15 pages (one page fifteen times): 108 s in-process, 97 s with the servers. Two runs at once on the machine
  finished without meeting on a port; a task killed with SIGKILL left no server (a test holds this).
  A page engine (Indra OCR) ran through `linecaster transcribe` behind its package's server; its output was not
  compared with an earlier run's.
- **A vision-language model** (`lightonocr-2-1b`, the two newspaper pages): with no `vllm` on the machine,
  `--server-env auto` built vLLM 0.26.0 with uv; the server started on a reserved free port, the run wrote a
  Markdown file per page from the model's answer and left no process behind (1 min 33 s, most of it the server's
  start). Both pages ended with `finish_reason` `repetition`: the model loops on these dense Fraktur pages, and
  vLLM's repetition detection cut it short. The first attempt failed in vLLM: the machine has a CUDA toolkit
  (`nvcc` 13.0.88), so linecaster did not set `VLLM_USE_FLASHINFER_SAMPLER=0`, and FlashInfer's sampler did not
  compile ("ptxas ... Unsupported .version 9.3; current version is '9.0'"); the run stopped with vLLM's own last
  lines. With the variable set by hand it ran. The rule covers a missing toolkit, not one older than the wheel
  needs: open.
- **A vision-language model on layout regions** (`--layout pp-doclayoutv3 --recognition
  lightonocr-2-1b-regions`): a PaddleX layout server and a vLLM server in one task, each on its own port, both
  ready, two pages in 4 min 57 s, a Markdown file per page, no process left. `minicpm-ocr-1.0` did not start in the
  vLLM 0.33.0 environment uv built for it ("model type `minicpm_ocr` but Transformers does not recognize this
  architecture"): the preset's environment, not this change; open.
- **Not measured or validated**: GPU memory for one server per package against one server for all (the GB10
  reports none); an x86_64 machine; Surya, Falcon-OCR and OXR; a Ray cluster, and Ray workers started in the pipelines' environment; HF Jobs, where a
  task builds an engine package's environment from the generated script (the commit must be pushed, so the script
  itself was only unit-tested).

## One vocabulary: what 0.12.0 renamed and how it was checked (2026-11-17, decided by the maintainer)

The maintainer asked for a review of the whole code base and its docs for clarity, with Haystack as the model, and
approved a redesign over several minors (`PLAN-0.12.md`): 0.12 the words, 0.13 a pipeline API, 0.14 engines and
evaluation.

- **Decisions**: a pipeline's unit is a component; the print-shop components and their steps have descriptive names;
  HTTP fetching and the broker stay in the core, with docs of their own. "Step" stays the word for a kind of work:
  "role" read badly in prose, and "block" was what made "step" ambiguous.
- **Checked**: the golden test (`tests/golden/`) holds the sample pages' records, ALTO, PAGE-XML, hOCR, documents and
  texts to what 0.11.0 wrote, the renamed ids apart. Two newspaper pages through `transcribe_modular.v1` (PaddleX
  layout, line detection and recognition, then hierarchy, paragraphs and the document) on an aarch64 machine with a
  GB10 GPU gave byte-identical Markdown and text files under 0.11.0 and 0.12.0; their ALTO files differ only in the
  renamed engine and preset ids. The engine packages' tests pass in their environments.
- **Not checked**: an x86_64 machine (none at hand; the locks' wheels for it are checked by `tests/test_scripts.py`),
  a VLM preset, the kraken recipe on real pages, Ray and HF Jobs. The renames touch no engine code, but a pickled
  pipeline names the new module paths, so a first Jobs or Ray run of 0.12 should be a smoke run.
- `tests/test_engines_catalog.py` and `tests/test_page_engines_catalog.py` had failed since 0.10 (they read a
  preset's edition; CI does not run them). They pass again.

## Scoring for any script, and benchmarks as exports (2026-11-16, decided by the maintainer)

What 0.11.0 decides, after reading OmniDocBench (at 7ddb8df) and Omni Parse Bench (at 4bfb3f6) closely:

- **linecaster runs no external benchmark's code.** A benchmark is its ground-truth format, its scorer and its
  dataset; linecaster exports to it (`linecaster export omnidocbench`) and the benchmark's own evaluation scores the
  export, where its owners run it. The 0.10.5 integrations (`harness.v1`, the OmniDocBench blocks, the extra) are
  removed, and Omni Parse Bench has no export at all: its yes/no tests are generated from its own ground truth, and
  the maintainer wants full comparison with the ground truth, as OmniDocBench does, not test generation.
- **linecaster's own scorer takes the best of both**: OmniDocBench's methodology (elements matched before they are
  compared, tables by TEDS, reading order scored apart, results by attribute) without its limits (its text score
  keeps only `\w` and CJK ideographs, so combining marks are not compared; no NFC; predicted text and tables that
  match nothing are not counted), and Omni Parse Bench's international practice (its comparison fold keeps marks;
  its tags are a closed vocabulary with prose definitions, each label recording how it was made).
- **Element metrics are the default metrics**; the page CER and the word metrics stay, cheap and comparable with
  earlier scores. **`uax29` is the default tokenizer.**
- **Presets are linecaster's own.** A preset's reference (the model card, a reference script at a pinned commit) is
  kept as provenance; an override names its reason, a maintainer's decision for how linecaster runs things (a vLLM
  version, a server setting) or a measurement on linecaster's own ground truth for what the model produces. No
  check that reproduces a reference's numbers is wanted.

### The element scorer

- **Matching**: grapheme n-grams (3) propose up to 8 candidates per element; an element's home is the candidate it
  lies in or holds the most by containment (Sellers' semi-global edit distance of the shorter against the best
  stretch of the longer, a numpy row DP), at least 0.5, ties by similarity, then position. A subsequence measure was
  rejected: it calls any short text contained in any long one. Groups are the homes' connected components (one,
  split, merge, many, missed, extra). A group's sides are compared as wholes and the edits attributed to its
  ground-truth elements, so the element score forgives the order between groups; one output element holding the
  whole page is the page comparison. It is no bound on the page score: on OmniDocBench's demo pages (below) the
  element CER under `diplomatic` is 0.529 against a page CER of 0.516, as wrong matches cost and tables are compared
  by their cells' text where the page texts write HTML. 300 lines of a page match in 0.77 s on
  one core of an aarch64 machine with a GB10 GPU (CPU only).
- **TEDS** is computed by Zhang–Shasha in pure Python from the tables' cells (no HTML parse, no dependency). On 300
  random trees of up to four levels its distance equals APTED's (the `apted` package, installed outside the
  repository for the check) on every pair.
- A page whose paragraphs an output gives in another order scores element CER 0 against a page CER of 0.505 on the
  test page; the order rates (Kendall's share of pairs the other way round, and OmniDocBench's order edit distance)
  carry the difference.
- **Agreement with OmniDocBench's own evaluation** (its 18 demo pages and the demo predictions in its checkout, Chinese
  and English; its evaluation at 7ddb8df in a Python 3.11 environment, CDM off; the same ground truth imported by
  `import.omnidocbench.v1` and the predictions read as lines; aarch64 machine with a GB10 GPU, CPU only):
  - text, per page, linecaster's element NED of text elements (furniture left out) against OmniDocBench's text edit
    distance: Pearson 0.990, Spearman 0.940, mean |difference| 0.046 with `alnum` scoring; 0.985, 0.915, 0.084
    with `diplomatic` scoring (which compares punctuation and spaces OmniDocBench drops). linecaster is higher on
    average (+0.032 with `alnum`) because it counts predicted text that matches nothing.
  - tables, per table, TEDS: within 0.017 of OmniDocBench's on average under `diplomatic` (8 tables; at most 0.08,
    a table with LaTeX in its cells), 0.03 under `alnum`. One table OmniDocBench scores (0.999) is a layout table
    by `table_kind`, so linecaster compares it as text on both sides (`elements.tables: data`).
  - **Calibration: the matching lane is `alnum` by default**, not the first scored lane. Matching by `diplomatic`
    left two of the eight tables unmatched (TEDS 0: `$ \pm $` against `±`, spacing), as OmniDocBench matches on
    normalized text too; `alnum` keeps the letters and marks of every script, so matching stays script-aware.
  - reading order, per page, order edit distance: Pearson 0.57, Spearman 0.45, mean |difference| 0.14 (17 pages),
    after leaving out elements the ground truth's order does not rank (OmniDocBench orders no furniture; 0.55,
    0.42, 0.17 before). The rest is how a split is placed (linecaster: the first of its output elements) and which
    blocks OmniDocBench's match keeps; 17 pages are too few to tune on.
  - The tools on the same pages, as an evaluation would use them: `truth check` reads 18 pages (10 `zh-Hans`, 7
    `en`, 1 `mul`; every page with a `zh-Hans` block), partial reading orders and the transposed sizes;
    `benchmark init` writes a valid definition (all supports from the data, a `Hans` comment); `linecaster score`
    with `strata: [language, match]` gives element CER (`diplomatic`) 0.24 on English elements, 0.61 on mixed
    ones, 0.86 on Chinese ones, the direction OmniDocBench's own groups give (text edit distance 0.07 English,
    0.73 Chinese): the demo predictions are weak on Chinese.
  - Kept as they are (no measurement against them): containment 0.5, short 4, n-gram 3, candidates 8. Open: the
    same comparison on the full OmniDocBench set and on non-English ground truth with several runs.
- `ELEMENTS_VERSION` 1 is in evidence records and `Evidence3.comparable`: a change to how elements are cut, matched
  or attributed raises it.

### Typography from Omni Parse Bench

linecaster's `typography`, `cjk-punctuation`, `checkboxes`, `footnote-markers`, `bullets`, `leaders`,
`superscript-digits`, `romanian-comma-below` and `line-end-hyphens` normalizations, and the `typographic` lane, adopt
the rules of Omni Parse Bench's `omni_parse_bench.normalize.fold` (Apache-2.0).

- *Adopted as they are:* the checkbox glyphs and brackets (to ☒ ☐); the footnote markers (to their label); the
  bullet glyphs at a line's start; the leaders (with the sign rule for a dash before a digit); the superscript
  digits after a digit; the quote and prime classes (″ ‴ and TeX's quotes); the minus sign; the special spaces, the
  four arrow families, the fraction slash, `…`, the decimal middle dot, ≦ and ♢; ∗ as *; the CJK punctuation;
  ş ţ Ş Ţ as ș ț Ș Ț.
- *Adapted:* one-rule catalog entries applied in a lane's order, not one function; `typography` also folds ⁗, ‶ ‷ ‵,
  ‹ ›, the two- and three-em dashes, the small and full-width hyphen-minus and the ′′ NFKC makes of ″ (so it works
  after `nfkc` as well as before); `cjk-punctuation` also maps the full-width ASCII punctuation, the half-width
  ｡ ､ ｢ ｣, the corner brackets, 〝〞〟 and 《》 (as "), 〈〉 (as '), the lenticular and tortoise-shell brackets (as
  [ ]) and 〜 (Omni Parse Bench folds none of the brackets; they are modeled on the guillemets); `leaders` counts
  U+2010–U+2015 and the minus sign as dashes; the Romanian fold is for `ro` only, opt-in, and covers the decomposed
  letter with U+0327; the line-end hyphen rule uses the `regex` engine's `\p{Ll}`, joins only across a line break,
  and is opt-in by name, never in a lane: dehyphenation is a strategy's decision (the 94.5 % measurement).
- *Left out:* lowercasing (the lane casefolds); Omni Parse Bench's LaTeX reading (linecaster has `latex-text`);
  removing every Cf and private-use character (`invisible` keeps its fixed list); spacing accents after a letter as
  combining ones and ´ between letters as an apostrophe (rules for TeX-copied text that change letters); the CJK
  middle dots as · (・ separates words in Japanese); gershayim as " (Hebrew-specific); `squeeze` and wrapping
  hyphens' continuation positions (matchers, not normalizations). No measurement was made: no default names the
  lane.

### Tags: vocabularies and taggers

- **The labelling method is Omni Parse Bench's** (its `docs/tagging.md` and `vocab.py`, Apache-2.0, credited in the
  vocabularies' `provenance`): a closed vocabulary with one definition per label (what counts, what does not);
  prompts generated from the definitions, never paraphrased; answers named after the property; the reason asked
  first; a blind panel of two and a third on splits, settled per scheme by a rule (default: the third must agree
  with the first member; `majority` and `first` as reviews decide); a cache keyed by the hash of everything shown;
  the undecided written for review; evidence from computed (the geometry tagger) to the model panel. Undecided
  means nothing is recorded: a missing tag is never `no`.
- **The design of the model tagger** is the module docstring of `linecaster.engines.tagging` (the gate of a design
  document was waived by the maintainer's instruction to implement the plan autonomously).
- **The geometry tagger's defaults are the definitions' figures, not measured**: `max_tilt` 5° (the definition's
  own); `tiny` below 0.6 of the median body line height (6 pt fine print against 10–12 pt body type is 0.5–0.6, a
  running head or footnote at 8–9 pt, which the definition excludes, 0.7–0.8); `min_body_lines` 5; `elongation` 3
  (a single glyph's polygon gives no angle); `multi_column` overlap across the lines ≥ 0.25, along them ≤ 0.1,
  `full_width` 0.8. Geometry cannot see a half turn (an upside-down page with level baselines is `rotated: no`), and
  `tiny` is relative only (no dpi).
- **No preset of the model tagger**: the panel's members and their order (the first the one found right more often)
  come from a pilot review, as in Omni Parse Bench's recipe.
- **Open**: measure the thresholds on reviewed tags; a review page for `linecaster.tagging-review/1`; corrections
  applied last; the audit (the panel asked about the rules' decisions); a fixed review sample; a tagging slot in the
  pipelines.

### Working choices, until there is a reason to change them (2026-11-16; the maintainer has no preference yet)

- **`suppressed`** means content the source records but itself keeps out of the page's text (a library's label in
  the scan); `removed` is a linecaster step's decision to drop something. Written for the vocabulary, since nothing
  defined it before.
- **The model tagger ships no preset**: its panel waits for a pilot review of the models' answers.
- **TEI `unclear` stays `illegible`**: its text is kept, but scoring writes it as U+FFFD, so no model is scored
  against a reading its transcriber doubted, at the cost of counting those characters as errors even when read
  right. An `uncertain` status (rendered, and counted or not by a benchmark) is the alternative if that cost shows
  in an evaluation.

### Descriptions in the body

`page-layers-described` puts what an annotator wrote about a zone in the body, after its region (a picture without
lines in its place; the page's last). In a document it is a `paragraph` block with the role `description`: the
document format's block kinds stay as they are, and the role says what the text is.

### OmniDocBench's ground truth, imported

- On 10 of the 18 pages of OmniDocBench's demo ground truth, `page_info`'s width and height are the image's size
  transposed while the polygons fit the image; `import.omnidocbench.v1` does not rescale such pages and keeps the
  stated size (`omnidocbench__stated_size`). Imported without `--read-images`, `truth check` reports their boxes
  as outside the image.
- Its block `text` rejoins words divided at a line end ("evap-" + "orator" as "evaporator", also "point-of-" +
  "contact" as "point-ofcontact"); the importer keeps the printed division mark on the line and records the
  source's joined word as `joined` edits, so `divided-words` writes OmniDocBench's form.
- It gives no `order` to page furniture and discarded elements, so its pages' reading order is partial by
  construction.
- Decision: its `en_ch_mixed` is the page language `mul` (BCP 47's multiple languages), the raw value kept on the
  source.

## Tesseract on other scripts (2026-11-15, aarch64 machine with a GB10 GPU; CPU only)

The script samples (`linecaster.testing.scripts`) drawn as page images with the installed fonts (`script_image`:
DejaVu Sans, Gargi for Devanagari, Phetsarath for Thai, Noto Sans CJK; no Mongolian font was installed) and read by
`tesseract.recognition.v1` (tesserocr 2.12.0, Tesseract 5.5.3) with tessdata_best's script models at the pinned
commit, on the samples' line boxes; character error rate (code points, `diplomatic` lane), 19 to 71 characters per
sample, so one error is 1.4 to 5 points:

| Sample | Model | words joined (before) | Tesseract's line text | and `preserve_interword_spaces` |
|---|---|---|---|---|
| Latin | `script/Latin` | 0.0 % | 0.0 % | 0.0 % |
| Fraktur | `script/Fraktur` | 0.0 % | 0.0 % | 0.0 % |
| Greek, polytonic | `script/Greek` | 0.0 % | 0.0 % | 0.0 % |
| Cyrillic, pre-reform | `script/Cyrillic` | 3.6 % | 3.6 % | 3.6 % |
| Arabic | `script/Arabic` | 71.7 % | 26.7 % | 30.0 % |
| Hebrew, pointed | `script/Hebrew` | 81.8 % | 15.9 % | 22.7 % |
| Devanagari | `script/Devanagari` | 0.0 % | 0.0 % | 0.0 % |
| Thai | `script/Thai` | 106.9 % | 106.9 % | 3.4 % |
| Chinese, vertical | `script/HanT_vert`, mode 7 | 89.5 % | — | — |
| Chinese, vertical | `script/HanT_vert`, mode 5 | — | 57.9 % | 5.3 % |
| Japanese, vertical | `script/Japanese_vert`, mode 5 | — | 50.0 % | 0.0 % |
| Chinese, simplified, horizontal | `script/HanS` | — | 90.6 % | 6.2 % |
| Chinese, traditional, horizontal | `script/HanT` | — | 87.5 % | 28.1 % |
| Japanese, horizontal | `script/Japanese` | — | 53.3 % | 0.0 % |
| Korean | `script/Hangul` | 43.3 % | 43.3 % | 10.0 % |

- The engine wrote a line as its words joined by spaces. Tesseract's words of a right-to-left line come out in
  reading order but each with its letters in visual order (`مسب` for `بسم`); its line text (`GetUTF8Text`) is in
  logical order. Thai, Chinese, Japanese and Korean got a space between letters Tesseract reads as words of their
  own; Tesseract's `preserve_interword_spaces` leaves them out but drops spaces in Arabic and Hebrew, so it is a
  per-script setting (the Thai, Hangul and vertical presets).
- Vertical lines need page segmentation mode 5 (a block of vertical text); mode 7 reads one or two characters.
- English is unchanged by the line text: on 54 lines (the sample page with 4 and 8 lines, the Latin, Fraktur, Greek,
  Cyrillic and Devanagari samples; `eng` and `script/Latin`), the words joined and Tesseract's line text were the
  same. Real scans were not tried; the x86_64 machine was not at hand.
- The remaining Arabic and Hebrew errors are in the vowel marks and points; the Cyrillic ones are ѣ read as ъ; most
  of the horizontal traditional Chinese ones are ASCII commas read for the full-width ones (the `diplomatic` lane
  does not fold them). The horizontal Chinese and Japanese pages are the samples' texts set horizontally, built in
  the engine's test.
- Drawn pages are clean: these numbers say the engine reads each script in its direction, not how well Tesseract
  reads scans of it.

## Transcription strategies and release versioning (2026-11-15, decided by the maintainer)

**Why.** Measuring Wikisource's 10,067 words divided across a page break (the wikisource-cp-gt dataset, whose
transcriptions mark them with `{{hws}}`/`{{hwe}}`) showed that linecaster dehyphenated by a rule nobody had chosen:
the document builder's `resolve_mark` (squiddleocr's rule) removed the hyphen of ordinary divided words rightly
(9,696 of 9,722 without a lexicon, 9,685 with the item's text as one) but joined compounds divided at their own
hyphen wrongly (of 345: 94.5 % without a lexicon, `steellike`, `railroad`, `welldisposed`; 56.8 % with the item
lexicon, which also wrongly kept `to-day` where the item attests it). Text was changed silently in other places too:
NFC and drop-capital edits in every "as written" text, `normalized` edits stored in the records, three fixed text
variants written by default, a hyphen join inside the `reading@1` lane. The maintainer: "Dehyphenation strategy is a
sensitive, language- and script-specific, opinionated decision. It can be present in recipes, but cannot be default."

**What was decided.**

- `literal` (the readings exactly as given, not even NFC) or a named strategy (normalizations in order, mixed and
  matched); applied when a text is written, never stored; no text written by default; no dehyphenation by default.
  An unresolved division mark under `flow` joins without a space and stays (`de-pends`): nothing is guessed.
- "Verbatim" is now literal, "readable" normalized; "diplomatic" survives only as a lane.
- Lanes are comparison strategies built from the same normalizations; CER counts grapheme clusters; a ground truth
  declares what its transcription embodies and scoring warns on a mismatch.
- The catalog is versioned by the release, as Haystack's components are: no editions, no lock, no migrations; an
  index of hashes makes a change of behaviour visible in review; run records name every entry with its settings and
  hash. Data formats keep their own versions, rise only on an incompatible change, and are upgraded on read.

**Parity**, on the frozen 0.9 code and data:

- Scoring: every CER and role rate of the scoring fixture the same as 0.9's with `unit: codepoint`; the lanes give
  the old lanes' output on hand-made and random text (`reading` without its hyphen join).
- Text, on 40 random items of the recomposition parity generator: the page text equals 0.9's `verbatim_txt` (all
  40); the literal document equals 0.9's lines-mode document, and with `unicode-marks+flow` its reflowed document,
  block by block (the legacy spans that counted a removed mark clipped); `latin-historic+unicode-marks+flow` Markdown
  equals `readable_md` apart from formulas (`$$...$$`) and pictures, which the document writes and `readable_md` left
  out.
- The Wikisource items (wikisource-cp-gt's item Markdown, written by 0.9.3), 40 items (20 random, 20 with divided
  words) rebuilt with `divided-words+flow`: 26 identical; of 176 differences, 174 are page-break words the source
  does not mark, which 0.9.3 dehyphenated by default and 0.10 keeps as printed (`re-member`), 2 spacing (0.10 the
  better). Every word the source marks is written whole as before. The dataset keeps them as printed (the
  maintainer: "leave them as printed").

## linecaster's own document instead of Docling's (2026-11-14, decided by the maintainer)

Docling was a good start and linecaster outgrew it: the DoclingDocument had no place for what the data model knows
(formatting, the region of each piece of a continued paragraph, a picture's image), and its serializers decided the
HTML and Markdown. The page's or item's document is now `linecaster.document` (`linecaster.document/1`), built by
the same composition rules as before (blocks by content role, paragraphs as recomposed or as laid out, continuations
across pages, the policy's layers and table rules, sections) and written by linecaster's own serializers (HTML,
Markdown, text, the complete JSON). docling-core stays only as the extra `docling`, for the Docling importer and the
SmolDocling adapter. What decided the details:

- **Parity with the old builder, on content.** The frozen pre-recomposition builder
  (`tests/blocks/composition/legacy_builder.py`, a DoclingDocument) and the new document agree block by block (kind,
  text, layer, heading level, section, grid, each origin's page, box and characters) on the fixtures and 40 random
  items, from lines and from paragraphs, with and without sections: 53 cases. The one difference is a gain: an origin
  now names its own region where Docling's region map gave a continued paragraph its first region only.
- **The region labels stay as strings** (`text`, `section_header`, `page_header`, ...): released layout presets map
  their models' labels onto them, and their hashes include those maps. They are linecaster's vocabulary now
  (`region_label`, `LABEL_ROLES`); only the name Docling went.
- **A one-time exception to "released editions never change"**: `docling-composition@1`, `squiddle@1` and
  `item-texts@1` were removed from the lock rather than kept as legacy, since their engine is gone; run records
  naming them resolve only with 0.8.x. `squiddle@2` names `linked-composition@1`.
- **Names**: a preset is named after its model or its method (`linked-composition`: paragraphs linked across page
  breaks), never with generic words (`document`, `default`). The item stage has no recipe for now: `item-texts` said
  nothing about what it does, and its normalization (`latin-historic`) is to be replaced (open items).

## Ground truth from any source (2026-11-14, decided by the maintainer)

Ground truth is read by importers, a step of its own (`import`), into the data model; a public source's markup is
read through declarative conventions in the catalog, layered (`mediawiki` < `enwikisource`), the one kind of entry
that names a source (CLAUDE.md's scope exception). Wikitext is read by one parser, wikitextprocessor, in
`linecaster-mediawiki`: the page's HTML built by MediaWiki's rules (Cite, Math through texvcjs, Poem,
TemplateStyles, ProofreadPage's header and footer), read by the HTML converter under the wiki's conventions, every
line anchored in the revision. The reader reads no network: wikitextprocessor would fetch a wiki's interwiki map and
ask Wikidata; Wikidata is never asked, and a Wikidata link resolves only to the text its call brings. Against a
Parsoid-based dataset of 141,461 English Wikisource pages: words equal on 99.0 % of the pages with text (0.09 % of
the characters differ), lines anchored 99.0 %, every formula of the old dataset found on its page as KaTeX reads it
(8,557 against 8,220; the old one missed formulas in table cells and in lost footnotes).

## The scorer against two existing evaluations (2026-11-13, aarch64 GB10)

`linecaster score` run on the stored outputs of two existing evaluations, against their ground truths imported as
transcriptions, to check that linecaster's lanes and counts reproduce theirs.

- **A ground truth of 2,165 expert-transcribed pages** (DoclingDocuments, read with `formats.docling.from_docling`)
  against the stored output texts of two models (a kraken line recognizer and a 0.8B VLM; 2,165 and 2,146 pages
  without producer errors), compared page by page with the evaluation's own score records: the full text and the
  body text, in `diplomatic@1` and `reading@1`, have the same substitutions, deletions, insertions and hits on every
  page, so the same corpus rates (for example 0.03446 diplomatic and 0.02794 reading, full text, for the line
  recognizer). The ground truth's text rendered from its DoclingDocuments equals the evaluation's own on all pages.
  `reading@1` follows that evaluation's reading lane as its records were made (its markup removal, quotes, dashes,
  invisible characters); the evaluation's later table regrouping for index tables is not part of it.
- **A proofread ground truth** (running head, body, footnotes and running foot as text, no boxes; imported by a
  script of the evaluation's), 1,652 pages with text of a squiddle run, `ascii-alnum@1` (the evaluation's ASCII
  letters and digits): the reference lengths equal on every page, the edit distances on 1,642. The 10 others all
  hold a table: linecaster renders a table region from its cells, the evaluation from the table's lines. Corpus
  rates: full text 1.2348 % (the evaluation) against 1.2403 %, body 1.3742 % against 1.3797 %. Scoring took 14 s for
  the 1,657 pages, reading the records included.
- A failed page counts as an empty output in linecaster (the run is then not eligible), where the evaluations leave
  it out: the VLM's corpus rates over all 2,165 pages are higher than over its 2,146 (0.0885 against 0.0813
  diplomatic, full text).

## Page records in the annotation model: sizes (2026-11-13, aarch64 GB10)

The upgrade `page_2_to_3` run over real page records of three evaluation runs on proofread pages (three record files of
the squiddle recipe, one each of the grounding and transcription presets; read-only copies), sizes per page as
JSON Lines, gzip of a file and Parquet (zstd, the page record as a JSON string column, as `PageParquetWriter`
writes it):

| Records | Pages | page/2 JSON | page/2 gzip | page/2 Parquet | page/3 JSON | page/3 gzip | page/3 Parquet |
|---|---|---|---|---|---|---|---|
| squiddle (layout, lines, words, typography, paragraphs, DoclingDocument) | 1,657 | 81.6 KB | 14.2 KB | 11.1 KB | 50.1 KB | 10.9 KB | 9.2 KB |
| transcription mode (text-only lines, raw completion) | 2,210 | 8.8 KB | 0.8 KB | 0.8 KB | 7.2 KB | 0.8 KB | 0.7 KB |

- The squiddle records lose 39 % as JSON and 17 % as Parquet. The stored DoclingDocument was 9.5 KB of JSON per
  page (page/2 without it: 72.1 KB); the rest comes from leaving defaults out and from the words' ids
  (`<line>_w<n>`, derived again).
- The upgrade takes 2.2 ms per squiddle page in Python and keeps every page text (the transcription's
  `text`) except where page/2's stored row `text` was stale: on 3 of 500 pages it was computed before typography
  dropped an uncertain page number, which page/3 classifies `removed` and leaves out, as page/2's transcription did.
- The grounding records came from 0.7.3, whose parser fault left most of them without lines; they are no size
  measure of the grounding mode.

## LightOnOCR-3's grounding mode (2026-11-13)

Presets `lightonocr-3-0.8b-grounding@1` and `lightonocr-3-4b-grounding@1` (the maintainer's decisions: separate
presets; `page_number` placed by position as PP-DocLayout's; `aside_text` body text; the card's 4096 tokens).

Measured in an evaluation outside linecaster (141,461 proofread pages of 680 printed books, page images as lossy
WebP, 64 A40, linecaster 0.7.3, vLLM 0.30.0; its evidence records hold the numbers), against
`lightonocr-3-0.8b@3` and the `squiddle` recipe on the same pages:

- **The parser's fault in 0.7.3:** the model writes a block's content on the placeholder's line for 927,909 of
  951,891 blocks (only list blocks start their items on the next line); 0.7.3 took a placeholder only alone on its
  line, so 128,509 page records had no text. Fixed after 0.7.3; the measurements below parse the raw completions
  again.
- Completion tokens: +25.8 % against transcription mode (mean 598 against 475; per page median +24.4 %), as the card
  says. First requests ending at the cap (4096): 102 (transcription mode 68); the repair at 8192 kept 92, 10 still
  capped: the card's cap stands.
- vLLM's repetition detection (simulated with the model's tokenizer after every token, placeholder lines included):
  of 141,341 finished grounding completions the defaults (8-100 tokens, 16 times) would stop none (the largest repeat
  count of a finished one 14.9); 4-100 x 10 or 8-100 x 8 would stop 40 each. Of 113 stopped completions, 53 are dot
  leaders running on (a contents page with about 17 printed dots where the model writes about 120): the stop is
  right, the rest of the page is lost (open: a repair pass for `repetition` with other sampling, to be measured).
- Parse on real output: 0 unknown labels, 151 malformed placeholder lines, 406 pages without placeholders (377 empty
  completions, 29 on blank or plate pages), 29 pages with text before the first placeholder.
- `page_number` by position: of 43,652 numbers found in the ground truth's running head or foot, 80 placed as a
  footer that the head holds.
- Character error rate (letters and digits, lowercase): full page 0.79 % (transcription mode 1.09 %, squiddle 1.09 %;
  figure descriptions are out of the text), body 1.13 % (transcription 2.23 %, squiddle 1.11 %). Running heads and
  feet against the ground truth's: recall 69.3 %, precision 91.7 % (squiddle 94.2 %, 91.3 %): the 0.8B labels 35,093
  running heads `title`.
- Page records, mean per page: grounding 17.0 KB JSONL (1.8 KB in Parquet with zstd), transcription 11.4 KB,
  squiddle 90.1 KB (words with boxes, paragraphs, the DoclingDocument, ten steps).

## Repetition loops and vLLM's repetition detection (2026-11-12, x86_64 machine with 8 RTX A6000)

A VLM that loops writes the same few tokens until `max_tokens`, and the repair passes send it again at larger caps,
where it usually loops again: with `lightonocr-3-0.8b@3` (4096, then 8192, then 12,288) one looping page costs 24,576
tokens and about 85 s, holds up its task and leaves about 10,000 characters of repetition in its text. linecaster
cannot tell a loop from a dense table that needs more room: both end `length`.

Evidence from an evaluation outside linecaster, on printed book pages:

- 5,010 LightOnOCR-3-0.8B completions (2.06 M tokens): 15 stopped at the cap, all exact loops on one plate page; the
  other 4,995 finished. That page loops in about 3 of 4 runs whatever its pixels (15 of 20); when it loops, all three
  passes loop (85 s); the first repair rescued 2 of 9.
- vLLM's check (vLLM PR #35451, `v1/core/sched/utils.py` `check_sequence_repetition`) simulated exactly on the 5,010
  completions, with the model's tokenizer and the check after every token:

  | Pattern (tokens) | `min_count` | Finished completions stopped | Loops stopped | Tokens at the stop, median / max |
  |---|---|---|---|---|
  | 1-100 | 10 | 18 | 15/15 | 97 / 622 |
  | 2-100 | 6 | 4 | 15/15 | 85 / 374 |
  | 2-100 | 8 | 0 | 15/15 | 91 / 498 |
  | **4-100** | **10** | **0** | **15/15** | **127 / 622** |
  | 8-100 | 16 | 0 | 15/15 | 211 / 994 |
  | any-50 | any | - | 14/15 | - |

  The loose settings stop legitimate repetition: dot leaders of a table of contents (`. . . . .`), an asterism row
  (`* * * *`), tables of empty or elided cells (`<td></td>` six times, `<td>...</td>`). One loop's unit is longer
  than 50 tokens, so `max_pattern_size` 100.

Decision: the chat option `repetition_detection` passes vLLM's field through (defaults 4-100 tokens, 10 times; off
unless set), and nothing else: no client-side detector, no penalties or logits processors. The presets' own guards
(the n-gram processors of DeepSeek-OCR and Unlimited-OCR, MiniCPM-OCR's `no_repeat_ngram_size`, the repetition and
presence penalties of GLM-OCR, olmOCR 2, Nemotron Parse and Qwen3.5) stay: they are the model authors' settings and
make loops rarer, detection only ends a loop that happens anyway. vLLM before 0.17.0 (the first release with the PR)
and other servers ignore an unknown field without a word (vLLM logs it at debug level), so the option is refused
for them.

Validated on vLLM 0.30.0 (one server, `--data-parallel-size 4` over 4 RTX A6000, `lightonocr-3-0.8b@3`,
`transcribe_vlm.py --window 16 --tasks 8 --workers 8`, commit `42254ad`, defaults 4-100 tokens, 10 times):

- The looping page, 5 runs with detection on: it looped in 4, and each loop ended `repetition` after 100 tokens, the
  page in 1.2 s, no repair (with detection off: 24,576 tokens, about 85 s); the fifth finished by itself.
- The other 499 pages, runs alternating off, on, off, on: 692, 698, 713 and 710 pages a minute (43, 43, 42 and 42 s;
  the two `off` runs differ by more than `on` from `off`, so the check's cost is below this measurement's noise).
- Text: 134 pages differ between the two `off` runs (character difference 1.41 %), 117-129 between an `on` and an
  `off` run (0.93-1.51 %), 134 between the two `on` runs (1.52 %).
- **One page that finished in the three other runs ended `repetition` in one `on` run**: a list of illustrations the
  model wrote as an HTML table in three runs (1,928 characters) and with dot leaders (`. . . .`) in this one, where the
  check stopped it inside a long dot run after 213 tokens, losing the rest of the page (784 characters). A one-token
  unit repeated 40 times is also a 4-token pattern repeated 10 times, so `min_pattern_size` 4 does not spare a long
  dot leader; whether the model would have ended the leader cannot be told from this run.

Second round with linecaster's defaults changed to 8-100 tokens, 16 times (a run of one token is then stopped after
128 tokens; in the simulation they stopped every loop, at 211 tokens median), the same server and pages, commit
`28f9510`:

- The looping page, 5 runs: it looped in 4, each ended `repetition` after 188 tokens, the page in 1.5 s, no repair.
- The 499 pages, off, on, off, on: no page ended `repetition` (998 pages with detection on). 617, 716, 712 and 696
  pages a minute; the first run after the server's start was the slow one (it also sent one repair), the other
  `off` run and the two `on` runs are within 3 %.
- Text, over these four runs and the first round's two `off` runs: `off` against `off` 0.99-1.70 % of characters
  differ (6 pairs), `on` against `off` 0.84-1.59 % (8 pairs), `on` against `on` 1.13 %: detection changes no more
  than sampling at temperature 0.2 does from run to run.

**Decision (the maintainer, 2026-11-13): on by default** for every chat preset whose server takes it (vLLM 0.17.0 or
later), as a default of linecaster's adapters rather than in new preset editions; released editions keep their
content and hash, and the setting in effect is recorded per step and in `pipeline_sha256`. Measured on
LightOnOCR-3-0.8B only.

Still open for the other models: the simulation over the
other VLMs' evidence (dense and empty tables, tables of contents, indexes; DeepSeek-OCR and Unlimited-OCR on table
pages, since their processors exempt table tags and vLLM's check has no exemptions).

## GPU page decoding in a transcription run (2026-11-12, x86_64 machine with 8 RTX A6000, 124 vCPUs)

The `squiddle` recipe (layout, lines, recognition, tables and formulas served by `linecaster serve`, one per task) on
Ray, 8 tasks with one GPU each, over 500 lossy JPEG 2000 page scans of 21 printed books (25 pages each), from a
local checkout of the `image-decode-gpu` branch (commit `0eda6d1`); wall time from the launch to the last task,
model warm-up included, and the model blocks' `model_seconds` summed over the pages:

| Input, `--image-decode` | Wall | layout | lines | recognition | Text differs from the first row |
|---|---|---|---|---|---|
| JPEG 2000, `cpu` (Pillow, as 0.5.13) | 110 s | 319 s | 300 s | 491 s | — |
| JPEG 2000, `auto` (nvJPEG2000) | 66 s | 80 s | 109 s | 179 s | 57 pages (11.4 %), similarity 0.994 |
| WebP q80 (`webp-lossy-q80@3`), `auto` (Pillow: no GPU decodes WebP) | 68 s | 97 s | 123 s | 197 s | 264 pages (52.8 %), similarity 0.963 |

- Every model step is served here, and the server decodes each request's image again (three decodes per page): keeping
  decoded pages in a process saves nothing across requests, the GPU decoding is the gain. The model seconds fall with
  it although they time the model call only, probably because the server's Pillow JPEG 2000 decodes hold the GIL in
  the threads beside the model's (not profiled).
- nvJPEG2000 refused 48 pages, 24 of each of two books (their encoding, not chance); those were decoded with Pillow, and
  their texts equal the first run's exactly. So the models give the same text for the same pixels, and the 57
  differences (of the 452 pages decoded on the GPU, 12.6 %) come from the GPU's pixels alone. Without ground truth this
  says how often the text changes, not whether it gets better or worse. Similarity: difflib's ratio between the two
  texts of a page, averaged over the pages that differ.
- The WebP copies change far more text than the GPU decoding (they are a second lossy encoding; their pixel difference
  was not measured here), and they are about as fast without any GPU decoder: libwebp decodes quickly.
- Served blocks did not yet count `gpu_decoded`/`cpu_decoded` (the server decodes); they now count them from the step's
  `decoder`.

## PNG level for VLM requests (2026-11-12, aarch64 GB10 machine)

8 page scans thumbnailed to 2,048 px (as `lightonocr-3-0.8b`'s requests), Pillow PNG encoding: level 6 (Pillow's
default) 637 ms/page and 3.01 MB, level 3 216 ms and 3.14 MB, level 1 147 ms and 3.30 MB, level 0 70 ms and 7.00 MB;
every level decodes to the same pixels. Requests now use level 1 (`PNG_LEVEL`): the PNG only travels to the server.

## libwebp's method in a whole conversion (2026-11-12, x86_64 machine with 8 RTX A6000, 124 vCPUs)

`convert.py --preset webp-lossy-q80 --set image.method=M` (linecaster 0.5.11) on the same sample of 10,000 lossy JPEG
2000 page scans in 668 books (`--sample 10000 --sample-per-item 16 --sample-seed 2026`), GPU decoding, libwebp 1.6.0
encoding on the CPU, input and output on a network mount. Whole-run pages/s, median file size, and the median PSNR
to the JPEG 2000 decoded by Pillow (100 pages):

| method | pages/s | median size | PSNR |
|---|---|---|---|
| 1 | 138 | 485 KB | 41.36 dB |
| 2 | 133 | 415 KB | 41.10 dB |
| 3 | 99 | 401 KB | 41.61 dB |
| 4 | 100 | 402 KB | 41.61 dB |
| 5 | 93 | 397 KB | 41.53 dB |
| 6 | 62 | 386 KB | 41.53 dB |

Method 0 had no clean run (it was resumed); on 40 pages, encoded with Pillow directly, it gave files 27 % larger than
method 4 (673 against 506 KB median) at the same PSNR. In a whole conversion method 4 costs about 30 % of the
throughput against methods 1 and 2, for files 17 to 25 % smaller and the best PSNR; methods 5 and 6 save 1 to 4 % more
at up to 1.6 times the time. Decided: `webp-lossy-q80@3` uses method 4 again (libwebp's and Pillow's default); the
earlier per-image measurement (below) had suggested a gain of speed that a whole run does not show.

## Image conversion on the GPU (2026-11-12, aarch64 machine with a GB10 GPU, 20 CPU cores)

626 page scans as lossy JPEG 2000 (about 470 KB each, median about 2,000 x 3,600 px) converted to WebP q80
(`webp-lossy-q80`), nvImageCodec 0.10.0, Pillow 13.0.0 with OpenJPEG 2.5.4 and libwebp 1.6.0:

- **Decoding, GPU against CPU**, same colour handling after both: nvJPEG2000 differs from OpenJPEG by at most 1 of
  255 in every image, in 0.0027 % of the channel values (median; at most 0.0033 %); no image is identical. Lossless
  JPEG 2000 decodes identically. nvJPEG against libjpeg-turbo on 6 colour JPEG scans: at most 3 of 255, in about
  1.7 % of the values (its own inverse DCT and colour conversion; fancy upsampling is already on, off gives up to 10).
- **Throughput, local disk**: 626 pages in 20 s with GPU decoding (about 31 pages/s), 2 min 2 s with CPU decoding
  (about 5 pages/s); the encoding is libwebp on the CPU either way.
- **The outputs**: no WebP of the two runs is byte-identical; decoded, they differ by 48.5 dB PSNR (median of 63
  pages, at worst 44.9 dB), against 40.3 dB between a WebP and its JPEG 2000 source: lossy WebP amplifies the
  decoders' one-step differences in a few blocks, far below its own loss. Published images that must not depend on
  the machine need `accel=cpu`.
- **Hub buckets**: input from one bucket and output to another. Written one by one, the Hub takes about 4 files a
  second however many threads upload (1 thread: 0.8/s, 16: 4.4/s; it answers with 429 beyond), while reading scales
  (1 thread: 4 files/s, 16: 35/s): 626 pages took 2 to 3 min. With the converter's four stages (fetch, decode,
  encode, write; the fetching and writing windows bounded apart from the CPUs) and the files going up in batches
  (`HfApi.batch_bucket_files`, up to 128 a call), 626 pages took 47 s (805 a minute), no 429.
- **Pillow's JPEG 2000 decoder holds Python's GIL**: 4.6 pages/s with one thread, 4.3 with eight (WebP encoding
  scales: 2.6 to 17.6). Pillow 13's source says why: the decoder pulls its input through Python (`pulls_fd = 1` in
  `decode.c`; OpenJPEG reads through `j2k_read` → `_imaging_read_pyFd`), and `decode.c` releases the GIL only for
  decoders that do not; it never calls `opj_codec_set_threads`, so OpenJPEG decodes on one thread (`OPJ_NUM_THREADS`
  changed nothing). Pillow's JPEG decoding scales partly (45 to 142 pages/s with 8 threads), its JPEG encoding with
  optimized Huffman tables not at all (90 to 70). With Pillow, processes are the parallelism for JPEG 2000; the
  converter decodes one at a time per process. The working copies stay at full resolution (the maintainer's decision):
  no `reduce`. A CPU conversion therefore runs one worker process per CPU; with GPU decoding one per GPU
  is enough (the GPU decodes and libwebp encodes in threads).
- **x86_64 machine with 8 RTX A6000 and 124 vCPUs (AMD EPYC 7513), the same conversion** of 2,000 lossy JPEG 2000
  page scans on a network mount (read once before, so every run reads from the page cache), output to the same mount:

  | Run | Workers, tasks | Time | Pages/s |
  |---|---|---|---|
  | Pillow + libwebp in a process pool (the simplest script) | 64 processes | 77 s | 26 |
  | the same | 124 processes | 63 s | 32 |
  | local, CPU decoding | 124, 124 | 66 s | 30 |
  | Ray, CPU decoding | 124, 124 | about 50 s | 40 |
  | local, GPU decoding | 8, 64 | 34 s | 58 |
  | local, GPU decoding | 8, 8 | 29 s | 69 |
  | Ray, GPU decoding | 8, 64 | about 57 s | 35 |
  | Ray, GPU decoding | 8, 8 | 28 s | 71 |

  One page on one idle core: 0.75 s to decode, 0.88 s to encode (1.6 s; on the GB10 machine 0.35 + 0.39 s). nvJPEG2000
  against OpenJPEG on 200 of these pages: at most 1 of 255, under 0.005 % of the values; 2 grayscale pages nvJPEG2000
  refused were decoded by Pillow. With GPU decoding the GPUs ran at 0 to 60 % and the CPUs about half idle: libwebp
  sets the pace. What made the difference: one worker per CPU when the CPU decodes (Pillow's JPEG 2000 decoder holds
  the GIL), no CUDA start in CPU runs (124 processes starting CUDA at once took about 40 s), windows kept between a
  worker's tasks, and few long tasks (on Ray every task is a new process, which starts its windows again).
- **libwebp's method at quality 80** (100 of the 626 pages, GB10 machine, one encode per process):

  | method | s/page | size against 4 | PSNR to the source |
  |---|---|---|---|
  | 0 | 0.086 | +15.5 % | 40.24 dB |
  | 1 | 0.110 | +13.0 % | 40.26 dB |
  | 2 | 0.148 | +3.1 % | 39.83 dB |
  | 3 | 0.375 | −0.2 % | 40.34 dB |
  | 4 | 0.376 | 0 | 40.34 dB |
  | 5 | 0.413 | −1.2 % | 40.20 dB |
  | 6 | 0.611 | −3.8 % | 40.17 dB |

  Methods 0 to 2 skip libwebp's search for the best encoding decisions. These are times for the encoding alone, one
  image per process: they do not carry over to a whole conversion, where decoding, I/O and the windows set much of
  the pace (the whole-run comparison below). `webp-lossy-q80@2` used method 0 on their strength; `@3` is method 4.
- **What nvJPEG2000 refuses**: 2 of 200 pages on the x86_64 machine (30 of 2,000 in the runs above), grayscale JPEG
  2000 files whose code blocks use the vertically causal context (code-block style 0x08 in COD; the accepted files
  use 0); nvJPEG2000 rejects the stream while parsing it ("Bad jpeg"), whatever the output layout. Pillow decodes
  them.
- Fixed on the way: nvImageCodec's decoder and encoder are not safe to call from two threads at once (a crash), and
  `HfFileSystem.exists` is not safe from many threads (its directory cache); the converter lists each output folder
  once and writes to object storage without a temporary name.

## Repair passes on by default for LightOnOCR-3 0.8B (2026-11-12)

`lightonocr-3-0.8b@3` repairs at 8192 tokens and then, if needed, at 12,288. On the 33-page trial of table and formula pages (one RTX A6000,
vLLM 0.30.0), 5 pages stopped at 4096; repaired at 8192, 4 finished and one (a dense table) hit 8192 again, while at
12,288 all 5 finished (the longest after 8,958 tokens). A third run, the repair over the existing first-pass records at
8192, finished 3 of 5: a page that had finished after 7,959 tokens hit 8192 at temperature 0.1. 12,288 leaves room for
both; with 18,000 tokens of context a repair of up to 13,840 tokens fits beside the largest page prompt. The pass
escalates in at most two repairs (three passes): 8192, then 12,288 (twice and three times the first 4096), each sent
only while the pass before stopped at its cap; a page keeps the first completion that finished, else its first. On
the trial's figures this gives 4 of the 5 pages at 8192 and the fifth at 12,288, without 12,288-token requests for
the pages that finish at 8192.

Checked on the same 33 pages with `@3` itself (linecaster 0602da6, one RTX A6000, 3 minutes with the server's start):
6 pages stopped at 4096 (the first pass samples at 0.2, and a sixth looped this time); 5 finished at 8192 (2,334 to
7,520 tokens; the looping page's repair ended its loop at 2,334) and the dense table hit 8192 again and finished at
12,288 after 8,958 tokens, keeping its third pass. Stats: `repair_sent` 7, `repair_stop` 6, `repair_length` 1,
`repair_kept` 6; every page written, no rejects.

## Recipe scripts (2026-11-11, aarch64 GB10)

Since 0.5.0 no pipeline script installed `linecaster-kraken`, so linecaster could not run its own `squiddle` recipe:
`uv run launch.py squiddle IMAGES OUT --on hf-jobs ...` stopped in the dry run with "preset kraken-ppocrv6-medium@1
needs engine 'kraken.recognition.v1', which is not installed"; `--backend served --endpoint` does not help on Jobs,
whose servers listen on loopback. `pipelines/transcribe_modular.py` (PaddleX and Tesseract) can run every preset its
slots accept but the three kraken recognizers (9 of 12 recognition presets, all of the other slots).

Decision: the recipes stay YAML in the catalog, and each gets a uv script of its own, `recipes/<id>.py`, as its
environment and entry point (the pattern of one script per recipe, run as `hf jobs uv run <script URL> IN OUT`
without a checkout, but holding no logic: everything stays in the package and the catalog).
`transcribe_modular.py` stays engine-generalist. The scripts take linecaster from its `main` branch on GitHub (git
sources): with path sources a script fetched from its raw URL fails, since uv resolves `path = ".."` against the
directory the command runs in (checked with `pipelines/bind.py` at v0.5.1:
"Failed to build `linecaster @ file:///...`: does not appear to be a Python project"). A tag would make the URL
reproducible but needs the tag in the script it tags; `main` was chosen. A run from a checkout uses the lock, whose
linecaster commit moves when it is relocked with `--upgrade-package` for linecaster's packages.

Locks (packages): `recipes/squiddle.py` 214 (the modular script's 181 minus linecaster-tesseract and tesserocr, plus
35: linecaster-kraken, the kraken fork, torch, torchvision, triton, lightning and the CUDA libraries only torch uses);
`recipes/item-texts.py` 124 (the same as `pipelines/bind.py`). torch stays 2.14.0: only through linecaster-kraken's pin,
in `recipes/squiddle.py.lock` and the engine test scripts; the modular script's lock has none. HF Jobs of a recipe
script (`jobs.dependencies`, no `--commit`): `linecaster`, `linecaster-kraken`, `linecaster-paddlex` from
`git+...@main`, the OpenCV stub and the kraken fork at their locked commits, and 190 constraints (torch 2.14.0,
torchvision 0.29.0, paddlex 3.7.2, onnxruntime-gpu 1.29.0, ...). One page (`iiif_page_8.jpg`) with `squiddle@1` from
a copy of the script with path sources (the branch did not have `run.recipe` on GitHub yet): 20 s, md and hOCR
written, the run record naming `squiddle@1` and its hash.

## Open items

- **Internationalization: the long-term plan** (2026-11-15, the maintainer: English texts first, this as soon as
  possible). linecaster's defaults are now free of Latin-historic assumptions (nothing normalized unless a strategy
  says so, grapheme-cluster errors, the `alnum` lane over letters, marks and digits of any script), but other scripts
  and ground-truth traditions need, in this order:
  1. **Script, language and direction as data**: page, region and line carry an ISO 15924 script, a BCP 47 language
     and a writing direction (left to right, right to left, vertical), from the source where it says so (PAGE-XML's
     `primaryScript`, `primaryLanguage`, `readingDirection`, `textLineOrder`; HTML `lang`/`dir`; TEI `xml:lang`),
     else from Unicode's Script property; renderings write them back (HTML `lang` and `dir`, PAGE's attributes).
  2. **A script test set**: fake pages in Latin, Fraktur, Greek, Cyrillic, Arabic, Hebrew, Devanagari, Thai,
     Chinese, Japanese (vertical), Korean and Mongolian, covering combining marks, scripts without spaces, right to
     left, mixed direction, vertical writing and division marks; every scorer, renderer and importer test runs over
     it.
  3. **A scorer for any script**: `scoring.metrics.words` strips combining marks (its `[^\w\s]` has no `\p{M}`):
     Devanagari, vocalized Arabic, pointed Hebrew and Thai words fall apart, so word recall, over-extraction and role
     words are wrong for them (the CER is not affected). Words by Unicode's word boundaries (UAX #29), a declared
     tokenizer per script where those are not enough (Thai, Lao, Khmer, Myanmar need a dictionary), a character
     unit where words mean little (Chinese, Japanese: a line counts as one word today); benchmarks name their
     tokenizer.
  4. **Geometry and order by writing direction**: the line assigner's rows (sorted by `x0`), XY-cut and XY-Cut++
     (left group first) and the recomposition's margins follow the direction; vertical writing as columns, right to
     left; a layout model's learned order stays first. Imported ground truths keep their source's order already.
  5. **Normalizations per writing tradition**, as catalog data with their source named (Unicode data, Unihan,
     established mapping tables): Arabic (tatweel, vowel marks, alef and hamza forms, Persian and Arabic yeh and kaf),
     Hebrew points, Greek polytonic to monotonic, Cyrillic pre-reform letters, CJK variant and traditional and
     simplified characters, kana iteration marks, Indic nukta; with comparison strategies built from them.
  6. **Importers where such ground truth lives**: TEI (with conventions for `choice`, `sic`/`corr`,
     `abbr`/`expan`), line-level datasets (a line image and its text without a page: a line-only transcription in
     the data model), IIIF annotation pages (linecaster writes them, reads none), and conventions entries for further
     source families, each declaring what its text already is.
  7. **Benchmarks across traditions**: one definition per ground truth in its evaluation's repository, with
     conventions, lanes and tokenizer stated; evidence compared like with like within a script.
  8. **Recognizers per script**: presets for models that cover other scripts, with their scripts declared, routed by
     the existing by-script dispatch.

  Start with 1, 2 and 3 (they define the contract and make later results trustworthy), then 6 (ground truth drives
  the rest); 4, 5 and 8 as languages come in. Scripts, languages and directions are standards (Unicode, ISO 15924,
  BCP 47); a source's conventions are catalog data, never code.

  **Status on the branch `i18n` (2026-11-16):** 1 to 6 are done in a first form, 8 is begun (Tesseract's script
  models as presets, measured on drawn pages: "Tesseract on other scripts" above), 7 is the evaluations' work.
  - 1: `language`, `script`, `direction` classifications, checked (BCP 47 well-formedness only, no registry
    lookup; ISO 15924 by its shape, since ISO lists more codes than Unicode's Script property: `Jpan`, `Latf`),
    resolved through what encloses a target; inference (`linecaster.text.scripts`) only on request, never stored.
    PAGE-XML, ALTO, hOCR, HTML, documents and IIIF read and write them.
  - The PAGE language table (`linecaster.formats._languages`) was generated once from the PAGE 2019 schema and the
    ISO 639-3 code table (`iso-639-3.tab`); 30 PAGE names were mapped by hand (listed in the module). ALTO's and hOCR's three-letter codes are recorded as the
    ISO 639-1 code where one exists (BCP 47's canonical form; `eng` is well-formed but no valid tag).
  - 3: tokenizers `whitespace` (marks and joiners kept), `uax29`, `characters`; dictionary segmentation for Thai,
    Lao, Khmer and Myanmar is not there. Options: ICU's dictionary break iterator (PyICU: a native build, as an
    extra named after it) or PyThaiNLP (Thai only, Apache-2.0). `uax29` gives Thai per character, which overcounts
    words but is deterministic.
  - 5: Arabic, Persian, Hebrew, Greek and Russian normalizations. Not done: `indic-nukta` (NFC already decomposes
    the nukta letters, which are composition exclusions; a nukta-removing fold for comparison would be a choice,
    not a fact), CJK variants and traditional/simplified (Unihan's `kSimplifiedVariant`/`kTraditionalVariant` and
    `kZVariant` would give a many-to-one comparison fold; Unihan is under the Unicode License v3, permissive with
    its notice kept: the maintainer to decide whether a catalog entry may carry derived data with that notice;
    OpenCC's phrase tables, Apache-2.0, go further but need a phrase matcher), kana iteration marks.
  - 6: IIIF annotation pages and a TEI subset are read; line-level ground truth is a page with one line over the
    whole image.
  - Ordering by direction does not touch a layout model's learned order (PP-DocLayoutV3 keeps its own).
  - The opt-in rule step that records inferred scripts and directions (planned) is not built: nothing needed it
    yet, and a direction is needed before recognition, when there is no text to infer it from; a source or an
    option states it.
- **Transcription levels instead of `latin-historic`** (2026-11-14, the maintainer: "not fit for purpose anymore"):
  its eight replacements have no principle. To follow OCR-D's ground-truth levels 1, 2 and 3 (the rules as data in
  `OCR-D/gt-MufiLevelRules`, GPL-3.0: a catalog pin, not copied in), gaps filled from Unicode's decompositions, not
  by hand; ground truth and OCR compared at one level. A plan for the maintainer first.
- **Content roles in the page files** (2026-11-13): ALTO, PAGE-XML and hOCR write a region's region label, so a role
  without one of its own comes back as the role of its label (marginalia as paragraph, page_number as header,
  endnote as footnote). PAGE-XML has region types for marginalia, page-number, endnote and others: writing the PAGE
  type of the role (`ROLES`) and reading it back would keep them. The page files also resolve labels, levels and
  orders by the latest annotator, not by a policy's `precedence`.

- **Ray Serve is the model server of choice for the future (decided 2026-11-12, not to be built yet).** Today each
  task starts its own server (`ModelServer`, `ChatModelServer`) and holds a GPU for its whole duration, also while it
  works on the CPU. Ray Serve would make a cluster's GPUs one pool of model replicas that the tasks call, so GPUs that
  wait on CPU work could serve other tasks and pipelines; Ray is already in every pipeline script (`linecaster[ray]`),
  and its batching is opt-in (`@serve.batch`), so one page per request stays (the determinism rule). Not chosen:
  Triton (its gain is dynamic batching across requests, which would make a page's result depend on what else is in
  flight; kraken would run in its Python backend, as in `linecaster serve`), and LitServe, BentoML, TorchServe, KServe,
  Seldon (little beyond `linecaster serve`, or Kubernetes only). Worth building once a profile of a real multi-node
  run shows GPUs mostly waiting on CPU work; to settle then: the server outside the run (its versions and
  configuration in the run record), and HF Jobs (no Ray) keeping today's servers. A CTC recognizer gains nothing from
  vLLM (no autoregressive decoding, no KV cache): its speed comes from batching within a page and, if needed, an ONNX
  or TensorRT export inside its engine.
- A recipe of PaddleX and Tesseract presets for the engine-generalist modular script
  (`pipelines/transcribe_modular.py`, which has no kraken), once it is decided what "tested" means for a recipe now
  that evidence has left the catalog: for example a smoke test every recipe must pass (its pipeline built and run on
  a few generated pages, without failed pages) before it is released.

## Manifests and HTTP without an external package (2026-11-10, aarch64 GB10)

- Decided: linecaster depends on no external package for manifests or HTTP. `linecaster.formats.manifests` parses
  IIIF Presentation 2/3 (and one level of Collections) and METS/MODS (also inside OAI-PMH) with lxml;
  `linecaster.net.http` makes its own httpx clients and runs one retry loop for the direct path and the path through
  proxies, with linecaster's own sliding-window rate limiter (`linecaster.net.limits`). No retry library.
- Parity, manifests: a temporary test compared the new parser with the one used before on every manifest fixture
  of the test suite and on variants of each (a commit and its revert in the history): no difference in pages, image
  URLs, fallback URLs, OCR links, labels or metadata.
- Parity, HTTP, against one local server, the layer used before and the new one side by side (direct path): the
  same final result, trace entries (`tries`), attempt count and error for a plain 200, 503 twice then 200 (waits 2 s
  and 4 s), 520 once, 503 throughout, 403, the 404 fallback (to a 200, a 404, the same URL, a 503 throughout), a 429
  with `Retry-After` in seconds and as an HTTP-date (the pause), a 429 with `pause_on: []` (retried after its
  `Retry-After`), a 503 with `Retry-After` in seconds and as a date, `stop_on: [403]`, a response cut by the deadline
  per attempt, a refused connection, `max_retries: 0`; 12 requests at `3/1` and `5/2` took 4.1 s with both rate
  limiters. The only difference was the length of one pause after an HTTP-date `Retry-After` (1.3 s against 2.0 s:
  the date has whole seconds, so the wait depends on when in the second it was sent). The path through proxies:
  the existing proxy tests pass unchanged with both.
- Lock changes: the scripts with the old extra lose three packages (the manifest and HTTP package, its rate limiter
  and its retry library); `bind.py`, `launch.py` and the three test scripts gain h2, hpack, hyperframe and
  fake-useragent 2.2.0 (and httpx, httpcore where they were missing). torch is unchanged in every lock.

## Preparing 0.4.0: S3 in the core, reproducible Jobs (2026-11-10, aarch64 GB10)

- `s3://` is core: linecaster depends on `datatrove[io,s3]` (datatrove's `s3` extra is s3fs) and has no `s3fs` extra.
  Relocked with uv 0.13.6: torch unchanged in every lock (2.14.0 in `tests/test_engines_catalog.py`,
  `tests/test_page_engines_catalog.py`, `pipelines/transcribe_page.py`, `tools/cuda_probe.py`; none elsewhere). The
  four scripts that had the extra kept every version. `bind.py`, `launch.py` and the three test scripts gained s3fs
  (2026.7.0; 2026.6.0 in `tests/test_engines_catalog.py`), aiobotocore 3.10.0, botocore 1.43.117, aioitertools 0.13.0,
  jmespath 1.1.0 (and wrapt 2.5.2 where it was missing), and moved python-dateutil 4.0.0 → 2.9.0.post0 (botocore's
  `python-dateutil<3`).
- How a Job gets the lock's versions. datatrove's `JobsPipelineExecutor` (through `huggingface_hub.run_uv_job`) runs
  `uv run --with REQ ... --python 3.12 launch_pickled_pipeline.py PIK` and passes nothing else to uv. With uv 0.13.6,
  `uv run --with` ignored `UV_CONSTRAINT`, `UV_OVERRIDE` and the `constraint-dependencies` and
  `override-dependencies` of a `UV_CONFIG_FILE`; `--with-requirements` with a `-c` line inside applied constraints,
  but `run_uv_job` cannot pass it; a script's own `[tool.uv]` applied both. Pins as `--with name==version` would
  install packages a lock holds only for other platforms (the locks hold win32-only ones such as win32-setctime) and cannot
  override (surya-ocr's `pillow<11` against the lock's 12.3.0). Hence a launcher: a uv script named like datatrove's,
  its inline metadata the requirements, the lock's index packages as `constraint-dependencies` (which only bound
  what the requirements bring) and the script's `override-dependencies`, running datatrove's launcher.
- Checked without a Job, for every pipeline script: `uv pip compile` of the requirements (linecaster and its engine
  packages from the checkout in place of the archive), `-c` the constraints, `--override` the overrides, Python
  3.12, linux x86_64 and aarch64 (`aarch64-manylinux_2_34`: onnxruntime-gpu's aarch64 wheels need it): every
  resolved version is the lock's, nothing outside the lock. `transcribe_page.py` without the override does not
  resolve; without the constraints 27 of its packages resolve to other versions. The launchers of `bind.py` and
  `transcribe_page.py` ran with `uv run --python 3.12` (`--help`) and imported the lock's Pillow (13.0.0, 12.3.0)
  and torch (2.14.0).
- Not checked on HF Jobs: the launcher in a Job, the Jobs images' uv versions reading a script's `[tool.uv]`, and a
  script environment in place of `uv run --with`'s, which is layered over the image's Python (the servers the
  pipelines start come from the image's `PATH`, not from Python imports, so nothing should depend on the layering).
- `--commit` is required only where it is used: without a script, for a script in the linecaster checkout and for a
  source that points into the checkout. A derivative's script outside the checkout that takes linecaster from a git
  tag, branch or rev runs on Jobs without it.
- The six tests that failed on `main` (five in `test_allocate_proxies.py`, one in `test_tables.py`) patched
  `os.cpu_count`, but since 0.3.1 the worker count uses `available_cpus` (affinity and cgroup quota): on a machine
  with more CPUs than the test assumed the counts differed. The code was right; the tests now patch
  `available_cpus`. `tests/test_engines_catalog.py` failed on `pp-doclayoutv3@1`, released before
  `paddlex.layout.v1` had `reading_order`; the option is listed as added later, as kraken's `compile_backbone` is.

## linecaster as a generalist tool (2026-11-10)

- linecaster names no collection, site, institution, project or machine; project-specific code, defaults and names
  belong in derivatives. The recipe name `squiddle` is neutral and stays.
- `--namespace` is required with `--on hf-jobs` rather than taken from the logged-in account
  (`huggingface_hub.whoami`): a Job is billed to its namespace, and an account's token may reach both a personal and
  an organization's namespace, so an implicit choice could spend the wrong one silently. A required flag puts the
  namespace on the command line and in the run record, fails while the options are checked, before anything
  is launched and without a call to the Hub, and follows "no default presets": a run names what it ran.
- The User-Agent stays datatrove's `HF-Research/1.0`, deliberately: datatrove is integral to linecaster, and its
  `HTTPFetchReader` sends the same.
- The catalog's evidence records left (linecaster is not a data repository); the measurements stay in these notes.
  The evidence format and the tooling that produces evidence, evaluations and ground truth stay: the run record and
  the recipe stamps (what a measurement names), page records with per-step `measurements` and the traces (what it
  measures), `ManifestReader(existing_ocr=True)` and the `TranscriptionConverter` (reference transcriptions as
  `ocr_original` or `ground_truth`) and the writers (datasets). Scoring stays with the evaluation.
- `--naming squiddleocr` became `--naming flat --suffix .paddle`.

## Dependencies cleaned up; the modular script without kraken (2026-11-10, aarch64 GB10)

- `uv lock` (and `uv lock --script`, uv 0.13.6) applies the `[tool.uv.sources]` of path and git dependencies, not only a
  project's or script's own: a script with `linecaster[pybookget]` from a path or a git tag and no direct `pybookget`
  locked pybookget from linecaster's own source; a script with `linecaster-paddlex` from git and no direct
  `opencv-contrib-python` locked the stub as a git subdirectory at the same commit (a relative path source inside a
  git dependency), and listing it directly as well gave the same lock. The pip interface (`uv pip compile`,
  `uv run --with`) does not apply them: `linecaster[pybookget] @ <archive>` alone failed (pybookget is not on PyPI).
  Hence the sources in the packages that need them, and `jobs.dependencies` reading the rest from the script's lock.
- Relocking the scripts with their direct `pybookget`, `kraken`, `opencv-contrib-python` and `s3fs` removed, and the
  `s3fs` extra instead, kept every package and version in every lock; dropping `torch==2.14.0` from
  `transcribe_page.py`'s overrides kept torch 2.14.0 there (surya-ocr allows `>=2.7,<3`).
- `transcribe_modular.py` without `linecaster-kraken`: 219 → 184 packages, all removals (kraken, torch 2.14.0,
  torchvision, triton, Lightning, coremltools, the CUDA libraries only torch used, ...); nothing else moved.
- `uv run --script` does not remove what a script no longer lists from its cached environment: after the relock the
  modular script's environment still had kraken and ran the `squiddle` recipe in-process, until
  `uv sync --script pipelines/transcribe_modular.py` removed it (then the run stops with the `CatalogError`).
- The `squiddle` recipe against a server from `tests/test_engines_catalog.py`'s environment (kraken, PaddleX,
  Tesseract; `pipelines/transcribe_modular.py serve --recipe squiddle`) from the kraken-less script with
  `--backend served --endpoint`: one page of a folder of 17 mixed scans, no failed pages. Not compared with an
  in-process run.
- The runs recorded here with `pipelines/transcribe_modular.py --recipe squiddle` ran at the linecaster commits they
  name, when the script had kraken.

## The goldens retired (2026-11-10)

A derivative's goldens were the check that the modular pipeline reproduces that derivative line for line; they did
that through the migration (sample-60 1,560/1,560 lines, tables-7 651/651, in-process and served, on an aarch64 GB10
and an x86_64 RTX 4000 SFF Ada machine). With the migration done they are retired: no standing check replaces them,
and a change that moves numerics is judged when it is made. Removed: `tests/parity/` (`compare_goldens.py`,
`compare_exports.py`), the `parity` marker, and the `constraint-dependencies` list in every script, which held the
goldens' versions. Relocking without the list kept every third-party version (only the constraint entries left the
locks; the test scripts' locks also caught up with the local packages' versions). HF Jobs no longer pin those packages
in `uv run --with`.

The last comparison, on a cloud A40 (driver 535 with NVIDIA's CUDA 13 forward-compatibility library, x86_64, `--on
ray`, served, one task) against the goldens recorded on the aarch64 GB10 machine for sample-60: 1,560/1,560 lines
present, 1,552 line boxes equal (the other eight within 1 to 6 px), 1,513 lines equal in text and every word box,
32/60 pages exact; 14 character edits in 85,206 characters (CER 0.00016), all single uncertain glyphs (quote styles, a
space before a colon, ſ/s, ¬/-, â/á).

## Ray on Kubernetes: task reservations and threads (2026-11-10)

Planning a Ray cluster of one-GPU worker pods on a Kubernetes cluster, the first draft gave each worker 4 CPUs. With
the default `--cpus-per-task 12` no task would ever have been placed, and Ray gives no error for that. Hence the
launch check (`RayExecutor.check_cluster`), and `--mem-per-task-gb`, because lowering `--cpus-per-task` used to lower
the memory reservation with it. Tested with unit tests only, not yet on a cluster.

Thread pools: inside a pod `os.cpu_count()` is the node's CPU count (often over 100) while the pod's CPU limit is
12, so pools sized by it oversubscribe and the pod is throttled. Ray sets `OMP_NUM_THREADS` for a task; each task now
also sets MKL, OpenBLAS, numexpr and OpenCV (`OPENCV_FOR_THREADS_NUM`) and resizes already-loaded OpenCV and torch.
Not covered: ONNX Runtime's intra-op pool (its own pool, sized to the physical cores unless a session sets
`intra_op_num_threads`; linecaster creates no sessions itself, the engines' libraries do). Throughput with and
without the limits is not measured.

## Slurm: untested (2026-11-10)

The README says a pipeline (a list of blocks) runs on Slurm through datatrove's `SlurmPipelineExecutor`, from Python;
the pipeline scripts have no `--on slurm` (`run.ON`: local, ray, hf-jobs). Neither has run on a Slurm cluster: no
machine here has one. To validate on a cluster: the README's example (one GPU per task, `venv_path` with the engines),
then whether `--on slurm` is worth adding (the builder's stages as dependent array jobs, `depends=`).

## The pipeline shapes in the package (2026-11-10, aarch64 GB10)

Every pipeline script's code moved into `linecaster.pipelines` (`harvest`, `transcribe_modular`, `transcribe_vlm`,
`transcribe_page`, `bind`); each script is now its PEP 723 block, a docstring and `run.main` with its shape's names,
so a derivative's script can run a shape (a derivative's `squiddle.py` runs `transcribe_modular` with the squiddle
recipe and nothing else). Why a package of shapes and not a helper per pipeline: the glossary's "pipeline" is the list of blocks a
run builds, and the scripts were already "one per pipeline shape"; the term **pipeline shape** names the code, and the
package and file names follow the pipeline ids (`linecaster.pipelines.transcribe_modular`, `transcribe_modular.v1`).

- `pipeline_sha256` (describe mode) before and after the move, for 13 command lines over the five shapes (the
  modular pipeline with and without the squiddle recipe, with `--files`, `--item-texts --tasks 2`, served; bind with
  the item-texts recipe; harvest with manifests and resources; the VLM pipeline per page and per region; the page
  engine pipeline): all unchanged; `--recipe squiddle` stays `sha256:9ffdb240…3d31`. The help texts of all five,
  byte-identical. The generated docs: identical apart from the shape now named on each pipeline page.
  `linecaster catalog verify`: OK.
- The modular pipeline's `--files` then gained `PageFileWriter(skip_failed=True)` (the derivative's
  `FailedPagesDropped`, as a writer parameter: a block dropping failed pages in front of the files would also keep them
  from the item stage in one task, but not after the builder's cut, where the item stage reads the page records). Its
  hash with `--files` changes (`--recipe squiddle --files F`: `sha256:146a4bc5…0479` → `sha256:9e1893f6…833d`);
  without `--files`, not.
- The squiddle goldens with `pipelines/transcribe_modular.py --recipe squiddle` after both changes:
  sample-60 1,560 of 1,560 lines, 60 of 60 pages exact; tables-7 651 of 651, 7 of 7 exact.

## Many harvest workers writing to object storage (2026-11-09, a cloud VM, 250 proxies)

Observed on one harvest (`pipelines/harvest.py`, a proxy list of 250, OUT on S3-compatible object storage), not a
benchmark:
- One proxy per worker (`proxies_per_worker: 1`, then the default) with 250 workers: the workers hung. A stack dump
  (`kill -USR1`) showed the main thread waiting in `ExistingImages._list` → fsspec dirfs `ls` → `fsspec.asyn.sync`
  (the listing of `OUT/images/<item>/` that a resumed harvest does to reuse images), fsspec's IO thread idle in
  `select`. Only 28 of the 250 workers ever reached the broker; throughput fell to about 100–250 pages/min.
- 100 workers, one proxy each: 150 proxies idle, throughput lower than 64 workers sharing the proxies.
- `proxies_per_worker: share` with `--workers 64`: a clean start (slots 0–63 claimed at once, all 250 proxies held
  within minutes). The limit was the object storage, not the proxies.
- A relaunch within 3 minutes of stopping a run (before the old slot leases expired): the new workers started their
  slot search at their worker index inside the still-taken range and raced upward for the same slots.

Decisions: `share` is the default again; a run through proxies gets at most `OBJECT_STORAGE_WORKERS` (64) workers by
default with OUT on object storage; the reuse listing has a timeout (`LISTING_TIMEOUT`, 60 s); a worker with index k
takes the k-th free slot. The cause of the hung listing itself (botocore's own connect and read timeouts are 60 s by
default, yet it hung longer) is not known.

## XY-Cut++ reading order (2026-11-07, aarch64 GB10)

Layout models without a learned reading order (PP-DocLayout_plus-L) can now be ordered with XY-Cut++ instead of
plain XY-cut: `linecaster.data.geometry.xy_cut_plus_plus.xy_cut_plus_plus_order(boxes, labels, page_size)`, the
option `reading_order: xy-cut++` of `paddlex.layout.v1`, and the new edition `pp-doclayout-plus-l@2`.

Source: Liu, Li and Wei, "XY-Cut++: Advanced Layout Ordering via Hierarchical Mask Mechanism on a Novel Benchmark",
arXiv:2504.10258v3 (HTML and PDF). Implementations looked at before writing ours:
- The authors' code: `get_layout_ordering` and its helpers in `paddlex/inference/pipelines/layout_parsing/utils.py`
  of github.com/liushuai35/PaddleXrc, branch `eval_order`, commit 7873ab3 (a PaddleX fork, Apache-2.0, Copyright
  2024 PaddlePaddle Authors; SoMarkAI/OXR's NOTICE names it the authors' implementation). Followed where the paper is
  unclear, not copied: it is written around PaddleX's labels, sub-labels of its own (title text, vision footnotes)
  and pixel constants. Credited in the code's docstring. Its sibling repository liushuai35/XY-Cut_plus_plus
  (Apache-2.0) has only an evaluation script and says "code and data coming soon".
- PaddleX 3.7.2's `xycut_enhanced` (Apache-2.0), the product version: consulted for the page furniture (headers
  first, footers last).
- DocVortex (myhloli/DocVortex, MIT; MinerU's "shared XYCut++"), `analyzers/native/_shared/xycut.py`: geometry only
  (no labels, no matching; cross-column blocks merged back by bands), so not the paper's method; not used.
- home-still/xycut-plus-plus (Rust, GPL-3.0) and vquilon/xycut_ppy (no licence stated): not read further, not used.

Choices where the paper is ambiguous or inconsistent (each with what decided it):
- Label categories: `title`, `section_header` → title; `picture`, `chart`, `table`, `caption`, `seal` → vision;
  `footnote` → others (masked, matched last, as the authors' code does with its "other" blocks); every other label →
  text, cross-layout or not by geometry. `page_header` regions lead and `page_footer` regions close the page, top to
  bottom (PaddleX `xycut_enhanced`; the paper says nothing about furniture). Horizontal layouts only; the paper's
  vertical-title weights are unused.
- Cross-layout (Eq. 1-2): the median width of the page's text regions (paper: document-level); "overlap with at least
  2 other blocks" counted by the authors' sweep, which counts columns, not blocks stacked in one column. The code's
  extra rule (wider than 0.6 of the region) is left out.
- Isolated regions (Eq. 3): the paper's Euclidean distance to the page center would only pre-cut at regions near the
  middle of the page; a centered heading between two-column parts at a third of the height would not cut, and the
  masked heading then leaves the gutter free for a vertical cut through both parts. Taken from the code instead: the
  horizontal offset from the page's center line (≤ 0.2 of the page width, the paper's value), no other region but a
  visual one to the left or right at the same height; the cut at the region's top edge, regions assigned to bands by
  their top edge.
- Density (Eq. 4-5): τ_d once per band; > θ_v = 0.9 (paper; the code uses 1.0) cuts horizontally first, else
  vertically first, at all whitespace gaps of ≥ 1 px, the other axis when the first gives no cut. A band without
  single-layout text is cut as it is, nothing masked (the paper does not say).
- Matching (Eq. 7-13, Algorithm 1): the filter F of Eq. 7 taken literally would match no cross-layout region (nothing
  ranks above it); Algorithm 1 searches all of T, which is what is done. Term weights [M², M, 1, 1/M], M the larger
  page side (paper; the code fixes 10⁸, 10⁴, 1, 10⁻⁴). φ1: the code's directions (a visual region always horizontal,
  a candidate horizontal unless taller than three times its width) and projection overlap on the narrower region
  < τ_overlap = 0.3 (paper; the code 0.01). φ2: the code's edge gap, weighted by the side the pending region lies on
  (left, right, above, below the candidate), the sum of both axes when diagonal (Eq. 10). Eq. 14's rows by the
  paper's labels: title [1, 0.1, 0.1, 1], cross-layout [1, 1, 0.1, 1], vision and others [1, 1, 1, 0.1] (the code
  gives paragraph titles and visuals the cross-layout row). φ3 and φ4 as the paper writes them (the code also negates
  them below the candidate for titles and visuals). No early termination (same result). The first candidate in order
  wins a tie (Algorithm 1's strict `<`).
- Final sort (Algorithm 1, line 24): "label priority, then anchor index, then y1, x1" taken literally would put every
  cross-layout region before the page's text; sorted instead after each stage by anchor rank, then top, then left,
  as the code does; label priority orders the stages.
- `place_unordered` (the `LineAssigner`'s fallback when no region has an order, i.e. orphan rows alone on a page
  without layout regions) keeps plain XY-cut: on 5,000 synthetic orphan-row pages the two orders differed on 856, so
  switching would change released recipes' outputs (squiddle@1 reaches it).

Editions: an engine option whose default keeps the behavior is compatible (the engine id stays), changing the default
is not, so `reading_order` defaults to `xy-cut` and `pp-doclayout-plus-l@1` (which does not state it) keeps its hash
and its order. Edition 2 states `reading_order: xy-cut++`, released into the lock; `pp-doclayout-plus-l` without an
edition now means edition 2 (upgrade note). No other released preset or recipe has a model without learned order.

DocBench-100 (the paper's benchmark, 0.988 mean BLEU-4 for XY-Cut++, 0.797 for XY-cut) is not public: the authors'
repositories have the evaluation script with local paths only, and no copy was found on GitHub or Hugging Face. Not
scored.

Sample-60 (a 60-page sample of 19th-century scientific print), `--recipe squiddle --layout pp-doclayout-plus-l@1`
and `@2` (everything else from squiddle@1), in-process, one task, one run each; page Markdown (`--files md`,
furniture left out) scored the leaderboard's way with a fresh clone of the leaderboard's scoring harness
(consolidate → `normalize_outputs` postproc 3 as `kraken/PP-OCRv6-medium`, strip only → `score_dataset`).

| volume | CERread @1 (XY-cut) | CERread @2 (XY-Cut++) |
|---|---:|---:|
| book A | 0.0040 | 0.0040 |
| book B | 0.4712 | 0.2605 |
| book C | 0.0123 | 0.0123 |
| book D | 0.0058 | 0.0058 |
| book E | 0.1374 | 0.1374 |
| book F | 0.0065 | 0.0065 |
| all 60 pages: CERdip / CERread / recall | 0.1051 / 0.0924 / 0.9562 | 0.0730 / 0.0601 / 0.9563 |

- The order changed on 16 of 60 pages; the reading CER on 5, all in book B (two columns of species
  descriptions with centered section titles): page B1 0.5227 → 0.0089, B2 0.4362 → 0.0045, B3 0.3684 → 0.3565,
  B4 0.4715 → 0.4655, B5 (a plate page) 2.2329 → 2.2192. The other 11 changes are among page headers and page
  numbers (top to bottom, left to right now), which the Markdown leaves out: six pages of book A, four of book D,
  one of book F.
- The page text (`Transcription.text`, furniture kept) moves the same way: CERread 0.0939 → 0.0617.
- Book E and the remaining pages of book B stay far above PP-DocLayoutV3 with its learned order
  (CERread 0.0270 for all 60 pages in the same chain, "More line recognizers" below);
  whether that is PP-DocLayout_plus-L's regions or what is left of their order was not investigated.
- squiddle@1 after the change: `compare_goldens.py` 60 of 60 pages exact, 1,560 of 1,560 lines.
- Not measured: x86_64, tables-7, the full ground truth, other layouts (newspapers, many columns), DocBench-100,
  speed of the ordering alone (both runs 79 s for 60 pages with model loading).

## dots.mocr and LightOnOCR-3 on an RTX 4000 SFF Ada (2026-11-06)

The presets `dots-mocr@1` (leaderboard row 1), `lightonocr-3-4b@1` (row 4) and `lightonocr-3-0.8b@1` (row 11), first
runs through linecaster, on the 60-page sample, one after another on one RTX 4000 SFF Ada 20 GB (x86_64, compute
capability 8.9). One run each.

Setup:
- linecaster at 2b26d5d (a fresh clone), as the olmOCR-2 run of the same day: `pipelines/transcribe_vlm.py OUT
  --parquet <sample>/data --id-key PageID --recognition <preset>`, the vLLM venv's `bin` first on `PATH` (`vllm`,
  `ninja`).
  `ChatModelServer` started `vllm serve` on loopback with the preset's flags, the revision pinned; it stopped vLLM
  at the end of each run, before the next.
- dots.mocr: vLLM 0.26.0 (the leaderboard's), the venv of the olmOCR-2 run (`uv pip install --exclude-newer
  2026-07-26T00:00:00Z vllm==0.26.0`: torch 2.11.0+cu130, transformers 5.14.1). `--window 4 --initial-window 4
  --gpu-memory-utilization 0.6` and `PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True`: the leaderboard's scored run
  (`--max-window 4 --gpu-memory-utilization 0.6` on an L40S, the job's environment), not the driver's defaults (12
  and 0.9), which its docstring says ran out of memory in the vision encoder. The driver's transformers-v5 boot
  hazard did not occur (vLLM 0.26.0 itself needs transformers 5.5.3 or later).
- LightOnOCR-3-4B and -0.8B: vLLM 0.30.0 (the leaderboard's exception for these rows), a new venv made the same way
  (`--exclude-newer 2026-09-23T00:00:00Z vllm==0.30.0`, the day after the release: torch 2.13.0+cu130, transformers
  5.17.0, flashinfer-python 0.6.18.post1). `--window 12 --initial-window 4` (the driver's `Auto(initial=4,
  max_limit=12)`) and `--gpu-memory-utilization 0.8` (the driver's).
- Memory: no change to `--max-model-len`, and none to the memory share beyond the leaderboard's own. dots.mocr:
  weights 5.69 GiB, KV cache 5.86 GiB (219,536 tokens, 6.7 full contexts), but 15.6 of 20 GB in use at the peak, about
  3 GB above vLLM's 12 GB budget: the vision encoder's activations on full-size pages, which is why the leaderboard
  lowered the share. At the pipeline's default 0.8 (a 16 GB budget) that would have left well under 1 GB free.
  LightOnOCR-3-4B: weights 8.61 GiB, KV cache 4.56 GiB (132,476 tokens, 8.1 full contexts), 15.7 GB peak.
  LightOnOCR-3-0.8B: weights 1.72 GiB, KV cache 11.98 GiB, 15.6 GB peak.
- Kernels: FlashAttention 2 for the language model and the vision tower; LightOnOCR-3's linear-attention layers on
  the Triton/FLA GDN prefill kernel and the CUDA decode kernel.

Scored the leaderboard's way with the same clone of the leaderboard's scoring harness (consolidate →
`normalize_outputs` postproc 3 → `score_dataset`), next to the leaderboard's raw completions for the same pages
(`rows/<row>/raw.parquet`, column `raw_verbatim`) put through the same three steps. For these three rows the
leaderboard's published `normalized.parquet` scores the same as its raw completions re-normalized (both postproc 3,
after the front-matter fix).

| run | CER dip | CER reading | recall | loops |
|---|---:|---:|---:|---:|
| dots.mocr, linecaster, RTX 4000 SFF Ada | 0.0299 | 0.0178 | 0.9589 | 0 of 60 |
| dots.mocr, leaderboard, L40S, same 60 pages | 0.0264 | 0.0141 | 0.9633 | 0 of 60 |
| dots.mocr, leaderboard, 2,165 pages | 0.0503 | 0.0211 | 0.9836 | 0.88 % |
| LightOnOCR-3-4B, linecaster | 0.0324 | 0.0199 | 0.9553 | 0 of 60 |
| LightOnOCR-3-4B, leaderboard, A10G, same 60 pages | 0.0331 | 0.0207 | 0.9544 | 0 of 60 |
| LightOnOCR-3-4B, leaderboard, 2,165 pages | 0.0546 | 0.0247 | 0.9711 | 0.42 % |
| LightOnOCR-3-0.8B, linecaster | 0.0549 | 0.0307 | 0.9526 | 0 of 60 |
| LightOnOCR-3-0.8B, leaderboard, A10G, same 60 pages | 0.0633 | 0.0393 | 0.9521 | 0 of 60 |
| LightOnOCR-3-0.8B, leaderboard, 2,165 pages | 0.0896 | 0.0363 | 0.9659 | 0.88 % |

The 2,165-page rows: CER reading, recall and loop rate from RESULTS.md, CER diplomatic from the leaderboard page's
data (RESULTS.md gives the reading lane only).

- The request is the leaderboard's on every page: prompt tokens equal the leaderboard's on all 60 pages for all three
  models (dots.mocr 550,085 in all, the full-resolution passthrough; LightOnOCR-3 172,552, the 2048-px thumbnail).
  Byte-identical completions: dots.mocr 47 of 60, LightOnOCR-3-4B 34, LightOnOCR-3-0.8B 28 (sampling at temperature
  0.1 and 0.2, no seed, on the leaderboard as here).
- dots.mocr: the whole difference is one plate of book E, for which this run's completion is empty (one
  token, finish `stop`; the leaderboard's has the plate's captions, page CER 0.31). Without it, 0.0125 against 0.0125
  (reading) and 0.0247 against 0.0248 (diplomatic). Otherwise 4 pages worse and 4 better, all small.
- LightOnOCR-3-4B: better than the leaderboard's on 12 pages, worse on 6, all small (at most 0.018 page CER).
- LightOnOCR-3-0.8B: most of the difference is one text page of book B, where the leaderboard's completion
  moves one species' block (synonymy and description) to the end of the page (page CER 0.230 against 0.018 here).
  Without it, 0.0312 against 0.0312 (reading).
- No page reached its token cap (longest completions 1,320 of 16,384, 1,283 and 1,323 of 4,096), no errors, every
  finish reason `stop`, on the leaderboard's 60 as on these.
- Time (whole process: uv environment, vLLM's start, the pages; the pages alone from the first request to the
  last, with the window's pages in flight):

| model | process | before the first page | pages | s per page | leaderboard job, 2,165 pages |
|---|---:|---:|---:|---:|---:|
| dots.mocr (4 in flight) | 807 s | 75 s | 732 s | 12.2 | 8,406 s on an L40S, 3.9 s per page |
| LightOnOCR-3-4B (up to 12) | 433 s | 191 s | 242 s | 4.0 | 5,252 s on an A10G, 2.4 s per page |
| LightOnOCR-3-0.8B (up to 12) | 155 s | 106 s | 49 s | 0.82 | 2,302 s on an A10G, 1.1 s per page |

  The leaderboard's times include its jobs' start. dots.mocr is prefill-bound here (about 9,200 image tokens a page,
  some 880 prompt tokens per second). LightOnOCR-3's start includes vLLM's CUDA graph capture and the first Triton
  compile of the GDN kernels (148 s of engine init for the 4B).

Not checked: the leaderboard's images themselves (their vLLM builds, transformers, Pillow); a second run of each (no
run-to-run variation measured, so the empty dots.mocr page may or may not recur).

## Four more page readers: Surya OCR 2.5, Indra OCR, Falcon-OCR, OXR-1.0 (2026-11-06, aarch64 GB10 and x86_64 A6000)

A public OCR leaderboard's rows 10 (`datalab-to/surya-ocr-2.5`), 22 (`datalab-to/indra-ocr`), 25 (`SoMarkAI/OXR-1.0`)
and 26 (`tiiuae/Falcon-OCR`) as presets that run them the way the leaderboard's drivers do
(`drivers/{surya-ocr25,indra-ocr,oxr,falcon-ocr}-port.py` of the leaderboard's repository). None of them is a chat
model, so none fits `chat.v1`.

Decisions:

- **Page engines.** An engine whose unit is the page, run by `PageRecognizer` like any model block (`InProcess`, or
  `Served` behind `linecaster serve`), next to the `Chat` backend; its raw output verbatim in `extra["raw"]`, as for
  chat presets, and the leaderboard's post-processing left to the harness. One pipeline shape for all four:
  `pipelines/transcribe_page.py` (reader → `PageRecognizer` → writer → the service), a new script rather than
  `transcribe_vlm.py` because its environment differs (surya-ocr brings torch; `transcribe_vlm.py`'s lock stays as
  it was).
- **Engine packages**: `linecaster-indra` (`indra-ocr==1.1.2`), `linecaster-surya` (`surya-ocr==0.23.0`) and
  `linecaster-services` (Falcon-OCR's and OXR's clients, standard library HTTP, no dependency of their own). The
  vendor services' clients are in-process engines, not a new backend: one page per request, one request in flight
  per task (the leaderboard's drivers had up to 8 and 16 in flight). More tasks share one running service with
  `--recognition-endpoint`; the engine's `endpoint` is operational (left out of `pipeline_sha256`).
- **`ServiceServer`** starts what a page preset's `serve` block names: `vllm serve` on the fetched pin (Surya) or the
  vendor image's entrypoint (`serve.server: vendor`: `command`, `health`, `weights_dir`, new optional schema
  fields), without the pipeline's environment. The pipeline runs inside the vendor's image (on HF Jobs the preset's
  `serve.image`; here `docker run` of the same image digest, with uv mounted).
- **One environment for both packages**: surya-ocr pins OpenCV 4.11.0.86, indra-ocr takes any, so both get 4.11 (the
  leaderboard's Indra job resolved the newest of its day). surya-ocr declares `pillow<11`, linecaster `Pillow>=11`:
  the script overrides Pillow with the shared pin (12.3.0; the leaderboard's Surya run had 10.4.0) and keeps torch at
  the 2.14.0 build every other script has (surya-ocr would resolve 2.15.0; with the vLLM backend surya uses torch only
  to detect the device). No existing script or lock changed.
- **An engine may take the image file's bytes** (`image_input = "bytes"`): the leaderboard's Indra driver gave the
  package the dataset's own file. On the sample, Indra from the file reproduced the leaderboard's Markdown on 54 of 60
  pages; from a PNG of the decoded RGB pixels on 26 (CER reading 0.0486 against 0.0489; the aarch64 and the x86_64
  machine agreed on all 60 pages).
- **Falcon OCR is pinned at `177110bf`**, not the repository's head: every file of `/models/Falcon-OCR` in the
  leaderboard's image (`ghcr.io/tiiuae/falcon-ocr@sha256:2ec80252...`) has the git blob of that revision (2026-03-09),
  `model.safetensors` its sha256 (`6e7f73a5...`); head (Falcon OCR v1.5, 2026-09-11) has other weights.
- **OXR's form**: `output_formats` goes as one field per format, as httpx (the leaderboard's saturate 0.2.0) encodes a
  list. saturate 0.3.0's multipart sends `str(value)` (`"['markdown', 'json']"`), so OXR is not streamed through
  saturate. `OXR_API_HOST` is set to 127.0.0.1 (the entrypoint's vLLM and layout services bind loopback anyway);
  Falcon's entrypoint binds both its services to every address of the container and has no setting for it.
- **Surya's server flags** are the package launcher's for `VLLM_GPU_TYPE=a100-80` (the leaderboard's A100 80 GB),
  checked against the installed package (`linecaster_surya.package_flags`, a test); vLLM serves the fetched pin under
  the package's model name, and the package attaches through `SURYA_INFERENCE_URL`.

Runs on the 60-page sample, scored the leaderboard's way with a fresh clone of its scoring harness (consolidate →
`normalize_outputs` postproc 3 → `score_dataset`; the normalizer run from outside the project, as its run note
says), next to the leaderboard's own outputs for the same pages (its published `rows/<row>/normalized.parquet`). CER
reading:

| Model | Where | linecaster | leaderboard, same 60 pages | identical to the leaderboard | leaderboard, 2,165 pages |
|---|---|---|---|---|---|
| Surya OCR 2.5 | RTX A6000, vLLM 0.25.1 image | 0.0262 | 0.0251 | HTML of 52 pages, full-page completion of 30 | 0.0351 |
| Indra OCR | GB10 machine's CPU (aarch64), one task | 0.0489 | 0.0489 | 54 pages | 0.0621 |
| OXR-1.0 | RTX A6000, the leaderboard's image | 0.0380 | not published | - | 0.1104 |
| Falcon-OCR | RTX A6000, the vendor image | 0.0775 | 0.1301 | 47 pages | 0.1384 |

- Falcon-OCR: the gap is one plate page of book B on which the leaderboard's run looped (a numbered list from 101. to
  791., 5,466 characters, page CER 66.5) and this run did not (114 characters). Of the other 59 pages, 12 differ, by
  up to 0.07 page CER either way. The service reports no finish reason.
- OXR-1.0: the leaderboard's outputs for these pages are not published (its bucket has no OXR row), so there is no
  same-page comparison. Per volume here: book B 0.118 and book E 0.116, the other four 0.006 to 0.014; the
  leaderboard's full-benchmark number carries text read twice on book B's pages and runaway leader dots on three
  index pages of book F (the leaderboard's RESULTS.md).
- Surya: the blocks' confidences differ in the last digits on every page, so the raw JSON is never identical; no page
  fell back to block mode (the leaderboard's run: one).
- Time per page, one page in flight: Indra 0.3 s (one GB10 core), Falcon-OCR 2.3 s, Surya 4.8 s, OXR 2.6 s. The
  services took 68 s (Falcon-OCR), 336 s (vLLM for Surya, with torch.compile) and 185 s (OXR, the weights
  downloaded) to start.

Not verified: any of them on HF Jobs (the Falcon-OCR image has Python 3.10 and no uv, so the pipeline cannot run in it
there as it is); `GPUJobsExecutor` and Ray with these services (a vendor entrypoint's ports are fixed, so
`point_to_gpu` cannot move them); the page engines behind `linecaster serve`; on the x86_64 RTX 4000 SFF Ada machine.
The engines return text-only transcriptions; the geometry the vendors return (Surya's and Indra's blocks with boxes,
Falcon's regions, OXR's blocks) is kept in `extra`, not made into regions and lines.

Licenses: Surya OCR 2.5 and Indra OCR weights under modified OpenRAIL-M licenses (the "AI Pubs Open RAIL-M License
(Modified)": free for research and personal use and below USD 5 million (Surya) or 20 million (Indra) of revenue and
of funding, never for a competing product or service; the packages' code is Apache-2.0); OXR-1.0 under the "OXR
License" (Apache-2.0 with additional terms: commercial use without a separate license below USD 2 million of funding
and of revenue, never for a competing hosted API); Falcon OCR Apache-2.0.

## olmOCR-2-7B-1025-FP8 on native FP8 (2026-11-06, RTX 4000 SFF Ada)

The preset `olmocr-2-7b-1025-fp8@1` (leaderboard row 5) on the 60-page sample, on an RTX 4000 SFF Ada 20 GB (x86_64,
compute capability 8.9), which runs FP8 natively. The leaderboard's run was one HF Jobs `a10g-small` job (A10G,
Ampere: no FP8 tensor cores, so vLLM dequantizes the weights; the driver's docstring calls it the Marlin path).

Setup:
- linecaster at 2b26d5d (a fresh clone): `pipelines/transcribe_vlm.py OUT --parquet <sample>/data --id-key PageID
  --recognition olmocr-2-7b-1025-fp8@1 --window 12 --initial-window 4`. `ChatModelServer` started `vllm serve
  allenai/olmOCR-2-7B-1025-FP8 --revision 40bd720... --max-model-len 16384 --no-enable-prefix-caching
  --mm-processor-cache-gb 0 --limit-mm-per-prompt {"image": 1} --gpu-memory-utilization 0.8`, on loopback: the
  leaderboard driver's flags exactly. At most 12 pages in flight, 4 at the start, as the driver's saturate window
  (`Auto(initial=4, target_waiting=4, max_limit=12)`).
- vLLM 0.26.0 (the leaderboard's version) from PyPI in its own venv: `uv venv --python 3.12`, then `uv pip install
  --exclude-newer 2026-07-26T00:00:00Z vllm==0.26.0` (the day after the release, to approximate the image's
  resolve): torch 2.11.0+cu130, transformers 5.14.1, flashinfer-python 0.6.14, compressed-tensors 0.17.0. Its
  `bin` goes first on `PATH` (`vllm` and `ninja`). Not the leaderboard's image `vllm/vllm-openai:v0.26.0` (no Docker
  here), whose package versions were not compared. The venv of the MiniCPM-OCR run (a vLLM nightly, 0.32.1rc1, with
  a transformers dev build) was not used: it is not the leaderboard's version.
- vLLM picked `CutlassFP8ScaledMMLinearKernel` for the FP8 layers (W8A8) and FlashAttention 2.
- Memory: no change needed. Weights 9.56 GiB, KV cache 5.72 GiB (107,040 tokens, 6.5 times one full context),
  17.5 of 20 GB in use.

Scored the leaderboard's way with a fresh clone of the leaderboard's scoring harness (consolidate →
`normalize_outputs` postproc 3 → `score_dataset`), next to the leaderboard's raw completions for the same pages
(`rows/olmocr2/normalized.parquet`, column `raw_verbatim`) put through the same three steps:

| run | CER dip | CER reading | recall | loops |
|---|---:|---:|---:|---:|
| linecaster, RTX 4000 SFF Ada (FP8 W8A8) | 0.0350 | 0.0204 | 0.9431 | 0 of 60 |
| leaderboard, A10G, same 60 pages | 0.0345 | 0.0196 | 0.9436 | 0 of 60 |
| leaderboard, 2,165 pages (RESULTS.md) | 0.0576 | 0.0279 | 0.9573 | 0.55 % |

- The leaderboard's published `markdown` column for this row predates its front-matter fix of 2026-10-30 (made without a
  postproc bump): on 9 of these pages, all blank, it holds the YAML front matter alone, which scores 0.0461 / 0.0304
  / 0.9436. Compare against the raw completions re-normalized, not against that column.
- 34 of the 60 completions are byte-identical to the leaderboard's. linecaster's image encoding gives the driver's PNG
  bytes on all 60 pages (same Pillow), and the prompt tokens equal the leaderboard's (96,718 in all; 1,372 to 1,786 per
  page). Completion tokens 27,163 against 27,153.
- Page CER reading: worse than the leaderboard's on 16 pages, better on 5, equal on the rest. The largest difference is
  one plate of book B, where this run also read the two engraver lines (page CER 0.79 against 0.38);
  without that page 0.0198 against 0.0193. The others are small (at most 0.064 page CER, on a 61-character page), across all six volumes.
- No page reached its token cap (longest completion 1,325 of 8,192 tokens), no errors.
- Time: 291 s for the whole process (the uv environment, vLLM's start of 120 s with 19 s of torch.compile, then the
  pages); the 60 pages took 167 s, 2.8 s per page with up to 12 in flight. The leaderboard's job ran 3,527 s for 2,165
  pages on the A10G (1.6 s per page, its start included).
- Scoring: `normalize_outputs` needs `uv run --no-project --no-config <clone>/runners/normalize_outputs.py`; with uv
  0.13.6, `--no-project` alone still applied the clone's `exclude-newer` (2026-07-05), under which `docling-core>=2.89`
  does not resolve.

Not checked: the leaderboard's image itself (its own vLLM build, transformers and Pillow); a second run (sampling at
temperature 0.1, so run-to-run variation on these pages is not measured).

## The refactoring of November 2026 (2026-11-06)

Six phases, each merged into main after the suite and the goldens (sample-60, 60/60 pages exact): the decisions on
paper (glossary, conventions); renames, layout and the catalog format; tracing, contracts and the builder; rule-based
steps as catalog engines, recomposition and binding; backends and families (the chat backend, converters,
skeletons); docs; tests and engine hygiene. The plan and the per-phase designs were working documents under
`docs/plan/`, removed at `v0.1.0`; they are in the history at 9c7fe4e. Every rename is in `CHANGELOG.md` (0.1.0).

## Ray Data instead of an executor: a spike (2026-11-06, aarch64 GB10)

Could a pipeline's per-page blocks run as Ray Data `map_batches` stages (an actor per block, pages streaming
between them) instead of datatrove's executors? `tests/integration/ray_data_spike.py` builds the `squiddle@1`
pipeline as a normal run does (the script's `pipeline()`, the builder, one task) and runs its 11 per-page blocks
(LayoutDetector, LineDetector, LineAssigner, LineRecognizer, UnicodeNormalizer, TableRecognizer, FormulaRecognizer,
Typographer, Recomposer, Composer, RecipeStamper) as one `map_batches` stage each: `batch_size=1`, one actor per
block (`ActorPoolStrategy(size=1)`), each `warm_up()` once and then `block.run` per page; the five model blocks
`num_gpus=0.2` and 3 CPUs each, the rule blocks 0.5 CPU. A page travels between stages as a row (id, text, metadata
as JSON, the image media's fields as JSON, the image bytes); the round trip is exact for all 60 pages. Ray 2.59.0
from the `transcribe_modular.py` environment (extra `[ray]`), nothing installed, no lock changed, torch
2.14.0+cu130 before and after. Pages: sample-60, one run each, no warm-up run.

| | datatrove, local, 1 task | Ray Data |
|---|---|---|
| wall time, end to end | 84.4 s | 59.0 s |
| model loading | 16.1 s, one after another | in parallel, the longest 12.3 s (formulas) |
| after loading, to the last page | 65.4 s | 39.0 s |

- Outputs: the `ocr_new` transcription of all 60 pages is identical (every step's `seconds` and `datetime` left
  out); the whole rows of 59: the one page the normal run sampled for tracing has a `trace_id`.
- The gain is the blocks overlapping in separate processes: throughput is set by the recognition stage (44.9 s of
  the normal run's 65.4 s). Not measured: datatrove with two or more tasks on the one GPU, which overlaps the same way
  at the cost of each task loading its models.
- Blocks pickle into Ray actors with cloudpickle as they are (0.5 to 2 KB; `InProcess` leaves loaded models out).
  Five CUDA contexts instead of one; GPU memory not measured (the GB10 reports none). Ray sets `OMP_NUM_THREADS`
  to an actor's CPUs.
- Ray listens on every interface by default even with `_node_ip_address="127.0.0.1"`; with
  `RAY_ENABLE_WINDOWS_OR_OSX_CLUSTER=0` set before `import ray`, every Ray process listened on loopback only (the
  script checks this while the actors run). Ray writes `~/.ray/auth_token` (token auth is on by default) and session
  folders under `/tmp/ray`.
- What the Ray Data path lacks: resume (no completion markers), `OUT/logs` and datatrove's stats (a block's
  `stat_update`s stay in its actor), stage cutting (item shards, `--until`, `--after`, `--tap-after`), the
  `RejectWriter` and the error budget (`run()` per page resets it), tracing, the run record, writers per rank.
  Back pressure was not exercised on 60 pages.

The same day, the two datatrove alternatives the comparison left out (same machine and pages, one run each, the GPU
otherwise idle; `uv run pipelines/transcribe_modular.py IMAGES OUT --recipe squiddle` plus the flags):

| | wall time, end to end | goldens (sample-60) |
|---|---|---|
| in-process, 1 task (above) | 84.4 s | — |
| `--backend served`, 1 task | 65.5 s (of it 15.3 s the server's warm-up) | 60/60 pages, 1560/1560 lines exact |
| in-process, `--tasks 2 --workers 2` | 64.4 s (the longer task 61.5 s) | 60/60 pages, 1560/1560 lines exact |
| Ray Data (above) | 59.0 s | `ocr_new` identical to the 1-task run |

Each closes most of the gap: 25.4 s of the 84.4 s with Ray Data, 18.9 s served, 20.0 s with two tasks. Served with
two tasks (a server per task) and larger `--window` values were not measured.

Recommendation: do not adopt it now. The outputs are the same and the time after loading is 1.7x shorter here, but
all of it comes from overlapping the blocks, and resume, logs, stats, rejects, tracing, the run record and stage
cutting would each have to be rebuilt on Ray. With served or two tasks per GPU, datatrove
gets within 6 s of it on these 60 pages; revisit only when one GPU per task is clearly underused on Jobs.

## Readable item texts from the item recomposition (2026-11-06, aarch64 GB10)

The six whole items of the 2,165-page ground-truth set, from the squiddle recipe's page records of the parity run
above (531a422). Before: `ItemTexts` (its own line flow, `join_lines`), recorded at ff3328f. After: `bind.py --recipe
item-texts` (`Binder` → `Recomposer(unit="item")` → `CharacterNormalizer` → `ItemTextWriter`).

| Item | Pages | Paragraphs before | after | Decisions before | after | Differ | Only before | Only after | CER before | after |
|---|---|---|---|---|---|---|---|---|---|---|
| book A | 341 | 1,392 | 1,521 | 287 | 268 | 54 | 19 | 0 | 0.0288 | 0.0287 |
| book B | 648 | 6,390 | 8,631 | 2,769 | 2,163 | 186 | 636 | 30 | 0.0705 | 0.0693 |
| book C | 84 | 492 | 600 | 314 | 299 | 1 | 15 | 0 | 0.0388 | 0.0388 |
| book D | 516 | 2,426 | 2,847 | 2,082 | 1,980 | 55 | 102 | 0 | 0.0475 | 0.0472 |
| book E | 60 | 144 | 206 | 438 | 414 | 1 | 26 | 2 | 0.1491 | 0.1494 |
| book F | 516 | 3,096 | 3,843 | 3,155 | 2,994 | 17 | 163 | 2 | 0.0828 | 0.0827 |
| all | 2,165 | 13,940 | 17,648 | 9,045 | 8,118 | 314 | 961 | 34 | 0.0615 | 0.0610 |

- Paragraphs: the readable texts' blocks other than tables (a paragraph continued across regions or pages counts
  once). Decisions: a line-end hyphen removed or kept, keyed by page and the line it ends (after: the last line of
  the row). CER: `readable_txt` against the ground truth's page texts of the item joined in page order, whitespace
  collapsed to single spaces, edit distance over the ground truth's length (3,220,317 characters). The ground truth
  is as laid out and full page (running heads, page numbers, line-end hyphens kept), so both CERs include those.
- Differ (314): 311 hyphens the old flow removed (a lower-case letter followed) are kept now because the item has
  the hyphenated form elsewhere (`attested`): `ear-coverts`, `under tail-coverts`, `blackish-purple`,
  `fusco-nigricante`, `au-dessous`, `Au-devant`, `lui¬|même` → `lui-même`, `semi¬|cercle` → `semi-cercle`; 3 the
  other way (`letter_follows`), marks at the foot of a page whose paragraph continues on the next page.
- Only before (961): 834 rows ending in a hyphen after which the recomposition starts a new paragraph at an indented
  row (hanging indents in species descriptions and references, most of them in book B:
  `anfractibus nunc per-|paucis`), so the mark stays at the paragraph's end; 82 region ends the recomposition does
  not continue (`olive to red-` at the end of a region); 37 lines the old flow joined side by side within a row
  (index entries, `Calcarius lapponicus-|130`); 8 row ends inside a paragraph without a decision.
- Only after (34): continuations across a region or page break the old flow did not join.
- verbatim_txt: identical for all six items. Item documents (md, txt, json) from `bind.py`'s blocks equal
  `BindItem`'s for all six in the project environment; `bind.py`'s own lock has docling-core 2.106.0 (the project
  2.105.0), whose JSON says `version` 1.11.0 instead of 1.10.0, md and txt identical.
- The squiddle recipe after the change: `compare_goldens.py` 60 of 60 pages exact, 1,560 of 1,560 lines.

## Rule-based steps on their engines: parity (2026-11-06, aarch64 GB10)

The squiddle recipe before (531a422) and after the rule-based steps moved onto their engines and presets
(`ratios@1`, `unicode-recomposition@1`, `docling-composition@1`), in-process:

- Page runs, sample-60 and tables-7, `--text reflow` and `lines`, with and without `--furniture`, formats md, txt,
  html, doclang, json, hocr, alto, page, transcription (2,412 files): md, txt, html, doclang and the Docling JSON
  byte-identical; hOCR, ALTO and PAGE identical apart from the step records (the typography step now named by its
  engine and preset, new recomposition and composition steps); transcription JSON and page records identical apart
  from the steps and, with `reflow`, the paragraphs the `Recomposer` adds. The documents replayed from the same page
  records with sections and dividers on and off: 5,360 files, all identical.
- `compare_goldens.py`: 60 of 60 pages exact, 1,560 of 1,560 lines.
- Item documents (`BindItem`, reflow) of the six whole items of the 2,165-page ground-truth set from the same page
  records: md, txt, html, doclang, json identical. Item texts (`--item-texts`) of two whole items run again: the
  text files identical; the JSONL rows differ only in their trace context.

## Four kraken changes measured one by one (#1, 2026-11-04, HF Jobs L4)

Each change alone against the same baseline, the 2,165-page ground-truth set, one `l4x1` Job
per variant (one server reads every page), `--recipe squiddle`. Branches: kraken fork `perf/line-prefetch`
(b4f651aa), `perf/early-seq-lens` (cf21c0cd), stock 3d235ee8; linecaster `perf/kraken-sort-by-width`,
`perf/kraken-compile`; each variant a `measure/...` branch whose only commit is the kraken pin.

| change | recognition, steady state | vs baseline | text changed | shortest body lines (width/height < 2) | CERdip | CERread | recall | furniture |
|---|---|---|---|---|---|---|---|---|
| baseline (stock 3d235ee8) | 0.802 s/page | | | | 0.0576 | 0.0419 | 0.9754 | 0.8491 |
| 1 line prefetch | 0.733 s/page | −8.5 % | none | none | = baseline | | | |
| 2 seq_lens before the forward pass | 0.786 s/page | −1.9 % | none | none | = baseline | | | |
| 3 batching by line width | 0.728 s/page | −9.2 % | 0.220 % | 8.25 % of their characters | 0.0577 | 0.0416 | 0.9752 | 0.8441 |
| 4 torch.compile of the backbone | 0.719 s/page | −10.3 % | 0.021 % | 0.05 % | 0.0576 | 0.0419 | 0.9754 | 0.8485 |

- Changes 1 and 2 are in main (fork 48eecb78, both together; −12 % measured earlier on 300 pages).
- Change 3 reads the shortest lines (single characters, page numbers, the last word of a paragraph) worse:
  in a batch of only narrow lines they get little padding. Not adopted; batching stays as kraken forms it.
- Change 4 keeps the CER and the short lines; its 163 s warm-up per server pays off from about 2,000 pages
  per server (0.083 s saved per page). Candidate for long runs, ideally with the compile cache kept between
  Jobs (`torch.compiler.save_cache_artifacts` / `load_cache_artifacts`).
- Earlier round of the same day with 4 Jobs per variant: queueing for free L4s made launch-to-finish times
  misleading; the Jobs' own runtime is what counts.

## Later: hardware acceleration across platforms (parked 2026-11-04)

Ideas, none measured:

- kraken stays on PyTorch: CUDA (with torch.compile and its cache), MPS on Macs, CPU elsewhere; one model
  file, kraken's own code. AOTInductor `.pt2` packages per GPU type would remove the warm-up.
- PaddleX models: every one in the chain has a `PaddlePaddle/<name>_safetensors` variant whose architecture
  transformers 5.12 implements (pp_doclayout_v3, pp_ocrv6_*_det, slanet, pp_lcnet, pp_formulanet); PaddleX's
  transformers engine would put the whole chain on torch and drop onnxruntime-gpu. Changes numerics (goldens
  were recorded on ONNX Runtime) and speed is unknown.
- ONNX Runtime execution providers (TensorRT, CoreML, OpenVINO, DirectML) for platforms without a usable
  PyTorch; costs an export path of our own for kraken.
- VLMs off NVIDIA: llama.cpp (`llama-server`, GGUF) or MLX-VLM behind the same OpenAI interface as `chat.v1`;
  GGUF files as `converted` / `quantized` model documents, each with its own evidence. GGUF does not suit
  kraken (no graph importer in ggml; a reimplementation).

## kraken: batching by line width and torch.compile (#1, 2026-11-04: aarch64 GB10, HF Jobs L4)

Changes 3 and 4 of that issue as options of `kraken.recognition.v1`, off by default: `sort_by_width` (a
page's lines go to kraken widest first, by box width / height, and come back in line order) and
`compile_backbone` (`torch.compile(dynamic=True)` of the PP-OCRv6 backbone). Measured with `--recipe squiddle
--set recognition....`, against the same commit without them (93bac25, kraken fork 48eecb78).

The 2,165-page ground-truth set, HF Jobs `l4x1`, 4 tasks of 541 pages each, served:

| | recognition, steady state | compile warm-up | characters changed | CERdip | CERread | recall | furniture |
|---|---|---|---|---|---|---|---|
| kraken-ppocrv6-medium@1 | 0.724 s/page | | | 0.0576 | 0.0419 | 0.9754 | 0.8491 |
| + sort_by_width | 0.650 s/page (−10 %) | | 0.220 % | 0.0577 | 0.0416 | 0.9752 | 0.8441 |
| + sort_by_width + compile_backbone | 0.529 s/page (−27 %) | about 167 s per server | 0.223 % | 0.0578 | 0.0416 | 0.9752 | 0.8437 |

- Scored with the leaderboard's frozen scoring harness (leaderboard lane). sample-60 and tables-7 move the same way
  (sample-60 CERread 0.0268 → 0.0265). On sample-60 locally (aarch64 GB10, in-process): 0.716 → 0.631 → 0.530 s/page,
  compile warm-up about 52 s.
- Characters change much more than on the single book of the issue (0.03 %): other batches pad differently, which
  flips CTC near-ties; word boxes move more often than text.
- The furniture drop is the typography step: it removes 70–72 page numbers as uncertain instead of 61, because
  short page-number lines come out with other text or confidence in other batches. Its rule was tuned on the
  old batching.
- Compiling pays off only for long-lived servers: about 167 s of warm-up against 0.12 s saved per page, so
  from about 1,400 pages per server. With 541 pages per task the compiled run used more GPU time in total
  than sorting alone.
- Neither option was adopted from this round: `sort_by_width` was dropped (it is not in linecaster), and
  `compile_backbone` is an option off by default (see the entry above for both measured on their own).

Where the characters change with `sort_by_width` (full ground truth, against kraken's own batching):

| region | line width / height | lines | lines changed | characters changed | mean confidence |
|---|---|---|---|---|---|
| body | < 2 (one or two characters) | 3,430 | 569 | 8.25 % | −0.119 |
| body | 2–5 | 2,961 | 242 | 1.76 % | −0.012 |
| body | 5–10 | 7,093 | 762 | 0.94 % | −0.001 |
| body | 10–20 | 26,590 | 1,831 | 0.21 % | ±0 |
| body | ≥ 20 | 27,229 | 1,087 | 0.07 % | ±0 |

Sorted widest first, a page's narrowest lines end up together in the last batch, only a few dozen pixels wide;
in kraken's order they share batches with full-width lines and are padded to them. Page numbers dropped only with
sorting (17; 6 the other way): `viii` (0.97) → `rii` (0.60), `vii` (0.99) → `ru` (0.69), `ii` (0.95) → empty,
`xj` (0.97) → empty, `IX` (0.99) → `IX` (0.74), `G3` (0.91) → `G3` (0.67). The typography rule (mean character
confidence below 0.75) only reveals it; lowering it would keep the wrong readings.


## kraken line prefetch (#1, 2026-11-04: aarch64 GB10, x86_64 RTX 4000 SFF Ada, HF Jobs L4)

Issue #1: kraken's recognition loop makes the CPU wait for the GPU on every line (the
empty-line check on a tensor built on the device) and once per batch (`seq_lens` copied after the backbone is
queued). Fork commit `48eecb78` (storytracer/kraken, `perf/recognition-prefetch`): lines are extracted,
transformed and checked on the CPU in a producer thread, `seq_lens` goes to the device before the forward pass,
and the last partial batch is recognized also when a page ends in empty lines (stock kraken flushed it only on an
append, so such lines were never recognized and the page failed `zip(strict=True)`). Batches are formed as
before, so the output is unchanged.

| machine | recognition, pinned `3d235ee8` | patched `48eecb78` | output |
|---|---|---|---|
| aarch64 GB10, sample-60 in-process | 0.73 s/page | 0.77 s/page (noise) | goldens 1,560/1,560 lines |
| x86_64 RTX 4000 SFF Ada, sample-60 in-process | 0.647 s/page (warm) | 0.61 s/page (−6 %) | goldens 1,560/1,560 lines |
| HF Jobs `l4x1`, the ground-truth set's first 300 pages, served | 0.903 s/page | 0.793 s/page (−12 %) | 300/300 pages, 7,276/7,276 lines identical |

The GB10 gains nothing: its CPU does not stall the GPU the way an L4 host does. On the L4 recognition sets the
pace (served wall 274 s → 242 s). Not done yet (they change 0.02–0.03 % of characters): batching by line width
and `torch.compile` of the backbone, changes 3 and 4 of the issue.

Same change set: TablesStep and FormulasStep send no image for a page without their regions (the engines still
record the step), a malformed served answer is that page's error, the readiness probe uses the step route, and
`HFImageDatasetReader` raises when a repository has no Parquet files (an image folder such as
the ground-truth set silently read 0 pages with `--dataset`; it is read as `hf://datasets/...` IMAGES).

## Specs are reference documents (2026-11-04)

`specs/` describes what is, without history. Moved here from them:

- The catalog's role models: HTRMoPo v1 and Hugging Face model cards (Markdown with YAML front matter),
  OCR-D (functional steps, declared resources, provenance per processing step), Docling (typed options per
  engine, one factory per stage), spaCy (versioned registry names that stay resolvable), Datalab's marker,
  surya and chandra (configuration declared once, evidence with its source), the uv-scripts
  `ocr/models.json` (one catalog, support levels), an evaluation tool's profiles (label mappings as data).
- WebP encoding effort, one measurement on an aarch64 GB10 machine, a 3996 × 5964 newspaper JPEG: decode 0.09 s;
  encode effort 0: 1.67 s / 17.2 MB, 25: 1.99 s / 17.1 MB, 80: 7.0 s / 16.6 MB, 100: 9.6 s / 16.4 MB. Effort 0 is 4×
  faster for 4 % more bytes; left at Pillow's default (80) until measured on a broader sample.
- The kraken source lesson (a source applies only to direct dependencies) is under "Lessons" below.

## launch.py: recipes and models by name (2026-11-04, aarch64 GB10)

`uv run launch.py squiddle IMAGES OUT` and `uv run launch.py chandra-ocr-2 IMAGES OUT`: a recipe names its
pipeline (`chain.v1`), a whole-page preset runs in `vlm.v1`; `launch.py` finds the script declaring that
`PIPELINE` (`catalog.code.pipelines`, ast) and execs `uv run --script pipelines/<script>.py ... --recipe NAME`
(or `--vlm NAME`), so the pipeline keeps its own environment and launch.py needs only linecaster's core.
Discussed and dropped: the kind of entry as first argument (`model`/`recipe`/`pipeline`), `server` and `cluster`
words, and names such as run.py (`uv run run.py`), recipe.py, transcribe.py, read.py, lc.py. Own combinations
use the pipeline scripts directly. Names stay unambiguous: the catalog already refuses an id used by a preset
and a recipe. A preset that is one step (a line recognizer, a region reader) gets a hint instead: which pipeline
and flag, and the recipes that use it. Checked: `--dry-run` builds the squiddle chain with its recipe record and
chandra-ocr-2's vLLM command at the pinned revision.

## One catalog (2026-11-04, aarch64 GB10)

The catalog is one folder, `src/linecaster/catalog/data/`: the engine packages' catalogs (kraken, PaddleX,
Tesseract: 21 models, 18 presets, their evidence) and the derivative's (the recipe `squiddle` and its 4 evidence
records) were moved into it, and the entry-point group `linecaster.catalog`, `--with-dir` and recipe file paths
went. Presets are grouped by step (`presets/<step>/<id>.md`, the folder checked against `step`). "kind" is gone: a
preset names its engine, `engine: kraken.recognition.v1`, with `options:` beside it; a recipe its pipeline,
`pipeline: chain.v1`; code ids end in `.v<n>` (were `/1`). The generated docs are grouped by kind
(`docs/catalog/{engines,models,presets/<step>,pipelines,recipes}`); engine and pipeline pages are read from the
source with `ast`, since no environment has every engine.

- The lock was re-released from scratch: the functional content changed shape (`engine` a string, `options` at
  the top), so every hash changed; the editions stayed (39 presets at edition 1, `slanet-plus` at 2; `squiddle@1`).
  `slanet-plus@1` was dropped from the lock; no run had recorded it. This is the last re-baselining before runs
  record editions in earnest; from now on a released edition changes only as a new edition.

## Pipelines and recipes (2026-11-03, aarch64 GB10)

"Recipes" were pipeline shapes with slots, and since the defaults went they chose nothing: renamed `pipelines/`
(`chain.py`, kind `chain/1`; `vlm.py`, `vlm/1`; `cuda_probe.py` to `tools/`; since 2026-11-05
`transcribe_chain.py` and `transcribe_vlm.py`, and the item stage `items.py` is `bind.py`). A **recipe** is now a catalog
document: a pipeline kind, a preset edition for each slot, options; edition, provenance, support level and evidence
like presets. Its hash covers its presets' hashes (and so their model pins), and it is released only on released
preset editions. `--recipe id[@edition]` or a recipe file fills the slots and options the command line leaves open;
what the command line gives instead goes into the run record as overrides. `RecipeStamp` (before the first writer)
puts the recipe edition and hash into every `ModelInfo`, so page rows and ALTO/PAGE/hOCR name it.

- The derivative ships `squiddle@1` (its catalog, entry point `linecaster.catalog`): pp-doclayoutv3@1,
  pp-ocrv6-medium-det@1, kraken-ppocrv6-medium@1, slanet-plus@2, pp-formulanet-plus-l@1, text reflow. Its evidence:
  the goldens reproduced (sample-60 1,560/1,560 lines and tables-7 651/651, in-process and served).
  `uv run pipelines/chain.py IMAGES OUT --recipe <the derivative's checkout>/catalog/recipes/squiddle.md` on
  sample-60: goldens 1,560/1,560, `squiddle@1` in every ALTO step and in `run.yaml`. The derivative's command stamps the
  recipe when its options are the recipe's.
- The recognizer comparison stays preset evidence (it varied one preset), with the rest of the pipeline as
  `context`.

## The catalog: models, presets, evidence (2026-11-03, aarch64 GB10)

`docs/reference/catalog.md` is the design; built in parallel by three agents (engines, VLMs, provenance) on top of the
foundation (`linecaster.catalog`). In the checkout: 39 models with their upstream cards copied verbatim, 39 presets
released as edition 1 (`slanet-plus` also edition 2), 39 evidence records.

- **PaddleX downloads** `PaddlePaddle/<name>_onnx` (ONNX Runtime) or `_safetensors` (transformers) from Hugging Face
  at `main`, without a revision (PaddleX 3.7.2, `official_models.py`), into `~/.paddlex/official_models/`. Those
  repositories are what is pinned now; the engines load the pinned snapshot with `create_predictor(model_dir=...)`.
  Identical outputs to PaddleX's own download on 3 pages (layout V3 and plus-L, lines, PaddleX small rec, SLANet_plus
  table HTML, PP-FormulaNet_plus-L LaTeX); tiny/small det, tiny/medium rec and PP-FormulaNet-L not compared.
- **kraken's PP-OCRv6 models** are trained from scratch on an architecture adapted from PP-OCRv6 (their card), not
  converted from PaddleOCR's weights: `derived_from` is only the Zenodo mirror relation.
- **Tables** need four models; `submodels` (by PaddleX name) pins the classifier and the two cell detectors next to
  SLANet_plus, so their file hashes are part of the edition (`slanet-plus@2`; `@1` held them as an option).
- **Hashes cover only what a document states** (`exclude_unset`): adding the server fields `revision_flag`,
  `pin_ignore`, `server_packages` and `draft` to `Serve` had changed every chat preset's hash through the defaults.
  The current editions were released again under that rule before the first push.
- **Chat presets**: requests, server commands and Jobs plans byte-identical to the former spec classes for all 20
  models, with two deliberate changes: LightOnOCR-3 (0.8B, 4B) now names `vllm/vllm-openai:v0.30.0`, the version the
  leaderboard validated them with (the old recipe used 0.26.0, with which LightOn says they loop); Unlimited-OCR-2's
  recorded `sglang_version` is now the wheel that runs (`0.5.20.dev10+g8d62f5fb9c`).
- **Licenses to check by hand** (as the cards state them): chandra "AI Pubs Open RAIL-M License (Modified)",
  Nemotron `OpenMDW-1.1`; SmolDocling's front matter says CDLA-Permissive-2.0, its text Apache-2.0.

Parity of `recipes/chain.py` through presets (pinned PaddleX snapshots, kraken from its pin) with the derivative's
goldens (recorded on the GB10 machine): sample-60 1,560/1,560 lines and 60/60 pages exact in-process (80 s), served
with the server in the task (71 s) and against `uv run recipes/chain.py serve` (47 s); tables-7 651/651 in-process and
served. Served pages carry preset, edition, hash and the step's start time in every `ModelInfo`.

## One recipe per pipeline (2026-11-03, aarch64 GB10)

The scripts had made the environments self-contained, but the pipelines were still copied once per machine: the
squiddle chain three times (`examples/`, `recipes/ray/`, `recipes/hf-jobs/`), its model list four times (with
`examples/squiddle_models.json`), the chat page and region pipelines twice each, the kraken + PaddleX metadata block
twice. Now:
- `recipes/chain.py`: layout → lines → assignment → kraken, PaddleX PP-OCRv6 or Tesseract (`--recognizer`) → NFC →
  tables → formulas → typography → document, with --files/--exports/--texts. One environment holds all three
  engines (torch + PaddleX + tesserocr resolve together), so the PaddleX + Tesseract combination needs no script of
  its own. The HF Jobs chain now runs NFC, typography and page composition too (it wrote raw page rows before).
- `recipes/vlm.py`: a chat VLM per page, or per PP-DocLayoutV3 region with `--regions` (MiniCPM-OCR is one model it
  takes; its DSpark draft comes from the spec, its image from the recipe's table of validated images).
- `linecaster.runtime.run` gives both the same command line: `--on local|ray|hf-jobs`, `--backend in-process|served`
  (default in-process here, served on Ray and Jobs), `--endpoint`, `serve` (`linecaster serve` with the recipe's
  models, picked by its options) and `ray ...` (Ray's CLI from the recipe's environment). Page rows go to
  `OUT/rows/${rank}.jsonl.gz`, logs to `OUT/logs`, on every machine.
- `ServeModels(script=...)` starts a recipe's `serve`; `jobs.dependencies(commit, script)` reads a recipe's metadata
  (`engines=False`: linecaster alone, for page VLMs in a vLLM image).
- `point_to_gpu` moves each server and loopback client up by the GPU index instead of setting all of them to
  `base_port + GPU`: with a layout server and vLLM in one task, the old rule put both on the same port.
  `base_port` is gone from `RayGPUExecutor` and `GPUJobsExecutor`.
- Dry runs (`--dry-run`) give the old recipes' plans: images, `--with` lists and server commands (MiniCPM: the
  same vLLM flags with the DSpark speculative config, `outside_venv`, 0.8 of the GPU).
- Both recipes carry `linecaster[ray]` for `--on ray`; `dependencies()` leaves the extra out of a Job's list. Adding
  Ray and Tesseract changed no version in the lock the goldens run used (packages added only).

Checked on the GB10 machine against the derivative's goldens and on Ray (3 pages, one task):

| run of `recipes/chain.py` | sample-60 lines (box + words) | tables-7 lines | wall, sample-60 |
|---|---:|---:|---:|
| in-process | 1,560/1,560, 60/60 pages exact | 651/651, 7/7 | 88 s |
| `--backend served` (the task starts `serve`) | 1,560/1,560, 60/60 pages exact | 651/651, 7/7 | 63 s |
| `--endpoint` against `uv run recipes/chain.py serve` | 1,560/1,560, 60/60 pages exact | | 47 s |
| `--on ray`, Ray started with `uv run recipes/chain.py ray start` | 3/3 pages written | | |

`recipes/vlm.py` on the GB10 machine (vLLM 0.21.0, started in the task, `--gpu-memory-utilization 0.3`), sample-60:
- page mode, LightOnOCR-2-1B: 60/60 pages in 232 s, CERread 0.0372 (CERdip 0.0738, 4 of 60 truncated), leaderboard lane.
  The old HF Jobs recipe's run of the same model scores 0.0403 with today's harness; sampling is at temperature 0.2.
- `--regions` (PP-DocLayoutV3 in-process + LightOnOCR-2-1B per region): 60/60 pages in 584 s, no errors, 418 regions
  read; 64 of them ran into the token limit (LightOnOCR's known looping on crops). Not scored.
- HF Jobs: a LightOnOCR page smoke was launched; MiniCPM regions was canceled while it waited for an L4.

## Self-contained uv scripts instead of environment folders (2026-11-03, aarch64 GB10)

`envs/kraken-paddlex` and `envs/paddlex-tesseract` are gone. Every example, recipe and server is a uv script
with inline metadata (PEP 723) and a `<script>.py.lock` next to it:
- `servers/kraken-paddlex.py`, `servers/paddlex-tesseract.py`: `linecaster serve` with one engine combination.
  `ServeModels(script=...)` starts one with `uv run --script`; `linecaster.runtime.jobs.dependencies(commit, engines)` reads
  its metadata for a Job's `--with` list (sources as URLs at the commit, pins for the packages its lock resolves), so
  the pins live in one place per combination instead of in `jobs.py`.
- `examples/squiddle_chain.py` carries the kraken-paddlex block (in-process needs the engines); the VLM examples and
  the HF Jobs launchers carry core linecaster only; `recipes/ray/squiddle_chain.py` carries linecaster with Ray and
  runs Ray's own CLI from its environment (`uv run recipes/ray/squiddle_chain.py ray start --head`), because Ray's
  `uv run` support (`RAY_ENABLE_UV_RUN_RUNTIME_ENV`) does not handle scripts: workers came up without Ray. It is
  switched off in the recipe. Checked on the GB10 machine: 3 pages, one task, server started from the script.
- Locking the scripts afresh moved seven packages the old env lock had older: the CUDA libraries (cuBLAS 13.8,
  NVRTC/runtime 13.4, cuFFT 12.4, cuRAND 10.4.4), cuDNN 9.27 (paddlex-tesseract) and scipy 1.16–1.18,
  scikit-image 0.26. All are pinned back to the goldens' versions in `constraint-dependencies`, the same list in
  every engine script; the kraken-paddlex lock then differs from the old env lock only in soupsieve, pyarrow and
  ujson.
- uv's `required-environments` is not accepted in script metadata. `tests/test_scripts.py` stands in: same pins and
  kraken source in every script, a lock per script, the pins resolved, and Linux wheels for aarch64 and x86_64 for
  every package with platform wheels. One allowed source build: coremltools (kraken's CoreML format, no aarch64
  wheel; built from source on aarch64 before as well; not on the recognition path).

Parity of the scripts with the derivative's goldens (recorded on the GB10 machine): `uv run
examples/squiddle_chain.py`, in-process and served through `uv run servers/kraken-paddlex.py`:

| run | sample-60 lines (box + words) | tables-7 lines | wall, sample-60 |
|---|---:|---:|---:|
| in-process | 1,560/1,560, 60/60 pages exact | 651/651, 7/7 | 89 s |
| served | 1,560/1,560, 60/60 pages exact | 651/651, 7/7 | 48 s |

## More line recognizers: PaddleX PP-OCRv6 and Tesseract (2026-11-03, aarch64 GB10)

Two more engines for `RecognitionStep`, next to kraken:
- `linecaster_paddlex:PaddleRecognitionModel`: PaddleOCR's own PP-OCRv6 recognizers (`PP-OCRv6_{tiny,small,medium}_rec`)
  on PaddleX's ONNX Runtime engine. Lines cut as PaddleX's OCR pipeline cuts them (minimum-area rectangle, warped upright),
  sorted by aspect ratio, `batch_size` 8. Words: the text split at whitespace (kraken's rule), placed along the line
  rectangle by the CTC columns of their characters (PaddleX's `return_word_box` mapping); no per-word confidence.
  PP-OCRv5 left out on purpose: PP-OCRv6 only.
- `linecaster_tesseract:TesseractRecognitionModel` (new package `linecaster-tesseract`): Tesseract 5.5.3 LSTM through
  tesserocr 2.12.0 (the wheels bundle Tesseract and Leptonica on Linux aarch64 and x86_64), page segmentation mode 7 on
  each line's bounding box, outside the polygon painted white, 4 px white padding. Words, boxes and confidences from
  Tesseract. Language data from tessdata_best (default) or tessdata_fast, pinned to a commit, cached in
  `~/.cache/linecaster/tessdata`. On the CPU, one line at a time.
- New engine combination PaddleX + Tesseract (no torch, so no PP-FormulaNet there); now the script
  `servers/paddlex-tesseract.py`.

Comparison on the 60-page sample: the same chain for every row (PP-DocLayoutV3 → PP-OCRv6 medium detection → line
assignment → *recognizer* → NFC → tables → typography → document → Markdown), in-process, one task, scored as-is
(no postproc) with the leaderboard's frozen scoring harness (`score_dataset`). Wall includes model loading.

| recognizer | CERdip | CERread | recall | wall, 60 pages |
|---|---:|---:|---:|---:|
| kraken PP-OCRv6 medium (bf16) | 0.0341 | 0.0270 | 0.9508 | 72 s |
| PaddleX PP-OCRv6 medium | 0.0387 | 0.0315 | 0.9343 | 49 s |
| PaddleX PP-OCRv6 small | 0.0375 | 0.0300 | 0.9351 | 44 s |
| PaddleX PP-OCRv6 tiny | 0.0446 | 0.0376 | 0.9123 | 33 s |
| Tesseract best, `script/Latin` | 0.0430 | 0.0364 | 0.9131 | 132 s |
| Tesseract best, `eng` | 0.0595 | 0.0516 | 0.8570 | 110 s |

- kraken's port reads better than PaddleX's own runtime of the same model family on every volume but one (book D); the
  likely difference is the line image (kraken's polygon-based extraction against PaddleX's rectangle warp). Not
  investigated further.
- PaddleX small is as good as medium here (0.0300 vs 0.0315): a 60-page sample, no conclusion about defaults.
- Tesseract with the Latin script model is close to PP-OCRv6 tiny; `eng` alone loses on the German, French, Latin and
  Russian volumes. Tesseract is the slowest (CPU, single process); more tasks would spread it over cores.
- No default changed.

## A derivative's features in linecaster (2026-11-03, aarch64 GB10)

Every feature and option of the derivative's 0.3 paddle pipeline (its legacy command with the paddle pipeline), where it
lives now. eynollah and kraken's blla pipeline are out of scope (they stay in the derivative's legacy command).

| 0.3 feature or option | status | where |
|---|---|---|
| PP-DocLayoutV3 layout, learned reading order | already in linecaster | `LayoutStep` + `PaddleLayoutModel` |
| `--layout-model PP-DocLayout_plus-L` (XY-cut order) | already in linecaster | `PaddleLayoutModel(model_name=...)` |
| `--layout none` (the page is one text region) | missing, built | `SingleRegionLayout` (`blocks/layout/single_region.py`) |
| PP-OCRv6 detection, `--det-model`, `--unclip-ratio` | already in linecaster | `LinesStep` + `PaddleLineModel(model_name, unclip_ratio)` |
| lines into regions, orphan rows, pictures skipped | already in linecaster | `AssignLinesToRegions` (`formulas_separately=False` without formulas) |
| kraken recognition, `-m tiny/small/medium/path`, `--batch-size`, `--precision` | already in linecaster | `RecognitionStep` + `KrakenRecognitionModel` |
| `--device` | already in linecaster | `device` of every engine (in-process; the server's otherwise) |
| `--rtl` | already in linecaster | `KrakenRecognitionModel(text_direction=...)`, `ComposePage(rtl=)`, `BindItem(rtl=)` |
| `--tables` | already in linecaster | `TablesStep` + `PaddleTableModel` |
| `--formulas`, `--formula-model` | already in linecaster | `FormulasStep` + `PaddleFormulaModel` (29/29 formulas identical, 82e2e7b) |
| `--typography` (heading levels, demotion, headline split, drop capitals, uncertain page numbers) | already in linecaster | `Typography` |
| NFC of the as-written text | linecaster's choice (0.3 kept kraken's decomposed text) | `NormalizeUnicode` |
| `--text reflow/lines` | already in linecaster | `ComposePage(text=)`, `BindItem(text=)` |
| `--sections` | per item already; per page missing, built | `BindItem(sections=)`; `ComposePage(sections=)` |
| `--dividers` | per item already; per page missing, built | `ComposePage` keeps the item → region map (`extra["docling_region_of"]`); `dividers` on `PageFilesWriter` / `PageExportsWriter` |
| `--furniture` | already in linecaster | `furniture` on the export writers (the items always sit in Docling's furniture layer) |
| `--per-document` | already in linecaster | `BindItem` + `ItemExportsWriter`; `ImageFolderReader(item_id=, sequence=)` (built) puts a run's pages into one item in name order |
| `-f md, txt, json` | already in linecaster | `PageFilesWriter`, `PageExportsWriter`, `ItemExportsWriter`; JSON now formatted as docling's `save_as_json` |
| `-f html, doclang` | missing, built | `linecaster.formats.docling.export` / `to_html` / `to_doclang` in all three writers |
| `-f hocr, alto, page` | already in linecaster | linecaster's lxml serializers (not kraken's, by design) |
| `--detail word` | already in linecaster | the serializers' default (words are the finest level) |
| `--detail line` | missing, built | `PageFilesWriter(detail="line")` (a word-less copy to the serializers) |
| `--detail glyph` (0.3's default) | not in linecaster, by design | no glyph level in the data model; the derivative's default becomes `word` |
| `--plots` | missing, built | `linecaster.images.plots.plot_layout`, `PageFilesWriter` format `plot` (`<page>.layout.jpg`) |
| processing settings in ALTO | already in linecaster | `ModelInfo` per step → ALTO `Processing` |
| output naming `<name>.<suffix>.<ext>`, next to the image unless `-o`; per-document stem (folder name, file stem or `document`); `--suffix`; format `auto` = md | derivative-specific | the derivative's `cli.py` (writer `suffix=`, a `PageFilesWriter` subclass for "next to the image") |
| status lines (typography and reflow counts), failed pages listed at the end | derivative-specific | datatrove's stats instead; an in-process exception stops the task (served errors are recorded per page) |

**Parity.** A derivative's command (its 0.4, now built from these blocks) against its legacy command on the same
machine and environment: sample-60 + tables-7 (67 pages), a folder of 17 mixed scans, a folder of 12 formula
pages, each in 7 configurations (defaults with every format and plots; `--text lines --furniture --sections
--dividers --detail line`; `--no-typography --no-tables --no-formulas`; `--layout none`;
`--layout-model PP-DocLayout_plus-L`; reflow with `--dividers --furniture`; `-m small --det-model
PP-OCRv6_small_det --unclip-ratio 2.0 --batch-size 4` on scans and formulas), and the 6 books × 10 pages per
document in 4 combinations. Each run twice: as shipped, and with NFC switched off (`--no-nfc`, hidden, for
parity only). Scripts and outputs outside the repository.

- **Without NFC every document format and the plots are byte-exact** in every configuration on every page:
  md, txt, html, doclang, json, layout.jpg (96 pages × 7 configurations, c7 on 29 pages), with `--furniture` aside
  (below).
- **As shipped (NFC):** md, txt, html and doclang are byte-exact or exact after NFC of 0.3's text on every page,
  except where NFC changes reflow decisions: 10 division marks on 9 sample-60 pages (`mâ-`/`choire`,
  `géné-`/`ral`, `exté¬`/`rieur`, ...), removed now because the character before the mark is a letter after
  NFC and a combining accent (Mn) in 0.3's decomposed text. The same cause as on the books (above). JSON:
  the same plus charspans (lengths of NFC strings).
- **`--furniture` in json and doclang:** 0.3 moved page headers and footers into the body layer; linecaster keeps
  them in Docling's furniture layer and the export chooses. JSON differs in `content_layer` of those items,
  DocLang by the `<layer value="furniture"/>` marker; md, txt and html are exact. Kept by decision.
- **JSON provenance clamping:** docling-core clamps provenance boxes to the page whenever it validates a
  document; 0.3's JSON had them clamped only when Markdown or text was exported before JSON in the same run
  (`-f json` alone kept a picture box at y = −3). `DocumentBuilder.build` now validates (clamped always); 4
  sample-60 pages with picture boxes past the edge are exact since.
- **JSON charspans and DocLang:** docling-core's DocLang export rewrites the provenance charspans of the document
  it serializes; 0.3 saved its JSON from that same document, so with `doclang` before `json` in `-f` 0.3's
  charspans changed (reflow paragraphs: every row's span restarted at 0). linecaster writes JSON from the
  stored document and `to_doclang` works on a copy, so the order of formats does not matter; the parity runs
  list json before doclang.
- **hocr, alto, page** are linecaster's serializers, so the files differ by design; read back with linecaster's
  readers, every line on every page has the same text, line box and word boxes (words: NFC text and box),
  with three conventions of kraken's serializer set aside: kraken writes whitespace runs as words of their
  own (hOCR, PAGE), collapses double spaces between ALTO Strings, and clips line boxes to width − 1 / height − 1
  (one `--layout none` page whose line reaches the right edge). At `--detail line` kraken's ALTO has one
  box-less String per line, linecaster's one String with the line's box: same text and line boxes.
- **Served** (`linecaster serve` with the derivative's models config, defaults, 96 pages and the 6 books): identical to
  in-process.
- **Per document** (6 books, reflow / lines + sections + dividers / reflow + dividers + furniture / lines +
  furniture): without NFC md, txt, html, doclang and json identical for all 24 (furniture layer aside); with NFC
  the lines combinations exact after NFC, reflow 4/6 books (book D, book F: the NFC
  division marks, as above).

- `--rtl` and `--device cpu` on one page (iiif_page_8, left to right): exact without NFC (kraken on the CPU at
  32-true, the PaddleX models on ONNX Runtime's CPU provider).

Not exercised here: a right-to-left page, `--device tensorrt` / `coreml`, `-m` with a model file path,
PP-FormulaNet-L, x86_64.

## Unlimited-OCR, Unlimited-OCR-2, PaddleOCR-VL-1.6, GLM-OCR specs; SGLang in ServeChatModel (2026-11-03, not yet run)

- Four page specs from the leaderboard drivers: `models/unlimited_ocr.py` (`UnlimitedOCR` on vLLM 0.26.0,
  `UnlimitedOCR2` on SGLang), `models/paddleocr_vl.py`, `models/glm_ocr.py`. Checkpoints pinned to the
  leaderboard's; completions verbatim, the leaderboard's post-processing (grounding strip, Baidu's Markdown
  converter, strip) left to the harness.
- PaddleOCR-VL-1.6 is run as the leaderboard runs it: the VLM alone on the whole page with `OCR:`, the
  recipe's client-side `smart_resize`; not PaddleOCR-VL's PP-DocLayout + VLM pipeline.
- `ServeChatModel` starts SGLang for a spec with `server = "sglang"`: `python -m sglang.launch_server
  --model-path ... --enable-metrics`, the spec's `server_env` through `env`, its `server_packages`
  installed into the server's Python with `uv pip install --python` first, and `gpu_memory_utilization`
  passed as `--mem-fraction-static`. `recipes/hf-jobs/chat_page.py` runs SGLang specs with
  `outside_venv` (the image's `/opt/sglang/bin/python3`).
- Unlimited-OCR-2 cannot take `--revision` (Baidu's SGLang then skips its tokenizer fix-up). The leaderboard
  refused to start unless the default branch was the pinned commit. Since then the default branch has
  moved, with README and wheel changes only. So `revision_flag = False` makes the serve block compare
  git blob ids between the default branch and the pin, ignoring README, `.gitattributes`, `wheel/` and
  PDFs. Baidu's dev10 wheel is still read from the pinned revision (on main it is replaced by dev13).
- `lmsysorg/sglang:v0.5.20-cu130` (amd64) from its image config: SGLang in `/opt/sglang` (Python 3.12),
  first on PATH. The leaderboard's own Job ran `hf jobs uv run` on it, so uv is there.
- Not checked: any of the four on a GPU, and Unlimited-OCR-2 on an L4. The leaderboard ran it on an RTX PRO
  6000 with the card's flags for an 80 GB A800 (`--mem-fraction-static 0.7`, CUDA graphs up to 16384
  prefill tokens).

## Qwen3.5-9B, Qianfan-OCR, DeepSeek-OCR and DeepSeek-OCR-2 specs for ChatPageStep (2026-11-03, not yet run)

- `models/qwen35.py`, `models/qianfan_ocr.py`, `models/deepseek_ocr.py` reproduce the leaderboard drivers; each
  module's docstring lists request, image handling, sampling and serve flags. Checkpoints pinned; vLLM 0.26.0.
- Qwen3.5-9B is the leaderboard's "greedy + card penalties" row: `neutral` prompt, temperature 0.0 with
  presence_penalty 1.5 and repetition_penalty 1.0, JPEG q95 capped at 2048 x 1024 px of area.
- Qianfan-OCR and DeepSeek-OCR send the page at full resolution. Qianfan gets the image bytes as received
  (the sample-60 lossless WebP decodes to the same pixels the leaderboard's dataset bytes did); DeepSeek gets
  RGB PNG/JPEG as is and anything else as RGB PNG.
- DeepSeek: vLLM's default resolution (Gundam), grounding prompt, `skip_special_tokens` false; the card's
  n-gram guard is registered at boot (`--logits_processors`, kept last on the command line) and set per
  request (`vllm_xargs`). v2 uses v1's processor and `<td>`/`</td>` whitelist, as the v2 vLLM recipe does;
  that the ids are the same tokens in v2's tokenizer is not verified.
- Completions are kept verbatim. The leaderboard's post-processing stays in the harness: `unwrap_fence` (Qwen),
  the `</think>` strip (Qianfan), `deepseek_strip_grounding` (both DeepSeeks, postproc 3).
  `qwen35.unwrap_fence` and `deepseek_ocr.strip_grounding` apply the same rules for other consumers.
- Memory: Qwen3.5-9B has 18.0 GiB of bf16 weights. The leaderboard ran it on an L40S at 0.9. On a 24 GB card
  (L4, A10G) about 2 GiB would be left at 0.9 for activations, the vision encoder and the KV cache. That
  fit has not been tested. The other three need 6 to 9 GiB of weights and ran on an A10G.

## SmolDocling and Nemotron 3.5 Parse specs; three leaderboard rows that are not chat models (2026-11-03, not yet run)

`SmolDocling` (`ds4sd/SmolDocling-256M-preview`) and `NemotronParse35` (`nvidia/Nemotron-3.5-Parse`) follow the
leaderboard's drivers (module docstrings). Not checked on a GPU yet.
- SmolDocling answers in DocTags. The completion is kept verbatim; `parse` also stores the leaderboard's conversion
  (docling-core, body + furniture, no image placeholder) in `extra["markdown"]`. The leaderboard converted with
  docling-core 2.89; the lock has a newer one, so a scorer that wants the leaderboard's exact text should compare
  both.
- Nemotron 3.5 Parse needs NVIDIA's vLLM plugin from the model repo. `ChatModel.serve_setup()` is a bash script that
  `ServeChatModel` runs before `vllm serve`. For this model it installs the plugin into the Python that runs `vllm`,
  the way the leaderboard's install script does. The card's flags include FlashAttention 3, a Hopper kernel: the
  leaderboard ran on an H200, and the flags as they are will not run on an L4. The leaderboard's Markdown rendering
  imports code from the model repo, so `parse` does not call it; `to_markdown` reproduces it.
- Not chat models, so no spec. They do not fit `ChatPageStep`:
  - `datalab-to/indra-ocr`: the leaderboard ran it in-process on CPU (the `indra-ocr` package: ONNX Runtime detector,
    orientation, script classifier, line recognizers, layout and reading order). It would need an engine package
    `backends/indra/` (`linecaster-indra`, pinning `indra-ocr==1.1.2` and the model tag `v1.1.0`). Its engine model
    would call `indra_ocr.load(mode="auto", furniture=False, math=False, dpi=200, threads=1)` and `Converter.convert(path)`
    on the page file, and return `page.markdown` (and the package's lines, if it exposes geometry). A page the package
    marks `source == "error"` would be an error.
  - `SoMarkAI/OXR-1.0` and `tiiuae/Falcon-OCR`: vendor page pipelines inside their own images: a layout model, a VLM
    behind the image's internal vLLM reading the regions, and the vendor's own Markdown assembly. The leaderboard
    posts the whole page to the vendor API: OXR `POST /v1/parse/sync` (multipart, `output_formats` markdown + json),
    Falcon `POST /falconocr/parse` (`{"images": [data URI], "skip_layout": false}`). Neither answers chat completions
    with a page transcription. They would need a served step with a per-model route and request (JSON or multipart)
    and a serve block that starts the image's entrypoint and waits for its health URLs (OXR: weights downloaded to
    `/models/oxr-model` first, then `/docs`; Falcon: vLLM `/health` and pipeline `/health`). Falcon's image is not
    known to have uv or Python 3.12, which `JobsPipelineExecutor` needs. The other way is to run the VLM through
    `ChatRegionStep` behind linecaster's own layout step, as for MiniCPM-OCR, but that is not the leaderboard's run.

## olmOCR-2-7B-1025-FP8 spec for ChatPageStep (2026-11-03, not yet run)

- `models/olmocr2.py` reproduces the leaderboard driver: no-anchoring v4 YAML prompt as a text part before
  the image, PNG with the longest side forced to 1288 px (LANCZOS), temperature 0.1, max_tokens 8192,
  repetition_penalty 1.05, stop `<|im_end|>`/`<|endoftext|>`; `--max-model-len 16384`, no prefix
  caching, no mm processor cache, one image per prompt; checkpoint pinned; vLLM 0.26.0 (the leaderboard's;
  the uv-scripts recipe has since moved to 0.29.0).
- The completion is kept verbatim; the YAML front matter is parsed into `extra["front_matter"]`.
  Dropping it from the scored text is the leaderboard's post-processing (`drop_front_matter`), left to the
  harness; `olmocr2.body()` does the same split.

## chandra-ocr-2, dots.ocr, OvisOCR2, OvisOCR3 specs for ChatPageStep (2026-11-03, not yet run)

- `models/chandra_ocr2.py`, `models/dots_ocr.py`, `models/ovis_ocr.py` reproduce the leaderboard drivers; request
  bodies (image bytes included) were checked equal to the drivers' `to_request` on JPEG/PNG/WebP, RGB and gray
  pages, and the serve flags equal the drivers' `SERVING` flags. Checkpoints pinned; vLLM 0.26.0 for all four.
- Completions verbatim. The leaderboard converts chandra's HTML layout blocks to Markdown
  (`chandra_html_to_markdown`) and drops Ovis's `<img src="images/bbox_…">` blocks (`drop_bbox_blocks`) in the
  harness's `normalize_outputs`, not in the drivers, so both stay in the harness.
- chandra: one attempt per page (the vendor client's loop retries at raised temperature are not run, as on the
  leaderboard).
- dots.ocr: the scored row ran with `--gpu-memory-utilization 0.6`, at most 4 pages in flight and
  `PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True` (`chat_page.py --env`); 0.8 / 12 ran out of memory.
- OvisOCR3 ran on an A100 on the leaderboard; on an L4 vLLM may pick another default GDN prefill backend
  (Qwen3.5 base), which can move numerics: compare at CER level.

## MiniCPM-OCR 1.0 through ChatRegionStep (2026-11-03, x86_64 RTX 4000 SFF Ada)

Setup: `ImageFolderReader` → `LayoutStep` (`linecaster serve`, PP-DocLayoutV3 ONNX) → `ChatRegionStep(MiniCPMOCR)` →
page rows, then the SDK's own assembly (`linecaster.adapters.minicpm_ocr.assemble_markdown`, keep footnote and aside_text
as the leaderboard's row did) and the leaderboard lane (consolidate → normalize postproc 3 → score_dataset).
- vLLM nightly 5d35ce3 (`0.32.1rc1.dev602+g5d35ce393`, cu130 wheel from the per-commit index, torch 2.14 cu130) with
  transformers at OpenBMB's pin, in its own venv on an x86_64 machine with an RTX 4000 SFF Ada 20 GB; `ninja` must be
  on PATH (the venv's bin) or the engine fails at startup. Serve flags from the SDK tutorial,
  `--gpu-memory-utilization 0.85`, DSpark speculative decoding with the matching draft model (mean acceptance length
  about 7).
- Reference: OpenBMB's SDK itself (minicpm-ocr 1.0.1 with PaddlePaddle GPU 3.3.0 and the PP-DocLayoutV3 Paddle model, the
  leaderboard image's lock) against the same server on the same pages.

| run | sample-60 CERdip / CERread / recall | tables-7 CERdip / CERread / recall | loops | wall, sample-60 |
|---|---|---|---:|---:|
| linecaster | 0.0361 / 0.0243 / 0.9379 | 0.8893 / 0.5622 / 0.9850 | 0 of 460 regions | 73 s |
| SDK | 0.0360 / 0.0241 / 0.9390 | 0.8885 / 0.5615 / 0.9843 | 0 | 77 s |

- Per book the two agree within 0.002 CERread; 39 of 60 pages give byte-identical Markdown.
- Layout: the region label sequence is the same on 52 of 60 pages, boxes within 3 px on 37. Differences come from the
  ONNX export vs PaddlePaddle, linecaster's containment suppression vs PaddleX's `filter_overlap_boxes`, and the SDK's
  `merge_blocks` (aligned text blocks merged into one composite crop), none of which is ported.
- Where a region's box matches within 1 px, the completion is identical for 320 of 339 regions; the rest differ by crop
  pixels (rounding, the polygon mask drawn by Pillow vs OpenCV) or decoding.
- No region hit its token cap (LightOnOCR-2, a page model, looped on 16 % of region crops).
- One sample-60 plate page has a single `image` region covering the page in linecaster's layout: nothing is read there.
- tables-7: the 5 content pages score CERread 0.209 (recall 0.985); the aggregate 0.562 comes from the 2 sparse pages of
  book F, where both linecaster and the SDK read about 470 characters the GT does not transcribe (CER 74 on those pages).

## NFC step and item-level documents (2026-11-03, aarch64 GB10)

**NFC (`NormalizeUnicode`, after recognition).** The chain with the step against the derivative's goldens
(recorded on the GB10 machine), goldens NFC-normalized (the parity scripts' new default; `--no-nfc` for raw):

| set | lines (box + words) | txt | md | raw, without NFC on the goldens |
|---|---:|---:|---:|---:|
| sample-60 | 1,560/1,560 | 60/60 | 60/60 | words 978/1,560, txt/md 27/60 |
| tables-7 | 651/651 | 7/7 | 7/7 | words 556/651, txt/md 1/7 |

Table padding in txt is unchanged by NFC: tabulate measures with `wcwidth` (a core dependency since the
post-recognition merge), which gives `a` + U+0308 and `ä` the same display width, so NFC(golden) and
linecaster's NFC output pad identically. (Without `wcwidth`, `len()` would count the combining mark and
the decomposed golden would pad one space less per such character.)

**Item-level documents (`BindItem`, `ItemExportsWriter`).** Goldens made with the derivative
itself on the 6 books of sample-60 (10 pages each, in `seq` order): a script (the derivative's own
`build_pipeline` with its command's defaults, then its `--per-document` branch) for four
combinations; cross-checked against the derivative's command (`BOOK --per-document --text lines
--sections --dividers -f md,txt,json`) for all 6 books: 18/18 files byte-identical.

| combination | from the same page rows without NFC (md / txt / JSON) | from the chain with NFC (md / txt) |
|---|---:|---:|
| reflow | 6/6 / 6/6 / 6/6 | 4/6 / 4/6 |
| reflow, dividers, furniture | 6/6 / 6/6 / 6/6 | 4/6 / 4/6 |
| lines, furniture | 6/6 / 6/6 / 6/6 | 6/6 / 6/6 |
| lines, sections, dividers | 6/6 / 6/6 / 6/6 | 6/6 / 6/6 |

- The port is exact: from the same rows, md, txt and docling JSON (structure; furniture layer and version
  normalized) are identical for every book and combination, and the derivative's own `DocumentBuilder` fed
  with the NFC'd rows gives linecaster's NFC output exactly (24/24).
- With NFC, reflow differs on 2 books, for a reason, not by accident: the derivative's `ends_with_mark`
  requires a letter before the hyphen, and in kraken's decomposed text that character is the combining
  accent (category Mn), so `mâ-`/`choire`, `sé-`/`pare`, `exté¬`/`rieur` kept their division marks.
  After NFC they are removed (11 decisions: 9 in book D, 2 in book F; one
  then continues a paragraph that the golden had broken). NFC before reflow is the consistent choice and
  the better text; it stays. The item JSON also differs after NFC in charspans (lengths of NFC strings).
- The derivative crashes on `--text reflow --sections` when a page has a title (confirmed with the
  command on book A: "Document hierarchy is inconsistent"): its reflow path re-parents
  the title into a new section without detaching it. linecaster opens the section first and puts the
  title inside, as the lines mode does (a test covers it); this combination has no golden.
- Docling renders a heading inside a section one `#` deeper (`### ` for level 2); the derivative's goldens
  show the same.

## Post-recognition blocks: retyper and page composition (2026-11-03, aarch64 GB10)

`Typography` (the derivative's retyper) and `ComposePage` (the derivative's `DocumentBuilder`, `--text lines`)
after the in-process squiddle chain (layout, lines, assign, recognition, tables), exported with
`PageExportsWriter(suffix=".paddle", furniture=True)`, compared byte for byte with the derivative's goldens
(recorded on the GB10 machine, `--text lines --furniture`; `tests/parity/compare_exports.py`):

| set | txt | md | docling JSON (furniture layer and version field normalized) |
|---|---:|---:|---:|
| sample-60 | 60/60 | 60/60 | 60/60 |
| tables-7 | 7/7 | 7/7 | 7/7 |

- Without the retyper: md 40/60 and 4/7 (headings demoted 34 times on sample-60, page numbers dropped 3
  times on tables-7). Headline splits and drop capitals do not occur on these pages; a differential check
  against the derivative's own `retype_page` + `DocumentBuilder` on 2,000 random synthetic pages (470 splits,
  442 drop capitals, 578 page numbers dropped, 678 demotions) gave identical md, txt and region ids,
  labels, levels and order on all of them.
- `wcwidth` is now a core dependency: tabulate (docling's text export of tables) pads with `wcwidth` when
  installed and `len()` otherwise, and kraken writes `ä` as `a` + U+0308, so 3 table pages' txt depended
  on whether the environment happened to have `wcwidth`. (The combining marks also mean the as-written
  text is not NFC yet; normalizing it is a separate, recorded transform, not done here.)
- Recomposition (`ComposePage(text="reflow")`, the derivative's default document mode; `linecaster.text.recomposition`
  is the derivative's `reflow.py` verbatim, `uniseg` now a core dependency): no reflow goldens exist, so it was
  checked against the derivative's own `DocumentBuilder(text="reflow")` fed with the same retyped regions and lines:
  md, txt and docling JSON identical on all 67 pages (446 + 33 paragraphs, 234 division marks removed, 1 kept, 4
  continuations across regions), and on the 1,000 reflow pages of the random check.
- Not ported: formula recognition (the derivative reads formula regions as LaTeX by default; no formula
  regions on these 67 pages; `ComposePage` takes `region.extra["formula"]` when a formula step
  provides it), paragraphs continued across pages (needs an item-level document), sections, Markdown
  dividers.

## Chat VLMs: LightOnOCR-2-1B through ChatPageStep (2026-11-03, aarch64 GB10)

Setup:
- Pipeline: `ImageFolderReader` → `ChatPageStep(LightOnOCR2, Served(..., max_window=48, initial_window=8), prepare_workers=4)` → `PageJsonlWriter`, run with `examples/chat_page.py`.
- Server: vLLM 0.21.0 (torch 2.11 cu130) on the same machine.
  - Flags: the spec's serve flags plus `--gpu-memory-utilization 0.22`, because the GPU was shared with `linecaster serve` and kraken-paddlex jobs.
  - The leaderboard pins vLLM 0.26.0. That version was not tested here.

Scoring: the rows were converted to the harness's input shape (id, raw, finish_reason) and scored with the
leaderboard's frozen scoring harness along the leaderboard's path (consolidation, output normalization, scoring).

| run | CERdip | CERread | recall µ | loops |
|---|---:|---:|---:|---:|
| sample-60, ChatPageStep | 0.0614 | 0.0285 | 0.9717 | 5/60 |
| sample-60, bare saturate `pump()` (same request/parse) | 0.0661 | 0.0292 | 0.9669 | 4/60 |
| sample-60, leaderboard's own outputs (vLLM 0.26.0, A10G), same pages | 0.0656 | 0.0321 | 0.9666 | 4/60 |
| tables-7, ChatPageStep | 0.9453 | 0.5539 | 0.9884 | 0/7 |
| tables-7, bare `pump()` | 0.9532 | 0.5662 | 0.9904 | 0/7 |
| tables-7, leaderboard outputs | 0.9701 | 0.5792 | 0.9877 | 0/7 |

- Prompt tokens are identical to the leaderboard's on every page, so the image geometry is identical.
- 29 of the 60 completions are byte-identical to the `pump()` run, and 24 to the leaderboard's. Sampling is at
  temperature 0.2.
- Run-to-run variance of `pump()` on sample-60 was CERread 0.026–0.030 on the common pages. The ChatPageStep result falls inside that range.
- All the looped pages (`finish_reason=length`, 4,096 tokens) are in book E, on every stack.

Throughput, on the same 310 pages (every 7th of the 2,165 ground-truth images), run back to back against the same
server while kraken-paddlex jobs shared the GPU:

| client | wall | pages/s |
|---|---:|---:|
| ChatPageStep pipeline | 1066 s | 0.29 |
| bare `pump()`, `Auto(8,48)`, 4 prep threads | 1251 s | 0.25 |
| (earlier, less contended: bare `pump()`, same settings) | 630 s | 0.49 |

The pipeline adds no measurable overhead. Contention from other GPU jobs dominates these numbers.
Client RSS was about 1.0 GB for the pipeline and 0.7 GB for `pump()`.

**vLLM on the GB10 (unified memory).**
- `--gpu-memory-utilization` is taken against the free memory at start. The same 0.22 gave a 12.3 GiB KV cache in one start and 22.7 GiB in another; EngineCore used 16 GB and 27 GB respectively.
- One start failed with vLLM's profiling assertion ("Initial free memory ... current free memory ..."): another process released memory while vLLM was profiling. Restarting fixed it.

**ServeChatModel** was checked on the GB10 machine with `examples/chat_page.py --serve --port 8133
--gpu-memory-utilization 0.15 --limit 6`. vLLM booted in-task in 143 s, 6 pages ran, and the server was stopped at the
end.

## HF Jobs recipe for MiniCPM-OCR 1.0 regions (not yet run on Jobs)

`recipes/hf-jobs/minicpm_regions.py`: PP-DocLayoutV3 (`ServeModels`, `linecaster serve`) → `ChatRegionStep(MiniCPMOCR)`
(`ServeChatModel`, vLLM) → page rows, both servers in each Job on one GPU.
- Image: the leaderboard's MiniCPM-OCR image (vLLM nightly 5d35ce3 on `vllm/vllm-openai`, transformers at OpenBMB's pin;
  uv and Python 3.12 from the vLLM base). Its SDK venv and Paddle layout model are not used.
- vLLM runs in the image's Python; `ServeChatModel(outside_venv=True)` starts it with `VIRTUAL_ENV` unset and the uv
  environment's `bin` off `PATH`, as the leaderboard recipe does. Draft model pinned through the speculative config's
  `revision` (vLLM passes it to the draft's `ModelConfig`).
- The pipeline and the layout server run in the uv environment from `dependencies(commit, kraken=False)`: linecaster +
  linecaster-paddlex + the OpenCV stub, no kraken (the image has no git) and no lightning.
- Memory: the last block boots first, so vLLM (`--gpu-memory-utilization 0.8` by default) profiles before the layout
  server loads into the rest of the L4.
- Checked locally: `--dry-run` (plan and dill pickle of the pipeline). Not checked: the Job itself, ONNX Runtime's CUDA 13
  wheels next to the image's CUDA, DSpark draft pulled by revision rather than from a local directory.

## HF Jobs image for ChatPageStep (not yet run on Jobs)

`vllm/vllm-openai:v0.26.0` (amd64) qualifies for `JobsPipelineExecutor`. From the image config:
- Python 3.12 (`PYTHON_VERSION=3.12`).
- uv, from `python3 -m pip install uv`, with `UV_PYTHON_INSTALL_DIR` and `UV_CACHE_DIR` set.
- The entrypoint is `vllm serve`, so `vllm` is on PATH.

How the Job is arranged:
- The executor builds the pipeline's uv environment, `--with linecaster @ git+...@<sha>` on Python 3.12.
- `ServeChatModel` starts the image's own `vllm` as a subprocess.
- vLLM never enters linecaster's environment.
- The image sets `UV_INDEX_STRATEGY=unsafe-best-match`, which also applies to that resolve.

## First build (2026-11-03)

### What exists

- Data model (`linecaster.data`, `linecaster.data.page`): `Transcription` (regions, lines,
  words, docling, model, source), `Page`, `PageImage`, `Item`, `Text`. Decisions in
  `docs/reference/data-model.md`.
- ALTO 4.4 / PAGE 2019 / hOCR 1.2 writers and readers on lxml, schema-validated
  (`docs/reference/serialization.md`); image conversion functions (`linecaster.images.convert`: lossless WebP at full
  resolution, combined size limit).
- Blocks on datatrove: readers (image folder, HF image dataset, page rows), model steps (layout,
  lines, recognition) with an in-process or a served backend, line assignment, page writers,
  `ServeModels`.
- `linecaster serve`: a stateless model server (aiohttp) hosting several engines; blocks reach it
  through saturate.
- Engines: `backends/paddlex` (PP-DocLayoutV3 layout, PP-OCRv6 detection), `backends/kraken` (kraken's
  PP-OCRv6 recognizer), moved from the derivative with their history; `envs/kraken-paddlex` is the
  environment that installs both.
- Recipes: `recipes/hf-jobs/squiddle_chain.py` (datatrove `JobsPipelineExecutor`, one
  `linecaster serve` per Job), `recipes/hf-jobs/cuda_probe.py`.

### Parity with the derivative's pipeline

The squiddle combination built from blocks (layout → lines → assign lines → recognition) reproduces the derivative's
outputs (its default paddle pipeline, batch 8, bf16-mixed on CUDA) line for line on sample-60, a 60-page sample of
19th-century scientific print from the ground-truth set: 1,560/1,560 lines identical in line box, text and every word
box.

| machine | in-process | served (datatrove + saturate + `linecaster serve`) |
|---|---|---|
| GB10, aarch64 | 60/60 pages exact | 60/60 pages exact |
| RTX 4000 SFF Ada, x86_64 | 60/60 pages exact | 60/60 pages exact |

Goldens are per machine: the derivative itself gives 50/67 byte-identical text files between the GB10 and the RTX 4000
SFF Ada machine (36 differing word tokens in 17 files), the usual GPU numerics. The derivative is run-to-run
deterministic on one machine (rerun: 60/60 identical). On the 7 table pages the recognized lines are identical too;
one extra line in linecaster's output is one that the derivative's typography step (retyper, after recognition, not
yet ported) removes.

On HF Jobs (L4) the served chain gives the same harness scores as on the GB10 machine to four decimals on the
60-page sample (CERdip 0.0338, CERread 0.0268, recall 0.9526 vs 0.9528); line geometry identical on
1,552/1,560 lines (different GPU numerics).

### Throughput (squiddle combination, per page, model time)

| machine | layout | lines | recognition | wall, 60 pages, served (models overlap) | wall, in-process |
|---|---|---|---|---|---|
| RTX 4000 SFF Ada, x86_64 | | | | 42 s (0.70 s/page) | 65 s |
| HF Jobs L4 | 0.21 s | 0.18 s | 0.74 s | | |
| GB10, aarch64 (GPU shared with other work) | 0.16 s | 0.13 s | 0.71 s | 98 s | 194 s |

Served is faster than in-process because the three models work on different pages at the same time
(one worker per model, saturate keeps several pages in flight).

### Full ground truth (2,165 pages, HF Jobs, 4 × L4)

The chain through datatrove + saturate on HF Jobs scores CERdip 0.0551, CERread 0.0451, recall 0.9754 with the
leaderboard's frozen scoring harness (the derivative's reference on the x86_64 RTX 4000 SFF Ada machine: 0.0587 /
0.0432 / 0.9756). Most pages score identically; the CERread gap sits in index pages that are tables (book B): the
derivative's PaddleX table step writes them row by row, matching the ground truth's line structure, while linecaster
has no table step yet and writes each cell as its own line. The table step is the next block to port.

### GPUs compared (full ground truth, complete chain incl. tables, 4 tasks on HF Jobs)

Model seconds per page (datatrove stats); recognition sets the pace because the models work on
different pages at the same time. Scores are identical on all three (CER reading 0.0419–0.0420).

| GPU | layout | lines | recognition | tables |
|---|---|---|---|---|
| L4 | 0.21 | 0.18 | 0.76 | – |
| A10G | 0.21 | 0.20 | 0.72 | 0.03 |
| L40S | 0.13 | 0.12 | 0.44 | 0.02 |
| RTX 4000 SFF Ada | 0.17 | 0.12 | 0.69 | – |

With one worker per model the L40S finishes about twice as fast as an L4.

### Replicas: several copies of the recognition model on one GPU (measured, then removed)

**Decision: `linecaster serve` keeps one worker per model.** A `--replicas NAME=N` option (N copies of
a model, each with its own worker thread on the model's queue; commit 3303cd3, reverted) was measured
and removed: the gain is small, depends on the current batching, and the option suggests a scaling path
that does not exist. Measurement: Full ground truth, complete chain, 4 tasks on HF Jobs; seconds per page = the sum of the
tasks' recognition-block wall time / 2,165 (the chain runs at the pace of recognition). Lines, words and
tables are identical for every N (2,165/2,165 pages).

| GPU | 1 replica | 2 replicas | 3 replicas |
|---|---|---|---|
| L4 | 0.819 | 0.756 (−7.6 %) | – |
| L40S | 0.452 | 0.416 (−7.9 %) | 0.405 (−10.4 %) |
| RTX 4000 SFF Ada (310 pages) | 0.714 | 0.686 (−4 %) | 0.671 (−6 %) |

(L4 1 and 2 replicas from the same commit; L40S 1 replica from the earlier run of the same chain.)
Recognition is GPU-bound, not GIL-bound: per-request time roughly doubles with two replicas (L4 0.81 →
1.49 s), and on the RTX 4000 SFF Ada kraken in two separate processes reaches the same total throughput as one (80
pages in 52 s alone; 2 × 80 pages in 102 s side by side). Replicas only fill the gaps between a page's
batches. The lever left is the recognizer's GPU efficiency (8 lines per forward pass in bf16), which
changes numerics if the batching changes.
Revisit only with a server that runs model copies on separate CUDA streams or processes, or after a
change that makes recognition much faster (then layout, at about 0.2 s/page, sets the pace).

### Region recognition with a page model

`ChatRegionStep` with PP-DocLayoutV3 regions and LightOnOCR-2-1B (a page-trained VLM): the model loops
to its token limit on 68 of 418 region crops of the 60-page sample (page headers 30, footers 15,
footnotes 15); with those regions left empty the reading CER is 0.0402 against 0.0285 for the same
model on whole pages. The block works; region reading wants a region-trained model or tighter
per-region limits.

### Lessons

- `[tool.uv.sources]` applies only to a project's own dependencies: the kraken fork came in
  transitively and uv resolved upstream kraken 7.1.1 (inert `--precision`), so the first run was fp32.
  The engine environment lists kraken directly and pins the numerically relevant versions with
  `constraint-dependencies`.
- PaddleX pins `opencv-contrib-python` (GUI build, needs libGL, missing in the HF Jobs image):
  `stubs/opencv-contrib-python` satisfies the pin with the headless build of the same version; one
  `cv2` in the environment; parity unchanged.
- `ServeModels` must be the last block: datatrove chains generators, and only the last one lives until
  every page is written.
- `[tool.uv]`/`uv run --with` in Jobs: git dependencies are spelled out as direct URLs (fork, stub,
  subdirectories).

### Open

- Port the derivative's post-recognition steps (retyper, reflow, page composition into `docling`, tables,
  formulas) as blocks.
- `/v1/chat/completions` preset route for OpenAI clients.
- Deterministic algorithms flag: not set (the derivative does not set it and is run-to-run deterministic);
  cuDNN autotuning is off explicitly.

## Per-page files and item texts in one run (2026-11-03, aarch64 GB10)

`examples/squiddle_chain.py BOOKS OUT --item-from-parent --files OUT/files --texts OUT/texts`
in-process on sample-60 (images grouped by book in subfolders, 6 books): 1 m 45 s; page rows, 360
per-page files (`<item>/<page>.hocr|.alto.xml|.page.xml|.txt|.md|.json`) and 18 item texts.

- All 60 ALTO and 60 PAGE files validate against the schemas in `tests/schemas/`; the 60 hOCR files
  read back with `from_hocr` (1,560 lines, as recognized).
- readable variants: ſ folded (`proſtrati` → `prostrati` on book E), the as-written ſ kept
  in verbatim_txt; line-end hyphens resolved (`Verbin-/dung`, `Meso-/pleurit`, `Differen-/zierung`
  → joined, on book C); page headers and numbers (`— 38 —`) gone from readable, kept in
  verbatim; pages separated by form feeds in verbatim only.
- tables-7 (2 books): table regions appear as HTML tables in readable_md (cells span) and as
  tab-separated rows in readable_txt.
- The test pages are not consecutive within a book, so the joins across page breaks seen here are
  between unrelated pages; on a whole book they are the intended paragraph continuations.
- Item page order: `ItemTexts` sorts by `sequence`; `ImageFolderReader` sets none, so pages fall back
  to their ids (the source's page ids ascend with the sequence on these books).

## Chat presets: validation on the 60-page sample (2026-11-03)

Each spec ran through `recipes/hf-jobs/chat_page.py` (ChatPageStep + ServeChatModel in one HF Job) on the
sample-60 pages, and was scored the leaderboard's way (consolidate → `normalize_outputs` postproc 3 →
`score_dataset`) next to the leaderboard's own outputs for the same 60 pages (the leaderboard's consolidated rows).
CER reading, linecaster vs leaderboard:

| Model | GPU | linecaster | leaderboard |
|---|---|---|---|
| rednote-hilab/dots.ocr | L4 | 0.0170 | 0.0170 |
| datalab-to/chandra-ocr-2 | L4 | 0.0190 | 0.0197 |
| baidu/Unlimited-OCR-2 (SGLang) | L4 | 0.0251 | 0.0262 |
| ATH-MaaS/OvisOCR2 | L4 | 0.0276 | 0.0274 |
| ATH-MaaS/OvisOCR3 | L4 | 0.0299 | 0.0325 |
| PaddlePaddle/PaddleOCR-VL-1.6 | L4 | 0.0309 | 0.0309 |
| Qwen/Qwen3.5-9B | L40S | 0.0358 | 0.0356 |
| zai-org/GLM-OCR | L4 | 0.0368 | 0.0360 |
| nvidia/Nemotron-3.5-Parse | H200 | 0.0403 | 0.0454 |
| baidu/Unlimited-OCR | L4 | 0.0429 | 0.0449 |
| baidu/Qianfan-OCR | L4 | 0.0482 | 0.0491 |
| deepseek-ai/DeepSeek-OCR | L4 | 0.0551 | 0.0543 |
| deepseek-ai/DeepSeek-OCR-2 | L4 | 0.0576 | 0.0628 |
| ds4sd/SmolDocling-256M-preview | L4 | 0.0643 | 0.0556 |

- Greedy decoding with identical requests reproduces the leaderboard exactly (PaddleOCR-VL-1.6, dots.ocr); the
  others differ within sampling and GPU variation (CIs on 60 pages are about ±0.02).
- SmolDocling is the largest gap (3 vs 5 truncated pages); the leaderboard copy compared against may not be the
  scored run (see the SmolDocling section above). Worth a second look.
- Not ported: indra-ocr (in-process ONNX package, not a server), OXR-1.0 and Falcon-OCR (vendor parse
  APIs, not chat completions).

## Manifests through pybookget: IIIF (2026-11-04) and METS (2026-11-05), aarch64 GB10

`ManifestReader` (before 2026-11-05 `IIIFManifestReader`) and `pipelines/harvest.py` checked against public
servers with linecaster's user agent, 2 requests per second, 3 pages per item:

- Wellcome Collection (`presentation/v3/b18035723`): a Presentation 3 manifest whose image service is Image
  API 2, so the request is `full/full` (not `max`); 36 canvases. Its canvases link ALTO (`seeAlso`), read as
  `ocr_original` (35 and 5 lines; none on the cover). Canvas files skip a number (`_0001`, `_0003`, `_0004`):
  pages count canvases, and each page's image and ALTO come from the same canvas. On 2026-11-04 a harvest of 3
  pages, then the squiddle recipe on `--rows`.
- Bodleian (a Presentation 2 manifest, 84 canvases): first image fetched at full size; the manifest has no
  `license`, so `rights` is empty.
- Heidelberg University Library (`diglitData/mets/cpg389.xml`, a manuscript, 694 pages): METS with `MAX`,
  `DEFAULT`, `DEFAULTPLUS`, `MIN`, `THUMBS`, `INTROIMAGE` groups; `MAX` taken; page labels from the METS
  ("Vorderdeckel", "Vorderspiegel 1"); no `FULLTEXT`. Title and rights (Public Domain Mark) from MODS.
- SLUB Dresden (OAI-PMH `GetRecord`, `metadataPrefix=mets`, a print of 472 pages): `ORIGINAL` taken, the
  full-size JPEGs (2848 × 4288); no `FULLTEXT` in this record.

Open: the per-task rate limit is the only limit (datatrove keeps no state between tasks); a run against one
server sets `--workers` × `--rate-limit` to what that server accepts.

## Tracing: overhead and storage (2026-11-05, aarch64 GB10)

The squiddle recipe on the 60-page sample, one task, in-process and served (`--backend served`: the task starts
`linecaster serve`), each configuration twice. Untraced is the commit before tracing (`e4b8d1d`); traced at
`--trace-sample` 0, 0.01 and 1. Seconds per page from the reader's first file to datatrove's "Processing done"
(warm-ups and server start left out):

| | untraced | sample 0 | sample 0.01 | sample 1 |
|---|---|---|---|---|
| in-process | 1.092, 1.088 | 1.092, 1.084 | 1.087, 1.078 | 1.091, 1.087, 1.091 |
| served | 0.811, 0.810 | 0.812, 0.811 | 0.815, 0.817 | 0.814, 0.818, 0.812 |

- The differences are within the run-to-run variation. The cost alone, on CPU: the modular pipeline with fake
  engines (ten blocks with the rejects writer) on 2,000 small pages, best of three: 0.526 ms per page untraced,
  +0.20 ms at sample 0 and 0.01 (every page's spans are recorded and held until it is done), +0.50 ms at sample 1.
- Storage (gzipped OTLP JSON lines): the task spans take about 1.05 KB per task in-process, 1.25 KB served; a traced
  page about 0.5 KB in-process (31,340 bytes for 60 pages at sample 1) and 1.7 KB served, pipeline and server
  together (102,518 bytes). Per 1,000 pages: sample 0, only the task spans (and 0.5 KB per failed page); sample
  0.01, about 5 KB in-process and 17 KB served; sample 1, about 0.5 MB in-process and 1.7 MB served.
- Memory of the buffer for unsampled pages: 3.3 KB per held span (tracemalloc), 39 KB for a page of twelve blocks.
- `linecaster serve` lost its last spans at first: saturate's `Engine` signals the server's process group and
  `uv run` passes the signal on, so the server got SIGTERM twice and the second cut its graceful end short; and
  PaddlePaddle puts its own SIGTERM handler in place at its first operation ("FatalError: Termination signal"),
  which ends the process at once. The server now ends on the first signal only and sets its handlers again after
  the engines load and after each model's first call; with that every request of the served run has its
  `linecaster.serve.*` spans (60 of 60 per model).
- vLLM 0.20.0 continues a `traceparent` from request headers when started with `--otlp-traces-endpoint`
  (protocol from `OTEL_EXPORTER_OTLP_TRACES_PROTOCOL`, default gRPC); saturate 0.3.0 sends the same headers with
  every request, so a chat request carries no page context and vLLM's spans are traces of their own. Not run
  against vLLM or an OTLP collector here.
- Parity: the squiddle recipe in-process (sample 0.01) and served (sample 1) reproduce the goldens (60 of 60 pages
  exact).
