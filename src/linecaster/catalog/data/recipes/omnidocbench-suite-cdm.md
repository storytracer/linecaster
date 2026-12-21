# omnidocbench-suite-cdm

OmniDocBench's end-to-end evaluation with its formulas scored by CDM as well: the measure `omnidocbench`, by the
scorer `omnidocbench-suite` (text, tables, reading order, and formulas by edit distance), and the measure
`omnidocbench_formula`, by the scorer `omnidocbench-cdm-suite` (formulas by CDM, the formula number the suite's
leaderboard reports, as the column `omnidocbench_formula_cdm`).

`omnidocbench-cdm-suite` renders every formula with the toolchain `texlive-imagemagick-ghostscript`, which is installed
once on the machine that scores (`linecaster toolchains install texlive-imagemagick-ghostscript`, without root); a
scoring stops, naming that command, where it is not installed. A scoring without that toolchain names
`omnidocbench-suite`, which has no CDM.
