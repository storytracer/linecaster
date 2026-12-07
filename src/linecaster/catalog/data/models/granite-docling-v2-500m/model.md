Granite Docling V2 500M is IBM's vision-language model that converts a page image into DocLang, an XML markup of the
page's blocks in reading order: text, headings, lists, tables (OTSL cells), formulas (LaTeX), code, pictures with
their class, running heads and feet, footnotes, each with its box on a 512 x 512 grid. docling-core reads DocLang
into a DoclingDocument. The card counts 0.54B parameters for the model (0.58B with the MTP heads). It reads a tile with 64 tokens or, on dense pages, with 256: a density router (0.1M parameters, on the vision encoder's features) chooses, and the card's clients run it before each request.
It is a fine-tune of `ibm-granite/granite-4.0-350m` (the card's front matter), which also lists the twelve languages.

This pin is the revision of 2026-12-01; the repository's later commit adds a model signature and changes no
weights. No vLLM release serves the model yet: the card installs a nightly build with `transformers==5.23.0`.
License: Apache-2.0 (the card; the repository has no license file).
The upstream card is in `upstream/54ee27705cf09546fe711a6641a30fc65db52bf9/README.md`.
