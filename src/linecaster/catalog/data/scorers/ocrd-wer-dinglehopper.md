# ocrd-wer-dinglehopper

Word error rate by dinglehopper's own code (`word_error_rate_n` on two strings, `distance` on their words), run in
the environment of the scorer package `linecaster-dinglehopper`.

- **Values of a row:** `word_distance` (the Levenshtein distance of the two sequences of words), `n_words` (the
  reference's words), `wer` (dinglehopper's rate of the page: `word_distance / n_words`).
- **Rate:** `dinglehopper_wer` = word_distance / n_words, the counts summed over the pages first. It can exceed 1.
- **Normalization:** dinglehopper normalizes both strings to NFC and nothing else. The substitutions of its file
  readers are not applied: the strings are the lane's.
- **Words:** the segments between Unicode's word boundaries (UAX #29, by `uniseg`), without those in which every
  character is punctuation, a symbol, a mark, a separator or a control or format character. Words are compared
  whole and with their case; punctuation inside a word stays (`3.14`, `can't`). Chinese ideographs, Hiragana and
  Thai are one word per character. Private Use Area characters count as letters; a U+FFFD is a symbol and divides a
  word.
- **A reference without words:** `n_words` is 0, `word_distance` the number of the output's words; `wer` is 0 for
  an output without words and `null` otherwise (dinglehopper returns infinity).
