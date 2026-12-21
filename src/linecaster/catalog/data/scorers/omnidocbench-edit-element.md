# omnidocbench-edit-element

Normalized edit distance per element, on linecaster's matching of elements (`linecaster.evaluation.matching`).

- **Values of a row** (one per ground-truth element, or per unmatched output element): `s`, `d`, `i`, `h`, `n`, and
  `m` = max(n, h + s + i).
- **Rate:** `element_ned` = (s + d + i) / m.
- For the suite's own number, on its own matching, name the scorer `omnidocbench-suite`.
