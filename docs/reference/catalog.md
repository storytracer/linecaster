# The catalog: models, presets, recipes, policies, conventions, normalizations, strategies, comparison policies, scored texts, matchings, vocabularies, scorers

The catalog describes every model Linecaster can run, how it runs it, the tested combinations, and the scorers a
benchmark can name. Its entries live in one folder, `src/linecaster/catalog/data/`, shipped with
linecaster; `linecaster.catalog` reads, validates and resolves them.

```
src/linecaster/catalog/data/
  models/<id>/model.yaml, model.md        # + upstream/<revision>/ (the upstream card, verbatim)
  presets/<step>/<id>.yaml, <id>.md       # one folder per step (STEPS)
  recipes/<id>.yaml, <id>.md
  policies/<id>.yaml
  conventions/<format>/<id>.yaml, <id>.md # one folder per format; the prose is required
  normalizations/<id>.yaml                # one rule each
  strategies/<id>.yaml                    # named lists of normalizations
  comparisons/<id>.yaml                   # how two transcriptions of one edition are compared
  scored-texts/<id>.yaml                  # what of a page a scoring compares: each side's layers
  matchings/<id>.yaml                     # how a page's elements are matched before they are compared
  vocabularies/<scheme>.yaml              # what a classification scheme's values mean
  scorers/<id>.yaml, <id>.md              # one measure, one implementation, its settings; the prose is required
  catalog.index                           # generated: every entry's hash
src/linecaster/catalog/schemas/<kind>.json        # generated from the Pydantic models
```

## What the catalog holds

The catalog and its docs are organized by sixteen kinds: engines and pipelines (code, by versioned id) and
fourteen kinds of catalog entry (models, presets, recipes, policies, conventions, normalizations, strategies,
comparison policies, scored texts, matchings, vocabularies, judgment tasks, scorers, check sets; a YAML file each),
besides the toolchains. The kinds of entry are one table in the code (`linecaster.catalog.registry.KINDS`: each kind's files,
format, id rule, index table and prose rule), so loading, the index and the checks of prose are the same for all.

