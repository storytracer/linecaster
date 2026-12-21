# Sampling designs

How linecaster draws a sample from a large collection by a declared design, records what it drew, and reads a rate
measured on the sample as a statement about a stated population. Terms are the [glossary](glossary.md)'s. The run
option `--sample` is something else: it picks the pages one run reads ([running](running.md#samples)).

    linecaster sample draw DESIGN POPULATION OUT [--total T] [--seed S]
    linecaster sample estimate OUT VALUES --numerator COL [--denominator COL] [--by COL]
        [--target population|stratum:<name>|set:<name> ...] [--weights design|none|strata] [--via SET]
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
- **`--weights strata`** (targets `population` and `stratum:<name>`): each stratum is estimated by itself and the
  strata are summed. A stratum the draw took whole (a census) counts each page once and has no sampling error. A
  sampled stratum is drawn by the last set whose strata hold it; where that set's other strata are all censuses,
  its pages are post-stratified by the set's weighting cells (a page stands for the stratum's pages in its cell's
  frame, the census strata's pages left out, over the stratum's measured pages in the cell), otherwise it is
  `stratum:<name>` with design weights. Only the sampled strata are resampled. A design with a census of each rare
  feature and one sampled set over all strata reads this way.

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

## Reports

`linecaster sample report RECORD SCORES... --out OUT` reads scored runs on a drawn sample (each `SYSTEM=FOLDER`, a
folder `linecaster score` wrote) and reports every system's rates from the record
(`linecaster.evaluation.report`). It is `sample estimate` for many systems and measures at once, with variants and
differences between systems; it runs no pipeline.

RECORD may also be a **page list**: a text file of page ids, or a table with `page_id` (and `cluster`, `item_id` and
any columns for variants). The pages are read as a simple random sample: one set, `sample`, and one weighting cell,
so the design-weighted rate is the plain pooled rate, and its resamples draw from the list. `--frame N` names the
pages the list was drawn from (not known when not given, which changes no rate); `--census` says the list is every
page of its frame, so nothing is resampled. `--fpc` (with `--frame` and `--resample pages`) applies the
finite-population correction: every resampled value's distance from the estimate is shrunk by √(1 − n/N). A page's
cluster is its `cluster`, else its item. `--cluster-column COLUMN` makes another column
of the record or of `--pages` the clusters (what is resampled, and what the `clusters` and `post` weightings group
by): volumes of a periodical, for example, in place of its title.

**Page measures** (`OUT/measures.parquet`, `linecaster.page-measures/3`; `/1` and `/2` are read, upgraded, where their furniture-neutral comparison was made with the settings of the entry `furniture-neutral`, and refused otherwise): a row per system
and page, and per column its numerator and denominator on that page (`<name>.numerator`, `<name>.denominator`). The
columns are the benchmark's measures' rates as the evidence record pools them: `<column>_<text>_<lane>` for the
measures of texts, elements and tables, `<column>` for the others ([rates](evaluation.md#values-and-rates)), each the
sum of the rate's numerator values over the page's rows of that measure over the sum of its denominator values (a
denominator of 1 counts the rows). A page without a measure's rows has nothing measured (0 and 0). `--measures FILE`
reads such a table instead of scored folders. The table's metadata names each column's measure, scorer, rate, the
scorer's hash and the measure's pooling (`micro` or `macro`, as the scoring pooled it; a column of a scoring before
0.20 pools `micro`), and each folder's files with their `sha256`, the benchmark and the linecaster that scored. Folders
whose column of one name was computed by another scorer, or by one with another hash, are refused in one table.

**A scored text the scoring did not score** (`--text ID`, default `furniture-neutral`; for each `--lane`, default
`alnum`): every rate of each measure of the `text` slot whose scorer runs in linecaster's process, by that scorer, as
the scoring would name it (`cer_furniture-neutral_alnum` for `cer: ocrd-cer`), computed from the scoring's `texts`
export (`prepared/texts/texts.parquet`: the ground truth's `full` and `body` texts and the output). Where the scoring
scored the text in that lane, its rows are read instead; both give the same numbers. The scored text is a catalog
entry ([evaluation](evaluation.md#rendering-both-sides)); one that renders layers the export does not hold is
refused. It changes what is compared, not the measure. For `furniture-neutral` (the ground truth's `body` text
against the output with the page's furniture set aside), `furniture_written_<lane>` is also written: the share of the
truth's furniture words found anywhere in the output, a summary computed by no scorer. Such columns are computed by
the linecaster that writes the report, in its lanes: the table's metadata names the scored text and the lanes by
their hashes (`computed`); the scorers' measures are the scoring's.

**Two ways of one measure** (`linecaster.evaluation.report.ways(folder, column, quick, suite)`): two rates of one
scored folder that measure the same, a scorer in linecaster's process and the suite it stands for (the page rates of
`omnidocbench-edit-text` in the lane `omnidocbench-text` and `omnidocbench-suite`'s text score), as two parts of one
column, the systems `<folder>:quick` and `<folder>:suite`. Written as one table (`write_measures`, whose metadata
`ways` names both rates with their scorers and hashes), their paired difference (below) on the same pages and
resamples says how far the quick way is from the suite's. Two identical ways differ by 0 [0, 0].

**Rates** (`OUT/rates.parquet`, `.csv`): for each system, measure (`--measure`, default all), pooled as its column's
pooling says: a `macro` column's rate is the mean of the pages' rates, each page with a denominator once, as the
evidence record's, a `micro` one's the ratio of the sums (`<measure>@page` is the mean of the pages' rates of a
`micro` column too), target (`--target`,
default the population and every set), weighting and variant, an estimate as above, with `pages` and `clusters`
measured (pages with a denominator), `missing`, `too_few` and `speaks_for`. A rate is **too few**, without a value,
under `--min-pages` (30) pages or `--min-clusters` (5) clusters.

| Weighting (`--weighting NAME=…`) | Each page counts |
|---|---|
| `none` | once: the pages pooled as drawn |
| `design` | by its weighting cell in this record |
| `strata` | by its stratum, each estimated by itself and summed (targets `population` and `stratum:<name>`): a stratum the draw took whole (a census) counts each page once and is not resampled; a sampled stratum whose set's other strata are all censuses is post-stratified by that set's weighting cells, each page standing for the stratum's pages in its cell's frame over its measured pages there; any other sampled stratum is `stratum:<name>` with design weights |
| `post-expected:TABLE` | as `post:TABLE`, but a cluster has its own cell where its expected pages in the set (the set's size times its share of TABLE's pages) are at least 10 and at least one was sampled: the cells follow from the counts, not from the draw |
| `post:TABLE` | by its cluster's known size: post-stratified by cluster to the page counts of TABLE (columns `cell`, a cluster, and `pages`); a cluster with fewer than 5 pages in the set is pooled with every other such cluster, and with the clusters of TABLE not sampled, in one cell |
| `clusters` | not by pages: the rate is the mean over the target's clusters of each cluster's rate over its measured pages, every cluster once (title-balanced); its interval draws clusters with replacement |
| `cells:RECORD` | by the weighting cell its cluster has in the same set of another draw of the same population table, with that cell's pages in that draw's frame (post-stratification) |
| `cells-sampled:RECORD` | the same, with that cell's pages in that draw's set: the make-up of the other draw's set |

The default is `as drawn=none` and `design=design`. `cells:` makes two draws comparable: the earlier, smaller
draw's pages weighted to the later draw's cells speak for the same population as the later draw's.

**Variants** are domains. `--variant "NAME: COND; COND"` keeps the pages where every condition holds, on the
record's columns, a page table's (`--pages`) or a system's own flags (`--flags`, a table with a `system` column:
checks of each system's output); `--split COLUMN` makes one variant per value. A condition is `column` (true),
`!column` (false or missing), `column==value`, `column!=value`, or `column>=n` (also `<=`, `>`, `<`). A page outside
the domain adds nothing but keeps its place in its cell, so the rate speaks for the target's pages in the domain.
A findings table given to `--pages` (a page column and `check`) becomes a column `check:<id>` per check,
`flagged` and `flagged:<action>`. `--exclude FILE` is different: the pages it lists have no value in any rate, and
their cells' other pages stand for them.

**Paired differences** (`--pairs MEASURE`; `OUT/pairs.parquet`, `.csv`): for each pair of systems (`--pairs-system`,
default all) and, as a family of its own, each system against `--reference`, the difference of the two rates on the
same pages in the same resamples (with a system's flags, the pages where neither is flagged), its percentile
interval, the bootstrap p-value `min(1, 2·min((#{d ≤ 0} + 1)/(B + 1), (#{d ≥ 0} + 1)/(B + 1)))`, and Holm's
adjustment within the family. A pair **separates** where its interval leaves out 0, after Holm where the adjusted
p-value is under 1 − level, and is **beyond the noise** where its interval leaves out `[−noise, noise]`
(`--noise`, the ground truth's own error rate, measured elsewhere). With B resamples no p-value is under
1/(B + 1): Holm over k pairs needs B well above k/(1 − level).
`--p-value normal` takes the p-values from the bootstrap standard error instead (`2Φ(−|d|/se)`), which has no such
floor. With `--noise`, **beyond the noise after Holm** is the normal test that the difference lies beyond
`[−noise, noise]` (`2Φ(−(|d| − noise)/se)`, 1 inside it), Holm-adjusted within the family: the margin as an
a-priori equivalence bound.

**Groups** (`OUT/groups.parquet`, `.csv`): for each measure, target, weighting and variant with pairs among the
systems, every largest set of systems of which no two separate after Holm is a group, lettered from the group whose
best system has the lowest rate. A system can be in several groups, and within a group the rates' order says nothing.

`OUT/report.md` holds the tables; `OUT/report.yaml` (`linecaster.report/1`) every input by `sha256`: the record's
files, the design's and the population's hashes, the measures table and each scored folder's files, the other
records of the weightings, the page tables, flags and exclusions, the run manifests given (`--run SYSTEM=FILE`),
the ground truth's revision as given (`--ground-truth`), the options, and the linecaster that wrote it.
