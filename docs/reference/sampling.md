# Sampling designs

How linecaster draws a sample from a large collection by a declared design, records what it drew, and reads a rate
measured on the sample as a statement about a stated population. Terms are the [glossary](glossary.md)'s. The run
option `--sample` is something else: it picks the pages one run reads ([running](running.md#samples)).

    linecaster sample draw DESIGN POPULATION OUT [--total T] [--seed S]
    linecaster sample estimate OUT VALUES --numerator COL [--denominator COL] [--by COL]
        [--target population|stratum:<name>|set:<name> ...] [--weights design|none] [--via SET]
        [--resample clusters|pages] [--seed S] [--resamples B] [--level L] [--json]

`draw` applies a sampling design (`DESIGN`, YAML) to a population table (`POPULATION`, Parquet or CSV, one row per
page) and writes a draw record into `OUT`. `estimate` reads the record and a table of values measured on its pages
(errors and characters per page and system, say) and prints each rate with its interval and the pages it speaks
for. The library calls are `linecaster.data.sampling.draw_files` (and `read_design`, `draw`, `write_draw`,
`read_draw`) and `linecaster.evaluation.estimates.estimate` (and `estimates`).

## A design

A **sampling design** (`linecaster.sampling-design/1`) is a YAML file that declares every decision of a sample, each
with its `why`. A design without a `why` for a decision is refused. An example: a core set of half the total, the
first pages in one random order with at most 160 pages of one title, and two targeted sets that share the other half.

```yaml
schema: linecaster.sampling-design/1
id: core-and-targeted
description: Pages of the collections at example.org, a core and two targeted sets.
seed: 20240101
population:
  page: page_id               # the table's page id column (unique)
  item: item_id               # carried into the record
  cluster: title              # pages of one title are a cluster: limits and resampling go by it
  where: {blank: false}
  exclude:
    - file: partial.parquet   # relative to the design: Parquet or CSV with the page column, or text, one id a line
      where: {partial: true}
      why: The ground truth covers only part of these pages.
  keep: [characters]          # more columns carried into the record
  why: The pages with text; blank pages are out.
order:
  key: "{seed}:{page}"        # the text hashed per page; also {item}, {cluster}
  why: One fixed random order, so that a smaller sample's core is the first part of a larger one's.
strata:
  rules:                      # the first rule that holds is a page's stratum
    - name: formula
      where: {formulas: {min: 1}}
      tag: {column: formulas, counts: formulas}
      why: Pages with a formula.
    - name: data table
      where: {data_tables: {min: 1}}
      tag: {column: data_table_cells, counts: cells of the page's data tables}
      why: Pages with a data table.
  otherwise: none
  why: One stratum per page, its rarest feature.
allocation:
  remainder: core             # the pages rounding leaves
  why: The total exactly.
sets:                         # drawn in this order; a page is in one set at most
  - name: core
    from: all
    size: {share: 1/2}
    per_cluster: {limit: 160, why: No title holds more than 160 core pages.}
    why: The headline, a picture of the collection.
  - name: formula
    from: [formula]
    size: equal
    per_cluster: {limit: {share: 1/10}, raise_to_fill: true, why: "A tenth of the set, or what fills it."}
    when_short: take-all
    halves: true
    why: Reported beside the core.
  - name: data table
    from: [data table]
    size: equal
    per_cluster: {limit: {share: 1/10}, raise_to_fill: true, why: "A tenth of the set, or what fills it."}
    when_short: take-all
    halves: true
    why: Reported beside the core.
```

| Field | Holds |
|---|---|
| `schema`, `id`, `description`, `seed` | the format, the design's name, prose, and the seed of the order (a whole number; default linecaster's default seed, 42; `draw --seed` replaces it, and the record states the seed used) |
| `population` | `page`, `item` and `cluster` (column names), `where` (conditions a page meets to be in it), `exclude` (each `file` with `where`, or `pages` listed, with its `why`), `keep` (more columns for the record), `why` |
| `order` | `key` (default `{seed}\t{page}`), `hash` (`sha256`), `why` |
| `strata` | `rules` (each `name`, `where`, an optional `tag` with `column` and `counts`, `why`), `otherwise` (the stratum of a page no rule holds for; default `none`), `why` |
| `allocation` | `total` (unless the draw is given one), `remainder` (the set that takes what rounding leaves), `why` |
| `sets` | each `name`, `from` (`all` or strata), `size`, `per_cluster` (`limit`, `raise_to_fill`, `why`), `when_short` (`take-all`, `error` (the default) or `{give_to: <set>}`), `halves`, `why` |
| `nest` | `record` (an earlier draw record, relative to the design), `sets` (an earlier set's name to this design's, where they differ), `why` |

A condition is the strata rules' ([evaluation](evaluation.md#samples-strata-and-splits-linecasterdatasample)): `true`
or `false`, or `{min, max}` (from `min`, inclusive, to under `max`); every condition of a rule must hold, and a value
that is missing meets none. A share is a number or a fraction (`1/2`, `0.1`), above 0 and at most 1.

The design's hash (`Design.sha256()`, in the manifest) is the `sha256` of its rules as canonical JSON, without
`description` and the `why`s: rewording a reason keeps it, changing a rule does not.

## The draw

1. **Population**: the table's rows whose columns meet `population.where`, less the pages any exclusion names.
2. **Strata**: a page's stratum is the first rule whose conditions all hold, else `strata.otherwise`.
3. **Order**: pages are ranked by the hexadecimal `sha256` of `order.key` with the seed and the page's ids filled
   in, lowest first; ties by the page id. A page's place depends on its ids and the seed alone: the table's row order
   and its other pages do not move it.
4. **Sizes** from the total T: `size` is a whole number, `{share: s}` (`floor(s * T)`) or `equal` (the pages the
   other sets leave, shared equally among the `equal` sets, each rounded down); the pages rounding leaves go to
   `allocation.remainder`. With a core of `{share: 1/2}`, five `equal` sets and the remainder to the core, T gives a
   core of `floor(T / 2)` plus 0 to 4 pages and five sets of `floor((T - floor(T / 2)) / 5)`.
5. **Sets**, in their order. A set's **frame** is the population's pages of its strata (`from`) that no earlier set
   took. The set takes the frame's pages in order, skipping a page while its cluster has the set's **cluster
   limit**, until it is full. The limit is a number, or `{share: s}` of the set's size (rounded down, at least 1);
   `raise_to_fill` raises it to the lowest limit that fills the set, or, where no limit can, to the largest
   cluster's pages, so that the whole frame is taken. A set its frame cannot fill follows `when_short`:
   - `take-all`: the set takes every page the limit allows, and the manifest reports the shortfall;
   - `error`: the draw stops;
   - `{give_to: <set>}`: that set grows by the shortfall and the draw is repeated until the sizes add up again or
     the receiving set runs short itself. A larger core can take pages of a short set, so it may take several
     rounds; the manifest lists them (`given`).
6. **Weighting cells and weights**: within a set with a cluster limit, every cluster that reached the limit is a
   **weighting cell** of its own, and the set's other pages are the cell `rest`. A set without a limit, and a set
   that took its whole frame (a census), is the one cell `all`. A page's **design weight** is its cell's pages in
   the frame over its cell's pages in the set, and its inclusion probability the inverse. Given where the set
   stopped, the pages of a cell are a random sample of the cell's pages in the frame: a cluster at the limit gave
   its first pages in the order, and every other page of the frame up to the last one taken is in the set.
7. **Tags and halves**: a page of a stratum with a `tag` carries the tag column's value and what it counts. A set
   with `halves` is ranked by the tag, ties in the order of rule 3; its first `floor(n / 2)` pages are `less`, the
   rest `more`. Nothing is selected by a tag.

## Nesting, top-ups and pages excluded later

A design with `nest` contains an earlier draw. Each page of the earlier record that is still in the population is
**carried**: it goes first into the set of the same name (or the one `nest.sets` maps it to), counts toward its
cluster's limit, and the set is then filled in order as rule 5 says. An earlier set's frame may reach a carried page
before its own set does (a larger core reaching a page of a targeted set): the page is then in the earlier set, and
the manifest counts it as `moved`. A carried page whose stratum is no longer one of its set's is not carried
(`ineligible`). A set smaller than the earlier draw's pages of it is an error: a nested draw is at least as large in
every set.

This makes two things safe:

- **A top-up**: a larger total with `nest` on the smaller draw contains it. Without `nest` a larger draw need not
  contain a smaller one: a cluster limit that is a share of the set grows with it, and a page taken at the smaller
  size can fall behind pages the higher limit lets in.
- **Pages excluded after the fact**: a new version of the design adds the exclusion and nests on the earlier
  record. The excluded pages leave; each set takes the next pages of its frame in order to fill up again; every
  other page stays in its set.

The manifest's `nest` section says what happened: the earlier draw's pages, how many were carried, excluded,
ineligible and moved, how many carried pages are missing (always 0), and how many pages of the draw a fresh draw of
the same design would not have taken (`out_of_order`) or would have taken instead (`displaced`). Where both are 0,
the nested draw is the fresh draw and its weights are exact; otherwise they are those of the fresh draw's rule
applied to the pages taken.

## The draw record

`OUT/draw.parquet` holds one row per page of the sample, in the order of the sets, each set's pages in the draw's
order:

| Column | Holds |
|---|---|
| the page column, the item column | the page's ids, under the population's names |
| `cluster` | the page's cluster |
| `set`, `position` | its set, and its place in the set (1-based) |
| `stratum` | its stratum |
| `order_key` | the hexadecimal `sha256` of its order key |
| `carried` | whether it was carried from the earlier draw |
| `cell`, `cell_frame`, `cell_sampled` | its weighting cell, the cell's pages in the frame and in the set |
| `weight`, `probability` | its design weight and inclusion probability |
| `tag`, `tag_counts`, `half` | its stratum's tag value, what the tag counts, its half |
| the `keep` columns | as in the population |

The file's metadata holds the manifest (`linecaster.draw`). `OUT/draw.yaml` is the **manifest**
(`linecaster.draw/1`): `linecaster` (the version that drew), `design` (`id`, `sha256`, `file`), `seed`, `total`,
`population` (`rows`, the `columns` read, their `sha256`, `not_where`, each exclusion's `source`, `sha256`, `listed`,
`in_population` and `out`, `pages`, `clusters`, the table's file and `sha256`), `strata` (per stratum: `pages`,
`clusters`, `sampled`), `sets` (per set: `from`, `size`, `drawn`, `frame`, `short`, `census`, `limit`,
`limit_raised`, `clusters`, `clusters_at_limit`, `largest_cluster`, `carried`, `unrepresented` (frame pages of a
cell with no page in the set) and its `cells`), `given`, `nest` and `record` (`file`, `pages`, `clusters`, `sha256` of
the lines `set<TAB>page id` in the record's order). `OUT/design.yaml` is the design as it was read. The population's
`sha256` covers the columns the design reads, one JSON array per page in page id order: the same pages and values
give the same hash, whatever else the table holds.

Nothing in a record depends on the clock or the machine: the same design and inputs give the same rows, the same
manifest and, with the same pyarrow, the same bytes.

## Estimates

A rate is a ratio of sums over pages (errors over characters). `linecaster sample estimate` and
`linecaster.evaluation.estimates.estimate` read it from the record for a **target**, with or without **design
weights**:

| Target | The pages it is about | Estimated from |
|---|---|---|
| `population` | every page of the population | a set drawn from all strata (`--via`; default the first) |
| `stratum:<name>` | the population's pages of the stratum | the last set whose strata hold it (or `--via`); its pages that earlier sets took count once each |
| `set:<name>` | the set's frame | the set |

- **`--weights design`** (the default): each measured page is weighted by its weighting cell, the cell's pages in the frame
  over its measured pages in the set. The rate speaks for the target's pages.
- **`--weights none`**: the pages are pooled as drawn. The rate describes the sample's make-up: with a
  cluster limit, a collection in which no cluster has more pages than the limit, not the collection itself.

Each estimate carries a sentence (`speaks_for`) that names the pages it is about, the exclusions and the weights.
Weights are taken again over the pages measured, cell by cell: a page without a value leaves the other pages of its
cell to stand for it, and the estimate counts it as `missing`.

**Intervals** are percentile bootstrap intervals (`--resamples`, default 2,000; `--level`, default 0.95), the ends
taken as in a benchmark's rates. Within each cell of the set an estimate comes from, its clusters are drawn with
replacement, as many as it has; a cell of one cluster (a cluster held at its limit) draws its pages instead. With
`--resample pages`, every cell draws its pages. The two answer different questions: the draw takes pages, so
drawing pages follows the design's own randomness; drawing clusters also counts how much titles differ, as if
the collection's titles were themselves a sample of titles, and gives wider intervals. A
census cell and the pages of earlier sets are not drawn: they hold no sampling error, given what was taken before.
The weights are taken again in every resample. A cell's draws depend only on the seed, the set and the cell's name,
so every system measured on one record gets the same resamples.
