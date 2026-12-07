PaddleOCR-VL-1.8 is PaddlePaddle's (Baidu) compact document parsing VLM (PaddleOCR-VL-1.8-0.9B, arXiv
2612.04209). It keeps the network of PaddleOCR-VL-1.5 and 1.6; only its weights are new. What changes from 1.6
to 1.8 in the two-stage design is the layout stage: PP-DocLayoutV4 (quadrilateral regions, the page's deformation,
the reading order) in place of PP-DocLayoutV3. The model recognizes text, tables, formulas, charts and seals and
does text spotting; the PaddleOCR pipeline adds layout detection and writes Markdown and JSON per page, and is the
card's way to read a page (the VLM alone is its way to read one element).

The card's front matter lists English, Chinese and "multilingual" and names no base model. License: Apache-2.0 (the
card's front matter; the repository has no license file at this revision).
The upstream card is in `upstream/ca6cbfe01cd8f7a226fdc4d0fcfed35f81695e0f/README.md`.
