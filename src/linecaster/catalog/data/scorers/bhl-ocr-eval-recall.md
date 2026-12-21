# bhl-ocr-eval-recall

Word recall by the scoring code of a public OCR leaderboard, at the commit the entry pins, run by the scorer package
`linecaster-wordrecall`: how many of the words of the ground truth's body text are in the output, whatever their
order.

- **Values of a row** (one per page): `recall_matched` (the body's words found in the output, as multisets: a word
  counts as often as it occurs in both), `recall_reference` (the body's words; a word with a U+FFFD is no target and
  is left out) and `recall` (the page's own rate as the code gives it, rounded to four places; `null` for a body
  without words).
- **Rate:** `recall` = recall_matched / recall_reference, the counts summed over the pages first, as the code's own
  reports pool them. A page the run lacks or failed on has an empty output: it adds its body's words and finds none.
- **The code normalizes by itself, so the benchmark's lanes do not apply:** it puts both texts through its own
  reading normalization (NFKC, case folding, quotation marks and hyphens unified, a word divided at a line's end
  joined, a fixed set of markup removed), replaces punctuation with spaces and cuts words at whitespace. A text
  without spaces is one word per run, and a combining mark that NFKC leaves beside its letter (a Hebrew point, an
  Arabic vowel mark) divides its word.
- **The texts are linecaster's:** the page's body text of the ground truth and the run's full text, as linecaster
  renders them under the benchmark's rendering policy and writes them by its output strategy (the page slot's export
  `texts`), before any lane.
- **Not the leaderboard's published numbers:** the leaderboard puts each model's output through a post-processing
  of its own before it scores, which linecaster does not. The rate is the leaderboard's measure on linecaster's
  texts.
