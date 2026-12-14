# omnidocbench-suite

OmniDocBench's end-to-end evaluation alone, as its authors run it: the suite matches the output's blocks to the
ground truth's by itself and scores text, formulas, tables and the reading order its own way. linecaster exports
both sides in the suite's formats (`linecaster ground-truth export omnidocbench` writes the same files), runs the
suite at its pinned commit in its own environment, and reads its scores back per page.

For numbers that others report with the same suite. Formulas are scored by edit distance here; the suite's
leaderboard reports them by CDM, which is the scoring recipe `omnidocbench-suite-cdm`'s (it needs a TeX
installation). The texts and lanes named here are not used by the suite, which
normalizes by its own rules; they are what a benchmark's other fields refer to.
