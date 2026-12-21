# ocrd-wer

Word error rate in words, by linecaster's own alignment (`rapidfuzz`).

- **Values of a row:** `s`, `d`, `i` (words substituted, deleted, inserted), `h` (words correct), `n` (the
  reference's words without illegible ones).
- **Rates:** `wer` = (s + d + i) / n, the main rate (a benchmark's measure `wer` names it `wer`), and `normalized`
  = (s + d + i) / (s + d + i + h), the formula the specification gives (named `wer_normalized`), which stays
  between 0 and 1; the counts summed over the pages first.
- **Defined by** OCR-D's evaluation specification: the Levenshtein distance in words, as its CER is in characters.
- **Words** are the specification's: the runs between whitespace without their leading and trailing punctuation
  (Unicode's general category P), so `e-mail` is one word and `world!` is `world`; a run of punctuation only is
  no word.
- **Decided here**, where the specification leaves it open: the main rate divides by the reference's words, as
  word error rates conventionally do; a word of the ground truth with an illegible character (U+FFFD) counts
  neither as an error nor in the length.
- **Beside it:** `ocrd-wer-uax29` cuts words as `ocrd-bag-of-words` does; `ocrd-wer-dinglehopper` runs
  dinglehopper's word error rate itself. None of them is held equal to another.
