# linecaster-paddlex

linecaster engines for [PaddleX](https://github.com/PaddlePaddle/PaddleX)'s layout analysis, text-line detection, text recognition, table and formula recognition, on ONNX Runtime (formulas on torch), and for its PaddleOCR-VL page pipeline, attached to a vLLM server. The package holds code only: the presets that configure these engines and the models they load (pinned, with their upstream cards) live in [linecaster's catalog](https://storytracer.github.io/linecaster/latest/catalog/).

| Engine | Class | Step |
|---|---|---|
| [`paddlex.layout.v1`](https://storytracer.github.io/linecaster/latest/catalog/engines/paddlex.layout.v1/) | `linecaster_paddlex:PaddleLayoutEngine` | layout: regions with labels and reading order |
| [`paddlex.lines.v1`](https://storytracer.github.io/linecaster/latest/catalog/engines/paddlex.lines.v1/) | `linecaster_paddlex:PaddleLineEngine` | lines: text lines with their geometry |
| [`paddlex.recognition.v1`](https://storytracer.github.io/linecaster/latest/catalog/engines/paddlex.recognition.v1/) | `linecaster_paddlex:PaddleRecognitionEngine` | recognition: the text of every line |
| [`paddlex.recognition.paddleocr-vl.v1`](https://storytracer.github.io/linecaster/latest/catalog/engines/paddlex.recognition.paddleocr-vl.v1/) | `linecaster_paddlex:PaddleOCRVLEngine` | recognition: a whole page through PaddleX's PaddleOCR-VL pipeline (the layout model, then the VLM on each region) |
| [`paddlex.tables.v1`](https://storytracer.github.io/linecaster/latest/catalog/engines/paddlex.tables.v1/) | `linecaster_paddlex:PaddleTableEngine` | tables: the structure of table regions |
| [`paddlex.formulas.v1`](https://storytracer.github.io/linecaster/latest/catalog/engines/paddlex.formulas.v1/) | `linecaster_paddlex:PaddleFormulaEngine` | formulas: formula regions as LaTeX |

Each engine is registered under its id in the entry-point group `linecaster.engines`. In a pipeline it runs behind `linecaster serve` (`Served`), which a task starts in this package's own environment (`environments/linecaster-paddlex.py`, with its lock); code that installs the package can also load an engine in its own process (`InProcess`). The engine pages list its options and presets.

## Install

The package is not on PyPI: install it from the repository, with linecaster from the same commit (it depends on
`linecaster>=0.14,<0.15`, the releases whose engine API, `linecaster.engines.api`, and data model it uses):

```bash
uv add "linecaster @ git+https://github.com/storytracer/linecaster@<commit>" \
       "linecaster-paddlex @ git+https://github.com/storytracer/linecaster@<commit>#subdirectory=engines/paddlex"
```

PaddleX pins OpenCV's GUI build; `stubs/opencv-contrib-python` swaps in the headless build of the same version
(this package lists it with that stub as its source, which `uv lock` applies to every project or script that installs
the package from a path or git; with `uv pip` or `uv run --with`, give the stub as a direct URL too).

## Tests

The engine's conformance (`linecaster.testing.check_engine`) and its own unit tests are in `engines/paddlex/tests/`.
They run in an environment that has the package; `tests/test_engines_catalog.py` installs every engine package
with the pipelines' pins (its PEP 723 block and lock), and runs other tests when given them:

```bash
uv run tests/test_engines_catalog.py engines/paddlex/tests
```

Tests marked `network` and `gpu` skip where the network or a CUDA device is missing: the conformance needs the network (the pinned `PaddlePaddle/<name>_onnx` and `_safetensors` snapshots); the formula engine's is `slow`.
