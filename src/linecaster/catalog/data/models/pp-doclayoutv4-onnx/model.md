PaddleOCR's PP-DocLayoutV4, the layout model of PaddleOCR-VL-1.8, in the ONNX package PaddleX downloads for its
ONNX Runtime engine (`PaddlePaddle/PP-DocLayoutV4_onnx`, an export of `PaddlePaddle/PP-DocLayoutV4`; the pin's
weights are those of the commit "final release weights" of 2026-12-02, the later commits change the card only).
The 25 classes of PP-DocLayoutV3 (`inference.yml`), one quadrilateral per region, a learned reading order, and an
estimate of the page's deformation (roll, shear, perspective). PaddleX knows the model from release 3.8.0.
License and languages are the card's.

PaddleX itself always downloads the repository's current `main`; linecaster pins a commit and loads that snapshot
from the Hugging Face cache through `create_predictor(model_dir=...)`.
The upstream card is in `upstream/70eac53301e3c064b848e7c9ec89b30a6f8d65ff/README.md`.
