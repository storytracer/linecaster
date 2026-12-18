## Source

The HTML editions of ebooks as Project Gutenberg and its mirrors serve them. The book's text is framed by the
distributor's matter: in the current files a header and a footer section (`#pg-header`, `#pg-footer`, class
`pg-boilerplate`) with the licence and the ebook's record; in files served without those sections, a line
"*** START OF THE PROJECT GUTENBERG EBOOK ... ***" before the text and "*** END OF ... ***" after it; in files
made before those sections, a preformatted block (`pre`) before the text and one after it, holding the licence and
those lines.

## How the markup works

Everything inside the header and footer sections, and the two lines that mark the start and the end, is the
distributor's; the rest of the body is the producer's edition. The edition's own markup is the producer's practice:
an entry that extends this one says what it means (for example `distributed-proofreaders`).

## Not in the rules

- Text outside the two marking lines that sits in no boilerplate section (older files put the licence after the end
  line in plain paragraphs) is not removed: a rule matches elements, not the stretch between two lines. A comparison
  leaves out what lies before the other text's first word and after its last.
- The ebook's credits line ("Produced by ...") inside the text is the producer's and stays.

## Open questions

- Whether files from before the boilerplate sections hold other distributor's matter the rules miss.
