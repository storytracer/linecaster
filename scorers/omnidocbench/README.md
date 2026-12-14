# linecaster-omnidocbench

[OmniDocBench](https://github.com/opendatalab/OmniDocBench)'s end-to-end evaluation as a linecaster scorer: the suite's own code at a pinned commit, run as its authors wrote it in its own environment, and its results read back per page. The package holds the adapter only: the scorer's catalog entry (the commit, the settings, the rates) lives in [linecaster's catalog](https://storytracer.github.io/linecaster/latest/catalog/).

| Scorer | Class | Slot |
|---|---|---|
| `omnidocbench.end2end` | `linecaster_omnidocbench:OmniDocBenchEnd2End` | page: the ground truth and the run of every page, exported in the suite's own format |

The scorer is registered under its name in the entry-point group `linecaster.scorers`. Two entries of the catalog configure it, and a benchmark names one of them or both:

| Catalog entry | Setting | What it computes |
|---|---|---|
| `omnidocbench` | `cdm: false` | the suite's scores of text, tables, the reading order, and of display formulas by edit distance; needs no toolchain |
| `omnidocbench-cdm` | `cdm: true` | the display formulas by CDM, the formula number of the suite's leaderboard; needs a TeX installation, ImageMagick 7 and Ghostscript, and fails without them |

`linecaster score` runs them in this package's own environment (`environments/linecaster-omnidocbench.py`, with its lock). `cdm` has no default and no value that lets the machine decide: a scorer computes the same thing wherever it runs.

## How the suite runs

The suite needs Python 3.10 or 3.11, and linecaster 3.12; it is no installable library (its package is named `src`, and it writes `./result` and `./logs` where it is started). So the adapter imports nothing of it:

1. It fetches the suite's repository at the commit the catalog entry names into linecaster's cache (`$LINECASTER_CACHE`, else `$XDG_CACHE_HOME/linecaster`, else `~/.cache/linecaster`; there `scorers/omnidocbench/<commit>`), and checks on every run that the checkout's `HEAD` is that commit and no tracked file is changed.
2. It writes the suite's config (`config.yaml` in the scorer's work folder): the export's `truth.json` and `predictions/`, the metrics (with `cdm: true` the display formulas' CDM alone), the matching's settings as the suite's own `configs/end2end.yaml` has them.
3. It runs the suite's own entry point with uv, in the suite's own project environment, with the work folder as the working directory:

   ```bash
   uv run --project <checkout> --python 3.10 --exclude-newer <date> python <checkout>/pdf_validation.py --config <work>/config.yaml
   ```

4. It reads the suite's result files (`<work>/result/`) back as one row per page; the suite's own aggregate file stays there.

It needs `git` and `uv` on `PATH` and, for the first run, the network. The work folder keeps what ran: `config.yaml`, `run.json` (the command, the commit, the seconds), `environment.txt` (the versions of the suite's environment), `suite.log` and the suite's `result/` and `logs/`.

## CDM's toolchain

CDM renders both formulas and compares the images. The suite starts `pdflatex` for a formula's PDF and `magick -density 200 -quality 100 <pdf>[0] <png>` for its image; where a program or a LaTeX package is missing it does not stop but scores the formula 0. So the scorer with `cdm: true` proves the toolchain before the suite runs, and fails naming everything that is missing:

- **ImageMagick 7** (`magick` on `PATH`; ImageMagick 6 has no such command) that may read PDF (its `policy.xml`), and **Ghostscript** (`gs` on `PATH`), through which it reads one.
- **A TeX installation** with `pdflatex` and `kpsewhich`, the class `article` and the packages `geometry`, `booktabs`, `multirow`, `amsmath`, `amssymb`, `upgreek`, `xcolor`, and `CJK` with the font family `gkai` in UTF-8 for formulas with CJK characters. In TeX Live these are the packages `latex-bin`, `latex`, `geometry`, `booktabs`, `multirow`, `amsmath`, `amsfonts`, `was` (it holds `upgreek`), `xcolor`, `graphics`, `graphics-def`, `graphics-cfg`, `tools`, `iftex`, `cjk` and `arphic`; a full installation is not needed.
- The suite takes the TeX installation named by `CDM_TEXLIVE_ROOT`, `CDM_TEXLIVE_BIN`, `CDM_PDFLATEX` or `CDM_KPSEWHICH` (or the same with `OMNIDOCBENCH_`), else `/share/texlive` or `/usr/local/texlive/2025/bin/x86_64-linux` where they exist, else the one on `PATH`. The scorer asks the suite which one it resolves, looks every file up there, and renders a formula with CJK text the way CDM does (`toolchain/` in the work folder). `run.json` records the programs and their versions.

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

Reading the results back is tested on result files written for the test. The tests that run the suite itself, at the catalog's pinned commit on a small export, run only when asked for, with `LINECASTER_TEST_OMNIDOCBENCH=1`; they need the network, `git` and `uv`. The one that runs CDM is skipped, saying what is missing, where CDM's toolchain is not installed.
