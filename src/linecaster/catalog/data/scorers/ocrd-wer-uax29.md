# ocrd-wer-uax29

`ocrd-wer` with the words of `ocrd-bag-of-words`: Unicode's word boundaries (UAX #29), a word with a letter, mark
or digit. `e-mail` is two words here and one under `ocrd-wer`; punctuation is never a word.

- **Values and rates** as `ocrd-wer`'s: `wer` (main) and `normalized`.
- **For** a benchmark that reports a WER beside the bag-of-words error and wants both to count the same words.
- **Decided here** as for `ocrd-wer`: the conventional main rate, and a word of the ground truth with an illegible
  character (U+FFFD) counts neither as an error nor in the length.
