# omnidocbench-suite-cdm

OmniDocBench's end-to-end evaluation with its formulas scored by CDM as well: the scorer `omnidocbench` (text,
tables, reading order, and formulas by edit distance) and the scorer `omnidocbench-cdm` (formulas by CDM, the
formula number the suite's leaderboard reports).

`omnidocbench-cdm` renders every formula and needs a TeX installation, ImageMagick 7 and Ghostscript on the machine
that scores; it fails, naming what is missing, where they are not there. A scoring without that toolchain names
`omnidocbench-suite`, which has no CDM.
