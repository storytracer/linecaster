# linecaster-oxr

linecaster engines for [OXR](https://github.com/SoMarkAI/OXR)'s document-parsing pipeline, through its makers' code
(`somark-oxr`, installed from their repository at a pinned commit): their D-FINE layout model finds the regions, the
OXR model reads each one and orders them behind a vLLM server, and their code assembles the page. The package holds
code only: the presets that configure these engines and the models they load (pinned, with their upstream cards) live
in [linecaster's catalog](https://storytracer.github.io/linecaster/latest/catalog/).

| Engine | Class | Step |
|---|---|---|
| [`oxr.recognition.v2`](https://storytracer.github.io/linecaster/latest/catalog/engines/oxr.recognition.v2/) | `linecaster_oxr:OxrRecognitionEngine` | recognition: the whole page, with the makers' layout, reading order and assembly |

The engine is registered under its id in the entry-point group `linecaster.engines`. In a pipeline it runs behind
`linecaster serve` (`Served`), which a task starts in this package's own environment (`environments/linecaster-oxr.py`,
with its lock), beside the vLLM server its preset names (`VendorServer`). No port is fixed: the layout model runs in
the engine's process, and vLLM listens on a free port of its task.

## The makers' code and its license

This package is Apache-2.0 and contains none of the makers' code. It installs and fetches it:

- `somark-oxr` (the page pipeline) is a dependency, installed from the repository's archive at the commit in
  `pyproject.toml`;
- the layout service (`dfine_la`), which the repository holds outside its installable package, is fetched from the
  same archive when the engine loads, into linecaster's cache, and used only if its git tree id is the pinned one
  (`linecaster_oxr.source`);
- the OXR model's vLLM plugin comes from the model repository at the pinned revision (the preset's
  `serve.server_packages`).

All three, and the weights, are under the **OXR License**: Apache-2.0 with additional terms that take precedence
(among them conditions on commercial use, on naming OXR in online services and on offering it as a hosted service).
Read it before using the engine:
[the model's page in the catalog](https://storytracer.github.io/linecaster/latest/catalog/models/oxr-1.0/) holds the
text.

## Tests

```bash
uv run tests/test_oxr_engine_catalog.py engines/oxr/tests
```
