# cer

Character error rate in grapheme clusters, by linecaster's own alignment (`rapidfuzz`).

- **Values of a row:** `s`, `d`, `i` (substitutions, deletions, insertions), `h` (hits), `n` (the reference's
  length without illegible characters).
- **Rate:** `cer` = (s + d + i) / n, the counts summed over the pages first.
- **Equal to** `dinglehopper-cer` on two strings without U+FFFD in the reference that are NFC already
  (`linecaster.testing.check_scorer`).
- **Differs:** an illegible character of the ground truth (U+FFFD) counts neither as an error nor in the length. No
  output can be required to have it.
