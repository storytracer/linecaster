# Comparing two transcriptions of one edition

Two transcriptions of the same printed book, made independently (a ground truth's pages and an
[HTML edition](#html-editions-with-page-breaks) made by others from the same print), say where each went wrong: where
they differ, at least one of them is not the print. `linecaster transcriptions compare` aligns their words, tests
whether they are of the same edition, and lists their differences, page by page. Terms are the
[glossary](glossary.md)'s.

    linecaster transcriptions compare TRUTH book.html OUT --b-conventions example-conventions

prints the verdict, the share of `TRUTH`'s words aligned, the page breaks tested and landing, and the counts of
differences, and writes them to `OUT`. It needs the `rapidfuzz` extra.

## The command

    linecaster transcriptions compare A B OUT [--policy editions] [--strategy STRATEGY]
        [--a-conventions ID] [--b-conventions ID] [--a-transcription NAME] [--b-transcription NAME]
        [--a-item ID] [--b-item ID]

| Argument | Meaning |
|---|---|
| `A` | the pages counted: every difference is on one of them. A folder of page records (sorted by item and sequence) or an HTML edition (a file ending `.htm` or `.html`) |
| `B` | the other transcription, as `A`. Where each of its pages but the first begins is a page break the edition test maps onto `A` |
| `OUT` | the folder the results go to |
| `--policy` | the [comparison policy](#the-comparison-policy) (default `editions`) |
| `--strategy` | a comparison strategy in place of the policy's (`reading+ae-oe+primes`) |
| `--a-conventions`, `--b-conventions` | an HTML edition's conventions entry, which says where its pages break; required for an HTML edition |
| `--a-transcription`, `--b-transcription` | the transcription of each page record compared (default: a page's only one, else `ground_truth`) |
| `--a-item`, `--b-item` | only the pages of this item |

The Python API is `linecaster.evaluation.comparison.compare(a, b, policy)`, on two sequences of `Page`s, and
`write(result, out)`; `linecaster.formats.edition.read_edition(html, conventions)` reads an HTML edition into pages.

## HTML editions with page breaks

An **HTML edition** is a book's text as one HTML file, made from a printed book, that keeps where each printed page
began: a **page break**, usually an element holding the page's number set in the margin. Which elements are page
breaks is a convention of the edition's producer: a rule of its [conventions entry](catalog.md#conventions-conventionsformatidyaml)
with the decision `page_break` (its label from the element's text, or an attribute's value; `extract`, a regular
expression whose first group is the label, and without a match, or without a label, the element is no page break and is read as
HTML, so that an element inside it may be one).

`read_edition` reads the HTML as the HTML importer reads any page (HTML's semantics and the entry's decisions:
notes, removed editorial text, captions), then cuts the text at the page breaks into one page record per printed
page, in order:

- the text before the first page break is a page of its own without a label (the pages a book does not number);
- a line a page break divides becomes two lines, one on each page; a region with lines on several pages is on each
  of them, with the lines it has there;
- a page holds its regions with their classifications, its lines and readings, the links between its regions, its
  descriptions, and the tables, formulas, edits and formatting of the lines it holds whole (a divided line keeps its
  text, not the annotations of spans of it);
- a note set between two blocks follows the block before it, on that block's page;
- every page's annotators name the conventions with their hash; its `metadata["page_label"]` is its label.

Read as one page (the HTML importer), a page break prints nothing.

## What is compared

Each page's text is rendered in the policy's layers under its [rendering policy](data-model.md#rendering) (the
`body` of `running-text`: the running text, without footnotes, sidenotes, tables and pictures, which transcriptions
move or write in markup of their own), goes through the comparison strategy (`reading` by default: markup removed,
NFKC, quotes and dashes folded, casefolded), and is cut into words (letters, combining marks and digits of any
script, with apostrophes inside a word). The words of all pages of a side are one sequence, each word knowing its page.

## The alignment

1. **Alignment anchors**: the n-grams of `ngram` words (6) that occur once in `A`, once in `B`, and in both.
2. The longest chain of them that increases on both sides (a longest increasing subsequence) is kept; an anchor
   that overlaps the one before is skipped.
3. Between two anchors, the words are aligned by Levenshtein's edit operations (rapidfuzz).

Pages one side lacks (front matter, pages a ground truth has not checked) become one gap instead of scattered
matches.

## Differences

A difference of at most `small` words a side (3) is a **small difference** and is classified, the first class that
fits, case-insensitively and with apostrophes ignored where words are joined:

| Class | When |
|---|---|
| `numbers_math` | a word on either side is a number (`1834`, `3.5`) or a TeX name a formula left as a word |
| `letters` | every word on both sides is one letter other than a, i, o |
| `join_split` | the words joined are the same (`to day`, `today`) |
| `page_divided` | one side's words and the word after them are the other's (a word divided at a page's end) |
| `compound` | the words with their neighbors joined are the same on both sides |
| `markers` | every word is one of the marks a call names (`markers=`); none by default |
| `diacritics` | the same without combining marks |
| `apostrophe_plural` | the same without a final s |
| `word_missing_or_extra` | words on one side only |
| `word_substitution` | other words |

The last two are **substantive**: they change what the text says. A larger difference is a **large difference**,
kept apart with its context (skipped or repeated lines, a moved caption, a page one side lacks). `B`'s words before
`A`'s first word or after its last are no difference.

## The edition test

Each page break of `B` is mapped through the alignment onto `A`: it is tested where one of the three words after it
is aligned, and it lands where that word of `A` is at most `tolerance` words (2) from a page start of `A` (after it,
or before the next). Then:

| Verdict | When |
|---|---|
| `same edition` | at least `aligned` (0.8) of `A`'s words are aligned as equal, at least `breaks_tested` (5) page breaks are tested and at least `breaks_land` (0.7) of those land |
| `same text, no page test` | aligned as above, fewer page breaks tested |
| `same text, other setting` | aligned as above, too few page breaks land: the same text on other pages (another printing) |
| `other text` | fewer of `A`'s words aligned |

## The comparison policy

A comparison policy is a catalog entry (`comparisons/<id>.yaml`, `linecaster.comparison`): what is compared and how.
Its hash covers every field but its description.

| Field | Meaning |
|---|---|
| `rendering`, `layers` | the rendering policy and the layers of each page compared |
| `strategy` | the comparison strategy both sides go through |
| `ngram` | the alignment anchors' length in words |
| `small` | the most words a side a small difference has |
| `edition` | the edition test: `aligned`, `breaks_tested`, `breaks_land`, `tolerance` |

The catalog ships `editions` (`running-text`, `body`, `reading`, 6, 3; 0.8, 5, 0.7, 2). Two texts that write æ and œ
differently, or a prime for an apostrophe, differ there under `reading`: `--strategy reading+ae-oe+primes` folds
both (the normalizations `ae-oe` and `primes`, for comparison only).

## What is written

| File | Holds |
|---|---|
| `comparison.json` | the record (`linecaster.comparison-record/1`): the policy with its content and hash, the strategy and the rendering policy with their hashes, each side's pages and sources (format, file hash, conventions with their hash), the marks named, the summary, and the linecaster that wrote it |
| `pages.parquet` | a row per page of `A`: `page_id`, `page_label`, `position`, `words`, `equal` (words aligned as equal), `substantive` and `other` (small differences), `large` (words in large differences) |
| `differences.parquet` | a row per small difference: its page (`page_id`, `page_label`, `position`) and where on it (`pos`, a share of its words), `cls`, `substantive`, `a` and `b` (the words, as compared), `context` (`A`'s six words before and after) |
| `large.parquet` | a row per large difference: its page and place, `pages` (of `A` it spans), `a_words`, `b_words`, `a` and `b` (the first 80 words), `context` |

The summary (in the record) holds the pages and words of each side, `aligned`, the counts of small, substantive
and large differences, `substantive_per_1k`, `large_words`, `breaks`, `breaks_tested`, `breaks_land` and the
`verdict`. The words are those the strategy wrote, not the texts as read.
