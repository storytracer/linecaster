# Judgments

A **judgment task** asks the same question about many **items**: which of two transcriptions matches the print where
they differ, whether a transcription is faithful to its page, which of two outputs is better. A **judge**, a small
open vision-language model served locally, answers it about every item; people answer it about a **review sample**
drawn with known inclusion probabilities; **agreement** says how often the judge and the people (and people among
themselves) give the same verdict; the **estimate** gives the rate of each verdict over all items, the judge's
verdicts corrected by the people's. Models and people write the same records, so every step reads both alike and
nothing overwrites anything.

Nothing in this is agentic: a judge is one request per item and order, with a question generated from the catalog,
an answer held to the scheme's verdicts, and its probabilities kept.

```text
items.jsonl ──linecaster judgments run──▶ judge.jsonl (verdicts of kind model)
                         │
   linecaster judgments sample ──▶ draw record (strata by the judge's verdict, inclusion probabilities)
                         │
   linecaster judgments export ──▶ review folder (index.html), Web Annotation, Label Studio, Argilla
                         │                            │
                         │               a person reviews, downloads verdicts-….jsonl
                         ▼                            ▼
   linecaster judgments import ──▶ people.jsonl (verdicts of kind human, with the sample's inclusion probabilities)
                         │
   linecaster judgments agree / estimate ──▶ agreement; rates (judge only, people only, corrected)
```

## The judgment task (`judgments/<id>.yaml`)

