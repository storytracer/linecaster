# ocrd-cer-dinglehopper

Character error rate by dinglehopper's own code (`character_error_rate_n` and `distance` on two strings), run in the
environment of the scorer package `linecaster-dinglehopper`.

- **Values of a row:** `distance` (the Levenshtein distance in extended grapheme clusters), `n_characters` (the
  reference's grapheme clusters; whitespace and line ends count, a CRLF as one), `cer` (dinglehopper's rate of the
  page: `distance / n_characters`).
- **Rate:** `dinglehopper_cer` = distance / n_characters, the counts summed over the pages first. It can exceed 1.
- **Normalization:** dinglehopper normalizes both strings to NFC and nothing else. The substitutions of its file
  readers (ligatures, Private Use Area characters, some punctuation; lines stripped) are not applied: the strings
  are the lane's.
- **An empty reference:** `n_characters` is 0, `distance` the output's length; `cer` is 0 for an empty output and
  `null` otherwise (dinglehopper returns infinity). The page adds its distance to the rate and nothing to the length.