| Kind | Is | Named | Lives in |
|---|---|---|---|
| engine | code that implements one step: runs a model, or applies rules | versioned id: `kraken.recognition.v1`, `hierarchy.ratios.v1` | `engines/<engine>/` (a package each); `chat.v1` and the rule-based engines in linecaster (`linecaster.engines`) |
| model | one upstream artifact at pinned revisions, with its card | slug: `kraken-ppocrv6-medium` | `models/<id>/model.yaml` |
| preset | an engine, a model pin and the engine's options, ready to use | slug: `kraken-ppocrv6-medium` | `presets/<step>/<id>.yaml` |
| pipeline | code: a template with slots and the run-anywhere command line | versioned id: `transcribe.v1` (the template's name) | `linecaster.templates.<name>` |
| recipe | a named combination: a pipeline, a preset per slot, options; a scoring recipe names measures in place of presets | slug, its components: `kraken-ppocrv6-medium-doclayoutv3`, `ocrd-pubtabnet-omnidocbench` | `recipes/<id>.yaml` |
| policy | a [rendering policy](data-model.md#rendering): which annotations go into which layer of a rendering, and whose count where several annotators gave one | slug: `page-layers` | `policies/<id>.yaml` |
| conventions | what one public source's markup means: rules an importer applies, each a match and a decision; may extend one other entry | slug: `enwikisource` | `conventions/<format>/<id>.yaml` |
| normalization | one named change of a text, applied when a text is written, never stored | slug: `long-s` | `normalizations/<id>.yaml` |
| strategy | a transcription strategy: normalizations in order, to write texts or to compare them (a lane) | slug: `latin-historic`, `alnum` | `strategies/<id>.yaml` |
| comparison | a comparison policy: how two transcriptions of one edition are compared word by word ([comparison](comparison.md)) | slug: `editions` | `comparisons/<id>.yaml` |
| scored text | what of a page a scoring compares: the layers of each side, and the code that makes a lane's two strings where they are more than the rendering | slug: `full`, `body`, `furniture-neutral` | `scored-texts/<id>.yaml` |
| matching | how a page's ground-truth elements are matched to the output's before the scorers of elements, tables, formulas and the reading order compare them | slug, how it matches: `ngram-containment` | `matchings/<id>.yaml` |
| vocabulary | what the values of one classification scheme mean: each value's definition, what counts and what does not | the scheme: `role`, `degraded` | `vocabularies/<scheme>.yaml` |
| judgment | a judgment task: one question a judge and people answer about many items, with its scheme and rubric ([judgments](judgments.md)) | slug: `ground-truth-check` | `judgments/<id>.yaml` |
| scorer | one published measure computed by one implementation with fixed settings, in one slot of a scoring | exact id, who defines the measure first and outside code after it: `ocrd-cer`, `pubtabnet-teds-structure`, `ocrd-cer-dinglehopper` | `scorers/<id>.yaml`; a reference scorer's adapter in `scorers/<name>/` (a scorer package) |
| check set | [truth checks](evaluation.md#truth-checks-linecaster-ground-truth-check-checks) of a ground truth's pages: each a test on the page's signals, the kind of defect it finds and the action for a page it finds | slug, what it reads: `ocr-decision-0.8b-reference` | `checks/<id>.yaml` |

Besides these: the **index** (`catalog.index`: every entry's hash) and the **run record** (`OUT/run.yaml`, and per
page each `Annotator` of the page record: what a run resolved).

## Ids and versions

| Term | Whose | Meaning | Example |
|---|---|---|---|
| `version` | upstream | what upstream calls it, verbatim, never parsed | `PP-OCRv6 medium`, `Chandra 2` |
| `revision` | upstream | the exact identity of the files | HF commit, version DOI, git commit, sha256 |
| `.v<n>` | linecaster | the contract of an engine's options or a pipeline's slots and options | `transcribe.v1` |
| `schema` | linecaster | the format of a YAML file | `linecaster.preset` |
| release | linecaster | the package version: it versions the catalog's entries too (release versioning) | `0.10.0` |

- Slugs (models, presets, recipes, policies): lowercase `[a-z0-9.-]`. They may contain upstream names
  (`deepseek-ocr-2`), never our versions. Ids are unique across presets and recipes, so a name means one
  thing.
- Code ids (`CODE_ID`): lowercase dotted names ending in `.v<n>`. An incompatible change is a new id
  (`.v2`); the old one stays registered. Adding an option is compatible when its default keeps the old
  behavior; changing a default, removing or renaming an option is not.
- A reference is an entry's `id`. What it does is identified by the hash of its functional content (the
  index; run records store it with the entry's settings). A reference from before 0.10, `id@edition`, resolves to
  this release's entry with an `EditionWarning` (`linecaster.catalog.registry.split_ref`).
- A tag or branch is resolved to a commit when a model is pinned; the tag is kept as `tag:` for information.
  Zenodo: the version DOI identifies the files, the concept DOI is information. Downloads without a commit:
  the file's sha256 is the revision.

## Files

A catalog entry is a YAML file, the data, validated strictly by `linecaster.catalog.schema` (unknown
keys are errors), and a Markdown file of the same name next to it, the prose for people (why these settings,
limitations, changes), without front matter. Tools read only the YAML; the docs generator also includes the
prose. The prose is optional, except for presets and recipes with `support: core`, conventions and scorers. The index
is YAML only, and so is an evidence record (kept outside the catalog, [below](#measurements-live-elsewhere)). Bulk data (page records,
exports) is JSON Lines or Parquet, not catalog data.

| Format | Schema id | JSON Schema |
|---|---|---|
| model | `linecaster.model` | `schemas/model.json` |
| preset | `linecaster.preset` | `schemas/preset.json` |
| recipe | `linecaster.recipe` | `schemas/recipe.json` |
| policy | `linecaster.policy` | `schemas/policy.json` |
| conventions | `linecaster.conventions` | `schemas/conventions.json` |
| normalization | `linecaster.normalization` | `schemas/normalization.json` |
| strategy | `linecaster.strategy` | `schemas/strategy.json` |
| vocabulary | `linecaster.vocabulary` | `schemas/vocabulary.json` |
| scored text | `linecaster.scored-text` | `schemas/scored-text.json` |
| matching | `linecaster.matching` | `schemas/matching.json` |
| scorer | `linecaster.scorer` | `schemas/scorer.json` |
| evidence (not catalog data; its schema ships here) | `linecaster.evidence/5` (`/4` to `/1` are read too) | `schemas/evidence-5.json`, `-4`, `-3`, `-2`, `-1` |
| benchmark (not catalog data) | `linecaster.benchmark/5` (`/4` to `/1` are read, upgraded) | `schemas/benchmark-5.json` |
| run record (`OUT/run.yaml`, not catalog data) | `linecaster.run-record/2` | `schemas/run-record-2.json` |
| page record, document (data, not catalog data) | `linecaster.page/6`, `linecaster.document/2` | `schemas/page-6.json`, `schemas/document-2.json` |

Catalog entries carry no version in their schema id: the release versions them. The data formats keep their own
versions ([compatibility](compatibility.md)).

Every YAML file names its format twice: its first line is `# yaml-language-server: $schema=<relative path to
src/linecaster/catalog/schemas/<kind>.json>` (for editors), and its field `schema` holds the schema id (for
tools). The JSON Schemas are generated from the Pydantic models (`linecaster catalog schemas`); the test suite
fails when a committed one differs from a fresh one.

YAML has 1.2 semantics, read with `ruamel.yaml` through `linecaster.catalog.yamlio`: only `true` / `false` are
booleans (`NO` stays Norwegian), and a duplicate key is an error. Values that look like numbers or versions are
quoted (`"1.0"`). Commands that write a file back (`pin`) keep its comments.

### Model (`models/<id>/model.yaml`)

| Field | Meaning |
|---|---|
| `id`, `version` | our slug; upstream's name, verbatim |
| `source` | `kind` (`hf`, `zenodo`, `git`, `url`) and `ref` (repo id, concept DOI, repository URL, download URL) |
| `pins` | one entry per upstream revision: `revision`, `tag`, `doi`, `pinned` (date), `files` (name → `sha256:<hex>`), `card`, `card_sha256`, `license_file` |
| `license` | SPDX id where there is one, else the license's own name |
| `languages`, `scripts` | ISO 639-3 (`mul` for many), ISO 15924 |
| `params` | parameter count, as upstream states it |
| `derived_from` | `ref` and `relation` (`mirror`, `converted`, `quantized`, `finetuned`) |

The upstream card is always copied, verbatim, at the pinned revision, whatever its license: Hugging Face
`README.md`, the HTRMoPo record, a repository README; a separate license file next to it. Its sha256 is in the
pin. Cards are never edited; license, languages and scripts in `model.yaml` are taken from them where they say.
A new upstream revision is a new entry in `pins`, with its own `upstream/<revision>/` folder. Model entries
are written by `linecaster catalog pin`.

### Preset (`presets/<step>/<id>.yaml`)

| Field | Meaning |
|---|---|
| `id`, `step` | the step must match the folder |
| `model` | `id` and `revision` of a model pin |
| `submodels` | further pins of a multi-model engine, by role |
| `engine` | the engine's id: `engine: kraken.recognition.v1` |
| `options` | the engine's options (its `Options` model) |
| `settings` | prompts, sampling and other request settings (chat presets; `repair`: the repair pass's `max_tokens`, 0 for off, and `temperature`) |
| `labels` | native layout label → region label, from which the layout step classifies each region's content role (the native label stays the region's `label`); unmapped labels are `text` |
| `by_script` | a by-script engine's strategies: ISO 15924 script code → preset `id` of the same step, and `"*"` → the default for every other script (required) |
| `serve` | the server it runs on: `server` (`vllm`, `linecaster`, `vendor`), `version` (vLLM: linecaster's, `VLLM_VERSION`, 0.30.0, unless the preset names another), `image` (for HF Jobs; vLLM: that release's `vllm/vllm-openai` image unless named), `flags`, `env`, `revision_flag`, `pin_ignore`, `server_packages`, `draft` (speculative decoding); a vendor's service also `command`, `health`, `weights_dir` ([page engines](#page-engines-and-their-services)) |
| `capabilities` | `unit` (`line`, `region`, `page`, `item`) and `produces` (the parts it adds, vocabulary `PARTS`) |
| `provenance` | `derived_from` (sources of the settings, each at a commit or revision), `authored_by`, `created` |
| `support`, `superseded_by` | see Support |

### Recipe (`recipes/<id>.yaml`)

| Field | Meaning |
|---|---|
| `id` | |
| `pipeline` | the pipeline it fills: `pipeline: transcribe.v1` |
| `presets` | slot → preset `id` |
| `measures` | a scoring recipe's measures: name → exact scorer id, each scorer once |
| `options` | the pipeline's options, by name (`text`: the item texts the recipe writes, `<strategy>:<format>`; a scoring recipe: `texts` and `lanes`) |
| `provenance`, `support`, `superseded_by` | as for presets |

`linecaster transcribe IMAGES OUT --recipe <id>` runs a recipe (see Pipelines and recipes); a recipe a downstream
project runs lives in this catalog too. A recipe is named after its components, the recognizer and the layout model
(`kraken-ppocrv6-medium-doclayoutv3`), never after a project.

A **scoring recipe** is a recipe of the pipeline `score.v1`: it names `measures` and no `presets`, and every other
recipe names presets and no measures. A benchmark names it as its `scoring` and takes its measures, and its `texts`
and `lanes` where the benchmark's file names none ([evaluation](evaluation.md#scoring-recipes)). It is named after
the definitions its measures hold (`ocrd-pubtabnet-omnidocbench`: OCR-D's, PubTabNet's and OmniDocBench's).

### Policy (`policies/<id>.yaml`)

| Field | Meaning |
|---|---|
| `id` | |
| `description` | what the policy is for (prose, not part of its functional content) |
| `sources` | optional: the papers, specifications or code it follows, as citations or URLs, not part of its functional content; an entry without them is linecaster's own rule, and its page says so |
| `rules` | the rules, the first that matches wins: `role`, `production`, `status`, `motivation` (each left out: any) and `to`, the layer (`body`, `furniture`, `background`, `invisible`, `notes`, `metadata`, `none`); without a match, the role's default layer |
| `precedence` | per scheme (`role`, `heading_level`, ...) or `order`: the steps or annotator names whose annotations count first; the latest annotator otherwise |
| `tables`, `markdown` | what counts as a table when written out; the Markdown a rendering writes |

A policy entry is a `linecaster.data.policy.RenderingPolicy` with a `schema` and a `description` (`PolicyDoc`); the
[data model](data-model.md#rendering) says what it decides. The catalog ships `page-layers`, the policy a component
renders with unless it is given another (`DEFAULT_POLICY_REF`; in code without the catalog,
`linecaster.data.DEFAULT_POLICY`), `page-layers-described`, the same with descriptions in the body, and `page-layers-footnotes-last`, the same
with footnotes in the notes layer, which a benchmark's texts hold after the body, and `running-text`, the running text of
a page in its body with footnotes, sidenotes, tables and pictures nowhere, which the comparison policy `editions`
compares ([comparison](comparison.md)). Components and pipelines name a policy by `id` (`--policy`);
`linecaster.catalog.registry.rendering_policy` resolves it. A policy decides layers, never text: what a text is
written as is its strategy's.

### Normalization (`normalizations/<id>.yaml`)

One concern, one rule (`linecaster.normalization.rules` for the rules on characters, `linecaster.document.strategy` for
those on a document's structure). A normalization is applied when a text is written or compared, never stored in a
record.

| Field | Meaning |
|---|---|
| `id`, `description` | |
| `scripts`, `languages` | the ISO 15924 scripts it is meant for (`*` any); BCP 47 tags (a language-specific one is never in a default) |
| `use` | `output` (a text written), `comparison` (a lane), or both |
| `subsumes` | normalizations whose effect this one includes (`nfkc`: `nfc`, `long-s`, `ligatures`), for the conventions check of scoring |
| `sources` | optional: the papers, specifications or code it follows, as citations or URLs, not part of its functional content; an entry without them is linecaster's own rule, and its page says so |
| `rule` | exactly one: on characters `unicode` (`NFC`, `NFKC`), `map` (a table; the longest key first), `patterns` (regular expressions in order, each a `match`, its `flags` (`I`, `M`, `S`), a `replace` (a space by default) and an `engine`: Python's `re`, the default, or `regex`, the regex package, for Unicode properties such as `\p{Ll}`), `case` (`fold`, `lower`), `keep` (only these characters), `whitespace` (`collapse`), `latex` (`text`: each LaTeX formula as the characters it prints); on the document `edits` (the source's corrections, expansions, regularizations applied), `divided_words: source` (a word the source marks as divided written whole), `division_marks: unicode-marks` (kraken-ppocrv6-medium-doclayoutv3ocr's rule, the document's words as its lexicon), `flow` (the rows of a component joined: by a space, or none where Unicode's line breaking joins the words; a row ending in an unresolved division mark joined without a space, the mark kept) |

The catalog ships the normalizations of the strategies below and of the lanes: `nfc`, `nfkc`, `long-s`, `ligatures`,
`r-rotunda`, `superscript-e`, `quotes`, `dashes`, `invisible`, `whitespace`, `casefold`, `lowercase`, `latex-text`,
`markup`, `html-tags`, `letters-digits`, `letters-marks-digits`, `ascii-letters-digits`, `editors-corrections`,
`editors-expansions`, `editors-regularizations`, `divided-words`, `unicode-marks`, `flow`, for comparing two
transcriptions `ae-oe` (æ and œ as ae and oe) and `primes` (primes as apostrophes and double quotes), and for other writing
traditions `arabic-tatweel`, `arabic-marks`, `arabic-letters`, `persian-arabic-letters` (Persian and Urdu),
`hebrew-points`, `greek-monotonic`, `cyrillic-prereform` (Russian), `japanese-iteration-marks` and
`romanian-comma-below` (Romanian). For comparing international typography (Omni Parse Bench's comparison fold,
Apache-2.0) it ships `typography` (quotes, primes, the minus sign and other dash-likes, spaces, arrows, the fraction
slash, the ellipsis, a decimal middle dot), `cjk-punctuation` (CJK and full-width punctuation as ASCII), `checkboxes`
(as ☒ and ☐), `footnote-markers` (`[1]`, `[^a]` as their label), `bullets` (a bullet glyph starting a line),
`leaders` (runs of dots, dashes, underscores), `superscript-digits` (set apart after a digit) and `line-end-hyphens`
(a hyphen at a line's end joined before a lowercase letter: dehyphenation, which no shipped strategy names). None is applied
unless a strategy names it: dividing words, dehyphenating, modernizing letter forms are a strategy's choice, never a
default.

### Strategy (`strategies/<id>.yaml`)

| Field | Meaning |
|---|---|
| `id`, `description` | `literal` is built in (no normalization: the text as read) and is no file |
| `use` | `output` (a text written: `--text latin-historic:md`) or `comparison` (a scoring lane) |
| `normalizations` | the normalizations by id, in the order they apply |
| `sources` | optional: the papers, specifications or code it follows, as citations or URLs, not part of its functional content; an entry without them is linecaster's own rule, and its page says so |
| `differs` | optional: where it departs from the sources it follows, and why; shown on its page, not part of its functional content |

`Catalog.strategy(ref)` resolves `literal`, a strategy's id, or an unnamed strategy: normalizations and strategies
joined by `+` (`latin-historic+unicode-marks+flow`), each strategy its normalizations. The catalog ships
`latin-historic` (`nfc`, `long-s`, `ligatures`, `r-rotunda`, `superscript-e`) for output and the lanes `diplomatic`,
`reading`, `typographic`, `alnum`, `alnum-nonmark`, `ascii-alnum` and `omnidocbench-text` (a text as the
OmniDocBench suite compares it) for comparison, `diplomatic` the default lane ([evaluation](evaluation.md)).

### Comparison policy (`comparisons/<id>.yaml`)

| Field | Meaning |
|---|---|
| `id`, `description` | |
| `rendering`, `layers` | the rendering policy (a policy entry's id) and the layers of each page compared (default `body`) |
| `strategy` | the comparison strategy both texts go through (default `reading`) |
| `ngram` | the alignment anchors' length in words (default 6) |
| `small` | the most words a side a small difference has (default 3) |
| `edition` | the edition test: `aligned` (0.8), `breaks_tested` (5), `breaks_land` (0.7), `tolerance` (2) |
| `sources` | optional: the papers, specifications or code it follows, as citations or URLs, not part of its functional content; an entry without them is linecaster's own rule, and its page says so |

`Catalog.comparison(ref)` resolves it (its rendering policy and strategy must exist) with its hash, which covers
every field but `description`. The catalog ships `editions`, whose rendering policy, `running-text`, puts footnotes,
sidenotes, tables and pictures nowhere. [Comparison](comparison.md) says what each field does.

### Scored text (`scored-texts/<id>.yaml`)

| Field | Meaning |
|---|---|
| `id`, `description` | |
| `truth`, `output` | the layers of each side rendered (`body`, `furniture`, `notes`), under the benchmark's rendering policy and written by its output strategy |
| `class`, `settings` | optional: the code (`module:Class`, a `linecaster.evaluation.render.ScoredText`) that makes the two strings a lane compares from both sides' texts, with its settings |
| `slots` | optional: the slots whose scorers may compare it (unset: `text`, `element` and `table`) |
| `sources` | optional, as for strategies |

`Catalog.scored_text(ref)` resolves it with its hash, which covers every field but `description` and `sources`. The
catalog ships `full` and `body`, both sides' rendering of their layers, and `furniture-neutral`, the ground truth's
body against the output's whole text with the page's furniture set aside (`FurnitureNeutral`, for the `text` slot
only; [evaluation](evaluation.md#rendering-both-sides)).

### Matching (`matchings/<id>.yaml`)

| Field | Meaning |
|---|---|
| `id`, `description` | |
| `class`, `settings` | the code that matches (`module:Class`) and its settings |
| `sources` | optional, as for strategies |
| `differs` | optional: where it departs from the sources it follows, and why; shown on its page, not part of its functional content |

`Catalog.matching(ref)` resolves it with its hash, which covers the class and the settings; the numbers a benchmark
tunes (`elements.containment`, `short`, `ngram`, ...) are the benchmark's. The catalog ships `ngram-containment`
([evaluation](evaluation.md#elements)).

### Vocabulary (`vocabularies/<scheme>.yaml`)

| Field | Meaning |
|---|---|
| `scheme` | the classification scheme it defines (`linecaster.data.SCHEMES`), also its id and file name |
| `description` | what the scheme classifies, in a sentence |
| `targets` | what it classifies, narrowest first: `span`, `word`, `line`, `region`, `page` |
| `values` | the closed list of values, each a `definition` (one or two sentences that stand on their own), `counts` (cases that are this value) and `does_not_count` (cases that are not, naming what they are instead where one can) |
| `open`, `pattern` | an open scheme (`language`, `script`) lists no values; its values match `pattern` |
| `answers` | a property scheme's (values `yes` and `no`): the answer that means each, named after the property (`yes: degraded`, `no: not_degraded`), so that a model's "yes" cannot be read as "yes, the marked place is right" |
| `reasons` | `status` only: the values of a classification's `reason`, as terms |
| `provenance` | where the definitions come from or what they are adapted from |

A vocabulary is the one text the docs, the taggers and the people who review their answers share: the model tagger
(`tagging.chat.v1`) generates its questions from it and never paraphrases it, so the first fix for a wrong answer is
to the definition. The catalog ships the vocabularies of `role` (every content role), `status` (with its reasons),
`production` and the property schemes `degraded`, `tiny`, `rotated`, `multi_column` and `form`; `verify` checks that
each defines a scheme of the data model and that `role`, `status` and the property schemes list exactly its values
([data model](data-model.md#classifications)). The content roles' PAGE-XML types, region labels and default layers
stay in code (`linecaster.data.policy.ROLES`); the role vocabulary's page shows them.

### Check set (`checks/<id>.yaml`)

| Field | Meaning |
|---|---|
| `id`, `description` | its id and file name; what the checks look for, in a sentence |
| `tagger` | whose answers the `model.*` signals are: the tagging engine (`tagging.decision.v1`) and, optionally, the model revision its annotator must record |
| `reference` | the transcription the `reference.*` signals compare the ground truth with (default `ocr_original`) |
| `real_word` | a regular expression: the reference's missing words that match it in full are `reference.missing_real` |
| `patterns` | name -> a regular expression; its matches in the ground truth's text are the signal `pattern.<name>`, in the text of the lines a rendering leaves out `removed.<name>` |
| `checks` | the truth checks, in order, each: `id`; `finds` (`non_corresponding`, `partial`, `structure`, `markup`); `when` (signal -> bounds `min`, `above`, `max`, `below`, all of which must hold); `score` (the signal reported, default the first of `when`); `action` (`review` or `exclude`); `reason` (one sentence a reviewer reads); `why` (not functional) |
| `provenance` | where the checks come from |

The hash of a check set is that of everything but `description`, the checks' `why` and `provenance`; each check also
has a hash of its own (the check and the settings its signals depend on), which every finding names. A check set
outside the catalog (a downstream project's, with its own thresholds and actions) is the same file, validated and
hashed the same way. The catalog's check sets flag for review only: what a dataset excludes is its own policy.

### Toolchain (`toolchains/<id>.yaml`)

A toolchain is a set of programs or shared libraries a machine may lack, pinned so that every machine installs the same ones
(`ToolchainDoc`): its `platforms`; its `parts`, each of a `kind` linecaster implements (`conda`: the explicit list
of a channel's packages for each platform with the SHA-256 of every file, unpacked by a pinned micromamba;
`texlive`: a scheme and packages from the frozen repository of a finished TeX Live year, the installer and the
package database pinned by SHA-512; `deb`: a Debian package of its publisher's repository for each platform with
its SHA-256, unpacked and never run); its folders of programs (`bin`) and of shared libraries (`lib`); the programs
it `provides`, with the pattern each one's version output must match; the `libraries` it must hold; a `probe`
(files its `kpsewhich` must find); optionally where it is applied (`applies`); and the `terms` of what it installs,
shown before anything is downloaded.

- **An entry is data.** Nothing it says is run as a command. linecaster downloads only the URLs it names, from
  their publishers, and checks every file before an installer sees it; it hosts and redistributes none of them.
- **Commands.** `linecaster toolchains install ID` installs one into `<cache>/toolchains/<id>/<hash>/`, without
  root; `check ID` says whether it is complete (exit code 1 if not); `path ID` prints its folder; `list` names
  them all. Nothing installs a toolchain in passing.
- **Its hash** covers every pin and names its folder, so a changed toolchain installs beside the old one.
- **Requiring one.** A scorer or a preset names the toolchains it needs under `requires`, and its hash covers
  theirs. A scoring stops with the install command where one is missing, and the scorer takes its programs from
  there alone. A preset's server gets its toolchains first on its paths, and the run stops with the install command
  before the server is built; a server in a container gets none.
- **Applied only where it holds.** CUDA's compatibility libraries are applied only on a machine whose NVIDIA
  driver supports an older CUDA and takes them (`applies`), because libraries older than the driver stop CUDA from
  initializing. Where the condition does not hold, the toolchain is neither applied nor needed. The log says
  which, and the run record lists each required toolchain with `applied` and `reason`.

### Scorer (`scorers/<id>.yaml`)

A scorer turns one comparison of ground truth and output into values under a published definition
([evaluation](evaluation.md#scorers)). A different setting is a different scorer, with an id of its own.

| Field | Meaning |
|---|---|
| `id` | |
| `slot` | what it compares, which is what linecaster prepares for it: `text`, `element`, `table`, `formula`, `order` or `page` (`linecaster.evaluation.api`) |
| `metric` | the measure: its `name`, its `definition` in a sentence, and `sources`, the paper, specification or code that defines it, each as a citation or URL (at least one; a definition's with the section) |
| `implementation` | the code that computes it: `kind` (`reference`, `library`, `optimization` or `definition`, in the order of preference), and by kind the fields below |
| `settings` | the implementation's settings, given to its class as keyword arguments |
| `requires` | the toolchains it needs installed, by id |
| `rates` | rate name → `numerator` (the values of a row that are summed), `denominator` (the values summed below the line, or `1`: a mean of the rows) and `better` (`lower` or `higher`). Rate names are lowercase with underscores and the entry's own: a benchmark's measure names their columns ([evaluation](evaluation.md#values-and-rates)) |
| `main` | of several rates, the one whose column is the measure's name alone (`main: cer`); not part of the hash. Unset, an entry's only rate is its main one, and several rates each take a suffix |
| `provenance`, `support` | as for presets |

| `implementation` | Names |
|---|---|
| `kind: reference` | `package` (the scorer package that hosts it), `scorer` (the package's name for it: its entry point in the group `linecaster.scorers`) and `reference` (what is run, at its exact version: a distribution and its version, or a repository at a commit) |
| `kind: library` | `class` (`module:Class` in linecaster, which wraps the outside function) and `reference` (the function it imports and the pinned package) |
| `kind: optimization` | `class`; `equal_to` (what it is tested equal to: a scorer id, or outside code at a version); `test` (the test that shows it, a file of the repository); `differs` (where it departs from what it equals, and why) |
| `kind: definition` | `class`; `formula` (the formula as its source states it); `differs` (whether code is known, and what the source leaves open); `test` (the test of the source's worked examples) |

Scoring is outsourced, and the kinds are the order in which an entry ties its number to an outside reference: the
outside code run as it is; the part of it that computes the measure, imported; linecaster's own faster version of
one of the two, shown equal by a test; and a paper's or a specification's formula, where no code exists or where
the measure is tied to its specification and not to a tool
([evaluation](evaluation.md#kinds-of-implementation)).

The Markdown file is required: it says what a row holds and what the entry's fields cannot.
`linecaster catalog verify` checks that:

- every toolchain an entry requires is a toolchain of the catalog;
- a `class` can be imported and fills the entry's slot;
- an `equal_to` that is an id names a scorer, and the chain of optimizations from it ends at outside code or at a
  definition: it comes back to no scorer of the chain;
- a `test` is a file of the repository;
- no two scorers share a rate's name. The shipped scorers are listed with their
slots and kinds in the [evaluation reference](evaluation.md#the-shipped-scorers).

**Adding a scorer:**

1. Find the published definition and the outside code that computes it. A measure without a published definition
   is no scorer. Then take the first kind that fits, in the order of preference.
2. **`reference`.** Where the outside code can run and gives values per page, host it: a scorer package
   (`scorers/<name>/`) with the adapter class, its entry point in `linecaster.scorers` and its environment
   (`environments/linecaster-<name>.py`), and an entry that names the exact version. The outside code is never
   copied into the repository.
3. **`library`.** Where the whole cannot take what linecaster prepares or gives no value per page, import the part
   that computes the measure: a class in linecaster that wraps the function, and an entry that names the function
   and the pinned package.
4. **`optimization`.** linecaster's own faster version, only of code of the first two kinds: a class in
   `linecaster.evaluation.scorers` with the slot as its `slot` and a `score` method
   ([slots](evaluation.md#slots)). Its entry names what it equals, and the test it names shows the two equal and
   pins each difference `differs` states.
5. **`definition`.** Only where no code exists: the formula of the paper or specification implemented as such a
   class. The entry cites the section and states the formula, `differs` says that no code is known and what the
   source leaves open, and the test uses the source's worked examples where it gives any.
6. Write the entry and its Markdown, then `linecaster catalog index`.
   `linecaster.testing.check_scorer` and `linecaster scorers check` test it
   ([checking scorers](evaluation.md#checking-scorers-linecaster-scorers-check)).

## Measurements live elsewhere

linecaster is not a data repository: the catalog holds no measurements, and neither do the docs. An evaluation
(a downstream project's, an evaluation project's) keeps its own records, in its own repository, and names what it measured
by id and hash. linecaster provides the format and the tooling to produce them:

- **The evidence format** (`linecaster.evidence/5`, `linecaster.catalog.Evidence`, `schemas/evidence-5.json`): one
  measurement per file, `preset: id` or `recipe: id` with its hash, `context` (for a preset measured inside a
  pipeline: the rest of it), `source` (`own-run`, `card-claim`, `vendor-benchmark`), `dataset` (`repo@revision`, or
  a description for claims), `metrics`, `date`, `hardware`, `software` (linecaster commit, server version,
  `backend`: `in-process` or `served`), `run`, `notes`. Claims are never measurements.
- **What a measurement names:** the run record (`OUT/run.yaml`: the recipe and its hash, every component's
  parameters, `pipeline_sha256`, and `catalog`: every entry the run used, with its settings and hash) and the recipe
  and presets stamped on every annotator of every page.
- **What it measures:** the page records (every transcription with its annotators' `measurements`: seconds, tokens,
  device), the traces (`linecaster traces OUT`: time per component and page) and the per-page and per-item files.
- **Ground truth and reference transcriptions:** `ManifestReader(existing_ocr=True)` and the
  `TranscriptionConverter` read a library's own ALTO, PAGE-XML, hOCR or text into a named transcription
  (`ocr_original`, `ground_truth`, ...) of the page record, next to `ocr_new`; the writers turn page records into
  datasets (JSON Lines or Parquet page records, ALTO, PAGE-XML, hOCR, text).

- **Scoring** (`linecaster.evaluation`, the [evaluation](evaluation.md)): ground truths imported as transcriptions,
  rendered under the same rendering policy as the output they are compared with, compared through lanes
  (comparison strategies), scored by the benchmark's measures into score records (`linecaster.score/3`) and aggregated
  into one evidence record, which names the run, the benchmark (`linecaster.benchmark/5`), the policy, the linecaster
  release that scored, each scored text, lane and matching by id and hash, and each measure with its scorer's id and
  hash and its pooling. A benchmark
  definition lives with the evaluation, like its evidence; linecaster ships the format, never a benchmark.
  `linecaster score RUN TRUTH --benchmark FILE` scores a run (score records and an evidence record, by default in
  `RUN/scores/`), `linecaster evidence check FILES` validates evidence records and `linecaster evidence compare
  FILES` puts those scored the same way side by side.

## Release versioning: the index

The catalog is versioned by the linecaster release, as a library's code is: entries carry no edition, there is no
lock of released editions and no catalog migration. What an entry does is identified by the hash of its functional
content (`canonical_sha256`):

- **a preset's**: `step`, the model pin and every submodel pin (`id`, `revision`, `files`), `engine`, `options`,
  `settings`, `labels`, `by_script` (each strategy's id with its hash) and `serve`. Only what the YAML file states
  counts, so a new optional schema field changes no hash; the prose, provenance, support level and capabilities are
  not part of it;
- **a recipe's**: its pipeline, each slot's preset with its hash and the options it states; the index also keeps
  `pipeline_sha256`, the hash of the pipeline its script builds from them (below). A scoring recipe's: its pipeline,
  each scorer with its hash and the options it states; it fills no slots of components, so the index keeps no
  `pipeline_sha256` for it;
- **a policy's**: everything but its `description`;
- **conventions'**: the format, the resolved rules (each rule's id, match, decision, fields, who and place) and the
  normalizations the transcription embodies (`transcription`);
- **a normalization's**: its rule; **a strategy's**: its normalizations, each with its hash, and its use;
- **a vocabulary's**: everything but its `description` and `provenance` (a definition is what a model tagger is
  shown, so a changed definition is a change of behaviour);
- **a scorer's**: what computes the number: its slot, the class that runs in the scoring process or the outside
  code a scorer package runs (`package`, `scorer`, `reference`), its settings, its rates and each toolchain it
  requires with that toolchain's hash. How the entry is labelled is no part of it: its `kind`, `equal_to`, `test`,
  `formula` and `differs`, the measure's description and the prose. A score record, an evidence record and a benchmark's hash name each scorer with this
  hash.

`linecaster catalog index` writes every entry's hash to `catalog.index` (committed, never edited by hand);
`linecaster catalog verify` fails when it is stale. So a change of an entry's behaviour is a visible line in a
review's diff, and the release's CHANGELOG names every entry whose hash changed (**Changed outputs**). A run is
reproducible by its release (`linecaster==0.10.0` reruns 0.10.0's entries) and by its run record, which lists every
entry it used with its settings and hash (`catalog`: kind, id, sha256, settings). Model pins (revision and file
hashes) stay as they were: they identify weights, not behaviour of ours.

### A recipe's expanded pipeline

A recipe of a pipeline with slots names a pipeline id, presets and options; what runs is the pipeline its template
builds from them.
`catalog index` builds each recipe's pipeline (its template with `--recipe id` on placeholder folders, one task) and records its `pipeline_sha256`, the hash a run record of that recipe names; `verify` builds
it again, so a component, a parameter or a default that changed in code shows in the index.

Building it needs no engine: the **describe mode** (`linecaster.execution.run.describe`) builds the recipe's pipeline
template (`linecaster.templates`) in the current process, and components and backends import no engine before
`warm_up()`; a preset whose engine is not installed names the engine's class from the repository's engine packages
(`catalog.code`). So `verify` runs in the core environment, and its hash is the one a run of the pipeline
records.

### Conventions (`conventions/<format>/<id>.yaml`)

What one public source's markup or export means (a wiki's templates and classes, a TEI customization, a
repository's PAGE-XML profile), declaratively, in the format `linecaster.conventions` (`linecaster.conventions`). Its
Markdown sidecar is required, with the headings `## Source`, `## How the markup works`, `## Not in the rules` and
`## Open questions`: what the rules cannot say neatly.

| Field | Meaning |
|---|---|
| `id` | |
| `format` | the format whose importer applies it (`html`, `xml`, `json`, `text`, ...); its folder |
| `extends` | the parent entry, by id: the entry starts from the parent's resolved rules |
| `description`, `source` | what it is for and what it was written against (prose, not functional) |
| `rules` | each: `id`; `match` (`kind: tree` with a CSS selector and the conditions `text`, `style`, `inside`, `not_inside`; `kind: json` with a JSONPath, RFC 9535; `kind: text` with a regular expression); `decision` and its `params` (`linecaster.conventions.decisions`: `remove` with a reason, `invisible`, `unwrap`, `text_block` with a role, `cell`, `picture`, `text` (a picture that stands for text: its `alt`), `caption`, `note`, `edit`, `language`, `format`, `break`, `continues`, `runs_on`, `describe`, `page_break` (a page of the print begins here: its label from the text or `attr`, `extract` a regular expression whose group is the label; [comparison](comparison.md#html-editions-with-page-breaks))); `by` (`people`, who marked it in the source, or `rule`); `before`/`after` a rule id; `why`, `decided`, `open` |
| `disable` | a parent's rule id → why this source does not use it |
| `transcription` | the normalizations the source's transcription already embodies (normalization ids: `long-s` when it writes ſ as s); a child's list replaces its parent's. Importers copy it into `Source.normalized`; scoring warns where a lane does not apply one ([evaluation](evaluation.md#conventions)) |

**Layering.** A child's rule with a parent's id replaces it where it stands (or moves it, with `before`/`after`), a
new id is added at the end (or before/after a rule), `disable` removes the parent's; every entry of a chain has the
same format. `Catalog.conventions(ref)` resolves the chain into a `ResolvedConventions`: the rules in order, the
chain (`mediawiki>enwikisource`), the normalizations of its transcription (the nearest entry's) and the hash of what
the rules do (format, matches, decisions, fields, who, the transcription's normalizations; not the documentation). An importer records both in its annotator (`conventions`, `conventions_sha256`): two readings applied
the same rules when the hashes are equal.

**Checks** (`linecaster catalog verify`): resolvable; every decision applied by its format's importer; the
transcription's normalizations known; its prose and headings; across the children of one parent: a rule all of them
repeat belongs in the parent (promotion), an override equal to what it replaces is redundant.

Conventions are the one kind of entry that names a source: they are declarative, opt-in (nothing applies them
unless a run or ground truth names them), say what a source's markup means rather than what one dataset
counts, hold no copied pages (tests use fixtures written for them), and keep the source's name inside the entry.

## Steps, capabilities, labels

Steps (`STEPS`): `layout`, `lines`, `recognition`, `tables`, `formulas`, whose engines run models, and the
rule-based steps (`RULE_STEPS`) `image` (the working image), `hierarchy` (the hierarchy from type sizes),
`paragraphs` (the paragraphs of the rows: structure, no text),
`document` (the document) and `import` (a source document read into a transcription: the importers), and
`tagging` (classifications in property schemes: [taggers](#taggers), rules and a panel of models). Recognition reads a `unit` (`capabilities.unit`): `line` (kraken, PaddleX,
Tesseract), `region` (a VLM per layout region) or `page` (a VLM or a page engine reads the whole page: a **page preset**, which
a page preset); a rule-based engine reads a `page` or an `item` (the pages of one item, in order).
`OCRD_STEPS` maps the steps to OCR-D's functional steps for METS agents where OCR-D has one (`image`:
`preprocessing/optimization`, `hierarchy` and `tagging`: `layout/segmentation/classification`, `document`:
`layout/analysis`); the others are post-processing (`recognition/post-correction`).

What depends on the code belongs to the engine (`capabilities` on the class), e.g. kraken's word boxes with
confidences. What depends on the weights belongs to the model or preset: languages, scripts, output format.

## Engines

An engine is a class registered under its id in the entry-point group `linecaster.engines`
(`"kraken.recognition.v1" = "linecaster_kraken:KrakenRecognitionEngine"`), or one of linecaster's own
(`BUILTIN_ENGINES`): `chat.v1` (VLM presets, served only: `SERVED_ONLY`; the `Chat` backend), the single-region
layout and the rule-based engines. It declares
`engine_id`, `step`, `Options` (a Pydantic model whose fields have descriptions; the docs come from it) and
`capabilities`, and takes the pin as `weights` (and `submodel_weights`), fetched and checked by
`linecaster.catalog.fetch`. Engine packages carry code only; their presets and models are in this catalog.

`chat.v1`'s `Options` (`linecaster.engines.chat.ChatAdapter.Options`) are what a run may set over a chat preset's
settings (`Chat(..., overrides=...)`, `--set recognition.<option>=<value>`): `max_tokens`, `temperature` and
`top_p` over `settings.sampling`, `repair_max_tokens` and `repair_temperature` over `settings.repair` (the
[repair pass](glossary.md); off unless `repair_max_tokens` is above 0, which must then be larger than `max_tokens`;
a list of rising caps is one repair pass each; `lightonocr-3-0.8b` sets `[8192, 12288]`, the other presets leave it
off), and `repetition_detection` over `settings.sampling.repetition_detection` ([repetition detection](glossary.md):
on by default wherever the preset's server is vLLM 0.17.0 or later, `false` off, `true` the defaults,
`repetition_detection.<field>=<value>` for one of `min_pattern_size`, `max_pattern_size`, `min_count`; refused
for another server).

**Engine packages** (`engines/<engine>/`: `linecaster-kraken`, `linecaster-paddlex`, `linecaster-tesseract`,
`linecaster-indra`, `linecaster-indra2`, `linecaster-liteparse`, `linecaster-surya`, `linecaster-glmocr`, `linecaster-services`, `linecaster-falcon`, `linecaster-oxr`) have
versions of their own and a range of linecaster releases they work with (`linecaster>=0.8,<0.10`), and import from
linecaster only the data model (`linecaster.data`) and the engine API (`linecaster.engines.api`): the `Engine`
protocol, `Capabilities`, and the weight helpers `weights_of` (a model pin as `weights`), `hf_file` and
`hf_snapshot` (a Hugging Face pin's files, checked) and `model_entry` (a model's catalog entry);
`tests/test_import_rule.py` reads the packages with `ast` and fails on any other import. They are not on PyPI: a
preset whose engine is not installed is a `CatalogError` that names the package that provides it and the pipeline
scripts whose environments install it (`catalog.code.install_hint`). Each package has its tests in
`engines/<engine>/tests/` (conformance through `linecaster.testing.check_engine`, and its own units), run in an
environment that has it (`uv run tests/test_engines_catalog.py engines/<engine>/tests`; the page engines'
packages: `uv run tests/test_page_engines_catalog.py engines/<engine>/tests`, the environment of
`linecaster transcribe`; `linecaster-falcon`, whose torch is its own:
`uv run tests/test_falcon_engine_catalog.py engines/falcon/tests`; `linecaster-oxr` likewise:
`uv run tests/test_oxr_engine_catalog.py engines/oxr/tests`).

### Page engines and their services

A page engine is an engine of the recognition step whose unit is the page (`capabilities.unit: page`): it gets the
page image and returns the page's transcription, text-only, its raw output verbatim as a raw output (`RawOutput`),
as a chat preset's completion is kept. `PageRecognizer` runs it like any model component (`InProcess`, or `Served` through
`linecaster serve`); `linecaster transcribe` is its pipeline. Where the engine talks to a **service**, its
preset's `serve` block names it and `VendorServer` starts it in the task:

| `serve.server` | The service | Fields |
|---|---|---|
| `vllm` | `vllm serve <the model pin, fetched> --host --port <flags> --served-model-name <the Hugging Face id>`, for an engine package that attaches to vLLM (`surya.recognition.v1`, `paddlex.recognition.paddleocr-vl.v1`, `glmocr.recognition.v1`, `oxr.recognition.v2`) | `version`, `image`, `flags` (`{model}` in one is the fetched pin's folder), `env`, `server_packages` (installed into the server first, which uv then builds in an environment of its own: a model's vLLM plugin) |
| `vendor` | a vendor's page pipeline in its own image (`falcon.recognition.v1`): the image's entrypoint | `image` (by digest), `command` (the entrypoint), `env`, `health` (loopback URLs that must answer 200, in order), `weights_dir` (where the model pin is downloaded first, when the image reads the weights from a folder) |

The engine's `endpoint` option (where its service is) is operational: presets leave it to its default (the service's
loopback port), a task sets it to the free port it reserved for its vLLM, a pipeline sets it for a running service
(`--recognition-endpoint`), and the pipeline's hash leaves it out.

A page engine may also hold its model itself, behind `linecaster serve` like a line recognizer, with no service:
`indra.recognition.v1`, and `falcon-perception.recognition.v1` (package `linecaster-falcon`), which runs Falcon OCR
on the inference engine its makers publish and can batch the pages in flight (`max_in_flight`).

A page engine may run a library's own page pipeline of several models: `paddlex.recognition.paddleocr-vl.v1`
(package `linecaster-paddlex`) runs PaddleX's PaddleOCR-VL pipeline, its layout model a pin of the catalog (the
preset's `submodels`) on ONNX Runtime, its vision-language model the preset's model pin behind the vLLM server
`VendorServer` starts. The preset then names both pins, and the engine reimplements nothing of the pipeline.

A page engine may likewise run a vendor's own page pipeline from the vendor's code: `oxr.recognition.v2` (package
`linecaster-oxr`) calls the pipeline of OXR's makers, installed from their repository at a pinned commit, with their
layout model in the engine's process and the OXR model behind the vLLM server `VendorServer` starts, with the
model's own vLLM plugin installed from the model pin. Nothing of the makers' image, its entrypoint or its ports is
needed. `oxr.recognition.v1` (package `linecaster-services`) is the client of that pipeline's HTTP API in the
makers' image; no preset of the catalog names it.

### The single-region layout

`layout.single-region.v1` (`linecaster.engines:SingleRegionLayoutEngine`, preset `single-region`) is a layout
engine without a model: one region covering the page image (label `text`, classified as a paragraph, id `page`; both
options), alone in a reading order, by an annotator of kind `rule` and step `layout`. It has the model engines' call (`__call__(image, transcription)`), so
`LayoutDetector("single-region")` runs it, and like the rule-based engines it is built in and runs in the
pipeline's process only. `linecaster transcribe ... --layout single-region` reads a page as one region.

### Rule-based engines

The engines of the rule-based steps live in `linecaster.engines`, are pure Python and run in the
pipeline's process only (`IN_PROCESS_ONLY`; `linecaster serve` refuses them): `image.webp-lossless.v1`,
`hierarchy.ratios.v1`, `paragraphs.unicode.v1`, `document.linked.v1` and the by-script engine
`paragraphs.by-script.v1`. None of them changes a text: they add structure (headings, paragraphs, links), and a
strategy writes the text when it is written. Each has no weights; its
`Options` turn the rules' thresholds into options whose defaults are the values the rules have always had, and it
declares `scripts`: the ISO 15924 scripts it covers (`Latn`, `Hebr`, ...), `"*"` for all. The rules themselves stay
in `linecaster.text`, `linecaster.images` and `linecaster.formats`; the engines are thin.

The call per unit (`linecaster.engines.base`): page unit `__call__(t: Transcription, **options) -> Transcription`;
item unit `__call__(pages: list[Transcription], **options) -> list[Transcription]` (an item's pages in order; a page
is an item of one page); the image step takes and returns the image's bytes (`__call__(data, **options) -> (bytes,
info)`). Options given to a call override the engine's for that call. Each call appends an annotator (`Annotator`,
kind `rule`) with its `engine` id, its options as `settings` and its counts as `measurements`; the component that runs
it adds the preset and its hash, `seconds` and `datetime`. Composition is the exception: it renders the set
as a document (`linecaster.document`) and adds no annotator and no annotation. Its item unit is `item_document(pages, name, ...)`:
an item's document is no transcription.

Their components take a preset (`id`) or an engine spec (`InProcess("module:Class", **options)`), with `options`
over either, like model components but without a backend choice: `ImageConverter(output_folder, preset)` (`image`),
`HierarchyDetector(preset)` (`hierarchy`), `ParagraphBuilder(preset,
unit="page"|"item")` (`paragraphs`), `DocumentComposer(preset, unit="page"|"item")` (`document`). The presets of the
rules of the recipe `kraken-ppocrv6-medium-doclayoutv3`: `working-image`, `ratios`,
`unicode-paragraphs`, `linked-document`. Running text or the page as laid out is the presence of a
`ParagraphBuilder`: the `DocumentComposer` composes from paragraphs when there are, else from lines (diplomatic composition).

### Taggers

The engines of the `tagging` step (**taggers**, `linecaster.engines.tagging`) classify zones in property schemes
(`rotated`, `tiny`, `multi_column`, `degraded`, `form`; of a page and its transcription `blank`, `has_table`,
`has_equation`, `extra`, `omission`, `loop`) and other closed schemes, by the schemes'
[vocabularies](#vocabulary-vocabulariesschemeyaml). They are built in and run in the pipeline's process, called as the
model steps' engines are (`engine(image, transcription, page=None)`), and the `Tagger` runs them (by preset, or
by engine spec `InProcess(...)`). A tagger records
a classification only where its evidence decides, on the narrowest target (a line, a region, the page), naming the raw
output that holds the evidence.

- `tagging.geometry.v1` (`GeometryTaggingEngine`, preset `geometry-tags`): rules on geometry, annotator kind
  `rule`. `rotated` on lines (a vertical writing direction recorded, or a baseline, else a clearly elongated polygon,
  tilted by `max_tilt` degrees or more), `tiny` on lines (lower than `tiny` times the median height of the page's
  body text lines), `multi_column` on text regions (another text region beside it; `no` for a region alone that
  spans `full_width` of the page's text width). Its evidence (each line's tilt, height and ratio, the regions beside
  a region) is one raw output of format `json`; with `decide_no: false` it records only `yes`.
- `tagging.chat.v1` (`ChatTaggingEngine`): a panel of vision-language models behind OpenAI-compatible chat servers,
  annotator kind `model`. One question per target and scheme, generated from the vocabulary (the definition, what
  counts and what does not, the answers named after the property, `cannot_tell`, `not_here`; the reason asked for
  first, the answer last, as JSON), with the page and the target enlarged, its box drawn in red (`views`). Two
  members (`panel`, each a chat preset of the catalog or a served model) agree, or a third (`referee`) and the
  scheme's rule (`settle`: `first_with_referee` by default, `majority`, `first`) decide; an item no rule settles is
  recorded nowhere and written for review (`review`, JSON lines `linecaster.tagging-review/1`). Answers are cached
  under the hash of everything a member was shown and the model's revision (`$LINECASTER_CACHE/tagging`, else
  `~/.cache/linecaster/tagging`). Every member's completion is a raw output; the annotator records the members'
  presets, revisions and sampling (never a server's address or key), the rules and each vocabulary's hash. The
  catalog ships no preset of it: which models make a panel, and in which order, is for a review of their answers to
  decide.
- `tagging.decision.v1` (`DecisionTaggingEngine`, presets `ocr-decision-0.8b`, `ocr-decision-0.8b-check` and
  `ocr-decision-0.8b-truth`): a
  decision model behind an OpenAI-compatible chat server, annotator kind `model`. A decision model chooses between
  listed options in one token: each scheme's question (the preset's `questions`, worded as the model's card words
  them) is put to it with the page image, and for a question about a transcription with the page's text, and the
  probability of yes is the softmax over the two answer letters' log-probabilities at the model's calibration
  temperature. It classifies the page: `yes` at `threshold` or above, else `no`, with the probability of the
  recorded value as the classification's `confidence`, and one raw output of format `json` per page that holds
  every scheme's probability of yes, the two log-probabilities and the question. `ocr-decision-0.8b` asks about
  the page before anything reads it (`blank`, `has_table`, `has_equation`), `ocr-decision-0.8b-check` about a
  transcription of it (`extra`, `omission`, `loop`). The engine is the server's client (`endpoint`, operational);
  the run starts the server itself (vLLM serves the model as it is). With `api: systemone` it asks a decision
  server's own route instead (flide's `/v1/systemone`): the questions about the page in one request with the page
  alone, those about the transcription in another with its text (`states: shared`: all in one request, with the
  text), and the probability of yes as the server calibrates it. `ocr-decision-0.8b-truth` asks a ground truth's page both kinds (`blank`, `has_table`,
  `has_equation`, `has_figure`; `extra`, `omission`) for the truth checks.

### Scripts and dispatch

A preset whose engine is a by-script engine names its strategies in `by_script`: an ISO 15924 code per script that
needs its own rules, `"*"` for every other script.

```yaml
id: hebrew-latin-paragraphs
step: paragraphs
engine: paragraphs.by-script.v1
by_script:
  Hebr: hebrew-paragraphs
  "*": unicode-paragraphs
```

`engine_spec` resolves them into the engine's `strategies` (each strategy's engine, options, id and hash).
The engine (`ScriptDispatch`) routes each decision to the strategy of the script around it: for a decision at a row
end (a division mark, the separator between two rows) the script of the last character before the row end that has
one, else of the first after it (characters of the scripts Common and Inherited, such as spaces, hyphens, digits and
combining marks, have none). A script without a strategy of its own goes to `"*"`. Scripts are
Unicode's `Script` property, matched with the `regex` package's `\p{Script=...}`. `verify` checks that every
one is a preset of the same step and covers its script. The option's name `strategies` is the engine's own: its
values are presets of the step, not strategies of the catalog.

## Pipelines and recipes

Every pipeline template declares `PIPELINE`, its id: its name with `.v<n>` (`harvest.v1`, `transcribe.v1`,
`bind.v1`, `convert.v1`, `import_transcriptions.v1`, `score.v1`), and a verb of the command line runs it
(`linecaster transcribe`). A template with slots also declares `SLOTS` (slot → option; the option is the step's
name: `--layout`, `--lines`, `--recognition`, ...; the rule-based steps are slots too: `transcribe.v1` has
`--hierarchy`, `--paragraphs` and `--document`, `bind.v1` `--paragraphs` and `--document`; a slot left empty leaves
its step out, e.g. no paragraphs step: the page stays as laid out). It has no default presets: the user fills every
slot, or names a recipe (`--recipe id`), with single flags on top recorded as overrides in the run record
(`recipe`: the id, the pipeline id, the hash and the overrides). The texts a run writes are no slot:
`--text <strategy>:<format>` names each (a recipe may name them in its `options`).

The recipes of `transcribe.v1` fill it with a layout model, PP-OCRv6 line detection, a line recognizer, tables,
formulas and the rule-based steps, and differ in two of them:

| Recipe | Layout | Recognition |
|---|---|---|
| `kraken-ppocrv6-medium-doclayoutv3` | `pp-doclayoutv3` | `kraken-ppocrv6-medium` |
| `kraken-ppocrv6-medium-doclayoutv4` | `pp-doclayoutv4` | `kraken-ppocrv6-medium` |
| `tesseract-best-eng-doclayoutv4` | `pp-doclayoutv4` | `tesseract-best-eng` (English, on the CPU) |

`score.v1` has no slots of presets: its recipes are the scoring recipes, which name measures
([evaluation](evaluation.md#scoring-recipes)):

| Scoring recipe | Measures |
|---|---|
| `ocrd-pubtabnet-omnidocbench` | `cer: ocrd-cer`, `wer: ocrd-wer`, `bag_of_words: ocrd-bag-of-words`, `teds: pubtabnet-teds`, `teds_s: pubtabnet-teds-structure`, `formula_ned: omnidocbench-edit-formula` |
| `omnidocbench-suite` | `omnidocbench: omnidocbench-suite` |
| `omnidocbench-suite-cdm` | `omnidocbench: omnidocbench-suite`, `omnidocbench_formula: omnidocbench-cdm-suite` |

The item stage (`bind.v1`) has no recipe: its presets are
named (`--paragraphs unicode-paragraphs --document linked-document`, and the texts with `--text`). A recipe needs no
environment of its own: each of its presets runs in its engine package's
([architecture](architecture.md#the-command-line-and-the-environments)), whatever packages a recipe combines.

The pipeline ids of earlier releases stay registered (`linecaster.templates.RETIRED`): a recipe or a run record
that names `transcribe_modular.v1`, `transcribe_vlm.v1` or `transcribe_page.v1` finds `transcribe.v1`.

## Support

`core` (maintained, validated), `experimental` (works, may change), `legacy` (kept resolvable;
`superseded_by:` names the replacement).

## Commands

| Command | Does |
|---|---|
| `linecaster presets [--step STEP]` | lists the presets (and the recipes) |
| `linecaster scorers list` | lists the scorers by slot, and the scoring recipes |
| `linecaster scorers show --scorer ID` | a scorer's entry, with its hash |
| `linecaster catalog pin ID --hf REPO [--revision REV]` | pins a Hugging Face model: model entry, card, file hashes |
| `linecaster catalog pin ID --github OWNER/NAME --revision COMMIT --file F [--tag T]` | pins files of a GitHub repository |
| `linecaster catalog index` | writes `catalog.index`: every entry's hash, and each recipe's pipeline hash |
| `linecaster catalog verify` | checks the files (schema lines, prose next to its YAML file), the JSON Schemas against the models, cards, pins, the index (stale: a failure), conventions, recipes and their expanded pipelines |
| `linecaster catalog show REF` | the resolved functional content of a preset or recipe, with its hash |
| `linecaster catalog schemas [--out DIR]` | regenerates the JSON Schemas (default `src/linecaster/catalog/schemas/`) |
| `linecaster docs [--out docs] [--readme README.md]` | writes the generated docs (the catalog's pages among them; not in git, written before the site is built) |

The catalog's generated pages are grouped by kind: `docs/catalog/{engines, models, presets/<step>, pipelines,
recipes, policies, conventions, normalizations, strategies, vocabularies, scorers}/` and an index. Engine and pipeline pages are read from the source (`linecaster.catalog.code`, with
`ast`), so the engines need not be installed. The pages quote no measurements.