A catalog entry, `linecaster.judgment`, hashed like every entry (its hash covers its scheme's vocabulary):

| Field | What |
|---|---|
| `target` | what is judged against its page: `page`, `region`, `line` (a zone), `text` (one text), `pair` (two texts side by side: A and B), `difference` (a place where two texts differ, with the words around it) |
| `scheme` | a closed vocabulary (`vocabularies/<scheme>.yaml`) with the target among its `targets`: the verdicts, each with its definition, what counts and what does not |
| `views` | what the judge and the people see, in order: `page`, `crop` (the target enlarged), `texts`, `context` (a difference's words around it) |
| `rubric` | further rules, each a sentence in the scheme's terms |
| `order` | a target with two sides: `fixed` (A first), `random` (one order per item, from `seed`), `both` (the judge is asked in both orders) |
| `sides` | how the two sides are named where they are shown (`transcription A`, `output A`); never their sources |

A scheme of two sides names its **mirror**: the value each verdict becomes when A and B change places (`a_error`
and `b_error`). Every answer given with B shown first is read back through it, the judge's and the people's alike.
Every judgment also takes `cannot_tell`.

The catalog has three tasks: `transcription-difference` (scheme `difference`: `a_error`, `b_error`, `a_faithful`,
`b_faithful`, `both_wrong`, `convention`, `not_found`), `transcription-block-difference` (scheme `block_difference`:
`a_omits`, `a_adds`, `b_omits`, `b_adds`, `both_wrong`, `convention`, `other_page`, `not_found`) and
`output-preference` (scheme `preference`: `a_better`, `b_better`, `equal`, `both_bad`) and `error-attribution`
(scheme `error_attribution`: `ocr_error`, `truth_error`, `convention`; a difference between a page's ground truth and
an output, shown in a fixed order under the names `ground truth` and `output`, since the verdicts name the sides'
roles) and `ground-truth-check` (scheme `truth_check`: `ok`, `defect`; target `text`, a page's
ground truth against its scan, for setting defective pages aside: the verdict on a page that a
[truth check](evaluation.md#truth-checks-linecaster-ground-truth-check-checks) found, or on any other page; a truth
check finds pages, this task decides about them). A new task is a new entry, not new code.

## Items and verdicts

**Items** (`linecaster.judgment-item/1`, JSON Lines) hold what is shown: `id`, `task`, `cluster` (the title: limits
and resampling go by it), `page`, `images` (`page`, `crop`; paths relative to the items file, or URLs), `box`,
`texts` (`text`, or `a` and `b`), `context` (`before`, `after`), and `meta`, carried but never shown in blind mode
(the sources of the two sides belong there). An item's `sha256` is the hash of what is shown, images' bytes included.

**Verdicts** (`linecaster.verdict/1`, JSON Lines) are one annotator's answer about one item: the item and its hash,
the task and its hash, the annotator (`kind` `model`, `rule` or `human`, the data model's annotator kinds; its name,
preset and the preset's hash, revision, the linecaster that recorded it), the `value` (a verdict, `cannot_tell`, or
none where a model gave no usable answer). A model's verdict adds `confidence`, `probabilities`, `consistent` and
per order shown the answer, the value it means, the probabilities, the completion verbatim, the request's hash and
whether it came from the cache. A person's adds `mode` (`blind`, `check`), `shown_order`, `note`, `created`,
`lead_time_s`, `based_on` (the verdicts shown in check mode) and `sample` (the draw, set, stratum and inclusion
probability).

## The judge (`tagging.judge.v1`)

A judge is a preset of the engine `tagging.judge.v1`: the model and its revision, and how it answers. Switching
judges is naming another preset: `gemma-4-12b-qat-judge` (Gemma 4 12B, quantization-aware 4-bit) and
`qwen3-vl-8b-judge` (Qwen3-VL 8B Instruct), two families, so that one can check the other. The model is served by an
OpenAI-compatible server that runs already (`--endpoint`, vLLM; the preset's `serve` flags say how it was started).

- **The question** is generated from the task and its vocabulary: what the images show, the item's texts and
  context in the order shown, each verdict numbered with its definition, what counts and what does not, the rubric,
  and the reply asked for as one JSON object, a short reason first (`reasoning: short`) or the answer alone
  (`none`).
- **Constrained output**: the reply is held by the server's structured outputs to a JSON Schema whose answer is an
  enum of the verdicts' numbers.
- **Probabilities**: the answer token's log-probabilities (`top_logprobs`) are read for every number and
  renormalized over them; what the numbers missing from the top ones would hold is recorded (`uncovered`). The
  server reports them before the constraint applies, so they are the model's own preference.
- **Decoding**: temperature 0, top-p 1, no top-k, a seed, a cap, sent with every request, so the model's default
  sampling never applies.
- **Order**: under `both` each item is asked twice, A first and B first; the two values read back through the
  mirror must agree, else the verdict is `cannot_tell` (`consistent: false`), and the probabilities are the two
  orders' mean. A position bias then shows as inconsistency instead of hiding in the rates.
- **The cache**: every answer is kept under the hash of its request (the images, the question, the decoding) and
  the model's revision (`$LINECASTER_CACHE/judgments`); a rerun with the same inputs asks nothing. Without the cache
  a rerun is as deterministic as the server: vLLM at temperature 0 is not batch-invariant unless started with
  `VLLM_BATCH_INVARIANT=1`.
- **One item per request**: an item's answer depends on the item only.

```sh
linecaster judgments run items.jsonl judge.jsonl --task transcription-difference \
  --judge gemma-4-12b-qat-judge --endpoint http://127.0.0.1:8000/v1
```

## The review sample

`linecaster judgments sample` generates a [sampling design](sampling.md) from the judge's verdicts and draws it,
so every reviewed item has a declared inclusion probability:

- **strata**: `disagree` (the judge and another annotator, `--versus`, gave different values), then one stratum per
  verdict of the judge (`value-<verdict>`; `value-cannot-tell` holds the items whose two orders disagreed);
- **sizes**: half of `--total` proportional to the strata's items, half by Neyman allocation with each stratum's
  spread estimated from the judge's confidence (`sqrt(mean(c (1 - c)))`, 1/2 for `disagree`), each stratum at least
  `--min-per-stratum` or all it has (a census; the floors can make the sample larger than the total);
- **sets**: one per stratum, at most `--per-cluster` items of one title (raised where a stratum cannot be filled
  otherwise), in the order of `sha256` of the seed and the item's id.

The draw record (`draw.parquet`, `draw.yaml`, `design.yaml`) and the population it was drawn from
(`population.parquet`) are written to `--out`. The judge is fixed before the draw: a judge changed after it was
tuned on the reviewed items would be measured on its own training data.

## The review folder and the standard exports

`linecaster judgments export ITEMS VERDICTS... --task T --sample DRAW --out DIR --mode blind|check` writes:

- **`index.html`** with `data.js` and `images/`: the review tool. It opens from the disk in a browser, needs no
  server and uploads nothing. One card per item with the task's views; the verdicts as buttons with their
  definitions, keys `1`–`9`, `0` for `cannot_tell`; arrows to move, `Space` to the next open item, `n` a note,
  `p` the page or the crop, `z` zoom, `d` download. The two sides are shown side by side in the order drawn for the
  item; the verdict is read back through the mirror before it is stored.
  - **Blind mode** shows no other verdict, no stratum and no set (verdicts that will measure the judge must not be
    anchored on it); items come in two parts, the priority sets first (`--first`, by default the disagreements),
    each part in the order of the draw's keys, so no run of one stratum tells the judge's verdict. `--reveal` shows
    the other verdicts after one's own is given.
  - **Check mode** shows every verdict with its confidence and reason, and filters the items where they disagree
    (`f`). Its verdicts are triage: the estimate reads blind ones.
  - `--guide FILE` shows a text of the review's criteria beside the task's rubric (its hash is recorded in the
    folder's data).
  - Progress is kept in the browser; **Download verdicts** saves a `linecaster.verdict/1` file. `?reviewer=NAME`
    in the address fills the reviewer's name.
- **`web-annotation.jsonld`**: every verdict as a W3C Web Annotation in an `AnnotationPage` (motivation
  `assessing`; the verdict a `TextualBody` with purpose `classifying`, a reason or note one with purpose
  `commenting`; the target the item's image, its box a media fragment; `creator` the person or the software,
  `generator` linecaster), with a small context for the item, the task, confidence, mode and order shown.
- **`label-studio/`**: `config.xml` (the image, the two sides, the verdicts as `Choices`, a note) and `tasks.json`
  (model verdicts as `predictions` in check mode, none in blind mode; the order shown and the hashes in the task's
  data, so that an export reads back).
- **`argilla/`**: `settings.json` (fields, a label question with the verdicts, a text question for the note,
  metadata) and `records.jsonl` (one model verdict as the suggestion in check mode: Argilla keeps one per question).

`linecaster judgments import FILES... --out people.jsonl --items ITEMS --sample DRAW` reads the tool's files and
Label Studio JSON exports as verdicts of kind `human`, checks each item's hash against the items (a verdict given on
other content is refused), and takes each verdict's set, stratum and inclusion probability from the draw.

## Agreement

`linecaster judgments agree VERDICTS... --task T --items ITEMS` reports, for every pair of annotators on the items
both answered: the number of items and clusters, raw agreement, **Cohen's kappa**, **Gwet's AC1** (whose chance term
stays meaningful where one verdict is rare and kappa is not), the confusion table and per verdict the specific
agreement and the first annotator's precision and recall against the second; over all annotators
**Krippendorff's alpha** (nominal; any number of annotators, missing verdicts allowed) and **Fleiss' kappa** on the
items all answered. Intervals are percentile bootstraps over the items' clusters. These describe the items as
judged; on a sample drawn with unequal probabilities they are the sample's, not the population's.

## Estimates

`linecaster judgments estimate ITEMS VERDICTS... --task T --judge NAME --human NAME --sample DRAW` gives, for each
verdict `v`, the share of all judged items people would give `v`:

- **judge only**: the share of the judge's verdicts that are `v`; uncorrected, with no interval;
- **people only**: the design-weighted share of the reviewed items' people's verdicts that are `v`, stratum by
  stratum;
- **corrected**: prediction-powered inference, PPI++ per stratum (Angelopoulos, Duchi and Zrnic 2023; stratified
  by Fisch et al. 2024): per stratum `h`, `lambda_h * sum over its items of f + sum over its reviewed items of
  w_i (Y_i - lambda_h f_i)`, divided by all items; `f` is 1 where the judge said `v` (or its probability of `v`,
  `--score probability`), `Y` the share of the item's people who said `v`, `w` the design weight, `lambda_h` the
  plug-in `Cov(Y, f) / ((1 + n_h / N_h) Var(f))` held to [0, 1]. With strata by the judge's verdict, `f` is the same
  on a stratum's items and the corrected rate is the people-only one; the correction matters where `f` varies
  within strata (the disagreements, or probabilities as `f`).

Each comes with a percentile bootstrap that draws the reviewed items' clusters within strata and recomputes
`lambda` (`ci`), and the normal interval of the design-based variance of a stratified sample (`ci_normal`). The
report also gives the reviewed items and clusters, `cannot_tell` (an outcome, never dropped), sampled items not yet
reviewed, the correlation of `Y` and `f` and the effective number of reviewed items. **Accuracy** of the judge and
of any other annotator (`--also`) is the design-weighted share of all items where people give its verdict.

## Reproducibility

A verdict names the task's hash (its scheme's vocabulary included), the judge preset's hash, the item's hash and,
per order, the request's hash: a rerun with the same judge, items and server returns the same verdicts from the
cache. The review sample is a draw record of a sampling design, the same inputs giving the same bytes. A person's
verdict names the task's and the item's hashes, the order shown, the mode and the time.
