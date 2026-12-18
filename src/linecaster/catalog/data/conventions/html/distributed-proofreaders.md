## Source

The HTML editions Distributed Proofreaders' volunteers make from scans of printed books, published through
Project Gutenberg. The practice is set by the project's Proofreading Guidelines (2.0e), Formatting Guidelines (2.0a)
and Post-Processing FAQ (3.13); the classes are those the post-processing tools (guiguts, ppgen) and the
post-processors' own style sheets write. The rules say what the markup means; they were written against the
practice and checked on editions of the 2010s and 2020s.

## How the markup works

The proofreaders transcribe each page of the scan; the post-processor joins the pages into one book. In the HTML
edition:

- **page numbers**: where a printed page began, an element of class `pagenum` (or `pageno`) holds its number,
  usually as "[Pg 5]" and floated into the margin, often with an anchor `id="Page_5"` inside; some editions keep
  only the anchor. Whether page numbers are kept is the post-processor's choice, which the Post-Processing FAQ
  calls good practice. Each is a page break (`page_break`), labelled with the number.
- **running heads and page numbers in the text** are removed by the proofreaders: the edition holds no furniture.
- **footnotes** are moved to the end of a paragraph, chapter or the book and renumbered; their marks in the text are
  links to them. A note's text is a footnote (`note`); its mark is the post-processor's (`remove`).
- **sidenotes** are set in the paragraph they stand beside (`note`, marginalia); line numbers of verse likewise.
- **illustrations** are moved to a paragraph break; their caption is proofread as printed (`caption`). The picture
  itself is an `img` (HTML's own semantics).
- **the transcriber's note** says what the post-processor changed: printer's errors corrected silently, corrected
  and listed, or kept; spellings kept. It is the post-processor's text (`remove`, kept as a removed region).
- **words** broken at a line's end or across a page are rejoined; the long s is typed as s; typographic ligatures
  as their letters; æ and œ are kept as printed (the entry's `transcription`).

## Not in the rules

- **Corrections marked in the text** (a span of class `corr` with the printed reading in its `title`): the text is
  the post-processor's correction and the title the print's. linecaster's `edit` decision records a reading
  *other than* the printed one in an attribute; the reverse (the printed reading in the attribute) has no decision
  yet, so these spans are read as their text, the correction.
- **Tables** are read by HTML's semantics (`table` regions). Tables set as `pre` text, or as lists of cells in
  `div`s, are read as text.
- **Small capitals** are marked by class (`sc`, `smcap`) and printed in capitals by the style sheet's
  `text-transform`, which the HTML reader applies.
- **Decorated initials** set as a picture or a large letter in a block of its own (`div.dropcap`) are read where
  they stand, so the word reads divided ("O NE"); some editions repeat the letter in a span the style sheet hides
  (`span.hidden`, `display: none`), which the HTML reader does not read. A rule cannot join the letter to its word.
- **Illustration marks in brackets** ("[Illustration: ...]") appear only in plain-text editions.
- Classes that some post-processors invent for a transcriber's note (`transcribernote`, `tnbox`, `mynote`) or page
  numbers (`pgmark`, `pgbrk`) are not matched: each edition's style sheet names its own.

## Open questions

- Page numbers whose class names them otherwise (`pgmark`, `pgx`, `witpg`) or a table of contents' page-number
  column (`tocPageNum`, which is no page break) need a check across many editions before rules for them are added.
- Whether a decision for corrections with the print's reading in an attribute (the reverse of `edit`) should be
  added to linecaster's vocabulary.
