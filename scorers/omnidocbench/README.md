# linecaster-omnidocbench

[OmniDocBench](https://github.com/opendatalab/OmniDocBench)'s end-to-end evaluation as a linecaster scorer: the suite's own code at a pinned commit, run as its authors wrote it in its own environment, and its results read back per page. The package holds the adapter only: the scorer's catalog entry (the commit, the settings, the rates) lives in [linecaster's catalog](https://storytracer.github.io/linecaster/latest/catalog/).

| Scorer | Class | Slot |
|---|---|---|
| `omnidocbench.end2end` | `linecaster_omnidocbench:OmniDocBenchEnd2End` | page: the ground truth and the run of every page, exported in the suite's own format |

The scorer is registered under its name in the entry-point group `linecaster.scorers`. `linecaster score` runs it in this package's own environment (`environments/linecaster-omnidocbench.py`, with its lock) for a benchmark that names the scorer `omnidocbench`.

## How the suite runs

The suite needs Python 3.10 or 3.11, and linecaster 3.12; it is no installable library (its package is named `src`, and it writes `./result` and `./logs` where it is started). So the adapter imports nothing of it:

1. It fetches the suite's repository at the commit the catalog entry names into linecaster's cache (`$LINECASTER_CACHE`, else `$XDG_CACHE_HOME/linecaster`, else `~/.cache/linecaster`; there `scorers/omnidocbench/<commit>`), and checks on every run that the checkout's `HEAD` is that commit and no tracked file is changed.
2. It writes the suite's config (`config.yaml` in the scorer's work folder): the export's `truth.json` and `predictions/`, the metrics, the matching's settings as the suite's own `configs/end2end.yaml` has them.
3. It runs the suite's own entry point with uv, in the suite's own project environment, with the work folder as the working directory:

   ```bash
   uv run --project <checkout> --python 3.10 --exclude-newer <date> python <checkout>/pdf_validation.py --config <work>/config.yaml
   ```

4. It reads the suite's result files (`<work>/result/`) back as one row per page; the suite's own aggregate file stays there.

It needs `git` and `uv` on `PATH` and, for the first run, the network. The work folder keeps what ran: `config.yaml`, `run.json` (the command, the commit, the seconds), `environment.txt` (the versions of the suite's environment), `suite.log` and the suite's `result/` and `logs/`.

The suite scores formulas by CDM only where a TeX installation (`pdflatex`, `kpsewhich`), ImageMagick 7 (`magick`) and Ghostscript (`gs`) are installed; otherwise by edit distance alone, and every row says which (`formula_metric`).

## Install

The package is not on PyPI: install it from the repository, with linecaster from the same commit (it depends on
`linecaster>=0.16,<0.17`, the releases whose scorer API, `linecaster.evaluation.api`, it uses):

```bash
uv add "linecaster @ git+https://github.com/storytracer/linecaster@<commit>" \
       "linecaster-omnidocbench @ git+https://github.com/storytracer/linecaster@<commit>#subdirectory=scorers/omnidocbench"
```

## Tests

The tests are in `scorers/omnidocbench/tests/` and run in an environment that has the package:

```bash
uv run --no-project --python 3.12 --with pytest --with-editable . --with-editable scorers/omnidocbench \
    pytest scorers/omnidocbench/tests
```

Reading the results back is tested on result files written for the test. The tests that run the suite itself, at the catalog's pinned commit on a small export, run only when asked for, with `LINECASTER_TEST_OMNIDOCBENCH=1`; they need the network, `git` and `uv`.
