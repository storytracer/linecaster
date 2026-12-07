Three questions about a page before anything reads it, answered by `davanstrien/ocr-decision-0.8b`, a 0.8B
decision model (Apache-2.0; a fine-tune of OneJev1.6-0.8B, Qwen3.5-0.8B): is the page `blank`, does it hold a table
(`has_table`), does it hold mathematical or chemical equations (`has_equation`). `ocr-decision-0.8b-check` asks the
same model about a transcription of the page.

- The model answers each question in one token, the letter A (yes) or B (no); nothing else is generated. The
  probability of yes is the softmax over the two letters' log-probabilities at temperature 2.5, the calibration
  the model's card gives for yes/no questions, so a clear answer is about 0.80 to 0.85 (or 0.15 to 0.20), not 0.99.
- The questions are worded as the card and its `audit_pdf.py` word them. `blank` is the no of the card's "Is there
  printed text on this page?" (its probability is one minus that question's).
- The page is sent at most 1,024 px on its longer side, as a JPEG of quality 90, the resolution the model was
  trained and evaluated at.
- **The record**: a classification of the page per scheme (`yes` at a probability of 0.5 or more, else `no`),
  with the probability of the recorded value as its `confidence` (so `p(yes)` is the confidence of a yes and one
  minus the confidence of a no), and one raw output for the page (JSON) with each scheme's `yes` probability, the
  two log-probabilities and the question asked. The card advises setting a threshold on pages of one's own; the
  probability is there for that.
- **The server**: any OpenAI-compatible server that hosts the model and returns log-probabilities; the engine is
  its client (`endpoint`, operational). vLLM 0.30.0 serves the model as it is
  (`vllm serve davanstrien/ocr-decision-0.8b --revision 2d11e11b...`); the request turns the model's thinking
  off, as the card's code does. flide, the server the card recommends, is not used.

Run it on the transcription whose page it should classify: `Tagger("ocr-decision-0.8b",
transcription="ground_truth", options={"endpoint": "http://127.0.0.1:8000/v1"})` records the three schemes on a
ground truth's pages, where the OmniDocBench export writes them as page attributes.

Experimental: checked on six pages of historical book scans against the card's own code (NOTES.md).
