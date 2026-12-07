# Combine models step by step

This tutorial transcribes a folder of page images with the modular pipeline. You choose a model for each step on
the command line, then swap one of them for another.

## What you need

- Python 3.12 and [uv](https://docs.astral.sh/uv/) 0.13.6 or newer
- a folder of page images, here `scans/`

An NVIDIA GPU is recommended: the models run much faster on one.

## 1. Get linecaster

```bash
uv tool install --python 3.12 git+https://github.com/storytracer/linecaster
```

This gives you the `linecaster` command. Nothing else needs installing: each OCR library has its own environment,
which uv builds the first time a run needs it.
To work on linecaster itself, clone the repository and run `uv tool install --editable .` in the clone.
If you followed [Run a vision-language model](vlm.md), you have it already.

## 2. See what you can combine

The modular pipeline works in **steps**: a layout model finds the regions of a page, a line detector finds the
lines, and a line recognizer reads each line. For every step you pick a **preset**: a model with its settings.

```bash
linecaster presets list --step layout
linecaster presets list --step lines
linecaster presets list --step recognition
```

Each command lists the presets of one step, with their engine, model and license.

## 3. Run it

Name one preset for each step:

```bash
linecaster transcribe scans/ out/ \
  --layout pp-doclayoutv3 \
  --lines pp-ocrv6-medium-det \
  --recognition paddlex-ppocrv6-medium
```

The first run installs the engines and downloads the models. No step has a default, so the command line says
exactly what ran.

## 4. Look at the result

| In `out/` | What it is |
|---|---|
| `pages/` | one page record per page: everything that was found, with who found it |
| `rejects/` | pages that failed, each with the reason |
| `run.yaml` | the run record: what ran, with which presets and versions |

To get files you can open, add the document step, a folder and the formats:

```bash
linecaster transcribe scans/ out/ \
  --layout pp-doclayoutv3 --lines pp-ocrv6-medium-det --recognition paddlex-ppocrv6-medium \
  --document linked-document \
  --files out/files --formats md,html
```

This writes a Markdown and an HTML file for each page. The run resumes: pages that are already done are not read
again.

## 5. Swap one model

Every step is independent of the others. This run keeps the layout and the lines and reads the text with
Tesseract instead:

```bash
linecaster transcribe scans/ out-tesseract/ \
  --layout pp-doclayoutv3 --lines pp-ocrv6-medium-det \
  --recognition tesseract-best-latin \
  --document linked-document \
  --files out-tesseract/files --formats md,html
```

Compare the two folders of Markdown files to see what the change did.

## 6. Add steps

More steps are more options. This run also reads tables, finds the headings and joins the lines into paragraphs:

```bash
linecaster transcribe scans/ out-full/ \
  --layout pp-doclayoutv3 --lines pp-ocrv6-medium-det --recognition paddlex-ppocrv6-medium \
  --tables slanet-plus \
  --hierarchy ratios --paragraphs unicode-paragraphs --document linked-document \
  --files out-full/files --formats md,html
```

Two more options are useful while you try things out:

| Option | Effect |
|---|---|
| `--dry-run` | prints the plan and its graph, and runs nothing |
| `--set recognition.batch_size=4` | changes one option of a step's preset |

`--help` lists every option.

## 7. Run a recipe

Once a combination works for your material, it can be kept as a **recipe**: a named, tested set of presets, one
for each step. Linecaster's catalog has the recipe `kraken-ppocrv6-medium-doclayoutv3`, and `--recipe` names it:

```bash
linecaster transcribe scans/ out-recipe/ --recipe kraken-ppocrv6-medium-doclayoutv3
```

The recipe reads the text with kraken and the layout, lines, tables and formulas with PaddleX. The two libraries
cannot be installed together with every other one, which is why each runs in its own environment, behind a small
server the run starts and stops. You do not have to do anything for that.

A step named on the command line replaces the recipe's choice there, and the run record lists what you changed.

## Next

- [Build the same pipeline in Python](python.md).
- Read the [overview](../concepts/overview.md) to see how the parts fit together.
