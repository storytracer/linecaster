# pubtabnet-teds-structure

TEDS of the tables' structure: rows, cells and spans, whatever the cells hold.

- **Values of a row:** `teds_s`.
- **Rate:** `teds_s`, the mean over the ground truth's tables.
- **Both grids are filled before they are compared:** a position of the grid that no cell covers is an empty
  cell. A table that writes its empty cells and one that leaves them out are the same table; the reference
  implementation scores them lower. The grid reaches as far as the cells do, so a last row or column of empty
  cells that one side leaves out is a missing row or column.
