Falcon OCR is TII's early-fusion vision-language model for document OCR (plain text, LaTeX for formulas, HTML for
tables), a crop model by design: whole pages go through the vendor's pipeline service (a layout model, then one
request per crop with a category prompt, and the vendor's Markdown assembly) in the vendor image
`ghcr.io/tiiuae/falcon-ocr`. The image ships its own copy of the weights (`/models/Falcon-OCR`). This pin is the
revision those files are: in the vendor image the preset serves (`ghcr.io/tiiuae/falcon-ocr@sha256:2ec80252...`, the
preset's `serve.image`), every file of `/models/Falcon-OCR` has the git blob of this revision, `model.safetensors`
its sha256 (checked 2026-11-06; NOTES.md). The card at this revision names no parameter count or language list.

Falcon OCR v1.5 replaced the weights in the same repository (2026-09-11): the pin `d259a7fb` is the commit that
released them, and the preset `falcon-ocr-1.5` serves a vendor image that ships them
(`ghcr.io/tiiuae/falcon-ocr@sha256:d0b4120b...`, whose `model.safetensors` has this pin's sha256; the image's other
files were not compared with the repository's). Its card says 270M parameters and recommends reading a page end to
end, the layout route only for very dense pages.

License: Apache-2.0 (the card's front matter; the repository has no license file).
The upstream cards are in `upstream/<revision>/README.md`.
