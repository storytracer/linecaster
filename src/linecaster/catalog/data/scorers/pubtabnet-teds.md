# pubtabnet-teds

TEDS of each ground-truth table against the output table of its matched group.

- **Values of a row** (one per ground-truth table): `teds`; the row's `as_table` says whether an output table was
  paired with it (without one the score is 0).
- **Rate:** `teds`, the mean over the ground truth's tables.
- **Equal to** PubTabNet's reference implementation where the equality test says so, and **differs** where the
  entry says so (`linecaster.testing.check_scorer`).
- **Both grids are filled before they are compared:** a position of the grid that no cell covers is an empty
  cell. A table that writes its empty cells and one that leaves them out are the same table; the reference
  implementation scores them lower. The grid reaches as far as the cells do, so a last row or column of empty
  cells that one side leaves out is a missing row or column.
