# Frozen scoring files

What the released linecaster of each folder's name wrote, kept so that a later release can show that it computes the
same numbers and reads the old files. Four pages written for the test (running text with furniture and a footnote, a
table, a formula, several scripts with an illegible character), a run that misreads them, a benchmark naming every
scorer that runs in linecaster's process, and: `scores/scores.parquet`, `scores/elements.parquet`,
`scores/evidence.yaml`, the `texts` export (`scores/prepared/texts/texts.parquet`) and `page-measures.parquet`.

| Folder | Written by | Benchmark | Also | Test |
|---|---|---|---|---|
| `0.18.3/` | `make_frozen.py` | `linecaster.benchmark/3`, the scorers of 0.18 | the scorers' hashes of that release's catalog index (`scorers.index`) | `tests/evaluation/test_frozen.py` |
| `0.19.2/` | `make_frozen_0_19.py` (the pages of `make_frozen.py`) | `linecaster.benchmark/4`, a measure for each scorer; the texts `full` and `body`, the lanes `diplomatic`, `reading` and `alnum`, strata of elements and pages, a bootstrap with resamples | the hashes of the scorers, strategies, normalizations and recipes of that release's catalog index (`catalog.index`) | `tests/evaluation/test_frozen_0_19.py` |

Each is written in that release's environment, from this folder (so that the files name no machine's paths):
`PYTHON -I make_frozen_0_19.py 0.19.2`. Never regenerated.
