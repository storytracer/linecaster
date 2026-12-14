# linecaster-wordrecall

linecaster scorers for two word scores, word recall and over-extraction, computed by a published per-page scoring code that is run as its authors wrote it. The package holds only the adapter and names no source: which repository and which commit is run is the setting of the scorers' entries in [linecaster's catalog](https://storytracer.github.io/linecaster/latest/catalog/), which also hold the definitions, their sources and how a row's values become a rate.

| Scorer | Class | Slot | Values of a row |
|---|---|---|---|
| `wordrecall.recall` (entry `recall`) | `linecaster_wordrecall:WordRecall` | page | `recall_matched`, `recall_reference`, `recall` |
| `wordrecall.over-extraction` (entry `over-extraction`) | `linecaster_wordrecall:WordOverExtraction` | page | `over_extraction_extra`, `over_extraction_output`, `over_extraction` |

Each scorer is registered under its name in the entry-point group `linecaster.scorers`. A scoring writes the page slot's export `texts` once (each page's full and body text of the ground truth and the run's text, as rendered, before any lane) and starts `linecaster scorers run` in this package's own environment (`environments/linecaster-wordrecall.py`, with its lock).

- **The code is fetched, never copied.** It is no installable package, so the scorer fetches its repository at the entry's commit into linecaster's cache (`<cache>/scorers/wordrecall/<commit>`, with git; the network on the first use), checks on every use that the checkout is that commit with no file changed, and imports the code's modules from it. A branch or a tag is refused: only a full commit hash pins.
- **The code scores the page.** Every page goes to the code's own `score_page(full, output, body_text=body)`, which normalizes the three texts by itself and cuts words at whitespace; the row keeps its counts and its own rate of the page. linecaster's lanes do not apply.
- **The counts sum across pages.** The catalog's rates divide the summed counts. A page the run lacks has an empty output: none of its body's words is found, and it adds no output words.
- **A run is recorded.** `run.json` in the scorer's work folder names the repository, the commit, the code's own scorer and normalization versions and the versions of jiwer and rapidfuzz.

## Pins

- `jiwer==4.0.0`: the one package the code imports, at the version its own lock holds at the pinned commit (it asks for `jiwer>=4,<5`). The two word scores are counts of words and do not pass through it; the code's module needs it to load.

## Install

The package is not on PyPI: install it from the repository, with linecaster from the same commit (it depends on
`linecaster>=0.16,<0.17`, the releases whose scorer API, `linecaster.evaluation.api`, it uses):

```bash
uv add "linecaster @ git+https://github.com/storytracer/linecaster@<commit>" \
       "linecaster-wordrecall @ git+https://github.com/storytracer/linecaster@<commit>#subdirectory=scorers/wordrecall"
```

## Tests

The checkout (on a repository made for the test), and the two scorers on pages in several scripts with the counts the pinned code gave, are in `scorers/wordrecall/tests/`. They run in an environment that has the package; `tests/test_wordrecall_scorers.py` installs it (its PEP 723 block and lock), checks the catalog's entries against it, scores an export written by a scoring, and runs the package's tests:

```bash
uv run tests/test_wordrecall_scorers.py
```

Tests marked `network` fetch the code at the entries' commit once and skip without the network.
