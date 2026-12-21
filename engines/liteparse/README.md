# linecaster-liteparse

linecaster engines for LiteParse with its OCRia-nano models, on the CPU. The package holds code only: the presets that configure these engines and the models
they load (pinned, with their upstream cards) live in [linecaster's catalog](https://storytracer.github.io/linecaster/latest/catalog/).

| Engine | Class | Step |
|---|---|---|
| [`liteparse.recognition.v1`](https://storytracer.github.io/linecaster/latest/catalog/engines/liteparse.recognition.v1/) | `linecaster_liteparse:LiteParseEngine` | recognition: the whole page |

The engine is registered under its id in the entry-point group `linecaster.engines`. In a pipeline it runs behind
`linecaster serve` (`Served`), which a task starts in this package's own environment (`environments/linecaster-liteparse.py`,
with its lock). It works with `linecaster>=0.19,<0.20`.

## Tests

```bash
uv run tests/test_cpu_page_engines_catalog.py engines/liteparse/tests
```
