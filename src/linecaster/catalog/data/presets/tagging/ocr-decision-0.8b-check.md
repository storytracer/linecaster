Three questions about a transcription of a page, answered by `davanstrien/ocr-decision-0.8b` with the page image and
the page's text before it: does the text hold something that is not printed on the page (`extra`: a hallucination,
another page's text), is a block of the page's printed text missing from it (`omission`), is it stuck in a
repetition loop (`loop`). The model, its calibration, the image and the record are those of `ocr-decision-0.8b`,
which asks about the page alone.

- The text is the transcription's page text (the transcription the `Tagger` runs on, a run's `ocr_new` by
  default), its first 6,000 characters, as the `ocr_transcription` of the state the model sees.
- The questions are worded as the model's card words them.
- The card finds `omission` the weakest of its checks (a few missing lines on a dense page are hard to see, and
  0.5 is a poor threshold for it on dense prose): the probability is in the record for a threshold of one's own.

Experimental: checked on six pages of historical book scans (NOTES.md).
