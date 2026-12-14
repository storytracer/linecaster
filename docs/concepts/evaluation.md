# Evaluation

Linecaster measures how well a run read its pages by comparing it with ground truth.

## The parts

| Part | What it is |
|---|---|
| ground truth | transcriptions made or checked by people, as page records |
| benchmark | a definition of how to score against one ground truth: which pages, which lanes, which scorers |
| scorer | a catalog entry that computes one published measure, such as the character error rate |
| score record | one scorer's values for one comparison, such as a page's text in one lane |
| evidence record | the result of scoring one run, with everything needed to compare it with another |

## How scoring works

```mermaid
flowchart LR
    G[ground truth files] -->|importer| GR[page records]
    I[page images] -->|pipeline| RR[page records]
    GR --> S[score]
    RR --> S
    B[benchmark] --> S
    S --> E[evidence record]
```

1. An **importer** reads the ground truth (ALTO, PAGE-XML, hOCR, TEI, HTML, plain text) into page records.
2. A pipeline transcribes the same pages.
3. Both sides are rendered the same way and normalized by the same **lane**.
4. The benchmark's scorers compare the two: the page's text, and each region, table and formula on its own.
   Linecaster prescribes no metric: the benchmark names its scorers. Scoring is outsourced: each scorer runs outside
   code as it is, or is tested equal to it, or implements a published formula where no code exists.

Rates are computed from the scorers' values, so results can be added up across pages without bias.

## What linecaster does not hold

Linecaster ships the scorers and the formats. Ground truths, benchmarks and results are data: they live in the
repository of the evaluation that made them, not in linecaster.

## Reference

[Evaluation](../reference/evaluation.md) defines the lanes, the scorers and the record formats.
