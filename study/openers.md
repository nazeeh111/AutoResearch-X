# How much does the proposer matter?

This is a separate extension to the [last-test study](boundary.md).
We added it while the historical bank was training, before opening any
new assessment outcomes. It does not change the two primary contrasts.
The goal is to compare the learned queue to sequential alternatives
under the same resource constraint and to separate selection of trials
from ranking them for confirmation.

## Matched pool

All policies have exactly the same Latin hypercube proposals, task,
trainer and seeds. No language model runs. These controls see only 12
of the 24 development prefixes, each eight units long. They spend the
unused 96 units on **one more long comparison**. Including unused credit,
the bill is 16 for the replicated baseline, 96 for screening, 576 for
the common long baseline and 1,920 for up to 20 comparisons. It totals
2,608 units with the same six-test requirement. The eight additional
paths on 120 slates cost 2,503,680 logical units. No new physical
training is needed. We record the timing for selection, historical
tuning, fitting and reading the paired tests independently.

Every selector sees the same first four proposals in order and the
observed baseline. Each of the next eight steps admits one distinct
proposal using only scores purchased so far.

* **Sample** continues in the supplied order.
* **Greedy** keeps the first best-scoring parent, including the baseline.
  It branches to the nearest unused recipe by absolute distance summed
  over six midrank-scaled coordinates. The earlier index breaks ties.
* **OpenEvolve** uses the actual pinned [population database](https://github.com/algorithmicsuperintelligence/openevolve/tree/96550a8c5d567ae074842db13bcab5c59ef30b80)
  for parent sampling. It uses the same nearest-proposal operator as
  greedy. The [adapter](../arx/policy.py) uses two islands, fitness
  increasing in negative loss, deterministic migration identifiers and
  [ordered membership](../arx/population.py). The offline
  [preparation script](../scripts/prepare.py) disables an unused embedding
  import. This exercise isolates archive selection. It does not test a
  code-writing agent or a complete upstream system.
* **Tuned Parzen** maximizes the product of smoothed good-to-bad density
  ratios over binned coordinates. Test two or four bins, good fractions
  of one quarter or one half, and symmetric pseudocounts 0.25 or 1.
  Choose the grid point with the highest number of discoveries in the
  48 historical development slates using current-score ranking. Break
  ties in the displayed nested order. The [test](../tests/test_openers.py)
  checks the histogram implementation against the original categorical
  Parzen score.

## Two rankings per selector

Rank these 12 by current loss, or by predicted success per expected
comparison from the frozen forest. Recompute all curve and recipe features
on the paid subset alone. Append all untried proposals in their original
order as possible replacements. Start each candidate only with the full
reserve available. Reclaim a disqualifying failure on any pair, even for
the control methods.

Commit all choices and both rankings before opening assessment. The
eight variants are scored on exactly the same six-pair criterion as the
other 14 policies. Every realized receipt is independently reproducible
from the selection archive, outcome census and price.

Compare each against value, deferred, the 24-trial current ranking and
the 24-trial learned queue. Compare the two rankings within each selector
as well. Use one simultaneous 95% family for all 36 differences, paired
by task over 20,000 draws with seed 318117. Compute the deferred policy's
expectation over the lottery exactly. For every arm retain the original
baseline if no candidate qualifies. Selection clocks include computing
both orderings. Do not sum them twice when reporting physical work.

## Repeat

Run `./reproduce opponents` to verify the published choices and outcomes,
including all sampled parents. This needs the pinned Python environment
and a Git fetch of the reviewed OpenEvolve files if absent. The measured
host used [dacite v1.9.2 source](https://github.com/konradhalas/dacite/tree/c789de1d53afcb5fb8a2b095a86a455516c633b1).
The launcher checks its ten Python files when wheel metadata is absent.
The regular install uses the pinned PyPI dependency. The full
command `./reproduce all` includes these steps. To run only this study
and the parent experiment in a fresh checkout use

```sh
./reproduce audit screen
./reproduce opponents freeze
./reproduce audit exam
./reproduce opponents score
./reproduce audit compare
./reproduce opponents compare
```
