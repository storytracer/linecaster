The recipe `kraken-ppocrv6-medium-doclayoutv3` with PP-DocLayoutV4 as its layout model: PP-DocLayoutV4 finds the regions and their reading
order, PP-OCRv6 medium detection finds the lines on the whole page, kraken's PP-OCRv6 medium recognizer reads them,
SLANet_plus rebuilds tables and PP-FormulaNet_plus-L reads formulas; the rule-based steps and the item texts are
the same.

- The lines and what the recognizer reads in them are the same as with PP-DocLayoutV3 (line detection is on the
  whole page); the regions differ, and with them which lines are text, furniture or part of a figure, and the
  reading order.
- On a page without anything printed PP-DocLayoutV4 mostly returns one `text` region as large as the page, where
  PP-DocLayoutV3 returns none. No line is found there, so the page has no text and its files are empty; the
  region stays in the page record.

Experimental: read on a 60-page sample of historical book scans only (NOTES.md).
