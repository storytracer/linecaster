# Run a vision-language model

A vision-language model (VLM) reads a whole page in one request and returns its text, often with layout and
tables. This tutorial runs one on a folder of page images.

## What you need

- Python 3.12 and [uv](https://docs.astral.sh/uv/) 0.13.6 or newer
- a folder of page images, here `scans/`
- an NVIDIA GPU
- nothing for the model's server: linecaster runs vLLM's own image where the machine has Docker with the NVIDIA
  runtime, and builds vLLM with uv where it does not

## 1. Get linecaster

```bash
uv tool install --python 3.12 git+https://github.com/storytracer/linecaster
```

This gives you the `linecaster` command. Nothing else needs installing: each OCR library has its own environment,
which uv builds the first time a run needs it.
To work on linecaster itself, clone the repository and run `uv tool install --editable .` in the clone.

## 2. Pick a preset

```bash
linecaster presets list --step recognition
```

A **preset** is a model with its settings. The presets whose engine is `chat.v1` are vision-language models, for
example `lightonocr-2-1b`.

## 3. Run it

The pipeline has one step to fill:

```bash
linecaster transcribe scans/ out/ --recognition lightonocr-2-1b --files out/files --formats md
```

Linecaster starts a vLLM server for the model, sends the pages to it and stops the server when the run ends.
Starting the server takes a few minutes. `out/files/` then holds a Markdown file per page, as the model wrote it,
and `out/pages/` the page records.

## 4. Use a server that is already running

If you already serve the model, name its address and no server is started:

```bash
linecaster transcribe scans/ out/ --recognition lightonocr-2-1b \
  --recognition-endpoint http://127.0.0.1:8000/v1
```

## 5. Let a layout model find the regions first

Some presets read one layout region at a time. Add a layout preset, and the model reads each region:

```bash
linecaster transcribe scans/ out/ --layout pp-doclayoutv3 --recognition minicpm-ocr-1.0
```

## What is in the page record

The model's answer is kept verbatim as a **raw output**, next to the regions, lines and text that linecaster
parsed from it. If a page looks wrong, the raw output shows what the model actually wrote.

## Next

- [Combine models step by step](first-run.md): a model for each step instead of one for the page.
- [Score a run against ground truth](score.md).
- The [catalog](../catalog/README.md) has a page for every preset, with the model's settings.
