# Components and pipelines

## Components

A component does one thing to a page: it finds the lines, reads them, or writes a file. Technically it is a
datatrove `PipelineStep`. Components are named after what they do.

| Step | Components | What they add |
|---|---|---|
| reading input | `ImageFolderReader`, `ImageParquetReader`, `ManifestReader`, `PdfReader`, `PageRecordReader` | the page and its image |
| `layout` | `LayoutDetector` | regions and their reading order |
| `lines` | `LineDetector`, `LineAssigner` | lines, and which region each belongs to |
| `recognition` | `LineRecognizer`, `PageRecognizer`, `RegionRecognizer` | the text |
| `tables`, `formulas` | `TableRecognizer`, `FormulaRecognizer` | table cells, LaTeX |
| `hierarchy` | `HierarchyDetector` | heading levels |
| `paragraphs` | `ParagraphBuilder` | paragraphs |
| `document` | `DocumentComposer` | the document |
| writing output | `PageJsonlWriter`, `PageParquetWriter`, `PageFileWriter`, `ItemTextWriter`, ... | files |

The [components reference](../components/README.md) has a page for each.

## Contracts

Every component declares a **contract**: which parts of the page record it reads and which it adds. A
`LineRecognizer` reads the image and the lines, and adds the text.

Before a run starts, linecaster checks the contracts of the whole pipeline. If a component reads something that no
earlier component adds, the run does not start and the message says what is missing.

## Writing a pipeline

A `Pipeline` is a list of components:

```python
from linecaster import Pipeline
from linecaster.components.layout import LayoutDetector
from linecaster.components.lines import LineAssigner, LineDetector
from linecaster.components.readers import ImageFolderReader
from linecaster.components.recognition import LineRecognizer
from linecaster.components.writers import PageJsonlWriter

pipeline = Pipeline([
    ImageFolderReader("scans/"),
    LayoutDetector("pp-doclayoutv3"),
    LineDetector("pp-ocrv6-medium-det"),
    LineAssigner(),
    LineRecognizer("kraken-ppocrv6-medium"),
    PageJsonlWriter("out/pages"),
])
pipeline.check()        # the contracts, before anything runs
pipeline.run("out")     # on this machine
```

A model component takes a preset by its id. `check()` returns a plan of stages, and each stage is a list that any
datatrove executor runs: `pipeline.run()` uses the local one. `pipeline.to_dict()` gives the pipeline as plain
data, and `Pipeline.from_dict()` builds it again.

## Pipeline templates and scripts

Most people do not write the list themselves. A **pipeline template** builds a common kind of pipeline from
command-line options, and a verb of the `linecaster` command runs it:

| Command | Builds |
|---|---|
| `linecaster transcribe` | a vision-language model or a page engine per page, or layout, lines and a line recognizer; then hierarchy, paragraphs and the document |
| `linecaster harvest` | downloads page images from manifests |
| `linecaster bind` | item texts and item documents from page records |
| `linecaster convert` | converts page images |
| `linecaster import` | reads transcriptions in any format into page records |
| `linecaster score` | scores a run against a ground truth |

Every verb takes the same shape: `linecaster <verb> INPUT OUTPUT ... --on local|ray|hf-jobs`, with `local` the
default.

A template has a **slot** for each step, and you fill a slot with a preset: `--layout pp-doclayoutv3`. No slot has
a default. A **recipe** fills all slots at once.

## Where a model runs

A model does not run inside the pipeline. It runs behind a server, and the model component sends it one page at a
time. This is the component's **backend**:

- an engine package's model runs behind `linecaster serve`, in the package's own environment;
- a vision-language model runs behind an OpenAI-compatible server such as vLLM.

Each task of a run starts the servers it needs, on ports of its own, and stops them when its pages are through.
You name a server only when one runs already (`--endpoint`). The rule-based steps need no model and run in the
pipeline's own process.

A request carries one page, so a page's result depends only on that page.

## Reference

[Pipelines](../reference/pipelines.md) has the details: contracts, checks, failures, the run record, samples.
