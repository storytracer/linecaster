# linecaster-glmocr

linecaster engines for [GLM-OCR](https://github.com/zai-org/GLM-OCR)'s document-parsing pipeline, through its makers' SDK
(`glmocr`): PP-DocLayoutV3 finds the regions, GLM-OCR reads each one behind a vLLM server. The package holds code only:
the presets that configure these engines and the models they load (pinned, with their upstream cards) live in
[linecaster's catalog](https://storytracer.github.io/linecaster/latest/catalog/).

| Engine | Class | Step |
|---|---|---|
| [`glmocr.recognition.v1`](https://storytracer.github.io/linecaster/latest/catalog/engines/glmocr.recognition.v1/) | `linecaster_glmocr:GlmOcrEngine` | recognition: the whole page, with the SDK's layout and assembly |

The engine is registered under its id in the entry-point group `linecaster.engines`. In a pipeline it runs behind
`linecaster serve` (`Served`), which a task starts in this package's own environment (`environments/linecaster-glmocr.py`,
with its lock), beside the vLLM server its preset names (`VendorServer`).

## Tests

```bash
uv run tests/test_glmocr_engine_catalog.py engines/glmocr/tests
```
