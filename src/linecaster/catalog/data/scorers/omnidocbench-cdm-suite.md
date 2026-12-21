# omnidocbench-cdm-suite

The display formulas of OmniDocBench's end-to-end evaluation scored by CDM (character detection matching), by the
suite's own code at the commit the entry pins, run by the scorer package `linecaster-omnidocbench`. CDM compares two
formulas as they print, not as they are written: each is rendered from its LaTeX with every token in a color of its
own, the tokens are located in the two images and matched, and the score is the F1 of the matched tokens. Two ways
of writing one formula that print alike with the same tokens (`x_{1}^{2}` and `x^{2}_{1}`) then score 1, where an
edit distance of the LaTeX counts edits. A token of another name stays another token, though: `{a \over 2}` for
`\frac{a}{2}` prints alike, and the suite's CDM matches every glyph but the fraction's bar.

- **Which scorer for which number:** this scorer gives the formula number of the suite's leaderboard and nothing
  else. The suite's scores of text, tables and the reading order, and of formulas by edit distance, are the scorer
  [`omnidocbench-suite`](omnidocbench-suite.md), which needs no toolchain. A benchmark names one of them or both; the two read
  the same export and the suite matches the pages in each run, so the formulas compared are the same.
- **The toolchain, without which the scorer does not run:** CDM starts `pdflatex` (a formula as a PDF) and
  `magick` (ImageMagick 7's command, which reads the PDF through Ghostscript, `gs`, at 200 dpi), and looks files up
  with `kpsewhich`. Where one of these or a LaTeX package is missing the suite does not stop: it scores the formulas
  0. The scorer therefore requires the toolchain
  [`texlive-imagemagick-ghostscript`](../toolchains/texlive-imagemagick-ghostscript.md), which pins all of them, and
  takes its programs from there alone: not from `PATH` and not from a TeX installation the suite's variables name,
  so that every machine renders with the same programs and the scorer's hash says which. Install it once on each
  machine, without root:

      linecaster toolchains install texlive-imagemagick-ghostscript

  A scoring that names this scorer stops before anything is computed where the toolchain is not installed and
  complete (`linecaster toolchains check texlive-imagemagick-ghostscript`), and says so; it never falls back to
  another measure.
- **What the scorer proves before the suite runs:** that the suite itself, asked in its own environment, resolves
  the toolchain's `pdflatex` and `kpsewhich` and would start the toolchain's `magick` and `gs`; that its TeX
  installation holds every file CDM's templates load (the class `article`, the packages `geometry`, `booktabs`,
  `multirow`, `amsmath`, `amssymb`, `upgreek`, `xcolor`, and `CJK` with the font family `gkai` in UTF-8); and that a
  formula with CJK text renders the way CDM does it, with `pdflatex` and then `magick -density 200 -quality 100
  <pdf>[0] <png>` (in `toolchain/` in the work folder). `run.json` records the toolchain's id, hash and folder, the
  versions from its manifest, and the programs with their version output.
- **Values of a row** (one per page; `null` where the page has no display formula): `formula_cdm_n` and
  `formula_cdm_sum` (the ground truth's display formulas the suite scored, and their summed CDM), `formula_cdm_page`
  (the page's mean over its formulas) and `formula_cdm_pages` (1 where there is one), `formula_cdm_zeros` (the
  formulas scored 0), `formula_cdm_errors` (the formulas the suite's CDM raised an error on, from its
  `metric_debug.CDM.exception_cases`; it scores them 0), and `match_fallback` (the reason the suite's matching fell
  back on for the page, a timeout; else `null`).
- **Rates and the suite's own aggregates** (its `<prefix>_metric_result.json`, kept in the scorer's work folder):
  `omnidocbench_formula_cdm` is the mean of the pages' values (`display_formula.page.CDM.ALL`), which is the
  leaderboard's formula number, there in percent; `omnidocbench_formula_cdm_sample` the mean over the formulas
  (`display_formula.all.CDM.all`). Only pages that have a display formula count. Where the ground truth has a display
  formula on a page and the suite has no sample of it, the suite counts the page with 0 in its page mean, and so does
  the row (`formula_cdm_page` 0, `formula_cdm_pages` 1, no `formula_cdm_n`).
- **A score of 0:** a ground-truth formula without a counterpart in the prediction (the run lacks the page, or wrote
  no formula there) scores 0, and so does a formula whose LaTeX `pdflatex` cannot set (a command of a package the
  templates do not load, an unbalanced brace) or whose rendering takes longer than the suite's 30 seconds for each
  program. The suite reports neither case; `formula_cdm_zeros` counts both, and only an error inside CDM's own code
  is in `formula_cdm_errors`.
- **What the suite runs:** only the display formulas' CDM (its config names no other metric), after matching every
  page as it always does. The suite keeps pictures of every formula pair under `result/<prefix>_display_formula/` in
  the work folder; `CDM_SAVE_VIS=0` turns that off. The number of formulas rendered at once is the suite's
  (`OMNIDOCBENCH_CDM_WORKERS`, 13 by default); none of this changes a score.
- **The suite's environment, the pages and the prediction files:** as for [`omnidocbench-suite`](omnidocbench-suite.md): the
  suite's checkout at the pinned commit in linecaster's cache, run with uv in the suite's own project environment
  under Python 3.10 (`uv run --project <checkout> --python 3.10 --exclude-newer <exclude_newer> python
  <checkout>/pdf_validation.py --config <work>/config.yaml`); a page is found by `predictions/<page id>.md`. Of the
  suite's environment variables only those for the workers and the pictures are passed on; CDM's others (its CJK
  font, its color tolerance, its timeouts) change scores and are not, and those for the place of TeX are set by the
  scorer, to the toolchain.

The rates' names above are their columns where a benchmark names this scorer's measure `omnidocbench_formula`, as the scoring recipes do: the entry's own rates are the same names without that prefix.
