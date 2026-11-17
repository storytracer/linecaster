# linecaster-kraken

linecaster engines for [kraken](https://github.com/mittagessen/kraken)'s PP-OCRv6 line recognizer on torch. The package holds code only: the presets that configure these engines and the models they load (pinned, with their upstream cards) live in [linecaster's catalog](https://storytracer.github.io/linecaster/latest/catalog/).

| Engine | Class | Step |
|---|---|---|
| [`kraken.recognition.v1`](https://storytracer.github.io/linecaster/latest/catalog/engines/kraken.recognition.v1/) | `linecaster_kraken:KrakenRecognitionEngine` | recognition: the text of every line |

Each engine is registered under its id in the entry-point group `linecaster.engines`. In a pipeline it runs behind `linecaster serve` (`Served`), which a task starts in this package's own environment (`environments/linecaster-kraken.py`, with its lock); code that installs the package can also load an engine in its own process (`InProcess`). The engine pages list its options and presets.

## Install

The package is not on PyPI: install it from the repository, with linecaster from the same commit (it depends on
`linecaster>=0.13,<0.14`, the releases whose engine API, `linecaster.engines.api`, and data model it uses):

```bash
uv add "linecaster @ git+https://github.com/storytracer/linecaster@<commit>" \
       "linecaster-kraken @ git+https://github.com/storytracer/linecaster@<commit>#subdirectory=engines/kraken"
```

kraken itself comes from our fork (the PP-OCRv6 code with the inference precision fix), which this package declares
as kraken's source (`[tool.uv.sources]`): `uv lock` applies it to every project or script that installs the package
from a path or git. `uv pip` and `uv run --with` do not; there, give `kraken @ git+https://github.com/storytracer/kraken@48eecb78`
too (on HF Jobs, `linecaster.execution.jobs.dependencies` does).

## Tests

The engine's conformance (`linecaster.testing.check_engine`) and its own unit tests are in `engines/kraken/tests/`.
They run in an environment that has the package; `tests/test_engines_catalog.py` installs every engine package
with the pipelines' pins (its PEP 723 block and lock), and runs other tests when given them:

```bash
uv run tests/test_engines_catalog.py engines/kraken/tests
```

Tests marked `network` and `gpu` skip where the network or a CUDA device is missing: the CPU conformance needs the network (the weights come from the pinned Hugging Face mirror, `small-models-for-glam/kraken-ppocrv6-*`), the CUDA one a GPU too.
