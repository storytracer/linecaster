# omnidocbench-suite-cdm

OmniDocBench's end-to-end evaluation with its formulas scored by CDM as well: the scorer `omnidocbench` (text,
tables, reading order, and formulas by edit distance) and the scorer `omnidocbench-cdm` (formulas by CDM, the
formula number the suite's leaderboard reports).

`omnidocbench-cdm` renders every formula with the toolchain `texlive-imagemagick-ghostscript`, which is installed
once on the machine that scores (`linecaster toolchains install texlive-imagemagick-ghostscript`, without root); a
scoring stops, naming that command, where it is not installed. A scoring without that toolchain names
`omnidocbench-suite`, which has no CDM.
