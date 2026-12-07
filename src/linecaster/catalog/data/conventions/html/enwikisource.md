## Source

English Wikisource (en.wikisource.org), its `Page:` pages as their wikitext is read by the MediaWiki importer:
expanded with the wiki's own templates, Lua modules and style sheets from the dump of 2026-11-01, built into HTML.
The rules match the classes and attributes the templates write; they extend `mediawiki`, which holds what
MediaWiki and its extensions write on every wiki.

## How the markup works

English Wikisource's editors transcribe a scanned page into its `Page:` page: the running head and anything
printed above the text in the page's header, the text in its body, a footer below. They mark what the page prints
with templates whose output is HTML with classes of their own (`wst-*`, `ws-*`) and TemplateStyles style sheets:
the running head's left, centre and right (`{{RunningHeader}}`, `{{rh}}`), centred and indented blocks, poems
(`{{ppoem}}`), sidenotes, ditto marks, dot leaders in tables of contents, figures (`{{FreedImg}}`), corrections of
printing errors (`{{SIC}}`) and notes of the editors (`{{tooltip}}`, `{{Errata}}`). Most of it is read by HTML's own
semantics: blocks and inline elements, `visibility: hidden` (`{{dhr}}`, `{{gap}}`, `{{ht}}`), `text-transform` in
the style sheets (`{{uc}}`, an Index's styles), the text a style sheet generates (`::after`: the dash after a
run-in heading), ARIA headings (`{{ph}}` and its kinds write `role="heading"`), `lang`. The rules say the rest:
what a class means where HTML does not.

- **The Index's style sheet** (`Index:<file>/styles.css`) applies to every page of the index, as ProofreadPage
  applies it: a book's own case for its headings and table captions, its dashes and spaces after run-in
  headings, the dots it prints in an empty cell.
- **Initials**: `{{dropinitial}}` writes the initial in spans of its own and a category link after them; the
  rest of the word follows the link directly and is the page's text (a link's trail). An initial set as a
  picture (`image=`) has the letter as the picture's alternative text: the rule `initial-pictures` reads it as
  that letter, in its line. Where the editors put a space between the template and the rest of the word
  (`{{di|O|image=...}} {{uc|nce}}`), the text has it ("O NCE").
- **Figures of `{{class figure}}`**: the caption (`wst-figure-caption`) is a caption (rule
  `class-figure-captions`).

A page's last paragraph runs on onto the next page unless the page ends it: `{{nop}}` marks the end of a paragraph
at a page's end.

- **Stanzas across a page break** (editions 2 and 3): `{{ppoem}}` writes a complete poem on each `Page:` page, and
  `start=follow` / `end=follow` join a stanza only in the main namespace. The reader records each top-level
  template call on the first element it writes (`data-mw-template`, `data-mw-param-<name>`), so the rules match
  the call: a page's first stanza `continues` (on the poem's element), its last `runs_on` (on its stanzas: one
  element takes one decision, and a call can have both). Each page reads as it is; an item joins them.
- **Words divided across a page break** (edition 4): `{{hws}}` and `{{hwe}}` (`{{hyphenated word start}}`,
  `{{hyphenated word end}}`) write each half as printed, in a span whose `title` is the whole word; the main namespace
  prints the whole word where `{{hwe}}` stands and nothing for `{{hws}}`. Each half is read as printed with a
  `joined` edit giving the whole word; an item's pages read together (`link_pages`) pair the halves and write the
  whole word, including a compound's own hyphen (`inter-crossing`), where the wiki does. The reader marks a call
  inside a line too when a rule names its template, so the rule matches the span the call writes.

The transcription itself is already normalized, and the entry says so (`transcription`, copied into each page's
`Source.normalized`; scoring checks a lane against it): the long s is written s and typographic ligatures (ﬁ, ﬂ, ﬀ,
ﬅ) as their letters, æ and œ kept, r rotunda modernized ([Wikisource:Style guide/Orthography]); a word broken over
two lines is rejoined, a true hyphen kept ([Help:Beginner's guide to typography]); MediaWiki stores the text in NFC.

Not every page follows the rule: some editors keep the long s (`{{ls}}`, the class `typographic-long-s`, which a
reader's gadget may show as s; a few type ſ) or a ligature (ﬁ, ﬂ). Such a page's text is as its editors wrote it,
and its record does not claim what its text does not embody: the importer checks every page and leaves `long-s`
or `ligatures` out of that page's `Source.normalized` (counted in its measurement `not_normalized`). A
transcription strategy or a comparison lane with `long-s` and `ligatures` writes s, fi and fl for every page.

[Wikisource:Style guide/Orthography]: https://en.wikisource.org/wiki/Wikisource:Style_guide/Orthography
[Help:Beginner's guide to typography]: https://en.wikisource.org/wiki/Help:Beginner%27s_guide_to_typography

## Not in the rules

- Templates whose output has no class of its own and that no rule names cannot be matched in the HTML: `{{ua}}` (an
  editor's note, its text followed by "(Wikisource contributor note)"). Its text is read as printed text.
- A word divided across two pages is joined only where an item's pages are read together, not on one page.
- What `{{FreedImg}}` and a file link show is a picture region with the file's name; the importer has no image.
- A numbered list's markers. `{{*!}}` and its kinds write an `ol` (`wst_olist`) whose numbers the browser counts,
  in the form the Index's style sheet gives them (`::marker`, CSS counters: "(a)", "1.—"); the importer generates
  no counters, so the numbers the page prints are not in the text. The items are list items.
- `{{TOC page listing}}` inside a `{{TOC begin}}` table stands between the table's rows; its label ("PAGE") is
  not read.
- A call of a template that does not exist, or one its editor left unclosed, prints the template's name
  ("Template:fine#") as MediaWiki prints it; the text it was meant to hold is not on the page.
- The classes no rule names are read by HTML's semantics. Most are typography and layout (centred, smaller,
  small capitals) or print nothing (spacing, rules, anchors); the importer counts them (`unmapped`).

## Open questions

- `{{ua}}`: a rule naming the template (`[data-mw-template=Ua]`) would match its output as `{{hws}}`'s is.
- Dot leaders (`ws-noexport`) are removed whole; a list of illustrations that sets credits inside the leader element
  loses them.
