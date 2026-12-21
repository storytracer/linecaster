# Frozen scoring files

What the released linecaster of each folder's name wrote, kept so that a later release can show that it computes the
same numbers and reads the old files (`tests/evaluation/test_frozen.py`). Four pages written for the test
(running text with furniture and a footnote, a table, a formula, several scripts with an illegible character), a run
that misreads them, a `linecaster.benchmark/3` naming every scorer that runs in linecaster's process, and:
`scores/scores.parquet`, `scores/elements.parquet`, `scores/evidence.yaml`, the `texts` export
(`scores/prepared/texts/texts.parquet`), `page-measures.parquet` and the scorers' hashes of that release's
catalog index (`scorers.index`).

Written by `make_frozen.py` in that release's environment: `PYTHON -I make_frozen.py OUT`. Never regenerated.
