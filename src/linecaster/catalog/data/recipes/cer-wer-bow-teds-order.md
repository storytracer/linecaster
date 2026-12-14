# cer-wer-bow-teds-order

A scoring for printed historical text: how many characters are wrong, how many words, whether the words are there
whatever their order, how well tables came out, and whether the reading order is the ground truth's.

- **`cer`** counts characters in grapheme clusters and leaves a character the ground truth marks illegible out of
  the count; **`dinglehopper-wer`** is the word error rate as dinglehopper computes it, in its own environment.
- **`bag-of-words`** does not punish another reading order; **`order-edit`** measures it apart. The reading order
  needs a ground truth that orders its blocks: a benchmark on one that does not names its scorers one by one.
- **`teds`** and **`teds-structure`** score each ground-truth table against the output table matched to it; a table
  that was not output as a table scores 0.
- Both texts (`full`, `body`) in two lanes: `diplomatic` (as printed) and `reading` (case, punctuation and marks
  aside). A benchmark that names its own texts or lanes keeps them.
