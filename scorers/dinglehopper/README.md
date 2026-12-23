# linecaster-dinglehopper

linecaster scorers that run [dinglehopper](https://github.com/qurator-spk/dinglehopper)'s character and word error rates as their authors wrote them: the package holds only the adapter, dinglehopper comes from PyPI at an exact release, and the scorers' entries (the definition, its sources, how a row's values become a rate) live in [linecaster's catalog](https://storytracer.github.io/linecaster/latest/catalog/).

| Scorer | Class | Slot | Values of a row |
|---|---|---|---|
| `dinglehopper.cer` (entry `dinglehopper-cer`) | `linecaster_dinglehopper:DinglehopperCer` | text | `distance`, `n_characters`, `cer` |
| `dinglehopper.wer` (entry `dinglehopper-wer`) | `linecaster_dinglehopper:DinglehopperWer` | text | `word_distance`, `n_words`, `wer` |

Each scorer is registered under its name in the entry-point group `linecaster.scorers`. A scoring prepares the two strings of every page, text and lane once and starts `linecaster scorers run` in this package's own environment (`environments/linecaster-dinglehopper.py`, with its lock), which gives each pair to dinglehopper's own string functions (`character_error_rate_n`, `word_error_rate_n`, `distance`) and writes one row per pair.

- **The counts sum across pages.** `distance / n_characters` and `word_distance / n_words` are dinglehopper's own rates of a pair (`cer`, `wer`); the catalog's rates `dinglehopper_cer` and `dinglehopper_wer` sum the counts over the pages first.
- **Only NFC is applied.** dinglehopper's string functions normalize both strings to NFC and nothing else; the substitutions of its file readers (ligatures, Private Use Area characters, lines stripped) are not part of the scorers. What is compared is linecaster's to decide: the lane has written both strings.
- **An empty reference** has a length of 0 and the output's length as its distance; dinglehopper's rate of the pair is then infinite, and the row holds `null` for it (0 where the output is empty too).

## Pins

dinglehopper names only lower bounds for its dependencies, and two later releases change what it computes, so the package pins them:

- `dinglehopper==0.11.0`: the release the catalog's entries name.
- `uniseg==0.10.0`: with 0.10.1 dinglehopper's patch of the word-break property (Private Use Area characters as letters) no longer has an effect, and such words are cut differently.
- `multimethod==2.0.2`: with 2.1 `word_error_rate_n` on two strings fails as an ambiguous dispatch.

## Install

The package is not on PyPI: install it from the repository, with linecaster from the same commit (it depends on
`linecaster>=0.22,<0.23`, the releases whose scorer API, `linecaster.evaluation.api`, it uses):

```bash
uv add "linecaster @ git+https://github.com/storytracer/linecaster@<commit>" \
       "linecaster-dinglehopper @ git+https://github.com/storytracer/linecaster@<commit>#subdirectory=scorers/dinglehopper"
```

dinglehopper depends on `ocrd`, which brings a large tree of packages (image and web libraries among them); the scorers import only a small part of it, and no system packages are needed.

## Tests

The scorers on fixtures in several scripts, the equality of linecaster's own `cer` with `dinglehopper-cer` (and the two differences by design: a U+FFFD in the reference, text that is not NFC), and a scoring's prepared pairs scored in this environment are in `scorers/dinglehopper/tests/`. They run in an environment that has the package; `tests/test_dinglehopper_scorers.py` installs it (its PEP 723 block and lock), checks the catalog's entries against it and runs the package's tests:

```bash
uv run tests/test_dinglehopper_scorers.py
```
