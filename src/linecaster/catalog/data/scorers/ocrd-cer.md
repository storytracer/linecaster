# ocrd-cer

Character error rate in grapheme clusters, by linecaster's own alignment (`rapidfuzz`).

- **Values of a row:** `s`, `d`, `i` (substitutions, deletions, insertions), `h` (hits), `n` (the reference's
  length without illegible characters).
- **Rates:** `cer` = (s + d + i) / n, the main rate (a benchmark's measure `cer` names it `cer`), and `normalized`
  = (s + d + i) / (s + d + i + h), the specification's normalized form (named `cer_normalized`), which stays
  between 0 and 1; the counts summed over the pages first.
- **Defined by** OCR-D's evaluation specification: a character is a grapheme cluster, the rate is the Levenshtein
  distance over the reference's length. The specification is what the measure is tied to and cited by, not a tool.
- **Decided here**, where the specification leaves it open: the clusters are cut by compiled code (`regex`'s
  `\X`, by the newer Unicode rule: a consonant stacked with a virama or coeng in Myanmar, Khmer and Balinese is one
  cluster with the consonant after it); an illegible character of the ground truth (U+FFFD) counts neither as an
  error nor in the length, since no output can be required to have it; neither text is normalized by the scorer.
- **Beside it:** `ocrd-cer-dinglehopper` runs dinglehopper itself. The two give the same counts on the scorer package's
  fixtures; they are not held equal, and differ in the three points above and in dinglehopper's NFC normalization.
