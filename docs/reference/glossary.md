# Glossary

The words linecaster uses. Each word has one meaning. A word that needs a second meaning gets a qualifier
("content role", "datatrove `Document`") and is never used bare for it. Code, docs and commit messages use
these terms; a new term is added here before it is used.

The first four sections are the core: what you need to read any other page. The sections after them belong to
one subject each and link to the page that explains it.

## Pipelines

| Term | Meaning |
|---|---|
| **component** | One processing unit of a pipeline. Technically a datatrove `PipelineStep` with a contract. Components are named after what they do: `LineRecognizer`, `ParagraphBuilder`, `PageJsonlWriter`. |
| **step** | One kind of work in a pipeline: `layout`, `lines`, `recognition`, `tables`, `formulas`, `image`, `hierarchy`, `paragraphs`, `document`, `import`, `tagging`. An engine does the work of one step and a preset belongs to one step, so the presets of a step are interchangeable. datatrove's class is always written `PipelineStep`. |
| **contract** | What a component reads, adds, replaces and removes in the page record, with its unit and its kind (reader, writer, model, transform, server). Contracts are checked before a run starts. |
| **part** | One named piece of a page record that a contract refers to: `image`, `lines`, `text`, `paragraphs`. The [parts](#parts) table lists them. |
| **unit** | What one call of a component or an engine processes: a `line`, a `region`, a `page` or an `item`. |
| **condition** | A test on the page record. A component with a condition (`when=`) processes only the pages that pass; the others go through unchanged. |
| **composite** | A named group of components that is used like one component, with one contract (`ModularTranscriber`). |
| **pipeline** | An ordered list of components that a stream of pages passes through. A datatrove executor runs it. |
| **pipeline template** | The code that builds one kind of pipeline from options (`linecaster.templates.transcribe`), with an id (`transcribe.v1`). |
| **slot** | A place in a pipeline template that a preset fills. It is named after its step, and so is its flag (`--layout`, `--recognition`). No slot has a default preset. |
| **environment** | The packages a pipeline or an engine package runs with, at pinned versions: a uv script with its lock in `environments/`. Pipelines run in one; each engine package has its own, behind a server a task starts. |
| **recipe** | A tested way to fill a pipeline template, as a catalog entry: a preset for each slot and the options. |
| **stage** | One datatrove pipeline run as part of a longer computation. Stages run one after another and hand over through files. A pipeline is cut into stages where the unit changes from page to item. |
| **executor**, **job**, **task**, **worker**, **shard** | datatrove's terms. The executor runs a pipeline as tasks. A job is one launch (one HF Job, one SkyPilot managed job, one Slurm job). A task is one unit of work. Workers are tasks running at the same time. A shard is the part of the input one task reads. |
| **backend** | Where a component's engine runs: in the pipeline's process (`InProcess`), behind `linecaster serve` (`Served`), or behind an OpenAI-compatible server (`Chat`). |
| **server** | A process that hosts models: `linecaster serve`, vLLM, or a vendor's own image. The server components `EngineServer`, `VLMServer` and `VendorServer` start one inside a task; they go last in a pipeline. |
| **run** | One execution of a pipeline over one input, into one run folder. |
| **task range** | Tasks `K` to `K + M - 1` of a run that one launch runs (`--local-tasks M --local-rank-offset K`, datatrove's `local_tasks` and `local_rank_offset`), or that one job runs (`--tasks-per-job`). Several machines then share one run folder. |
| **ledger** | `logs/sky-ledger.jsonl` of a run on SkyPilot: one line per job that ended, with its times and the bound of its cost, against which the run's cap (`--max-dollars`) is held. |
| **run folder** | The output folder of a run: `pages/` (the page records), `rejects/`, `logs/`, `traces/` and `run.yaml`. |
| **run record** | `run.yaml` in the run folder: the pipeline as it ran, with every component's parameters, the recipe, the command line and the software versions. |
| **sample** | The pages a run reads when it is given a sample rule (`--sample N`). The same input and rule always give the same pages. |
| **reject** | A page that failed a check or a component. It is written to `rejects/` with the reason and stays in the page records with its errors. |
| **error budget** | The share of a task's pages that may fail in a component before the task fails. |
| **warm-up** | What a component loads before its first unit: an engine, a client. |
| **functional parameter**, **operational parameter** | A functional parameter can change what a run writes. An operational parameter only says where things are or how the work runs (folders, ports, worker counts). The run record's hash covers the functional ones. |
| **downstream project** | A project built on linecaster, with its own pipelines, components or engines. Project-specific code lives there, never in linecaster. |

### Parts

| Part | Meaning |
|---|---|
| `image` | The page image's bytes, as the reader brought them. |
| `metadata` | The page record's own fields: ids, sequence, the image's record, the metadata. |
| `transcription_file` | A transcription delivered with the page as a file (ALTO, PAGE-XML, hOCR or text). The `TranscriptionConverter` reads it into a transcription. |
| `regions`, `reading_order`, `lines`, `baselines`, `text`, `words`, ... | What presets produce (`PRODUCES` in the catalog's schema). |
| `line_regions` | Lines assigned to the layout regions and ordered within them (`LineAssigner`). |
| `hierarchy` | Heading levels, headline splits and drop capitals (`HierarchyDetector`). |
| `paragraphs` | The paragraphs of the rows, with the decisions that made them (`ParagraphBuilder`). Structure only, no text. |
| `tags` | Tags with their basis (`Tagger`). |
| `document` | The document of a page or an item (`DocumentBuilder`). It travels with the page through the pipeline and is not stored in the page record. |

## Models and the catalog

| Term | Meaning |
|---|---|
| **model** | Weights from upstream (or learned data such as hyphenation patterns), pinned to a revision. |
| **engine** | Code that does the work of one step: it loads a model and processes one unit per call. Engines have a versioned id (`kraken.recognition.v1`). Rule-based engines need no model. Built-in engines are in the core; engine packages (`linecaster-kraken`, ...) add more. |
| **preset** | A named configuration of one engine: its options and the model it loads. A preset is what you pick for a step (`--recognition kraken-ppocrv6-medium`). |
| **catalog** | linecaster's register of models, presets, recipes, normalizations, strategies, rendering policies, conventions and vocabularies. It holds no measurements. |
| **catalog entry** | One thing in the catalog: a YAML file, with an optional Markdown file for prose. |
| **revision** | The exact upstream commit a model is pinned to. |
| **code id** | The versioned id of an engine or a pipeline template: `<name>.v<n>`. |
| **index** | `catalog.index`: the hash of every catalog entry. A change in it is a change of behavior. |

## Pages, items and text

| Term | Meaning |
|---|---|
| **item** | A named, ordered container of pages: a book, an issue, a PDF, a folder of images. linecaster assumes nothing more about it. |
| **page** | One page of an item, with its image and its annotation sets. |
| **page record** | A page as stored and as passed through a pipeline (`Page`): the image reference, the annotation sets and the metadata. Components read it and add to it. |
| **item record** | An item with its pages in order, as the `ItemAssembler` passes it on. |
| **page image** | The image a page's coordinates refer to (`PageImage`). |
| **annotation** | One thing an annotator said about a page: a zone, a reading, a table, a formula, a classification, an edit, a link, a reading order. Never changed after it is added. |
| **annotation set** | Everything one source said about one page (`AnnotationSet`). |
| **transcription** | An annotation set that also holds text (`Transcription`). A page has named transcriptions: `ocr_new` (linecaster's), `ocr_original` (delivered with the page), `ground_truth`. |
| **annotator** | Who or what added annotations (`Annotator`): a model, a rule-based engine, a delivered file, or people. It records the engine, the preset, the recipe and the linecaster version. |
| **raw output** | What one request returned, verbatim (`RawOutput`): a model's completion or an engine's native result. |
| **zone** | A place on the page image (`Zone`): a region or a line, with a box and a polygon. |
| **region** | A zone found by layout analysis. |
| **line** | One printed or written line (`Line`): a zone and, once recognized, its reading. |
| **reading** | The text a recognizer read on one line (`Reading`), with its words and alternatives. Stored exactly as given. |
| **reading order** | The order in which a page's regions and lines are read. |
| **row** | The lines of one region that sit side by side at the same height. Detection often splits one printed line into several lines of one row. |
| **classification** | A value of one scheme given to a target (`Classification`): content role, production, heading level, language, script. |
| **content role** | What a region or line is: paragraph, heading, marginalia, footnote, header, page number. Always written with "content". |
| **region label** | The coarser word layout models use for a region (`text`, `title`, `table`, `picture`). Each content role maps to one. |
| **edit** | Another form of a target's text that the source itself states (`Edit`): corrected, expanded, regularized, or the whole of a divided word. The original text stays. |
| **paragraph** | Running text built from the rows of lines (`Paragraph`), with the decisions that made it. |
| **document** | The reader-facing result for a page or an item (`linecaster.document.Document`): titles, headings, paragraphs, tables and notes in order. Built from transcriptions, written as HTML, Markdown, text or JSON. datatrove's class of the same name is always written "datatrove `Document`". |
| **block** | One unit of a document (`Block`): a heading, a paragraph, a list item, a caption, a table, a picture. |
| **rendering** | Anything written from an annotation set: a document, ALTO, PAGE-XML, hOCR, a IIIF annotation page, a text. Renderings are written out and never stored in the page record. |
| **rendering policy** | A catalog entry that decides which annotations go into which layer of a rendering. It changes no text. |
| **layer** | Where a rendering puts content: `body`, `furniture` (running heads, page numbers), `notes`, `background`, `invisible`, `metadata` or `none`. |
| **normalization** | One named change of a text, as a catalog entry: `nfc`, `long-s`, `flow`. Nothing is normalized unless a strategy says so. |
| **strategy** | A named, ordered list of normalizations, as a catalog entry (`latin-historic`). It is applied when a text is written (`--text latin-historic:md`), never to what is stored. Several joined by `+` make an unnamed one (`nfc+long-s+flow`). |
| **per-script engine** | The engine that a by-script engine sends a script's decisions to: a preset of the same step (`by_script`). Its option is named `strategies`; a bare "strategy" is the catalog's. |
| **literal** | The strategy that changes nothing: the readings exactly as given. |
| **text** | A written text of a page or an item: a strategy and a format (`literal:txt`). |
| **flow** | The normalization that joins the rows of a block into running text. A division mark that nothing resolved is kept. |
| **division mark** | A hyphen the typesetter added where a word was divided at a line end. |
| **script** | A writing system, by its ISO 15924 code (`Latn`, `Hebr`). A uv script is always an "environment's script" or a "downstream project's script". |

## Evaluation

| Term | Meaning |
|---|---|
| **ground truth** | A transcription made or checked by people, which runs are scored against. |
| **benchmark** | A definition of how runs are scored against one ground truth: the dataset, the pages, the rendering policy, the scored texts, the lanes, the measures with their pooling (or a scoring recipe that names them), the matching of elements and the bootstrap's unit. |
| **evaluation** | Runs scored under a benchmark, with their score records and evidence records. An evaluation lives in its own repository. |
| **scorer** | A catalog entry that turns one comparison of ground truth and output into values under a published definition: the definition with its source, an implementation at a version, its settings. A different setting is a different scorer. |
| **exact scorer id** | A scorer's id, which names who defines the measure first and, for outside code, the code that computes it: `ocrd-cer` (OCR-D's specification), `ocrd-cer-dinglehopper` (the same measure by dinglehopper), `pubtabnet-teds`. No scorer is called by a bare measure's name. |
| **measure** | A name a benchmark or a scoring recipe binds to one exact scorer id and a pooling (`measures: {cer: {scorer: ocrd-cer, pooling: micro}}`). Its rates' columns are named after it, and every score record names it beside the scorer and the scorer's hash. |
| **pooling** | How a measure's rate is made of its rows over many pages: `micro` (the values summed, then divided once) or `macro` (the mean of the pages' rates, each page with a nonzero denominator once). Every measure names one. |
| **main rate** | The rate of a scorer with several that takes the measure's name alone (`cer` of `ocrd-cer`); every other rate is named `<measure>_<rate>` (`cer_normalized`). A scorer with one rate has it as its main rate. |
| **linecaster's own rule** | A decision of comparing or combining that no outside source defines (a normalization, a strategy, a rendering policy, the U+FFFD rule): an entry without `sources` says so, and no citation is invented for it. |
| **slot** (of a scorer) | What a scorer compares, which is what linecaster prepares for it: `text`, `element`, `table`, `formula`, `order` or `page`. A pipeline's slots are filled by presets, a scoring's by scorers. |
| **scoring recipe** | A recipe of the pipeline `score.v1`: the measures, texts, lanes, pooling and matching of a scoring, named after its components like every recipe (`ocrd-pubtabnet-omnidocbench`, the standard one, which a benchmark still has to name). |
| **kind of implementation** | Where a scorer's number comes from, in the order of preference: `reference` (the outside code run as it is, in its own environment), `library` (the part of the outside code that computes the measure, imported), `optimization` (linecaster's own faster version of one of those, with a test that shows it equal and every difference stated) or `definition` (a paper's or specification's formula implemented where no code exists). |
| **recall**, **over-extraction** | Two word scores a public OCR leaderboard reports, computed by its own code (the scorers `bhl-ocr-eval-recall` and `bhl-ocr-eval-over-extraction`): the share of the ground truth's body words found in the output, and the share of the output's words that are not in the ground truth's full text. |
| **rate** | A number of a scoring over many pages or elements: a scorer's values summed and divided as its entry says. A rate's name is its entry's own (`cer`, `normalized`); its column is named by the measure (`cer`, `cer_normalized`), and a rate of a text, an element or a table also names the text and the lane (`cer_full_diplomatic`). |
| **value** (of a score record) | One number a scorer gives for one comparison (substitutions, a table's TEDS, the words found). Rates are computed from values and never stored. |
| **summary** (of a page) | What a scoring keeps of a page besides its score records: whether the run lacks it or failed on it, its slices and profile, and, where a benchmark asks, the words per content role (`role_words`) and the role confusion of regions (`confusion`). |
| **toolchain** | Programs or shared libraries linecaster does not hold and a machine may lack (a TeX installation, ImageMagick, CUDA's compatibility libraries), pinned file by file in a catalog entry and installed into linecaster's cache by `linecaster toolchains install`. A scorer or preset that needs one requires it (`requires`), and its hash covers the toolchain's. |
| **scorer package** | A package that hosts reference scorers (`linecaster-dinglehopper`), with an environment of its own, as an engine package hosts engines. |
| **score record** | One measure's values for one comparison: a page's text in one lane, an element, a table, a formula, a page's reading order. It names its measure and its scorer with the hash, and every rate is derived from the values. |
| **evidence record** | A measurement of a preset or recipe with its source: the run, the benchmark and the scoring it was measured with. Kept by an evaluation, never in the catalog. |
| **element** | A part of a page that is scored on its own: a region's text, a table or a formula. |
| **match group** | Elements of the ground truth and of the output that were matched to each other and are compared as wholes. |
| **lane** | A strategy both sides of a comparison go through before they are counted (`diplomatic`, `reading`, `alnum`). |
| **scored text** | What of a page a scoring compares, as a catalog entry: the layers of the ground truth and of the output rendered, and, where a lane's two strings are more than both renderings, the code that makes them (`full`, `body`, `furniture-neutral`). A rate of a text names it (`cer_full_diplomatic`). |
| **matching** (of elements) | How a page's ground-truth elements are matched to the output's into match groups before they are compared, as a catalog entry (`ngram-containment`); the numbers it uses are the benchmark's `elements`. |
| **stratum** | The pages or elements that share one value of a dimension (content role, language, script, a tag, a dimension of the page profile), or the pages that meet one strata rule of a sample or a sampling design. Rates are reported per stratum. |
| **page profile** | The values computed from one page's ground truth, by dimension: whether it is blank or holds only a picture, its data tables, formulas and footnotes, its share of digits, its letters in scripts other than its language's and its long-tail characters. Computed when asked, never stored in a page record. |
| **long-tail character** | A letter of a language's own script that is not among the language's exemplar characters in Unicode's CLDR (a historic letterform, a rare ideograph). |
| **slice** | The pages of a benchmark whose ground truth has tables, formulas, or neither, with rates of their own. |
| **split** | A named share of a ground truth's items (`test`, `train`). Every page of an item is in the same split. |
| **comparison of transcriptions** | Two transcriptions of one edition aligned word by word, tested for being the same edition, and their differences listed by page (`linecaster transcriptions compare`, [comparison](comparison.md)). |
| **comparison policy** | A catalog entry that says how two transcriptions are compared: the rendering policy and layers, the comparison strategy, the alignment anchors' length, the size of a small difference, the edition test. |
| **alignment anchor** | An n-gram of words that occurs once in each of two transcriptions; the longest chain of them increasing on both sides anchors their alignment. Not a zone's anchor. |
| **edition test** | Whether two transcriptions are of the same edition: enough of the first's words aligned, and enough of the second's page breaks landing on the first's page starts. |
| **small difference** | Where two aligned transcriptions differ by at most a few words a side (the policy's `small`), classified (`word_substitution`, `page_divided`, ...). |
| **large difference** | Where two aligned transcriptions differ by more words than a small difference has: skipped or repeated lines, a moved caption, a page one side lacks. |
| **substantive** (difference) | A small difference that changes what the text says: a word substituted, missing or extra. |
| **export** | A ground truth and a run written as another project's benchmark files (`linecaster ground-truth export omnidocbench`). |
| **truth check** | One declared test of a ground-truth page for a defect of the ground truth: a transcription of another page, one that covers only part of the page, one whose structure differs from the page's, markup left in the text. Its bounds on the page's signals, its action and its reason are data in a check set. A truth check only finds pages: whether a found page's ground truth is defective is a verdict, of a person or a judge, in the judgment task `ground-truth-check` (scheme `truth_check`). |
| **check set** | A catalog entry, or a downstream project's file of the same format, that declares truth checks (`checks/<id>.yaml`). It is recorded by its hash with every finding. |
| **signal** | One number about a ground-truth page that a truth check reads: a decision tagger's probability of yes, a count of what the ground truth records, a comparison with a reference transcription, a pattern's matches, the page's place in its item. |
| **reference transcription** | Another transcription of the same page that a truth check compares the ground truth with, such as the OCR delivered with the page (`ocr_original`). |
| **finding** | A page a truth check found: the check, the kind of defect, the action (`review` or `exclude`), the reason, the score and the check's hash. A finding changes nothing in the ground truth. |

## Running at scale

Explained in [pipelines](pipelines.md).

| Term | Meaning |
|---|---|
| **item shard** | A folder of page records that holds every page of a set of items, so that a later stage reads whole items. |
| **observer** | A callback before and after each unit of a component: progress, taps, tracing. |
| **tap** | An observer that writes the page records as they leave a given component (`--tap-after`). |
| **partial run** | A run of part of a pipeline: up to a component (`--until`) or from the page records after one (`--after`). |
| **item rank**, **page rank** | An item's place in the sample order, and a page's place within its item. Both come from a hash of the seed and the ids. |
| **stratified sample** | A sample whose pages are chosen separately for each stratum. |
| **strata rule** | One entry of a sample rule's ordered `strata`: a name, conditions on the page profile and how many pages to take. The first rule a page meets is its stratum. |
| **secret reference** | `EnvVar("NAME")`: a credential named by its environment variable. It is read in the task and never stored. |
| **image warning** | A fault in an image file that is read around and recorded, without failing the page: for example an optional PNG chunk with a wrong checksum, or EXIF that cannot be read. |
| **working image** | The image preset `working-image`: lossless WebP at full resolution, 8-bit sRGB. |
| **manifest** | An item's list of its pages and their files: a IIIF Presentation manifest or a METS document. |
| **resource** | A remote file of an item or a page (a catalogue record, a manifest, OCR, an image), fetched and kept as a raw copy with a fetch record. |

## Sampling designs

Explained in [sampling designs](sampling.md).

| Term | Meaning |
|---|---|
| **sampling design** | A YAML file (`linecaster.sampling-design/1`) that declares every decision of a sample drawn from a large collection, each with its `why`: the population, the order, the strata, the sample sets and their sizes, cluster limits, what a short set does, an earlier draw to contain. |
| **draw** | One application of a sampling design to a population table, for one total. The same design and table always give the same draw. |
| **draw record** | What a draw writes: `draw.parquet` (a row per page with its set, stratum, weighting cell and design weight), `draw.yaml` (the manifest, `linecaster.draw/1`) and the design as it was read. |
| **sample set** | One part of a draw, taken from its frame in the design's order: a core set that pictures the collection, a targeted set of one stratum. A page is in one sample set at most. |
| **frame** | The pages a sample set is drawn from: the population's pages of its strata that no earlier sample set took. |
| **cluster** | The pages that share one value of the design's cluster column (a title). Cluster limits and the bootstrap of estimates go by cluster. |
| **cluster limit** | The most pages of one cluster a sample set takes (`per_cluster`). |
| **weighting cell** | Within a sample set, a cluster that reached the cluster limit, or the set's other pages (`rest`), or the whole set (`all`). |
| **design weight** | A page's weighting cell's pages in the frame over its pages in the sample set: how many pages of the frame it stands for. Its inverse is the page's inclusion probability. |
| **carried page** | A page of an earlier draw that a nested draw takes first into the same sample set. |
| **target** (of an estimate) | The pages an estimate speaks for: the population, the population's pages of one stratum, or one sample set's frame. |
| **page measures** | A table of a run's measures per page: for each system and page, every measure's numerator and denominator (`linecaster.page-measures/3`). |
| **furniture-neutral** (scored text) | The ground truth's body text against the output with the page's furniture lines set aside at its ends: running heads, page numbers and the like neither cost nor count. |
| **weighting** (of a report) | How a report weighs the pages of a rate: not at all (as drawn), by the record's design weights, or by another draw's weighting cells (post-stratification). |
| **post-stratification** | Weighting a draw's pages by the weighting cells of another draw of the same population, so that both speak for the same pages. |
| **variant** (of a report) | A domain: the pages where the variant's conditions hold. A page outside it adds nothing to a rate but keeps its place in its weighting cell. |
| **paired difference** | Two systems' rates on the same pages, subtracted in each of the same resamples: a sharper test than two separate intervals. |
| **too few** | A rate without a value, because fewer pages or clusters than the report's minimum were measured. |
| **group** (of a report) | A largest set of systems no pair of which a paired difference separates after Holm's adjustment. |
| **title-balanced rate** | The mean over clusters of each cluster's rate, every cluster counting once (weighting `clusters`). |
| **page-mean rate** | The mean of the pages' rates, each page counting once (`<measure>@page`), where a rate otherwise pools. |

## Judgments

Explained in [judgments](judgments.md).

| Term | Meaning |
|---|---|
| **judgment task** | A catalog entry (`judgments/<id>.yaml`, `linecaster.judgment`) that asks one question about many items: its target, its scheme, the views shown, a rubric and, for two sides, the order. |
| **item** (of a judgment task) | One thing a judgment task asks about (`linecaster.judgment-item/1`): its images, texts, context and cluster. Not an item of a collection (a book): always "judgment item" where both could be meant. |
| **verdict** | One annotator's answer about one judgment item (`linecaster.verdict/1`): a value of the task's scheme or `cannot_tell`, by a model, a rule or a person, with what the annotator saw. |
| **judge** | A model that answers a judgment task, as a preset of `tagging.judge.v1`. |
| **sides** | The two texts of a `pair` or `difference` target, A and B, shown in an order per item. |
| **mirror** | A scheme's map from each value to the value it becomes when A and B change places. |
| **review sample** | The judgment items people review, drawn by a sampling design generated from the judge's verdicts, each with its inclusion probability. |
| **blind mode**, **check mode** | How the review tool shows an item: without any other verdict (blind, for estimates), or with every verdict (check, for triage). |
| **review folder** | What `linecaster judgments export` writes: the review tool (`index.html`, no server), its data and images, and the standard exports. |
| **agreement** | How often annotators give the same verdict, as raw agreement, Cohen's kappa, Gwet's AC1, Krippendorff's alpha and Fleiss' kappa. |
| **corrected rate** | A verdict's rate over all judgment items from the judge's verdicts corrected by people's on the review sample (prediction-powered inference, PPI++ per stratum). |

## Vision-language models

Explained in the [catalog](catalog.md#engines).

| Term | Meaning |
|---|---|
| **pass** | One request for a page. A page has more than one pass only when it is repaired. |
| **repair pass** | A further request for a page whose completion stopped at its token limit, with a higher limit. The page keeps the first completion that finished. |
| **repetition detection** | vLLM's guard against a completion that loops: the server ends it early. Such a page is not repaired. |
| **grounding** | A model's mode that labels and locates every text block of the page while it transcribes it. linecaster makes one region per block. |
| **adapter** | The code that talks to one VLM family over the OpenAI-compatible API: its request and its parsing (`linecaster.engines.chat`). |
| **page engine** | An engine whose unit is the page: it reads the whole page and returns its transcription (`PageRecognizer` runs it). |
| **service** | The server a page engine talks to that is neither `linecaster serve` nor a chat server: a vendor's own image. `VendorServer` starts it. |

## Ground-truth sources

Explained in the [catalog](catalog.md) and in [evaluation](evaluation.md).

| Term | Meaning |
|---|---|
| **importer** | An engine of the `import` step: it reads a source file into a transcription. |
| **source file** | The file, record or wiki page an importer reads (`SourceFile`). |
| **conventions** | A catalog entry that says what one public source's markup means, as rules an importer applies. |
| **match** | Where a conventions rule points: a CSS selector, a JSONPath or a regular expression. |
| **decision** | What a conventions rule says the matched thing is: `remove`, `text_block`, `note`, `edit`, `cell`, `page_break`. Also: one choice the `ParagraphBuilder` made at a row end, always written "paragraph decision". |
| **coverage** | What an importer's conventions handled on a page: the matches per rule and what no rule matched. |
| **anchor** | Where a zone's text comes from in the source text: a character range. |
| **HTML edition** | A book's text as one HTML file, made from a printed book, that keeps where each printed page began; read into one page record per printed page (`linecaster.formats.edition`). |
| **page break** | Where a printed page begins in a text that runs on: an element of an HTML edition that a conventions rule decides is one (`page_break`), with the page's label. |
| **line image** | An image of one line with its text, as line-level ground-truth datasets give them. |
| **tokenizer** | How a text is cut into words for a scorer of words or a page's role words (`uax29`, `whitespace`, `characters`, `ocrd`). A model's tokenizer is always written "the model's tokenizer". |

## Classification schemes

Explained in the [data model](data-model.md).

| Term | Meaning |
|---|---|
| **vocabulary** | A catalog entry that defines the values of one classification scheme. |
| **property scheme** | A classification scheme whose values are `yes` and `no`: `degraded`, `tiny`, `rotated`, `multi_column`, `form`. |
| **tag** | A classification in a property scheme, with its basis. No tag does not mean `no`. |
| **tagger** | An engine of the `tagging` step: rules on geometry, a panel of models, or a decision model. |
| **production** | How content was made: printed, typewritten, handwritten, stamped, born digital. |
| **writing direction** | The direction a page or block is written in: `horizontal-lr`, `horizontal-rl`, `vertical-rl`, `vertical-lr`. |
| **motivation** | Why an annotation was made (`segmenting`, `transcribing`, `classifying`, ...). The W3C Web Annotation term. |
| **shape** | Geometry without an annotator of its own (`Shape`): a word, a glyph, a cell. |
| **word**, **glyph** | A word of a reading, and one character of a word, each with its box and confidence. |
| **link** | A cross-reference between two annotations (`Link`): caption of, note of, continues. |
| **range** | A logical unit of content across pages (`Range`): a chapter, a section, an article. |
| **reference** | A string naming an annotation in the same set (`Ref`). |
| **measurements** | Numbers an annotator records for a page: seconds, tokens, device. |
| **XY-cut**, **XY-Cut++** | The two ways linecaster computes a reading order when the layout model gives none. |
| **cross-layout region** | A text region that spans several columns: longer than 1.3 times the median region and overlapping two or more others horizontally. XY-Cut++ sets it aside before cutting. |

## Fetching

Explained in [HTTP](http.md) and [broker](broker.md).

| Term | Meaning |
|---|---|
| **HTTP policy** | How a run's requests go out, from one YAML file (`--http-policy`): rate limits, retries, the User-Agent, the proxies, and a host entry for each host that differs. |
| **host entry** | The settings of one host in an HTTP policy. They replace the general ones. |
| **HTTP block** | A host turning a request away because of where it comes from: a 429 by default (`block_on`). The proxy is left out for that host, or the worker's requests to it pause. An HTTP block does not count as a failed attempt. Always written with "HTTP" or of a proxy or host; a bare "block" is a document's. |
| **unexpected HTML** | A successful response with an HTML page where an image, XML or JSON was expected. A failed attempt by default. |
| **pause** | A time in which a worker sends no request to a host and its requests wait. |
| **breaker** | A guard against an outage: when most recent attempts got a server error, requests pause until the host answers again. |
| **broken proxy** | A proxy that failed several attempts in a row itself. It is left out for every host for a while. |
| **proxies per worker** | How many proxies of a list one worker holds at a time. |
| **broker** | A shared folder through which workers on any machine agree on who uses which shared thing, such as a proxy. It has no server. |
| **lease** | A worker's claim on one thing in the broker. It expires unless renewed. |
| **mark** | A note in the broker that something is unavailable until a time. |
| **worker identity** | Who holds leases in the broker: a numbered place on a machine, which outlives the processes that fill it. |

## Tracing

Explained in [tracing](tracing.md).

| Term | Meaning |
|---|---|
| **trace**, **span** | OpenTelemetry's terms. A trace is one page's or one task's path through a run, made of spans. |
| **traced pages** | The pages that get a trace: a fixed share chosen by page id (`--trace-share`), plus every page that failed. |
| **trace context** | A page's `traceparent`, given by the reader. The page's spans are its children. |
| **task span** | A span of the task's own work: a warm-up, a server start, a writer's flush. |
| **gap** | The time a component had no page in it between its first page and its last. |

## Contributing

Explained in [conventions](conventions.md) and [compatibility](compatibility.md).

| Term | Meaning |
|---|---|
| **engine API** | What an engine package may import from linecaster besides the data model: `linecaster.engines.api`. |
| **fake engine** | A deterministic CPU engine for tests, one per step (`linecaster.testing`). |
| **conformance check** | `check_engine` and `check_component`: the tests every engine and every component must pass. |
| **generated docs** | The pages `linecaster docs` writes from code, docstrings and the catalog. Never edited by hand and not in git. |
| **breaking change** | A change after which code, a command line, a stored file or a catalog reference stops working or means something else. |
| **upgrade note** | The CHANGELOG entry for a breaking change: what changed, who is affected, what to do. |

## The name

A linecaster is a hot-metal typesetting machine that casts whole lines of type. linecaster makes a new, digital
edition of a printed item, line by line.
