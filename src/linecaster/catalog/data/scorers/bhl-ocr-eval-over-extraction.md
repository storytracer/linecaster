# bhl-ocr-eval-over-extraction

Over-extraction by the scoring code of a public OCR leaderboard, at the commit the entry pins, run by the scorer
package `linecaster-wordrecall`: how much of the output is words the page does not have.

- **Values of a row** (one per page): `over_extraction_extra` (the output's words that are not in the ground
  truth's full text, as multisets), `over_extraction_output` (the output's words) and `over_extraction` (the page's
  own rate as the code gives it, rounded to four places; 0 for an output without words).
- **Rate:** `over_extraction` = over_extraction_extra / over_extraction_output, the counts summed over the pages
  first, as the code's own reports pool them. A page the run lacks or failed on has an empty output and adds
  nothing.
- **The full text, not the body:** an output that also reads the page's header or number is not charged for it.
- **Illegible characters:** a ground-truth word with a U+FFFD takes one output word, otherwise unmatched, of the
  same length that agrees with it in every other character; that output word is then not extra.
- **The code normalizes by itself, so the benchmark's lanes do not apply:** it puts both texts through its own
  reading normalization (NFKC, case folding, quotation marks and hyphens unified, a word divided at a line's end
  joined, a fixed set of markup removed), replaces punctuation with spaces and cuts words at whitespace.
- **The texts are linecaster's:** the page's full text of the ground truth and of the run, as linecaster renders
  them under the benchmark's rendering policy and writes them by its output strategy (the page slot's export
  `texts`), before any lane.
- **Not the leaderboard's published numbers:** the leaderboard puts each model's output through a post-processing
  of its own before it scores, which linecaster does not. The rate is the leaderboard's measure on linecaster's
  texts.
