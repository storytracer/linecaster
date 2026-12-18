Six questions about a ground truth's page, answered by `davanstrien/ocr-decision-0.8b` (the model of
`ocr-decision-0.8b`) for the truth checks (`linecaster ground-truth check --checks`): what the
page holds (`blank`, `has_table`, `has_equation`, `has_figure`), asked of the page alone, and whether the
transcription holds text that is not printed on the page (`extra`) or lacks a block that is (`omission`), asked with
the transcription. A check set compares the first four with the structure the ground truth records and reads the
last two as they are.

- **The server is flide** (`api: systemone`), the server the model's card recommends: `flide serve --model
  davanstrien/ocr-decision-0.8b`. It encodes the page once for all of a request's questions and calibrates the
  probability of yes itself, with the model's `calibration.json` (temperature 2.5 for yes/no questions, as
  `ocr-decision-0.8b` applies to log-probabilities). The page goes in two requests: the four questions about the
  page with the page alone, the two about the transcription with the page and its text, so that what the page
  holds is not judged from the text. An OpenAI-compatible server runs it as well (`--set api=chat`).
- **The questions** are the card's wording; `has_figure` is one of the layout questions the card evaluates, worded
  like its `has_table` and `has_equation` statements, since the card does not print its wording.
- **The text**: the transcription's first 12,000 characters, the longest transcriptions the card says the model
  was trained with (`ocr-decision-0.8b-check` sends 6,000).
- **The threshold** stays the card's 0.5 for the classifications; a check set states its own thresholds on the
  probabilities in the raw output.

Experimental: compared on a few pages with the card's own client code (NOTES.md).
