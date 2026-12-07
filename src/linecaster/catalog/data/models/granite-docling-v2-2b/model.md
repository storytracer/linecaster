Granite Docling V2 2B is IBM's vision-language model that converts a page image into DocLang, an XML markup of the
page's blocks in reading order: text, headings, lists, tables (OTSL cells), formulas (LaTeX), code, pictures with
their class, running heads and feet, footnotes, each with its box on a 512 x 512 grid. docling-core reads DocLang
into a DoclingDocument. The card counts 2.2B parameters for the model and 2.68B for all weights in the checkpoint (an output head of its own and the three MTP heads used for speculative decoding).
It is a fine-tune of `ibm-granite/granite-4.0-1b` (the card's front matter), which also lists the twelve languages.

This pin is the revision of 2026-12-01; the repository's later commit adds a model signature and changes no
weights. No vLLM release serves the model yet: the card installs a nightly build with `transformers==5.23.0`.
License: Apache-2.0 (the card; the repository has no license file).
The upstream card is in `upstream/1a542535d21bf6cc423f9b0fa96e94641b65217a/README.md`.
