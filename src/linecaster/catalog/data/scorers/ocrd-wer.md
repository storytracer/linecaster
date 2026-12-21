# ocrd-wer

Word error rate in words, by linecaster's own alignment (`rapidfuzz`).

- **Values of a row:** `s`, `d`, `i` (words substituted, deleted, inserted), `h` (words correct), `n` (the
  reference's words without illegible ones).
- **Rates:** `wer` = (s + d + i) / n, the main rate (a benchmark's measure `wer` names it `wer`), and `normalized`
  = (s + d + i) / (s + d + i + h), the formula the specification gives (named `wer_normalized`), which stays
  between 0 and 1; the counts summed over the pages first.
- **Defined by** OCR-D's evaluation specification: the Levenshtein distance in words, as its CER is in characters.
- **Decided here**, where the specification leaves it open: the main rate divides by the reference's words, as
  word error rates conventionally do; the words are Unicode's (UAX #29) with a letter, mark or digit, as
  `ocrd-bag-of-words` cuts them, so `e-mail` is two words where the specification's whitespace runs would make it
  one; a word of the ground truth with an illegible character (U+FFFD) counts neither as an error nor in the length.
- **Beside it:** `ocrd-wer-dinglehopper` runs dinglehopper's word error rate itself; the two are not held equal.
