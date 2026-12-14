# omnidocbench

OmniDocBench's end-to-end evaluation by the suite's own code, at the commit the entry pins, run by the scorer package
`linecaster-omnidocbench`. The suite reads the page slot's export (`linecaster.evaluation.omnidocbench.export`: the
ground truth as its JSON, each page of the run as Markdown), matches a page's Markdown to the ground truth's elements
by itself and scores what it matched. Its text comparison keeps letters, digits and CJK ideographs only.

- **Pages and prediction files:** the suite names a page by the file name of its `page_info.image_path` in the ground
  truth (the export writes `<page id>.png`) and reads its prediction from `predictions/<that name without its last four
  characters>.md`, so `predictions/<page id>.md`. A page without a prediction file is scored as an empty page; the
  export writes an empty file for a page the run lacks or failed on, which scores the same: all of its text and its
  tables are missed.
- **Values of a row** (one per page; `null` where the page has nothing of the kind). For `text`, `formula` (display
  formulas) and `table` alike: `<e>_n` and `<e>_edit_sum` (the matched elements the suite scored by edit distance,
  and their summed normalized edit distances), `<e>_edits` and `<e>_length` (their summed edit distances, and their
  summed lengths: the longer side of each), `<e>_edit_page` (the page's edit distance as the suite's own per-page
  file gives it: edits over lengths) and `<e>_pages` (1 where there is one). For tables also `table_teds_n`,
  `table_teds_sum` and `table_teds_structure_sum` (the table pairs, their summed TEDS and TEDS structure-only),
  `table_teds_page` and `table_teds_structure_page` (the page's mean over its table pairs), `table_teds_pages`, and
  `teds_timeouts` and `teds_errors`. For the reading order, of which a page has one sample: `order_edit_page`,
  `order_edits`, `order_length`, `order_pages`. For CDM: `formula_cdm_n`, `formula_cdm_sum`, `formula_cdm_page`,
  `formula_cdm_pages`. And `formula_metric` (`edit` or `cdm`) and `match_fallback` (the reason the suite's matching
  fell back on for the page, a timeout; else `null`).
- **Rates and the suite's own aggregates** (its `<prefix>_metric_result.json`, kept in the scorer's work folder).
  The suite averages every measure in more than one way, and each is a rate:
  - by page, the mean of the pages' values, which is what its leaderboard reports: `omnidocbench_text_edit`,
    `omnidocbench_formula_edit`, `omnidocbench_table_edit`, `omnidocbench_order_edit` (its
    `<element>.all.Edit_dist.ALL_page_avg`, also `<element>.page.Edit_dist.ALL`), `omnidocbench_table_teds` and
    `omnidocbench_table_teds_structure` (`table.page.TEDS.ALL`, `table.page.TEDS_structure_only.ALL`),
    `omnidocbench_formula_cdm` (`display_formula.page.CDM.ALL`). Only pages that have the element count.
  - by sample, the mean of the matched elements' values: `omnidocbench_text_edit_sample`,
    `omnidocbench_formula_edit_sample`, `omnidocbench_table_edit_sample` (`edit_sample_avg`),
    `omnidocbench_table_teds_sample` and `omnidocbench_table_teds_structure_sample` (`table.all.TEDS.all`,
    `table.all.TEDS_structure_only.all`), `omnidocbench_formula_cdm_sample` (`display_formula.all.CDM.all`).
  - whole, all edits over all lengths: `omnidocbench_text_edit_whole`, `omnidocbench_formula_edit_whole`,
    `omnidocbench_table_edit_whole`, `omnidocbench_order_edit_whole` (`edit_whole`).
  The suite's "overall" score (the mean of 1 minus the text edit distance, the table TEDS and the formula CDM, each
  by page) is no rate: it combines three.
- **A page of the suite's page mean without a sample:** where the ground truth has a table (or, for CDM, a display
  formula) on a page and the suite has no sample of it, the suite counts the page with 0 in its page mean, and so does
  the row (`table_teds_page` 0, `table_teds_pages` 1, no `table_teds_n`).
- **A TEDS timeout:** the suite gives one table pair `teds_timeout_sec` seconds for TEDS and TEDS structure-only
  together. A pair that takes longer is scored 0 on both and is in every average as a 0; nothing in its score says so.
  `teds_timeouts` counts those pairs on the page (from the suite's `metric_debug.TEDS.timeout_cases`), `teds_errors`
  the pairs its TEDS failed on, which it also scores 0. The suite writes the pairs to `logs/timeout_inputs/` in the
  work folder. A table's edit distance has no timeout.
- **CDM or edit distance:** the suite scores display formulas by normalized edit distance of the LaTeX, and by CDM
  (rendered formulas compared as images), which needs a TeX installation, ImageMagick 7 and Ghostscript. With `cdm:
  auto` CDM runs where `pdflatex`, `kpsewhich`, `magick` and `gs` are installed, beside the edit distance; a row's
  `formula_metric` says whether it ran, and without it the CDM values are `null` and the CDM rates have no value.
  Rows of runs with and without CDM hold the same edit distances.
- **The suite's environment:** the suite needs Python 3.10 or 3.11 and is no installable library, so the scorer
  fetches its repository at the pinned commit into linecaster's cache (`scorers/omnidocbench/<commit>`), checks that
  the checkout is that commit with no tracked file changed, and runs the suite's own entry point with uv in the
  suite's own project environment: `uv run --project <checkout> --python 3.10 --exclude-newer <exclude_newer> python
  <checkout>/pdf_validation.py --config <work>/config.yaml`, in the work folder. The suite's `pyproject.toml` pins
  the packages it names and not what they depend on; `exclude_newer` keeps those from moving, and the scorer writes
  the versions that ran to `environment.txt` in the work folder, beside `config.yaml`, `run.json` (the command, the
  commit, the seconds), `suite.log` and the suite's `result/`.
- **Settings of the suite that are fixed:** its matching is `quick_match` with the timeouts of its own
  `configs/end2end.yaml`; its environment variables that change what it computes are not passed on (those for the
  number of workers and the place of the TeX installation are).
