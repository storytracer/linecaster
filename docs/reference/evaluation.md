# Evaluation

linecaster scores transcriptions against ground truths and writes the result as evidence. It ships scorers (catalog
entries, each a published measure with an implementation), the scored texts, the lanes (comparison strategies of the
catalog) and the matchings of elements, the score pipeline and the formats (`linecaster.benchmark/5`,
`linecaster.score/3`, `linecaster.evidence/5`). It ships no
benchmark and no evidence: those live with the evaluation that made them
([catalog](catalog.md#measurements-live-elsewhere)).

linecaster prescribes no metric. A benchmark names its measures or a scoring recipe, and no measure is a default.
Scoring is outsourced: every number is tied to an outside reference as closely as it can be
([kinds of implementation](#kinds-of-implementation)). linecaster decides what is compared (the rendering policy,
the output strategy, the scored texts, the lanes, the matching of elements) and how results are combined (each
measure's pooling, the bootstrap's unit, strata), and a benchmark names each of these choices; a scorer decides the
number. Any two evidence records with the same benchmark, policy, output strategy, scored texts, lanes, matching and
scorers (each by hash), poolings, bootstrap and word rules are comparable, whatever model, pipeline or machine
produced the runs they measure.

```text
ground truth ──import──► transcription (source.kind ground_truth) ─┐
                                                                   ├─ render (one policy, one output strategy) ─ elements ─ lanes ─ scorers ─► score records ─ aggregate ─► evidence
run's page records ─────► transcription (ocr_new) ─────────────────┘
                                                                   └─ export ─► an external benchmark's files ─► its own evaluation
```

## Ground truth, benchmarks and evaluations

| What | Is | Where it lives |
|---|---|---|
| a source | transcriptions made or checked by people, in their own format (PAGE-XML, TEI, wikitext, a benchmark's JSON) | the source |
| conventions | what a public source's markup means, declaratively (`linecaster.conventions`) | linecaster's catalog |
| page records | the neutral exchange format: a ground truth imported into linecaster's data model, or a run's output | the dataset (`linecaster ground-truth publish`), the run |
| rendering policy, output strategy, scored texts, lanes, matchings | how both sides are rendered, written, compared and matched | linecaster's catalog |
| scorers | published measures, each with its definition, an implementation and settings ([scorers](#scorers)) | linecaster's catalog; the adapters of reference scorers in scorer packages |
| scoring | what is compared, the score records, strata, aggregation | linecaster (`linecaster.evaluation`) |
| a benchmark | a definition: a ground truth, its page set, the policy, texts, lanes, measures, matching, bootstrap (`linecaster.benchmark/5`; `linecaster benchmark init`) | the evaluation |
| an evaluation | the runs scored under a benchmark, their score records and evidence | the evaluation's own repository |
| an external benchmark | another project's ground-truth format, evaluation code and dataset (OmniDocBench) | that project; linecaster imports its ground truth and exports to it |

linecaster holds the tools and the formats; ground truths, benchmarks and evidence are data and live elsewhere. An
external benchmark's code is never copied into linecaster and never runs in the scoring process. Its ground truth is
read by an importer, so linecaster's scorers can score models on its pages. A ground truth and a run are written as
its files by an exporter, so its own evaluation scores them unchanged: run by hand, or as a reference scorer in an
environment of its own ([export](#export-to-omnidocbench-linecaster-ground-truth-export-omnidocbench)).

Scoring is `linecaster.evaluation` (import-light, like `linecaster.data`); its alignment needs the extra
`linecaster[rapidfuzz]`.

## Ground truth

A ground truth is a transcription like any other, stored in the page record under its name (`ground_truth`, or
the dataset's), with `source.kind = "ground_truth"`, `source.dataset` (`repo@revision`), `source.record` (the row
or file it came from) and `source.sha256`. Its annotator is of kind `human` (people transcribed or checked it; their
review in `settings.review`: `transcribed`, `proofread`, `validated`, or the source's own word) or `file` (a
delivered file whose making is unknown). It holds what its source has and no more: roles, boxes, reading order,
notes, continuations, corrections, illegible spans, each as the [data model](data-model.md) defines them, and,
in `source.normalized`, the normalizations its transcription already embodies (from its conventions' `transcription`:
a source that writes ſ as s embodies `long-s`).

Ground truth is read by **importers**, the engines of the `import` step, which `TranscriptionImporter` runs and
`linecaster import` runs over a source's documents into page records: ALTO, PAGE-XML, hOCR, plain
text, HTML and DoclingDocuments (the `docling` extra) in linecaster (`import.*.v1`, presets `alto-import`, ...), and formats that need
more in engine packages (MediaWiki wikitext: `linecaster-mediawiki`). A source with conventions of its own (a wiki's
templates and classes, a project's markup) is read with its **conventions**, a catalog entry its importer applies:
each rule a match in the format's standard and a decision in the data model's vocabulary (what is text, what is a
role, a note, an edit, what is removed and why). The importer records the conventions' chain and hash, the coverage
(what no rule handled) and, for a source text, where every line comes from (`Zone.anchor`). No source needs code of
an evaluation's own.

**What a ground truth supports** is recorded in its benchmark (below): which roles it marks, whether it has boxes,
a reading order of components, notes, continuations across pages. A benchmark that names a scorer or a summary that needs what the ground truth
lacks is refused.

## Rendering both sides

Ground truth and output are rendered under the same [rendering policy](data-model.md#rendering), named in the
benchmark. A **scored text** (a catalog entry, [catalog](catalog.md#scored-text-scored-textsidyaml)) says what of a page
is compared: the layers of each side, and where the two strings a lane compares are more than both renderings, the
code that makes them. A benchmark names its scored texts (`texts`); the catalog ships three:

| Text | Ground truth's layers | Output's layers | Is |
|---|---|---|---|
| `full` | body, furniture, notes | the same | everything printed on the page, in reading order |
| `body` | body, notes | the same | the page without its furniture (running heads, page numbers, catchwords, signature marks) |
| `furniture-neutral` | body, notes | body, furniture, notes | the ground truth's body against the output's whole text with the page's furniture set aside: from the top and from the bottom, at most 4 lines at each end are set aside while at least 2/3 of a line's words in the lane are words of the ground truth's furniture lines, blank lines passed over (`linecaster.evaluation.render.FurnitureNeutral`). An output that writes the running head, the page number or the signature mark loses nothing for it, and one that leaves them out loses nothing either. For the `text` slot only: an output's elements are not cut by it |

Each is the page's literal text as laid out (its lines' readings in reading order, tables as Markdown or HTML, a
formula region as `$LaTeX$` in place of its lines, as a ground truth writes a formula),
then the benchmark's **output strategy**'s rules on characters (`output`, default `literal`: nothing changed): what
a model writes about a figure (descriptions) is in neither, unless the policy puts it in the body
(`page-layers-described`: after its region, one per line). What a policy puts in the notes layer follows the
body's last line, in its own order, in the texts and among the elements: `page-layers-footnotes-last` puts
footnotes there, so that a ground truth that lists a footnote beside the passage that refers to it and an output
that has it at the foot of the page agree on where it stands. A ground truth's `corrected` edits are not applied: the
output is compared with what is printed. Its `illegible` spans become U+FFFD, one per character
(`linecaster.evaluation.illegible`, the one place of the rule for that character).

## Lanes

A **lane** is a comparison strategy (a catalog `strategy` with `use: comparison`, [catalog](catalog.md#strategy-strategiesidyaml)):
normalizations both sides go through before they are counted, named by id and recorded with its hash. A benchmark
names its lanes, or its scoring recipe does; `diplomatic` (`DEFAULT_LANE`, what a benchmark of 0.19 that named none
was scored in) is the comparison with the fewest assumptions, NFC and
whitespace only (so that two encodings of the same text, and a text written in printed lines against one written in
paragraphs, are equal), case, punctuation, ſ, ligatures, diacritics and markup kept; every other lane adds decisions.

| Lane | Normalizations |
|---|---|
| `diplomatic` | NFC; whitespace runs to one space, trimmed. Case, punctuation, ſ, ligatures and diacritics kept |
| `reading` | formulas as the characters they print (`latex-text`: `$\frac{1}{2}$` as `1⁄2`, which NFKC makes of `½` too; `$\alpha$` as `α`; sub- and superscripts as their characters); markup removed (the HTML tags that mark text inside a word or a line, such as `sub`, `sup`, `b`, `i` and `span`, without a trace, so that `185<sup>mm</sup>` is the word `185mm`; as a space: special tokens, box arrays, the other HTML tags of a fixed list, Markdown headings, bullets and rules, LaTeX macros, and the characters `` ` * \| ~ { } $ \ ``); HTML character references that end in a semicolon as their characters (`&amp;` as `&`); NFKC; invisible format characters removed; quotes and dashes unified; casefolded; whitespace collapsed. No hyphen at a line end is joined: that is a strategy's choice, never a lane's |
| `typographic` | `reading`, with international typography folded as Omni Parse Bench's comparison fold does: superscript digits after a digit set apart before NFKC (`1,240¹` as `1,240 1`); after markup is removed, checkboxes as `☒` and `☐` (`[x]`, `✔`, `[ ]`, `□`), footnote markers `[1]` and `[^a]` as their label after a space, a bullet glyph starting a line and leaders (runs of three or more dots, dashes, underscores, `=` or `*`) as a space; after quotes and dashes, `typography` (low quotes, guillemets, primes, the minus sign, special spaces, arrows, the fraction slash, `…`, a middle dot between digits as `.`) and `cjk-punctuation` (`。、「」【】（）`… as ASCII); casefolded; whitespace collapsed. No hyphen at a line end is joined (`line-end-hyphens` is opt-in by name, `typographic+line-end-hyphens`), and language-specific letters stay (`typographic+romanian-comma-below`) |
| `alnum` | formulas as the characters they print (`latex-text`); markup removed; NFKC (ſ to s, ligatures split, superscript digits to digits); invisible format characters removed; casefolded and NFKC again; only letters, combining marks and digits of any script kept, each run of anything else one space |
| `alnum-nonmark` | NFC; casefolded; only letters and digits kept (0.9's `alnum@1`) |
| `ascii-alnum` | HTML tags removed; lowercased; only the ASCII letters and digits kept (accented letters, ſ and ligatures separate words) |
| `omnidocbench-text` | a text as the OmniDocBench suite compares it (its `normalized_text`, at the commit its scorers pin): `\textcircled{x}` as `x`; the circled numbers and letters (①–⑳, ⓐ–ⓩ, Ⓐ–Ⓩ) as their digits and letters; the literal `\t`, `\n`, `/t` and `/n` and every tab and newline removed; then everything but word characters (Python's `\w`) and CJK ideographs removed, spaces included. No NFC. Its entry states where it differs: U+FFFD is kept (linecaster's rule), and the suite's conversion of inline LaTeX to text is left out |

A lane from before 0.10 (`alnum@2`, `diplomatic@1`, ...) is read as today's (`alnum`, `alnum-nonmark` for `alnum@1`;
`reading@1` without its hyphen join) with a warning. NFKC appears only in a lane, never in an output text: a lane
makes two texts comparable, it is not a reading text.

### Conventions

A ground truth that declares the normalizations its transcription embodies (`source.normalized`) is checked against
each lane: a declared normalization that neither the lane nor the output strategy's rules on characters apply,
themselves or through one that `subsumes` it (`nfkc` subsumes `nfc`, `long-s`, `ligatures`), is a difference the
comparison counts that is the ground truth's convention, not the output's error. Each score record of a text names those
(`conventions`), and the run warns once per lane (`ConventionsWarning`, and on the console of `linecaster score`).
A ground truth whose conventions entry declares `r-rotunda` and `divided-words`, scored in `alnum`, is an example:
the source rejoins words divided at a line end, and the output as read does not.

**U+FFFD in the ground truth** marks one illegible character. The rule for it is linecaster's: its own scorers of
characters (`ocrd-cer`, `ocrd-cer-codepoint` and the scorers of elements and formulas) let it match any one character of
the output and exclude it from both the errors and the reference length; `ocrd-wer` and `ocrd-bag-of-words` do the same
with a word that holds one. Each entry states this as a difference from the outside code it equals or the specification
it implements, and every evidence record states the rule (`scoring.illegible`). A reference scorer counts it as its own
code does.

## Scorers

A **scorer** is a catalog entry ([catalog](catalog.md#scorer-scorersidyaml)): one published measure, computed by one
implementation with fixed settings, in one slot. A different setting is a different scorer: `ocrd-cer` counts grapheme
clusters, `ocrd-cer-codepoint` code points. A scorer's id is **exact**: it names who defines the measure first
(`ocrd-` for OCR-D's evaluation specification, `pubtabnet-` for the TEDS paper's code, `omnidocbench-` for the
OmniDocBench suite's functions), and, where outside code computes it, that code after the measure
(`ocrd-cer-dinglehopper`). No scorer is called by a bare measure's name.

A benchmark binds names to scorers: each **measure** is a name of its own and one exact scorer id
(`measures: {cer: ocrd-cer, teds: pubtabnet-teds}`). The measure's name names the rates' columns
([values and rates](#values-and-rates)), and every score record names the measure beside the scorer and the scorer's
hash. No measure is a default: a benchmark names its measures (`measures`) or a scoring recipe (`scoring`), which names
them.

    linecaster scorers list                       # the scorers by slot, and the scoring recipes
    linecaster scorers show --scorer ocrd-cer     # one entry with its hash

### Slots

A scorer fills one **slot**: it compares what linecaster prepares for that slot (`linecaster.evaluation.api`) and
returns the comparison's values, a mapping of names to numbers and flags. The values go into a score record as they
are.

| Slot | Comparison | What linecaster prepares | One row per |
|---|---|---|---|
| `text` | `TextPair` | the page's text of both sides ([rendering](#rendering-both-sides)), written by the output strategy and normalized by the lane: two strings | page, text and lane |
| `element` | `ElementGroup` | a [match group](#elements): the ground truth's elements of the group and the output's elements joined, each as the lane writes it | ground-truth element, text and lane; and output element that matches none |
| `table` | `TablePair` | a ground-truth table and the output table paired with it in its match group (none where the output has no table there), with the function that writes a cell's text as the lane compares it | ground-truth table, text and lane |
| `formula` | `FormulaPair` | the cleaned LaTeX, without spaces, of a ground-truth formula and of the output formula paired with it in its match group | ground-truth formula of the first text |
| `order` | `Order` | the output's positions of the matched ground-truth elements, in the ground truth's order | page |
| `page` | `PageExport` | a folder with the ground truth and the run of every page of the benchmark, as the export the scorer names: a suite's own format, or the page's texts before any lane ([exports](#reference-scorers)) | page |

The elements of a page are cut and matched only where a benchmark names a measure of the `element`, `table`,
`formula` or `order` slot. A measure of the `order` slot needs a ground truth that orders its blocks
(`supports.reading_order`).

### Kinds of implementation

Scoring is outsourced. linecaster ties every number to an outside reference as closely as it can, and an entry says
how closely (`implementation.kind`). The four kinds are an order of preference:

| Kind | Is | Runs | The entry names |
|---|---|---|---|
| 1. `reference` | the outside code run as it is: its authors' or a maintained tool's, at a pinned version | in the environment of the scorer package that hosts it ([reference scorers](#reference-scorers)) | the package, the package's scorer and what is run |
| 2. `library` | the part of the outside code that computes the measure, imported, where the whole cannot take what linecaster prepares or gives no value per page | in the scoring process | the function and the pinned package |
| 3. `optimization` | linecaster's own faster version of one of the first two | in the scoring process | what it equals (`equal_to`: a scorer, or outside code at a version), the test that shows it (`test`) and every difference (`differs`) |
| 4. `definition` | the formula of a paper or a specification implemented, where no code exists or where the measure is tied to its specification and not to a tool | in the scoring process | the formula (`formula`), whether code is known and what the source leaves open (`differs`), and the test of the source's worked examples (`test`) |

An optimization may equal another optimization, as long as the chain ends at outside code or at a definition:
`ocrd-cer-element` equals `ocrd-cer`, which implements OCR-D's evaluation specification. The shipped scorers are of the kinds `reference`, `optimization` and
`definition`. linecaster's own scorers (`linecaster.evaluation.scorers`) are the classes of the last two kinds.

What cannot be outsourced stays linecaster's, and every record states it: what is compared (the text, the lane, the
matching of elements, how tables and formulas are read), how results are combined (pooling, intervals), and the rule
for an illegible character of the ground truth ([U+FFFD](#conventions)). A scorer's hash covers what computes the
number and not how the entry is labelled ([catalog](catalog.md#release-versioning-the-index)).

### The shipped scorers

Each scorer has a page with its definition, its sources, its implementation, its settings and its rates.

| Scorer | Slot | Measure | Kind | Rates |
|---|---|---|---|---|
| [`ocrd-cer`](../catalog/scorers/ocrd-cer.md) | `text` | character error rate, in grapheme clusters (OCR-D's evaluation specification) | definition | `cer` (main), `normalized` |
| [`ocrd-wer`](../catalog/scorers/ocrd-wer.md) | `text` | word error rate (OCR-D's evaluation specification), in its words | definition | `wer` (main), `normalized` |
| [`ocrd-wer-uax29`](../catalog/scorers/ocrd-wer-uax29.md) | `text` | word error rate, in Unicode's words (UAX #29), as `ocrd-bag-of-words` counts them | definition | `wer` (main), `normalized` |
| [`ocrd-cer-codepoint`](../catalog/scorers/ocrd-cer-codepoint.md) | `text` | character error rate, in code points | optimization of jiwer's character alignment | `cer_codepoint` |
| [`ocrd-bag-of-words`](../catalog/scorers/ocrd-bag-of-words.md) | `text` | bag-of-words error (OCR-D's evaluation specification) | definition | `bag_of_words` |
| [`ocrd-cer-dinglehopper`](../catalog/scorers/ocrd-cer-dinglehopper.md) | `text` | character error rate, as dinglehopper computes it | reference (`linecaster-dinglehopper`) | `dinglehopper_cer` |
| [`ocrd-wer-dinglehopper`](../catalog/scorers/ocrd-wer-dinglehopper.md) | `text` | word error rate, as dinglehopper computes it | reference (`linecaster-dinglehopper`) | `dinglehopper_wer` |
| [`ocrd-cer-element`](../catalog/scorers/ocrd-cer-element.md) | `element` | character error rate of matched elements | optimization of `ocrd-cer` | `element_cer` |
| [`omnidocbench-edit-text`](../catalog/scorers/omnidocbench-edit-text.md) | `text` | normalized edit distance of texts (OmniDocBench): the edit distance in code points over the longer text's length | optimization of the edit distance the OmniDocBench suite calls | `ned` |
| [`omnidocbench-edit-element`](../catalog/scorers/omnidocbench-edit-element.md) | `element` | normalized edit distance of matched elements (OmniDocBench) | optimization of the edit distance the OmniDocBench suite calls, on linecaster's match groups | `element_ned` |
| [`pubtabnet-teds`](../catalog/scorers/pubtabnet-teds.md) | `table` | tree-edit-distance-based similarity, TEDS (Zhong et al., 2020) | optimization of the TEDS paper's code (PubTabNet) | `teds` |
| [`pubtabnet-teds-structure`](../catalog/scorers/pubtabnet-teds-structure.md) | `table` | TEDS of the structure alone | optimization of the TEDS paper's code (PubTabNet) | `teds_s` |
| [`ocrd-cer-formula`](../catalog/scorers/ocrd-cer-formula.md) | `formula` | character error rate of formulas' LaTeX | optimization of `ocrd-cer` | `formula_cer` |
| [`omnidocbench-edit-formula`](../catalog/scorers/omnidocbench-edit-formula.md) | `formula` | normalized edit distance of formulas' LaTeX (OmniDocBench) | optimization of the edit distance the OmniDocBench suite calls, on linecaster's pairing of formulas | `formula_ned` |
| [`omnidocbench-edit-order`](../catalog/scorers/omnidocbench-edit-order.md) | `order` | reading-order edit distance (OmniDocBench) | optimization of the edit distance the OmniDocBench suite calls, on linecaster's match groups | `order_edit` |
| [`kendall-tau-order`](../catalog/scorers/kendall-tau-order.md) | `order` | Kendall tau distance of the reading order | definition | `order_kendall` |
| [`omnidocbench-suite`](../catalog/scorers/omnidocbench-suite.md) | `page` | OmniDocBench's end-to-end evaluation | reference (`linecaster-omnidocbench`) | `text_edit`, `table_teds`, `order_edit`, `formula_edit`, ...: the suite's scores of text, tables, reading order and, by edit distance, formulas, by its three averages |
| [`omnidocbench-cdm-suite`](../catalog/scorers/omnidocbench-cdm-suite.md) | `page` | OmniDocBench's formula score by character detection matching (CDM) | reference (`linecaster-omnidocbench`) | `cdm`, `cdm_sample`: the suite's CDM of display formulas, by page and by formula |
| [`bhl-ocr-eval-recall`](../catalog/scorers/bhl-ocr-eval-recall.md) | `page` | word recall: the share of the words of the ground truth's body text that are in the output, by a public OCR leaderboard's scoring code | reference (`linecaster-wordrecall`) | `recall` |
| [`bhl-ocr-eval-over-extraction`](../catalog/scorers/bhl-ocr-eval-over-extraction.md) | `page` | over-extraction: the share of the output's words that are not in the ground truth's full text, by the same code | reference (`linecaster-wordrecall`) | `over_extraction` |

`omnidocbench-edit-text`, `omnidocbench-edit-element`, `omnidocbench-edit-formula` and `omnidocbench-edit-order` equal the
suite's function on what linecaster compares: `omnidocbench-edit-text` in the lane `omnidocbench-text` is the suite's
text distance on a whole page's text, without its matching. The suite's own number, on its own matching and
normalization, is `omnidocbench-suite`'s; the two are put side by side as two ways of one measure
([sampling](sampling.md)).

Two scorers of one slot may be one computation with different rates (`ocrd-cer-element` and
`omnidocbench-edit-element`, `ocrd-cer-formula` and `omnidocbench-edit-formula`): a page computes it once.

### Values and rates

A scorer's entry says how its values become rates (`rates`). A **rate** is the sum of its `numerator` values over
the sum of its `denominator` values, both taken over the rows; a denominator of 1 is the mean of the rows. The
entry also says which way is better. `ocrd-cer`'s rate `cer` is `(s + d + i) / n`: the substitutions, deletions and
insertions of the alignment of output against ground truth, over the reference's length (`n = s + d + h`, `h` the
hits); its rate `normalized` is `(s + d + i) / (s + d + i + h)`, the form OCR-D's specification calls normalized,
which stays between 0 and 1. Rates are not stored: they are derived from the values, so a corpus rate is exact
([aggregation](#aggregation)).

A rate's name is its entry's own. Its column is named by the measure: the entry's **main rate** (`main`, or its only
rate) takes the measure's name alone, every other rate `<measure>_<rate>`; an entry with several rates and no main
one names each of them so. No two rates of a benchmark may get one name. A result names its rates like this:

| Slot of the measure | Name | Example (`cer: ocrd-cer`, `teds: pubtabnet-teds`, ...) |
|---|---|---|
| `text`, `element`, `table` | `<column>_<text>_<lane>` | `cer_full_diplomatic`, `cer_normalized_full_diplomatic`, `element_ned_body_reading`, `teds_full_diplomatic` |
| `formula`, `order`, `page` | the column | `formula_cer`, `order_edit`, `omnidocbench_text_edit`, `recall` |

`linecaster.evaluation.aggregate.spec(scorer, rate)` gives a rate's numerator and denominator from the catalog,
`rates(records, spec(scorer, rate), pooling=...)` computes it over one measure's rows, and `column(...)` names it.

**Words.** Three scores compare words as multisets, whatever their order. They differ in what they compare:

| Scorer | Compares | Normalized by | Words cut by | Says |
|---|---|---|---|---|
| `ocrd-bag-of-words` | one text of the ground truth with the same text of the output, for each text and lane | the lane | Unicode's word boundaries (UAX #29) | how far the two bags of words differ, in both directions at once |
| `bhl-ocr-eval-recall` | the ground truth's `body` text with the output's `full` text | the outside code's own normalization; no lane applies | whitespace, after that normalization | how much of the body the output has |
| `bhl-ocr-eval-over-extraction` | the output's `full` text with the ground truth's `full` text | the same | the same | how much of the output is in no text of the page |

`ocrd-bag-of-words` cuts the lane's text by UAX #29 (its setting `words: uax29`, `linecaster.evaluation.tokens`) and
keeps the segments that hold a letter, mark or digit. Chinese ideographs, Hiragana and Thai are one word per
character (Unicode leaves those scripts to a dictionary), Katakana runs are whole, and the other scripts follow
their own boundaries. A word with an illegible character (U+FFFD) is left out on both sides. Its rows hold the words
of the ground truth (`words_true`), of the output (`words_output`), those in both as multisets (`words_both`) and
those in one only (`words_differing`).

`bhl-ocr-eval-recall` and `bhl-ocr-eval-over-extraction` are computed by a public OCR leaderboard's scoring code at a pinned commit, which
their entries name. linecaster hands over the page's texts as rendered and written by the output strategy, before
any lane, and the code does the rest. `bhl-ocr-eval-recall` leaves a body word with a U+FFFD out; for `bhl-ocr-eval-over-extraction` such a
word of the ground truth takes one output word of the same length that agrees with it in every other character. The
two rates are that measure on linecaster's texts. They are not the leaderboard's published numbers, which it
computes after post-processing each model's output.

`ocrd-wer`, `ocrd-wer-uax29` and `ocrd-wer-dinglehopper` are no bags: they align the two sequences of words, so
another reading order costs. `ocrd-wer` cuts words as OCR-D's specification does (the runs between whitespace,
leading and trailing punctuation removed: the tokenizer `ocrd`), so a word joined by a hyphen is one;
`ocrd-wer-uax29` cuts them as `ocrd-bag-of-words` does (UAX #29, a word with a letter, mark or digit), so it is two.
`ocrd-wer-dinglehopper` cuts them as dinglehopper does.

### Scoring recipes

A **scoring recipe** is a recipe of the pipeline `score.v1` ([catalog](catalog.md#recipe-recipesidyaml)): it names
measures, and in its options the texts, lanes, pooling and matching of a scoring. A benchmark that names one
(`scoring: <id>`) takes its measures, each with the recipe's pooling, and its texts, lanes and matching where the
benchmark's file names none.

| Scoring recipe | Measures | Texts | Lanes | Pooling | Matching |
|---|---|---|---|---|---|
| [`ocrd-pubtabnet-omnidocbench`](../catalog/recipes/ocrd-pubtabnet-omnidocbench.md) | `cer: ocrd-cer`, `wer: ocrd-wer`, `bag_of_words: ocrd-bag-of-words`, `teds: pubtabnet-teds`, `teds_s: pubtabnet-teds-structure`, `formula_ned: omnidocbench-edit-formula` | `full`, `body` | `diplomatic`, `reading` | `micro` | `ngram-containment` |
| [`omnidocbench-suite`](../catalog/recipes/omnidocbench-suite.md) | `omnidocbench: omnidocbench-suite` | `full` | `diplomatic` | `micro` | |
| [`omnidocbench-suite-cdm`](../catalog/recipes/omnidocbench-suite-cdm.md) | `omnidocbench: omnidocbench-suite`, `omnidocbench_formula: omnidocbench-cdm-suite` | `full` | `diplomatic` | `micro` | |

`ocrd-pubtabnet-omnidocbench` is linecaster's standard scoring, named after the definitions it holds; a benchmark still
names it, since nothing scores by default. The suite of the two OmniDocBench recipes normalizes by its own rules and uses
neither the texts nor the lanes.

### Reference scorers

A reference scorer runs as its authors wrote it, never in the scoring process. A **scorer package** hosts it
(`scorers/<name>/`: `linecaster-dinglehopper`, `linecaster-omnidocbench`, `linecaster-wordrecall`): the package holds
the adapter only,
registers each scorer in the entry-point group `linecaster.scorers`, and has an environment of its own
(`environments/linecaster-<name>.py` with its lock;
[architecture](architecture.md#the-command-line-and-the-environments)). A reference scorer fills the `text` or the
`page` slot.

A scoring prepares what the reference scorers compare once, in its scores folder (`OUT`: `--out` of `linecaster
score`, by default `RUN/scores`):

| Path | Holds |
|---|---|
| `OUT/prepared/text.parquet` | the `text` slot's pairs: one row per page, text and lane with `page_id`, `item_id`, `text`, `lane`, `reference`, `output` (the two strings after the output strategy and the lane) and `conventions` |
| `OUT/prepared/<export>/` | the `page` slot's export, named by the scorer's setting `export` (below), and `pages.json` (the page and item ids in it); where several tasks scored the pages, in shards: `task-<rank>/` per task (its pages, each with its own `pages.json`), `lacking/` for the pages the run lacks, and `shards.json` listing them |
| `OUT/outside/<name>.jsonl.gz` | the rows the scorers of the package `linecaster-<name>` wrote |
| `OUT/outside/<scorer>.work/` | the work folder of a scorer of the `page` slot: what the suite ran with and wrote (per shard in `<shard>/`, the whole export in `./`), and `shards.json`: each shard's pages, rows, seconds and the timeouts its rows count, such as `teds_timeouts` |

The `page` slot has two exports (`linecaster.evaluation.outside.EXPORTS`):

| Export | Holds | For |
|---|---|---|
| `omnidocbench` | the ground truth and the run in a suite's own format: `truth.json` and `predictions/<page id>.md` ([export](#export-to-omnidocbench-linecaster-ground-truth-export-omnidocbench)) | `omnidocbench-suite`, `omnidocbench-cdm-suite` |
| `texts` | `texts.parquet`: per page `page_id`, the ground truth's `full` and `body` texts and the run's full text as `output` (empty for a page the run lacks or failed), as rendered and written by the output strategy, before any lane (`export_texts`) | `bhl-ocr-eval-recall`, `bhl-ocr-eval-over-extraction`: a scorer that normalizes by itself and compares the output with several texts of the ground truth at once |

The scoring then starts `linecaster scorers run --scorer ID ... --prepared OUT/prepared --out
OUT/outside/<name>.jsonl.gz` once for each scorer package, in that package's environment. A scorer of the `page`
slot runs once per shard of its export, one shard at a time, and its rows are put together in the pages' order: a
page's numbers are the same whatever shard it is in. A shard bounds what one run of the suite holds; suites are not
run side by side, since they would compete for the machine, and the suite's TEDS gives a table that takes longer than
its timeout (120 seconds) 0. Any timeout a shard's rows count is warned of (`ScorerTimeoutWarning`, naming the
scorer, the shard and the count): those numbers depend on the machine's load. It reads the rows back and
completes them as score records, like the rows of linecaster's own scorers. Every reference scorer returns rows per page: a suite
that only prints totals is not hosted.

- **A local scores folder.** Reference scorers need a scores folder on the local file system; one on object
  storage is refused. `linecaster.evaluation.run.score_run` without `out` keeps the prepared comparisons in a
  temporary folder.
- **Over many tasks.** The tasks of `linecaster score` score with linecaster's own scorers and keep each page's prepared
  pairs. The reference scorers run once, when every task is done
  ([scoring many pages](#scoring-many-pages-linecaster-score)).
- **OmniDocBench.** The scorer `omnidocbench-suite` writes the export `linecaster ground-truth export omnidocbench`
  writes and runs the suite on it at the commit its entry pins
  ([export](#export-to-omnidocbench-linecaster-ground-truth-export-omnidocbench)). It scores formulas by edit
  distance and needs nothing but uv.
- **Formulas by CDM.** The scorer `omnidocbench-cdm-suite` runs the same suite for its formula score by character
  detection matching alone: each formula of both sides is rendered and the characters compared where they stand,
  so two ways of writing one formula in LaTeX can score alike. Rendering needs pdfLaTeX, ImageMagick 7 and
  Ghostscript: the scorer requires the toolchain
  [`texlive-imagemagick-ghostscript`](../catalog/toolchains/texlive-imagemagick-ghostscript.md) and uses its
  programs alone, never the machine's. Install it once on each machine, without root, with
  `linecaster toolchains install texlive-imagemagick-ghostscript`. A scoring that names the scorer stops before
  anything is computed where the toolchain is not installed, and names that command: it never scores by edit
  distance instead. A benchmark names a measure of the scorer, or the scoring recipe `omnidocbench-suite-cdm`, where the
  formula score has to be the one the suite's leaderboard reports.

### Summaries of a page

A benchmark may ask for two summaries of a page besides its measures' rows (`summaries`). They are not measures.

| Summary | Needs | Is |
|---|---|---|
| `role_words` | roles the ground truth marks (`supports.roles`; no boxes needed) | per page and content role, the words the ground truth puts in the role (`true`), those the output puts there (`output`) and their multiset intersection (`both`). Precision and recall per role follow (`role_precision_<role>`, `role_recall_<role>` in the evidence) |
| `confusion` | boxes on both sides (`supports.boxes`) | regions matched one to one by IoU (greedy, highest first, IoU ≥ 0.5), and a confusion table of their roles (`role_true`, `role_output`, `count`), with the unmatched on either side as `none` |

Role words are each line's words written as the scored texts are: its illegible spans as U+FFFD, then the output
strategy, then the first lane and the tokenizer `uax29` (the same word boundaries as `ocrd-bag-of-words`). A word with an
illegible character is left out.

### Flags of a page

Every score record says whether the output is missing (`missing`), its error (`error`) and the `finish_reason` of
its last annotator that recorded one, so that missing, failed and truncated pages are read next to the scores.

## Elements

The scorers of the `text` slot compare one string per page, so an output that reads every paragraph right but puts
them in another order, or cuts a paragraph in two, is charged as if it misread. The scorers of the `element`,
`table`, `formula` and `order` slots compare content where it is, as OmniDocBench does: each side is cut into
elements, the ground truth's elements are matched to the output's, and each match is compared on its own; the
reading order is scored apart. A page is cut and matched once, whatever number of such scorers a benchmark names.

**Elements** (`linecaster.evaluation.elements`), in each side's reading order: a region's run of lines (its text, as
the texts render it: illegible spans as U+FFFD), a table (in the ground truth by `table_kind`: data tables are tables, the rest text,
unless the benchmark's `elements.tables` is `all`; in the output every table, whatever its kind, so that any output
table can be a ground-truth table's partner, as in OmniDocBench), a formula (a formula region, or a line that is a display
formula), a description where the policy scores it (`page-layers-described`). An output without regions (a model's
Markdown) is cut into its lines, with the components that span lines
recognized: an HTML table, a pipe table, a display formula, a `#` heading. Each element records its role,
kind, layer, and the writing system and classifications that hold for it.

What is written in several ways is read as one thing, the same on both sides:

- **A display formula** is one in any of its delimiters: `$$…$$` or `\[…\]`, on one line or over several, and `$…$`
  or `\(…\)` filling a line (the opening `$` followed and the closing one preceded by something other than a
  space, so that two prices on a line are no formula). Its equation number is no part of it: a number after the
  closing delimiter, one on a line of its own at the formula's end, or a `\tag`.
- **A formula goes through the lanes as LaTeX** between delimiters, on one line: a lane that reads formulas reads it
  as the characters it prints, so a formula of Greek letters and signs has text to be matched by.
- **A pipe table's cells** are divided by the bars no backslash escapes; `\|` is a bar in its cell, and character
  references are decoded as an HTML table's are.
- **A table's grid is filled**: a position no cell covers is an empty cell, so a table that writes its empty cells
  and one that leaves them out are the same table ([scorers](#scorers): `pubtabnet-teds`).

**Matching** (a catalog entry, [catalog](catalog.md#matching-matchingsidyaml), named by the benchmark's
`elements.matching`): the catalog ships [`ngram-containment`](../catalog/matchings/ngram-containment.md)
(`linecaster.evaluation.matching.NgramContainment`): both sides' contents written by the output strategy and the matching
lane (`elements.lane`, default `alnum`: letters, marks and digits of any script, so markup, punctuation and
formula notation do not keep a match apart), as grapheme clusters, so it works the same in
every script. An element's candidates are the elements of the other side sharing the most n-grams of clusters; its
home is the candidate it lies in or holds the most (containment: one minus the edit distance of the shorter aligned
against the best stretch of the longer, over its length; at least `elements.containment`, default 0.5), ties broken
by similarity, then by position. Short elements (`elements.short`, default 4 clusters) need that similarity instead.
The homes' connected components are the **match groups**: `one`, `split` (one ground-truth element, several output
elements), `merge`, `many`, `missed` (no partner), `extra`; past `elements.max_cells` aligned clusters a page is one
group (`page`). Elements with nothing in the matching lane are matched again among themselves in the lane its setting
`bare_lane` names (`diplomatic`), and within each group each ground-truth table and formula is paired with the most
similar output table or formula still free. The matching is deterministic.

**What each slot's scorers are given** (`linecaster.evaluation.metrics.score_elements`):

| Slot | Comparison | Rows |
|---|---|---|
| `element` | for each text and lane, a group's sides as wholes: the ground truth's elements of the text's layers as segments, and the output's elements joined with spaces in their order, each as the lane writes it | one per ground-truth element (`side: truth`) and one per output element in a group without ground-truth elements of that text (`side: output`) |
| `table` | for each text and lane, each ground-truth table against the output table paired with it: within a group, each ground-truth table takes the most similar output table still free, by the matching lane | one per ground-truth table; `as_table` says whether an output table was paired with it |
| `formula` | each ground-truth formula of the first text against the output formula paired with it in its group, as for tables: the LaTeX of both cleaned (`linecaster.normalization.formulas.clean`) and without spaces. No lane is applied | one per ground-truth formula, without a lane |
| `order` | the page: for each matched ground-truth element that the ground truth orders, the position of its group's first output element (furniture an order leaves out is not ordered) | one per page (`level: page`) |

**What the shipped scorers make of it.** [`ocrd-cer-element`](../catalog/scorers/ocrd-cer-element.md) and
[`omnidocbench-edit-element`](../catalog/scorers/omnidocbench-edit-element.md) attribute a group's edits to the ground-truth elements they fall in
(`edit_counts_by`, summing to the group's counts): the element rates forgive the order between groups. They are no
bound on the page rates: a wrong match costs, and tables are compared by their cells' text where the page texts write
them as HTML or Markdown. An element with nothing in the matching lane (a row of asterisks, a rule of dashes)
cannot be matched there: such elements are matched among themselves by their text as written, before any of them
counts as missed or extra. A missed element counts all deletions, an extra element all insertions: extra text is
never free. [`pubtabnet-teds`](../catalog/scorers/pubtabnet-teds.md) and [`pubtabnet-teds-structure`](../catalog/scorers/pubtabnet-teds-structure.md) build
each table's tree from its cells (`linecaster.evaluation.teds`) and score a ground-truth table without an output
table 0. [`kendall-tau-order`](../catalog/scorers/kendall-tau-order.md) and [`omnidocbench-edit-order`](../catalog/scorers/omnidocbench-edit-order.md)
compare the positions with the ground truth's order (`linecaster.evaluation.order`).

Element rows are the rows of the `element`, `table` and `formula` slots (`elements.parquet`,
[score records](#score-records-linecasterscore3)). Besides its scorer's values each holds `level` (`element`),
`side` (`truth` or `output`), `element`, `index`, `kind`, `role`, `layer`, `group`, `match` (its group's kind),
`table_kind`, `as_table` and `attributes`. A page's summary holds the number of its groups by kind, of each side's
elements, of the output's tables and of those paired with a ground-truth table (`elements`).

## Strata

Rates by strata are a run's rates on part of what was compared (`linecaster.evaluation.strata`). The rates of the
scorers of the `element` and `table` slots are always given by `role` and `kind`; a benchmark's `strata` adds
dimensions:

- of an element: `role`, `kind`, `layer`, `match` (its group's kind), `table_kind`, and any scheme it records:
  `language`, `script`, `direction` (the writing system that holds for it), its region's classifications (a tag such
  as `degraded`);
- of a page (`pages:<dimension>` in the result): `slice`, any scheme the page records, `profile.<dimension>` (a
  dimension of the [page profile](#the-page-profile)) and `stratum` (the page's stratum under the
  [strata rules](#samples-strata-and-splits-linecasterdatasample) of the benchmark's sample rule), for the rates
  of the scorers of the `text` slot.

Rates by strata are computed on the rows of the first text and lane, and are named by the rate alone
(`element_cer`, `cer`: the measure's column alone).

Only recorded values count: what records none is in the stratum `unrecorded`, never given an inferred value. The
page profile is computed from the ground truth and says so by its name; a page whose profile has no value in a
dimension is `unrecorded` there too.

## The page profile

The page profile is what one page's ground truth says of the page, by dimension, in terms that mean the same in any
language, script and source (`linecaster.evaluation.profile`: `page_profile(gt, language=None)`, the definitions in
`PROFILE`). It is computed when asked and never stored in a page record.

| Dimension | Value | Is |
|---|---|---|
| `blank` | true or false | no line with text, no picture or chart region and no formula |
| `picture_only` | true or false | a picture or chart region (a picture, chart, map, music or advertisement), and no text but captions, credits, text inside the pictures and the page's furniture (running heads and feet, page numbers) |
| `data_tables` | a count | the tables printed as tables ([table kinds](#elements): `data`) |
| `formulas` | a count | the formulas: formula regions and formula spans of lines |
| `footnotes` | a count | the regions with a note's role (`footnote`, `footnote_continued`, `endnote`) and the `note_of` links |
| `digit_share` | 0 to 1 | the decimal digits (Unicode `Nd`, of any script) among the characters of the page's text that are not spaces |
| `other_script_characters` | a count | the letters in a script other than those the page's language is written in, whatever language a passage records |
| `long_tail_characters` | a count, or none | the letters of their passage's language's own scripts that are not written with its exemplar characters |

The text is the page's read lines as the default rendering policy shows them: lines and regions it puts nowhere
(removed, suppressed, duplicate; separators and noise) are left out, furniture is not.

The last two dimensions compare the text with what Unicode's CLDR says of a language (`linecaster.text.cldr`, an
extract of one CLDR release shipped as package data; `tools/cldr_extract.py` writes it), each with the language its
question is about:

- **`other_script_characters` asks whether the page mixes scripts**, so every letter is compared with the scripts
  of the page's language: the one recorded for the page, else the `language` given to `page_profile`. A language
  recorded for a passage does not exempt its letters: a Greek quotation on an English page counts whether the
  source marks it as Greek or not, so that a ground truth with careful language tags shows its mixed pages too.
- **A language's scripts** are those of the script its tag names (`sr-Latn`: Latin; `en-Latf`: Latin), else those
  CLDR lists as usual for the language (`ja`: Han, Hiragana and Katakana). Without a language CLDR lists, the
  letters outside the dominant script of the page's text count.
- **`long_tail_characters` asks whether a letter is unusual in its own language**, so each passage is compared with
  the language recorded for it: on a span of the line, the line, its region or the page (`Transcription.written`),
  else the `language` given. A quotation marked as Greek on an English page is judged as Greek here, and only its
  letters in that language's scripts are.
- **A language's exemplar characters** are CLDR's main and auxiliary sets together (the auxiliary set holds the letters of
  borrowed words and names: `é` in English). A tag falls back to what it starts with (`en-Latf` to `en`); a tag
  without a script takes the sets of every script its language has a locale in (`zh`: simplified and traditional).
  Letters are compared as grapheme clusters, NFC, lowercased; a letter with marks counts as written with the set
  when each of its code points is in it. A passage whose language has no exemplar characters in CLDR (Latin, Ancient
  Greek and many other historical languages) is not judged, and a page none of whose letters could be judged has no
  value.

As a page value ([strata](#strata), `--stratify`), a dimension is `profile.<dimension>`: `yes` or `no` for the two
that hold or not and for a count above zero or not, and for `digit_share` the tenth it lies in, by its lower bound
(`0.2`: from 0.2 to under 0.3). A page's summary in a scored run holds its profile (`profile`) beside its slices.

    linecaster ground-truth profile TRUTH [--transcription ground_truth] [--language TAG] [--out FILE.parquet]

prints, per dimension, the pages it holds for (for `digit_share`: those at 0.2 or more, and the mean) and the total
count, and with `--out` writes a row per page (`page_id`, `item_id` and the dimensions; the file's metadata names
the linecaster, the CLDR release, the language given and the definitions).

It also says which language each page was profiled with, since that decides the last two dimensions: `language` and
`language_source` (`page_language(gt, language)`): `recorded` on the page, else `given` (`--language`), else `none`;
and `passage_languages`, the languages recorded on parts of the page, which `long_tail_characters` judges their
passages by. The totals of both are printed under the table. No language is identified from the text: a language
is recorded by the source or by a step that says so, or it is given.

## Score records (`linecaster.score/3`)

A score record is one measure's values for one comparison: a page's text in one lane, an element, a table, a formula,
a page's reading order, a page of a suite. A scoring writes one row per measure and comparison.

| Field | Holds |
|---|---|
| `schema` | `linecaster.score/3` |
| `page_id`, `item_id` | the page |
| `level` | `page` or `element` |
| `slot`, `measure`, `scorer`, `scorer_sha256` | the slot, the benchmark's measure, its scorer's catalog id and the scorer's hash |
| `text`, `lane` | the text and lane compared; none for the rows of the `order` and `page` slots, no lane for a formula |
| the scorer's values | as the scorer returned them: `s`, `d`, `i`, `h`, `n` for `ocrd-cer` and `ocrd-wer`; `words_true`, `words_output`, `words_both`, `words_differing` for `ocrd-bag-of-words`; `teds` for `pubtabnet-teds`; each scorer's page lists its own |
| `conventions` | rows of the `text` slot: the [conventions check](#conventions) |
| `missing`, `error`, `finish_reason` | the [page's flags](#flags-of-a-page) |
| `run_id`, `benchmark`, `benchmark_sha256`, `policy`, `output` | what ties the row to its sources: the run, the benchmark with its hash, the rendering policy, the output strategy |
| `linecaster` | the linecaster release that scored |

Element rows hold the [element's fields](#elements) too. Rates are not stored: they are derived from the values, so
corpus rates are exact.

The rows are written as two Parquet files in the scores folder (`OUT`), each file's metadata naming the linecaster
that wrote it:

| File | Rows |
|---|---|
| `OUT/scores.parquet` | the rows of level `page`: the `text`, `order` and `page` slots |
| `OUT/elements.parquet` | the rows of level `element`: the `element`, `table` and `formula` slots |

The rows of different measures are one table: a row holds every field of the table, empty where its scorer has no
such value. A reader filters by `measure`.

Older score records are read upgraded (`linecaster.evaluation.run.upgrade_scores`), with a warning. A `score/2` row
names a scorer of 0.18: it is read with the scorer's id now and the measure that gives its rates the names they had
(`linecaster.evaluation.benchmark.SCORERS_0_18`: `cer` as `ocrd-cer` under `cer`, `teds-structure` as
`pubtabnet-teds-structure` under `teds_s`, `ned` as `omnidocbench-edit-element` under `element_ned`, ...), its recorded
hash kept. A `score/1` row is read as rows of linecaster's own scorers that hold the same values: a page row as rows of
`ocrd-cer` (`ocrd-cer-codepoint` where its `unit` is `codepoint`) and `ocrd-bag-of-words`; an element row as rows of
`ocrd-cer-element` and `omnidocbench-edit-element`, a table's also of `pubtabnet-teds` and `pubtabnet-teds-structure`, a
formula's also of `ocrd-cer-formula` and `omnidocbench-edit-formula`. A `score/1` row holds no counts of the reading
order, so `omnidocbench-edit-order` and `kendall-tau-order` need the pages scored again.

## Aggregation

- **Corpus rates** pool a measure's values over its rows as its `pooling` says, which every measure names. `micro`
  sums them and divides once, as the scorer's entry says ([values and rates](#values-and-rates)):
  `cer = Σ(s + d + i) / Σn`. `macro` is the mean of the pages' rates, each page with a nonzero denominator once.
  A rate with a denominator of 1 is the mean of the rows (`teds`). A value a row lacks adds nothing. The evidence
  names each measure's pooling.
- **Intervals**: a percentile bootstrap over the benchmark's `bootstrap.over`: `items` (pages of one item are drawn
  together) or `clusters` (the pages that share the value of `bootstrap.cluster`, a page value such as
  `metadata.title`, are drawn together; a page without one, or an item whose pages have two, is refused), with the
  seed, the number of resamples and the level the benchmark gives. A macro rate's resample is the mean of the drawn
  pages' rates. The evidence names all of them (`scoring.aggregation`).
- **Strata**: rates by role and kind of element, and by the dimensions the benchmark names ([strata](#strata)).
- **Slices**: the rates of the measures of the `text` slot on the pages whose ground truth has data tables
  (`tables`), formulas (`formulas`) or neither (`plain`; `linecaster.evaluation.slices`).
- **Eligibility**: a run is scored only on exactly the benchmark's page set; a page the run failed counts as an empty
  output, and the evidence says how many there were. A run that lacks pages of the set is not eligible: they are
  scored as empty outputs and everything is written, and `linecaster score` then ends with the exit code 1, so that
  a script does not take the result for a complete one.

## Scoring many pages (`linecaster score`)

`linecaster score RUN TRUTH --benchmark FILE` scores a run in one process. With `--on`, `--tasks` or `--workers` it
runs the pipeline `score.v1`, which scores the same way over many tasks, here (`--workers`) or on a Ray cluster
(`--on ray`), like every other pipeline:

    linecaster score RUN TRUTH --benchmark benchmark.yaml --tasks 32

Each task scores a share of the run's page records with those of the benchmark's measures whose scorers are linecaster's own
(`PageScorer`: its pages'
ground truth read in one pass, only their lines decoded) and writes their score records and page summaries
(`ScoreWriter`: `OUT/records`, `OUT/pages`). When every task is done, the driver puts them together
(`linecaster.evaluation.run.aggregate`): the pages the run lacks are scored as empty outputs, the
[reference scorers](#reference-scorers) run in their packages' environments, then the rates, intervals and
conventions check as above, into `OUT/scores.parquet`, `OUT/elements.parquet` and `OUT/evidence.yaml`. The score
records are the ones one process writes, page for page. With more tasks than page-record files, the tasks share each
file (every k-th record each), so any number of tasks has work.

`OUT` is the scores folder: `--out`, by default `RUN/scores`. A benchmark with reference scorers needs it on the
local file system, and a scorer of the `page` slot reads the run's page records again for its export. Each page's
summary names the task that scored it (`task`), and a scorer of the `page` slot runs once per task's shard of its
export, one shard after the other ([reference scorers](#reference-scorers)).

## Benchmarks (`linecaster.benchmark/5`)

A benchmark definition is a YAML file in the evaluation's repository:

| Field | Holds |
|---|---|
| `schema` | `linecaster.benchmark/5` (`/1` to `/4` are read, upgraded: [older formats](#older-benchmark-formats)) |
| `id`, `edition`, `description` | its name and edition (the evaluation's own versioning), and what it is for |
| `dataset` | the ground truth: `repo@revision`, the transcription's name, the importer |
| `pages` | the page set: a list of page ids, or a sample rule (`linecaster.data.sample`: seed, items, pages per item, pages, and `stratify`, `per_stratum`, `splits`, `split`, `strata`) applied to the ground truth when no ids are listed, and its `sha256` (of the sorted page ids, one per line). Where the rule reads the page profile: `profile_language` (the language that holds where a page records none; part of the hash) and, with strata rules, `stratum_counts` (per stratum `name`, `listed`, `selected`) and `no_stratum` (descriptions of the page set, not part of the hash) |
| `supports` | what the ground truth has: `roles` (a list), `boxes`, `reading_order`, `notes`, `continuations` |
| `policy` | the rendering policy both sides are rendered with |
| `scoring` | a [scoring recipe](#scoring-recipes), by id: its measures with its pooling, and its texts, lanes and matching where the file names none |
| `measures` | the [measures](#scorers) in place of `scoring`: name → `scorer` (an exact scorer id), `pooling` (`micro` or `macro`, [aggregation](#aggregation)), and optionally the measure's own `texts` and `lanes` in place of the benchmark's (not for the `formula`, `order` and `page` slots): `cer: {scorer: ocrd-cer, pooling: micro}`. A name is lowercase letters, digits and underscores, starting with a letter; a scorer is named once, without an edition |
| `summaries` | the [summaries of a page](#summaries-of-a-page) besides the measures' rows: `role_words`, `confusion`; none by default |
| `texts`, `lanes` | which [scored texts](#rendering-both-sides) and lanes are scored: both required unless the scoring recipe names them (`texts: [full, body]`, `lanes: [diplomatic]`). Each is scored once, whatever number of measures compare it; a text whose `slots` leave out a measure's slot is refused |
| `output` | the output strategy both texts are written with (`literal` by default) |
| `elements` | how elements are cut and matched: `matching` (a matching by id, required when a measure of the `element`, `table`, `formula` or `order` slot is named, unless the scoring recipe names it), `lane`, `tables` (`data` or `all`), `containment`, `short`, `ngram`, `candidates`, `stop`, `max_cells` ([elements](#elements)); part of the hash when such a measure is named |
| `bootstrap` | `over` (required: `items` or `clusters`), `cluster` (with `clusters`: the page value whose pages are drawn together), `seed`, `resamples`, `level` |
| `strata` | dimensions to report rates by ([strata](#strata)) |

A benchmark names `scoring` or `measures`, one of the two: a file with neither or with both is refused, and the
error lists the scoring recipes and the scorers. An unknown scorer id is refused (the ids of earlier releases too), as
are two measures whose rates would get one name. A measure of the `order` slot is refused where
`supports.reading_order` is false, `role_words` without `supports.roles`, `confusion` without `supports.boxes`.

**The hash** (`Benchmark.sha256`) covers the benchmark's functional content: everything but `description` and the
page set's counts, with each measure's name, its scorer's hash and its pooling, the hash of each scored text, lane and
matching and of the output strategy. A release that changes what one of them does changes the benchmark's hash, so
two evidence records with the same benchmark hash were scored the same way. `Benchmark.sha256_4` is the hash the same
definition has as a `benchmark/4`, where that format can say it (every measure `micro`, the bootstrap over items, no
measure's own texts or lanes, and the texts and matching that format scored with: `TEXTS_0_19`, `MATCHING_0_19`), and
`None` otherwise: evidence records of both formats compare by it ([evidence](#evidence-linecasterevidence5)).

### Older benchmark formats

`linecaster.evaluation.benchmark.read_benchmark` reads `linecaster.benchmark/1` to `/4` as `benchmark/5`, with a
warning (`BenchmarkWarning`). A `/4` file is read naming what that format left to linecaster (`upgrade_benchmark_4`):
each measure pooled `micro`, the texts `full` and `body` where it names none (or its scoring recipe's), the matching
`ngram-containment` and the bootstrap over `items`; its `sha256` is another than the one it had, which is its
`sha256_4`. `/1` to `/3` are read as `/4` first. A `/3` file's `scorers`, or the scorers of the scoring recipe it names, are scorers of
0.18: each is read as the scorer that computes the same numbers now, under the measure that keeps its rates' names
(`SCORERS_0_18`):

| Scorer of 0.18 | Read as (measure: scorer) |
|---|---|
| `cer`, `cer-codepoint`, `bag-of-words` | `cer: ocrd-cer`, `cer_codepoint: ocrd-cer-codepoint`, `bag_of_words: ocrd-bag-of-words` |
| `element-cer`, `ned` | `element_cer: ocrd-cer-element`, `element_ned: omnidocbench-edit-element` |
| `teds`, `teds-structure` | `teds: pubtabnet-teds`, `teds_s: pubtabnet-teds-structure` |
| `formula-cer`, `formula-ned` | `formula_cer: ocrd-cer-formula`, `formula_ned: omnidocbench-edit-formula` |
| `order-edit`, `order-kendall` | `order_edit: omnidocbench-edit-order`, `order_kendall: kendall-tau-order` |
| `dinglehopper-cer`, `dinglehopper-wer` | `dinglehopper_cer: ocrd-cer-dinglehopper`, `dinglehopper_wer: ocrd-wer-dinglehopper` |
| `omnidocbench`, `omnidocbench-cdm` | `omnidocbench: omnidocbench-suite`, `omnidocbench_formula: omnidocbench-cdm-suite` |
| `recall`, `over-extraction` | `recall: bhl-ocr-eval-recall`, `over_extraction: bhl-ocr-eval-over-extraction` |

A `/3` file's scoring recipe of 0.18 is read as its measures with its texts and lanes. A `/1` file is read with its
lanes by today's names and the unit `codepoint`. The fields `metrics`, `unit` and `words` of `/1` and `/2` become
measures and summaries (`upgrade_benchmark_2`, `METRIC_SCORERS`, then the table above):

| Metric of the older format | Read as |
|---|---|
| `cer` | the measure `cer: ocrd-cer`; `cer_codepoint: ocrd-cer-codepoint` where `unit` is `codepoint` |
| `token_recall`, `over_extraction` | `bag_of_words: ocrd-bag-of-words` |
| `elements` | `element_cer: ocrd-cer-element`, `element_ned: omnidocbench-edit-element` |
| `tables` | `teds: pubtabnet-teds`, `teds_s: pubtabnet-teds-structure` |
| `formulas` | `formula_cer: ocrd-cer-formula`, `formula_ned: omnidocbench-edit-formula` |
| `reading_order` | `order_kendall: kendall-tau-order`, `order_edit: omnidocbench-edit-order` |
| `role_words`, `confusion` | the summaries of the same names |

A file that names no `metrics` is read with `cer`, `token_recall`, `over_extraction`, `elements`, `tables`,
`formulas`, and `reading_order` where the ground truth supports it. The reader warns (`BenchmarkWarning`) where the
result differs from what the file asked for:

- `ocrd-bag-of-words` reports the rate `bag_of_words`; the word counts behind `token_recall` and `over_extraction` are in
  its rows (`words_both / words_true`, `(words_output - words_both) / words_output`);
- the scorers of tables report no share of tables found; a table's row says whether it was output as a table
  (`as_table`);
- with `unit: codepoint`, only `ocrd-cer-codepoint` counts code points; the scorers of elements, tables and formulas count
  grapheme clusters;
- with a tokenizer other than `uax29`, `ocrd-bag-of-words` cuts words by UAX #29.

## Evidence (`linecaster.evidence/5`)

One measurement per file, kept by the evaluation:

| Field | Holds |
|---|---|
| `schema` | `linecaster.evidence/5` |
| `preset` or `recipe` | what was measured, by id (the run record has its hash) |
| `source` | `own-run`, `card-claim`, `vendor-benchmark` |
| `run` | `uri` (the run folder), `run_id`, `pipeline_sha256`, `record_sha256` (of `run.yaml`) |
| `benchmark` | `id@edition`, its `sha256` and its `sha256_4` (where it has one, [benchmarks](#benchmarks-linecasterbenchmark5)) |
| `scoring` | `policy`, `output`, each of `texts` and `lanes` by id and `sha256`; each of `measures` by `name`, its scorer's `id`, the scorer's `sha256`, its `pooling`, and its own `texts` and `lanes` where it has them; `words` (with the summary `role_words`: the tokenizer of the role words and the version of the word rules); `elements` (where a measure of the `element`, `table`, `formula` or `order` slot is named: the version of the rules that cut elements, `linecaster.evaluation.ELEMENTS_VERSION`, the `matching` and the matching lane, each by id and `sha256`); `illegible` (the rule for a U+FFFD of the ground truth, `linecaster.evaluation.illegible.STATEMENT`); `aggregation` (`interval: percentile-bootstrap`, `over`: `items` or `clusters`, and the `cluster`); `software` (the versions of the libraries the scoring's numbers depend on: `regex`, `rapidfuzz`, `uniseg`); `scorer` (the linecaster that scored, version and commit) |
| `metrics` | name → `{value, lo, hi, n}`: every rate of every measure under its [name](#values-and-rates) (`cer_full_diplomatic`, `cer_normalized_full_diplomatic`, `teds_body_reading`, `order_edit`), and with the summary `role_words` `role_precision_<role>` and `role_recall_<role>` |
| `slices` | slice → `{definition, pages, metrics}`: the rates of the measures of the `text` slot on the pages whose ground truth has data tables (`tables`, `linecaster.evaluation.tables`), formulas (`formulas`), or neither (`plain`); `linecaster.evaluation.slices` |
| `strata` | dimension → value → `{pages, elements, metrics}` ([strata](#strata)) |
| `hardware` | `gpu` (model and count), `driver`, `cuda`, `cpu`, from the run record |
| `software` | the server's version (vLLM, ...), the engine packages' versions |
| `date`, `notes` | |

Older records stay readable, upgraded when read: `/4` naming what 0.19 scored with (the texts its rates name, else
those of the 0.19 scoring recipe whose measures it has, `full` for `omnidocbench-suite` and `omnidocbench-suite-cdm`,
else `full` and `body`; each measure `micro`; the matching `ngram-containment` where it names elements; the bootstrap over
items; `sha256_4` its benchmark hash); `/3` with its scorers of 0.18 as measures (the table of
[older benchmark formats](#older-benchmark-formats)) and their recorded hashes, its `unit` dropped; `/2` and `/1`
with their lanes by today's names, marked not comparable where a hash is missing. `linecaster evidence check`
validates a file of any version, and `linecaster evidence compare` puts evidence records side by side, only those
scored the same way (benchmark, policy, output strategy, texts, lanes, measures by name, scorer hash, main rate and
pooling in any order, word rules, element cutting and matching, the illegible character's rule, the aggregation, and
the versions of `regex`, `rapidfuzz` and `uniseg`, which decide the numbers). Two records that both state a
`sha256_4` compare by it, so a record of 0.19 and one of 0.20 that scored alike are comparable; the texts are then
not compared again, since that hash covers them. A record of 0.18 is not comparable with one of 0.19: it states
no illegible character's rule, no aggregation and no library versions, and `ocrd-cer`'s hash differs from `cer`'s.
A record of this format that names a scorer id of 0.18 is refused.

A scoring summarizes only the score records its benchmark's measures produce: a row of a measure computed by another
scorer, or by the same scorer with another hash (another release's entry), is refused with a request to score
again, and so are page measures of a folder whose rows another scorer computed. A benchmark refuses measures whose
columns collide (`cer` and a measure named `cer_full_diplomatic`) or take a name of the columns a scoring writes
besides them (`role_precision_…`, `role_recall_…`, `furniture_written_…`, `…_neutral_…`).

## Export to OmniDocBench (`linecaster ground-truth export omnidocbench`)

linecaster copies no external benchmark's code: it writes a ground truth and a run in the benchmark's formats, and the
benchmark's own evaluation scores them. For OmniDocBench (opendatalab/OmniDocBench, its end-to-end evaluation) there
are two routes on the same export:

- **As a scorer.** A benchmark that names the scorer [`omnidocbench-suite`](../catalog/scorers/omnidocbench-suite.md), or the
  scoring recipe [`omnidocbench-suite`](../catalog/recipes/omnidocbench-suite.md) (with formulas by CDM:
  [`omnidocbench-cdm-suite`](../catalog/scorers/omnidocbench-cdm-suite.md),
  [`omnidocbench-suite-cdm`](../catalog/recipes/omnidocbench-suite-cdm.md)), has `linecaster score` write the
  export to `OUT/prepared/omnidocbench/`, run the suite at the commit the entry pins in the environment of the
  scorer package `linecaster-omnidocbench`, and read its scores back as one row per page
  ([reference scorers](#reference-scorers)). The suite's rates are named `omnidocbench_*`.
- **By hand.** The command below writes the export, and the suite's owners' own command scores it, where and how
  they run it:

    linecaster ground-truth export omnidocbench OUT --ground-truth TRUTH/pages --pages RUN/pages [--ids IDS] [--tables data] [--strategy nfc]

`OUT` holds `truth.json` (OmniDocBench's ground-truth JSON), `predictions/<page id>.md` (a page the run lacks or failed
on: an empty prediction), `export.yaml` (what was exported and with what) and a `README.md` naming OmniDocBench's own
command; OmniDocBench runs in an environment of its own (Python before 3.12). The scorer's export takes the
benchmark's `elements.tables` as `--tables` and its output strategy, where it is not `literal`, as `--strategy`.

**The formats** (`linecaster.evaluation.omnidocbench`): the ground truth's regions in reading order become its
elements, their roles its categories (paragraphs `text_component`, headings `title`, running heads and feet `header`
and `footer`, page numbers `page_number`, footnotes `page_footnote`, captions `figure_caption`, tables `table` with
their HTML, formula regions `equation_isolated`); a line a formula fills (an equation number may follow) is its own
`equation_isolated`, an inline formula stays in its text as `$…$`. No boxes are written: OmniDocBench scores by
text and order. A run's page is Markdown: components in reading order, a heading `#` at its level, tables as HTML,
formula regions `$$…$$`; a transcription without regions (a VLM's completion) as the model wrote it. Pages carry
the attributes `tables` (data tables) and `formulas` (`yes`/`no`, the [slices](#aggregation)) and every scheme the
ground truth records on the page itself (a classification of the page: a tagger's `degraded`, the page's
`language`), the scheme as the attribute and the page's value for it. OmniDocBench groups its page results by them,
and its `filter` selects pages by one (`filter: {degraded: "no"}` in its config's `ground_truth`).

**Which tables are tables** (`--tables`, default `data`; `linecaster.evaluation.tables`), in the ground truth: a table is
`data` (printed as a table: at least two rows and two columns of filled cells, text or numbers alike), `contents` (a
table of contents or an index laid out as a table: entries with page, chapter or section references, the references
rising or the entries in alphabetical order) or `layout` (one row, one column or one cell, one column in practice, a
brace grouping lines). Only data tables are written as tables; the others are their text. `--tables all` writes every
table as a table. A prediction's tables are all written as tables, whatever their kind: the ground truth's kinds
decide which tables are scored, and OmniDocBench pairs any of the prediction's tables with them. `--strategy` applies an output strategy to every text of both sides (`nfc` puts both in one form).

**What OmniDocBench measures** (at ae0617a6, the commit its scorers pin): its text score keeps only letters, digits and CJK ideographs (`\w`), so
combining marks (Devanagari vowel signs, Arabic vowel marks, Hebrew points, Thai vowels), punctuation and spaces are
not compared, and nothing is put in NFC; predicted text that matches no ground-truth element and predicted tables that
match no ground-truth table are not counted; captions and footnotes are matched but not scored; its "overall" needs
its formula metric CDM (TeX Live) and pages with tables and formulas. Its reading-order distance is not 0 for a page
against itself where its matching splits or merges components. Its results are another view than those of the
scorers that compare what linecaster prepares: the suite matches and normalizes by its own rules and uses no lane.
For scripts with combining marks, a scorer that counts grapheme clusters in a lane that keeps the marks is the
measure.

## Checking a ground truth (`linecaster ground-truth check`)

    linecaster ground-truth check TRUTH [--transcription ground_truth] [--ids FILE] [--json OUT]

reads a ground truth's page records (a folder, local or fsspec; JSON Lines, gzipped or not, or Parquet) and reports,
per page and in total (`linecaster.evaluation.truth`: `check_page`, `check`, `render`):

| Reported | Is |
|---|---|
| `lines`, `lines_with_text`, `empty_lines` | the lines, those whose reading has text, those without (no reading, or an empty one) |
| `regions`, `regions_with_box`, `boxes_outside` | the regions, those with a box, and the zones whose box lies outside the image (by more than half a pixel; the source's image size, else the page image's; none without a size) |
| `reading_order`, `unranked_regions`, `unranked_lines` | `none`, `partial` or `complete`: every region and line ranked (by an order of regions, a region's lines with it; by an order of lines, each line) |
| `conventions`, `unmapped` | the conventions its importer applied, with their hash, and what no rule of them handled (the importer's `unmapped` measurement) |
| `characters`, `illegible_characters` | the readings' characters (code points) and those with `status` `illegible` (a span, a word or a line); in total their share |
| `language`, `script`, `direction`; `languages`, `scripts`, `directions` | the value recorded on the page (`Transcription.language("")`, ...), and every value recorded anywhere on it; in total the pages without one |
| `roles`, `statuses` | the regions' content roles and the statuses, with counts |
| `tables`, `table_kinds`, `formulas` | tables with cells by kind (`linecaster.evaluation.tables`: `data`, `contents`, `layout`); formulas of regions and inline (of a span) |
| `notes`, `continuations` | note regions (footnotes, endnotes) and `note_of` links; `continues` links |
| `normalized` | the normalizations the source declares it embodies |

In total also the pages whose texts are the same (whitespace aside: `duplicates`) and what the ground truth supports
(below). The text report names at most ten pages of each problem; `--json` writes everything
(`linecaster.truth-check/1`). A check changes nothing: what it finds is fixed in the source or its import.

## Truth checks (`linecaster ground-truth check --checks`)

    linecaster ground-truth check TRUTH --checks ID|FILE.yaml [--reference NAME] [--findings OUT.parquet]
        [--signals OUT.parquet] [--transcription ground_truth] [--ids FILE]

A ground truth made by people can be wrong where no scorer sees it: the transcription of a neighbouring page, a page
whose transcription covers only part of what is printed (an article transcribed alone, text inside a picture left
in the picture), a table or formula on one side only, a template the import did not expand. The **truth checks**
of a **check set** ([catalog](catalog.md#check-set-checksidyaml)) find such pages
(`linecaster.evaluation.checks`). They run in two stages:

1. **The model stage** (a pipeline): the `Tagger` with a decision tagger's preset on the ground truth's
   transcription, such as `ocr-decision-0.8b-truth` (`Tagger("ocr-decision-0.8b-truth", transcription="ground_truth",
   options={"endpoint": ...})`), which records the decision model's classifications and, in its raw output, each
   probability of yes. The ground truth's text is not changed: the tags are a model's annotations beside the
   people's.
2. **The checks** (this command, no model): each page's **signals** computed once, and every check's bounds tested
   on them.

| Signal | Is |
|---|---|
| `model.<scheme>` | the decision tagger's probability of yes for the scheme (the raw output of the last annotator of the set's `tagger.engine`, at its `revision` if the set names one) |
| `truth.words`, `truth.characters` | the ground truth's text (`Transcription.text`): its words (below) and characters |
| `truth.pictures`, `truth.tables` | picture and chart regions a rendering shows; tables with cells |
| `truth.data_tables`, `truth.formulas`, `truth.picture_only`, `truth.blank` | as the [page profile](#the-page-profile) counts them (the last two 1 or 0) |
| `reference.words`, `reference.shared` | the reference transcription's words; the words both share (multisets) |
| `reference.coverage`, `reference.precision` | shared over the reference's words; shared over the ground truth's words |
| `reference.missing`, `reference.missing_real` | the reference's words the ground truth lacks; those of them that match the set's `real_word` |
| `pattern.<name>` | the matches of the set's pattern in the ground truth's text outside its formulas (`$LaTeX$`, whose braces are not markup) |
| `removed.<name>` | the matches of the set's pattern in the text of the lines a rendering leaves out (what the source's conventions removed) |
| `item.first`, `item.last`, `item.edge` | the page is the first, the last, either of its item's ground-truth pages by sequence (1 or 0) |

Words are maximal runs of letters and digits (Unicode), casefolded; the ground truth's outside HTML tags and LaTeX
commands (the markup its text writes for tables and formulas; their cells' and symbols' letters and digits stay
words), the reference's all of them. The reference is another reading of the same
page, the check set's `reference` (`--reference` names another): the OCR delivered with the page reads a page it
transcribed well with most of the ground truth's words, so a block of its words missing from the ground truth is
text the ground truth lacks, and a ground truth that shares few of its words is likely of another page. An item's
extent is that of the pages read (all of them, also with `--ids`); `run_checks(..., item_extents=)` takes another.

A page lacking a signal a check names (no tagger's answer, no reference) is not checked by it and counted as
unchecked. A check whose bounds all hold gives a **finding**: the page and its item, the check, what it finds
(`non_corresponding`, `partial`, `structure`, `markup`), the action (`review`: flag for a person; `exclude`: leave
out of what is built on the ground truth), the reason, the score (the check's `score` signal) and the check's hash.
The command prints, per check, the pages checked, unchecked and found, and the pages found by any check; with
`--findings` it writes them, one row each (`linecaster.truth-findings/1`), with `--signals` every page's signals
(`linecaster.truth-signals/1`), for setting thresholds. Both files' metadata name the check set, its hash, each
check's hash and the linecaster that wrote them. A check changes nothing: a downstream project decides what its
findings do, by the actions of its own check set.

## Benchmark definitions from the data (`linecaster benchmark init`)

    linecaster benchmark init TRUTH OUT.yaml (--scoring RECIPE | --measure NAME=ID ...) [--id ID]
        [--transcription ground_truth] [--dataset REPO@REVISION] [--importer IMPORTER] [--sample N] [--sample-items M] [--sample-per-item K] [--seed S]
        [--stratify SCHEME] [--per-stratum K] [--split NAME:FRACTION ...] [--in-split NAME]
        [--strata FILE.yaml] [--profile-language TAG]

writes a `linecaster.benchmark/5` definition, validated, of the ground truth's pages (`linecaster.evaluation.truth.benchmark`):

- `scoring`: the scoring recipe `--scoring` names (`ocrd-pubtabnet-omnidocbench`, the standard one); or `measures`:
  the measures `--measure` names, each a name and an exact scorer id (`--measure cer=ocrd-cer`, repeatable), written
  with `pooling: micro`. One of
  the two is needed: there are no default measures, and the command refuses without, listing the scoring recipes and
  the scorers (`linecaster scorers list` shows them too). It also refuses a measure the ground truth does not
  support, such as one of the `order` slot on a ground truth that orders no blocks;
- `pages`: the page ids, sorted, with their `sha256`; every page, or the sample's (a sample rule, below), and then the
  rule too (`pages.rule`);
- `supports` from the data, as `truth check` finds it: `roles` every content role a region has, `boxes` where every
  region has a box, `reading_order` where every page is ordered (partly or completely), `notes` where a note region or
  link is, `continuations` where a `continues` link is;
- `dataset`: `--dataset`, else the one the sources name (all pages one); `importer`: `--importer`, else the import
  annotator's preset or engine, else the source's format;
- `texts` and `lanes`: `full` and `body`, `diplomatic` and `reading` with `--measure`, and `elements.matching:
  ngram-containment` where a measure compares elements; with `--scoring` the recipe's texts, lanes and matching hold
  and the file names none;
- `bootstrap`: `over: items`. Every choice the format requires is written out, so the file shows what to review.
  With `--stratify`, its scheme as the benchmark's `strata`; the other fields their defaults;
- with `--strata` (a YAML file: a list of strata rules, or a mapping with the list under `strata`): the rules in
  `pages.rule`, each stratum's pages in the ground truth and in the page set (`pages.stratum_counts`), the pages in
  no stratum (`pages.no_stratum`), `--profile-language` as `pages.profile_language`, and `stratum` as the
  benchmark's `strata`. `--strata` takes the place of `--stratify`, `--per-stratum` and `--sample`.

Comment lines above it say where it was made from, the summaries the data supports (`role_words` with roles,
`confusion` with boxes), that measures of the `order` slot cannot be named where the ground truth orders no blocks,
and, for each script recorded (a `script`, else the script subtag of a `language`: `zh-Hans`), what the lanes and
the scorers do with it: a script written without spaces is cut into words by Unicode's word boundaries; a script
whose letters take combining marks is counted by grapheme cluster by `ocrd-cer` and by code point, each mark apart, by
`ocrd-cer-codepoint`; a right-to-left script is compared in the order stored. The definition is the evaluation's to edit
and keep.

## Checking scorers (`linecaster scorers check`)

Two checks say whether a scorer can be relied on. Neither replaces the test an entry names (`implementation.test`),
which shows an optimization equal to the outside code or a definition right on its source's worked examples.

**The scorer API** (`linecaster.testing.check_scorer(scorer_id, scorer=None)`): the scorer of a catalog entry
scores a small sample comparison of its slot (`sample_comparison`). The check fails unless the class fills the
entry's slot, two calls on one comparison give the same result, the values are a mapping of names to numbers, flags
or strings (a scorer of the `element` slot: one mapping per segment), every value a rate of the entry names is a
number in every row, and no rate's denominator is zero on the sample. It returns what the scorer scored. Without
`scorer` it builds the entry's class, which runs in the scoring process; a scorer package's test passes its own class built with the
entry's settings.

**The behavior on a ground truth:**

    linecaster scorers check --scorer ID ... --ground-truth TRUTH --benchmark FILE [--pages 50] [--seed 42] [--json OUT]

scores at most `--pages` pages of the benchmark's page set with the scorers named, in place of the benchmark's own
measures (each under the measure the benchmark binds it to, else under its id with underscores), under its texts,
lanes, policy and matching (`linecaster.testing.scorers.behavior`). The run is made from the ground
truth itself:

| Output | Is | Expected |
|---|---|---|
| `identical` | the ground truth's records as the output | every rate at its best value: 0 where lower is better, 1 where higher is |
| `digits` | a share of the digits changed, in lines and table cells | nothing: the report says how far each rate moved |
| `rewritten` | every table's cells stored in another order with other spacing: the same table written another way | every rate as for `identical` |
| `page_left_out` | the first page missing from the run | a rate worsens, or the run is not eligible |
| `dots` | a paragraph of 2,000 dots appended to each page | nothing: the report names the rates that see it, so that one knows in which lanes a run of filler shows |
| `as_text` | the ground truth written as text (Markdown: a heading as `#`, a table as HTML, a display formula in `$$`; no regions), as a model that returns text writes a page | the rates of tables, formulas and the reading order at their best value; those of texts and elements are reported (a text's lines are elements of their own there, and markup counts in a lane that keeps it) |
| `table_compact`, `table_pretty`, `table_header`, `table_pipe` | that text with every table as compact HTML, as HTML with a tag a line, with its first row in `thead` as `th`, and as a pipe table | the tables' rates the same in all four |
| `formula_dollars`, `formula_brackets`, `formula_dollar`, `formula_parentheses` | that text with every display formula in `$$…$$`, `\[…\]`, `$…$` and `\(…\)` | the rates of formulas and elements the same in all four |

The command prints each rate on these outputs and the expectations that did not hold, and `--json` writes the
report (`linecaster.scorer-check/1`: the scorers with their hashes, the pages, the seed, the rates of each output).
Nothing is judged beyond those expectations: the report is the evaluation's to keep.

**Equality with the outside code** is tested where that code can run. Each entry names its test
(`implementation.test`), and each test also pins every difference the entry states (`implementation.differs`):

| Test | Runs | Shows |
|---|---|---|
| `scorers/dinglehopper/tests/` | in the scorer package's environment: `uv run tests/test_dinglehopper_scorers.py` | `ocrd-cer` and `ocrd-cer-dinglehopper` alike on the package's fixtures (not held equal: `ocrd-cer` is tied to the specification) |
| `tests/test_scorer_references.py` | a uv script with the outside libraries (jiwer, the OmniDocBench suite's Levenshtein function, SciPy): `uv run tests/test_scorer_references.py`; skipped in the core environment | `ocrd-cer-codepoint` equal to jiwer's character alignment; `omnidocbench-edit-element`, `omnidocbench-edit-formula` and `omnidocbench-edit-order` equal to the edit distance the suite calls; `kendall-tau-order` equal to half of one minus a statistics library's tau where the output ties nothing |
| `tests/test_teds_reference.py` | a uv script with the reference's own dependencies: `uv run tests/test_teds_reference.py` | `pubtabnet-teds` and `pubtabnet-teds-structure` equal to the TEDS paper's code (PubTabNet's `src/metric.py`, downloaded at test time and checked by its hash, never copied into the repository) |
| `tests/evaluation/test_scorers.py` | in the core environment, with the other tests | `ocrd-cer-element` and `ocrd-cer-formula` equal to `ocrd-cer`; `ocrd-bag-of-words` on the worked example of its specification; `ocrd-wer`'s counts and both rates on cases computed by hand (the specification gives no example) |

## Samples: strata and splits (`linecaster.data.sample`)

The sample rule (`linecaster.sample/1`) takes three optional parts; a rule without them selects, and is written and
hashed, as before:

- **splits**: named fractions of the items (`--split test:0.2 --split train:0.8`, `SampleRule(splits=..., split=...)`).
  An item is in the split where `H(f"split\t{seed}\t{item_id}") / 2**64` falls among the fractions' running sums, in
  their order: every page of an item in one split, the same split whatever else is listed, another split for another
  seed (`split_of`). A sample takes one split (`split`; `--in-split`, else the first named) and the rule's limits
  within it.
- **strata**: a page value (`stratify`) the caller supplies per page (`select(..., strata=...)`: a mapping of page ids
  or a function of the item and page id; `linecaster.evaluation.truth.page_values`: a scheme recorded on the page,
  `metadata.<key>`, `source.<field>`), each value's pages a stratum sampled apart by the rule: `per_stratum` pages
  of each, or `pages` shared in proportion to the strata's pages (largest remainders, ties by the value), or the
  rule's `items` and `per_item` in each. The strata's pages together come in the order of the rule's hashes; a page
  without a value is in the stratum `""`. A stratified sample reads the whole listing.
- **strata rules** (`strata`, in place of `stratify`, `per_stratum` and `pages`): an ordered list of
  `{name, where, take}` over each page's profile, which the caller supplies (`select(..., profiles=...)`: a mapping
  of page ids or a function of the item and page id; the [page profile](#the-page-profile)).

      strata:                                  # the first rule a page meets is its stratum
        - {name: blank,      where: {blank: true},                       take: all}
        - {name: formula,    where: {formulas: {min: 1}},                take: all}
        - {name: data-table, where: {data_tables: {min: 1}},             take: all}
        - {name: scripts,    where: {other_script_characters: {min: 5}}, take: all}
        - {name: numeric,    where: {digit_share: {min: 0.2}},           take: 500}
        - {name: other,      where: {},                                  take: 4000}

  A condition is `true` or `false`, or `{min, max}` (from `min`, inclusive, to under `max`; either may be left out);
  every condition of a rule must hold, `where: {}` holds for every page, and a dimension without a value meets no
  condition. There is no expression language. A page that meets no rule is in no stratum and is not sampled. Each
  stratum is sampled apart by the rule's hashes with `take` as its number of pages (`all`: every page), `items`
  and `per_item` applying inside each stratum, so a stratum's sample with a smaller `take` is the first pages of
  one with a larger and leaves the other strata's pages where they are. The strata's pages together come in the
  order of the rule's hashes. `stratum_of(rule, profile)` names a page's stratum.

All are recorded in the rule (`stratify`, `per_stratum`, `splits`, `split`, `strata`), and a sample's record
(`Sample.record()`) names the split hash (`split_hash`) where splits were used and, with strata rules, each
stratum's pages in the listing and in the sample (`stratum_counts`: `name`, `listed`, `selected`) and the listing's
pages in no stratum (`no_stratum`). A stratum's sampling weight is `listed / selected`.

## Publishing a ground truth (`linecaster ground-truth publish`)

    linecaster ground-truth publish TRUTH OUT [--transcription ground_truth] [--images FOLDER | --no-images]
        [--split NAME:FRACTION ...] [--seed S] [--license LICENSE] [--name NAME] [--shard-pages 1000]

writes a ground truth's page records as a dataset the Hugging Face Hub reads (`linecaster.evaluation.publish`):
`OUT/data/<split>-<n>-of-<m>.parquet`, one row per page, and a dataset card, `OUT/README.md`.

| Column | Holds |
|---|---|
| `id`, `item_id` | the page's ids |
| `image` | the page image (the Hub's `Image` feature: `bytes`, `path`): from `--images` (the file of the image's name, else of the page id), else read from the record's `image.uri`; none where it is not found |
| `text` | the transcription's literal text, as laid out (`Transcription.text`) |
| `language`, `script` | the values recorded on the page |
| `page` | the page record as JSON (`linecaster.page/N`) |

The card's front matter has the license the records record (an extension field or metadata key `<ns>__license`;
several: `other`), else `--license`, else `other`; the languages recorded (their primary subtags); the task category
`image-to-text`; the size category; and the splits as data files (by item, as above; default every page in
`train`). Its body lists the sources (`source.dataset` with page counts), the conventions with their hashes, the
languages, scripts and directions recorded with page counts, what the ground truth supports, the normalizations it
embodies (`source.normalized`), the counts, the splits, the columns, and the linecaster that wrote it.

## Run records

A run record (`OUT/run.yaml`) carries what evidence names: `run_id` (stamped on every annotator the run adds),
`pipeline_sha256`, the recipe and every catalog entry the run used with its settings and hash (`catalog`: presets,
policy, conventions, the strategies its texts were written by), `hardware` (GPU model and count, driver, CUDA, CPU)
and the software versions.
