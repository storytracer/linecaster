# linecaster-indra2

linecaster engines for Indra OCR on `indra-ocr` 1.3 and its model variants (Indra OCR 1.2, Indra Tiny), on the CPU. The package holds code only: the presets that configure these engines and the models
they load (pinned, with their upstream cards) live in [linecaster's catalog](https://storytracer.github.io/linecaster/latest/catalog/).

| Engine | Class | Step |
|---|---|---|
| [`indra.recognition.v2`](https://storytracer.github.io/linecaster/latest/catalog/engines/indra.recognition.v2/) | `linecaster_indra2:IndraRecognitionEngine` | recognition: the whole page |

The engine is registered under its id in the entry-point group `linecaster.engines`. In a pipeline it runs behind
`linecaster serve` (`Served`), which a task starts in this package's own environment (`environments/linecaster-indra2.py`,
with its lock). It works with `linecaster>=0.21,<0.22`.

## Tests

```bash
uv run tests/test_cpu_page_engines_catalog.py engines/indra2/tests
```
