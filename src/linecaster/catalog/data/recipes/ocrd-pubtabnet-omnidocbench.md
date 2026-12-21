# ocrd-pubtabnet-omnidocbench

linecaster's standard scoring, named after the definitions it holds: OCR-D's evaluation specification for the text,
PubTabNet's TEDS for tables and OmniDocBench's edit distance for formulas. Nothing scores by it unless a benchmark
names it: a benchmark names this recipe, another one or its own measures.

- **`cer`** (`ocrd-cer`) counts characters in grapheme clusters, **`wer`** (`ocrd-wer`) words; each gives the
  conventional rate over the ground truth's length and, as `cer_normalized` and `wer_normalized`, the
  specification's normalized form. A character or word the ground truth marks illegible is left out of the count.
- **`bag_of_words`** (`ocrd-bag-of-words`) does not punish another reading order.
- **`teds`** and **`teds_s`** (`pubtabnet-teds`, `pubtabnet-teds-structure`) score each ground-truth table against
  the output table matched to it; a table that was not output as a table scores 0.
- **`formula_ned`** (`omnidocbench-edit-formula`) scores each ground-truth formula against the output formula
  matched to it, by OmniDocBench's normalized edit distance.
- Both texts (`full`, `body`) in two lanes: `diplomatic` (as printed) and `reading` (case, punctuation and marks
  aside). A benchmark that names its own texts or lanes keeps them.
