# ocrd-bag-of-words

How far the output's words are from the reference's, whatever their order: a measure that does not punish another
reading order.

- **Values of a row:** `words_true`, `words_output` (the words of each text), `words_both` (those in both, as
  multisets), `words_differing` (those in one only: `words_true + words_output - 2 * words_both`).
- **Rate:** `bag_of_words` = words_differing / (words_true + words_output): 0 for the same words, 1 for no word in
  common.
- The three counts give the word recall (`words_both / words_true`) and the share of extra words
  (`(words_output - words_both) / words_output`) that linecaster reported before 0.16; they stay in the row.
