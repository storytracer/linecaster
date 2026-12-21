# linecaster-omnidocbench

[OmniDocBench](https://github.com/opendatalab/OmniDocBench)'s end-to-end evaluation as a linecaster scorer: the suite's own code at a pinned commit, run as its authors wrote it in its own environment, and its results read back per page. The package holds the adapter only: the scorer's catalog entry (the commit, the settings, the rates) lives in [linecaster's catalog](https://storytracer.github.io/linecaster/latest/catalog/).

| Scorer | Class | Slot |
|---|---|---|
| `omnidocbench.end2end` | `linecaster_omnidocbench:OmniDocBenchEnd2End` | page: the ground truth and the run of every page, exported in the suite's own format |

The scorer is registered under its name in the entry-point group `linecaster.scorers`. Two entries of the catalog configure it, and a benchmark names one of them or both:

| Catalog entry | Setting | What it computes |
|---|---|---|
| `omnidocbench` | `cdm: false` | the suite's scores of text, tables, the reading order, and of display formulas by edit distance; needs no toolchain |
| `omnidocbench-cdm` | `cdm: true` | the display formulas by CDM, the formula number of the suite's leaderboard; requires the toolchain `texlive-imagemagick-ghostscript` and does not run without it |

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

CDM renders both formulas and compares the images. The suite starts `pdflatex` for a formula's PDF and `magick -density 200 -quality 100 <pdf>[0] <png>` (ImageMagick 7, which reads the PDF through Ghostscript) for its image; where a program or a LaTeX package is missing it does not stop but scores the formula 0.

The catalog entry `omnidocbench-cdm` therefore requires the toolchain `texlive-imagemagick-ghostscript` (a catalog entry too: TeX Live 2025 with the packages CDM's templates load, ImageMagick 7 and Ghostscript, every file pinned by its checksum, for Linux on aarch64 and x86_64). It is installed once on each machine, without root, into linecaster's cache:

```bash
linecaster toolchains install texlive-imagemagick-ghostscript    # about 300 MB downloaded, 850 MB installed
linecaster toolchains check texlive-imagemagick-ghostscript
```

A scoring hands the installed toolchain to the scorer (`linecaster.evaluation.api.Toolchain`) and stops, naming the command above, where it is not installed. The scorer takes `pdflatex`, `kpsewhich`, `magick` and `gs` from the toolchain alone, never from `PATH` or from a TeX installation the suite's own variables name: it puts the toolchain's `bin` folders first on the suite's `PATH` and sets the suite's `CDM_PDFLATEX`, `CDM_KPSEWHICH` and `CDM_TEXLIVE_BIN` to it. Before the suite runs it proves that the suite resolves exactly these programs, that the TeX installation holds every file the templates load, and that a formula with CJK text renders (`toolchain/` in the work folder). `run.json` records the toolchain's id and hash, its versions and the programs.

To change what CDM renders with, change the toolchain's entry (its page in the catalog says how to update the pins): the scorer's hash covers the toolchain's.

## Install

The package is not on PyPI: install it from the repository, with linecaster from the same commit (it depends on
`linecaster>=0.19,<0.20`, the releases whose scorer API, `linecaster.evaluation.api`, it uses):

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

Reading the results back is tested on result files written for the test. The tests that run the suite itself, at the catalog's pinned commit on a small export, run only when asked for, with `LINECASTER_TEST_OMNIDOCBENCH=1`; they need the network, `git` and `uv`. The one that runs CDM is skipped, saying how to install it, where the toolchain is not installed (`linecaster toolchains install texlive-imagemagick-ghostscript`).
