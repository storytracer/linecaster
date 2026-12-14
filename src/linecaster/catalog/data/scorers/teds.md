# teds

TEDS of each ground-truth table against the output table of its matched group.

- **Values of a row** (one per ground-truth table): `teds`; the row's `as_table` says whether an output table was
  paired with it (without one the score is 0).
- **Rate:** `teds`, the mean over the ground truth's tables.
- **Equal to** PubTabNet's reference implementation where the equality test says so, and **differs** where the
  entry says so (`linecaster.testing.check_scorer`).
