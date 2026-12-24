# Evidence and decision history

Run `./reproduce proof --trace` at the repository root to follow one
recovery and one loss on classification, then a backup that won all
13 comparisons on regression. These cases were chosen after scoring.
For every search and every method use the records below.

## What was fixed before assessment?

| Panel | Plan or precommit | Decisions on GitHub before evaluation | Outcome records |
| --- | --- | --- | --- |
| Historical curves and 25 fresh classifiers | [Primary](https://github.com/nazeeh111/AutoResearch-X/commit/0ff589c7ca64c09e7d74ce8b7c58e82c86c9c24a), [stopping](../continuation.md), [audit](../census.md) | [1,514 searches](https://github.com/nazeeh111/AutoResearch-X/commit/c731c26ef5a1dbae3ae561d21ac30ad6602aa038) | [Methods](methods.csv), [tasks](tasks.csv), [intervals](statistics.json), [rejects](census-results.json) |
| 18 regression tasks | [Protocol](https://github.com/nazeeh111/AutoResearch-X/commit/dadbfe2990072f5f257ab0db4cd1d09e6742e8a1) | [First 72 queues](https://github.com/nazeeh111/AutoResearch-X/commit/63184c7ac001e487aeb1e4f184eaab0e25d987fc), [independent replication](https://github.com/nazeeh111/AutoResearch-X/commit/5045ca5baef3fa99239192285a1369ae5e7f2f92) | [Replicated outcomes](refill/results.json), [sensitivity](refill/sensitivity.json) |
| Byte decoder and lookup tables | [Two applications](../decoder.md) | [Two slates and replay](https://github.com/nazeeh111/AutoResearch-X/commit/0f4680aa9d313a8ea6d01b035f75e67c56bb57a8) | [Scores and costs](decoders/summary.json), [patches](decoders/patches/), [weights](decoders/checkpoints/), [Verilog](decoders/hdl/) |
| 13 additional tables and seven time series | [Long-run goal](https://github.com/nazeeh111/AutoResearch-X/commit/76d24d1215e7383ec6e5f729a4719a9b4c0833ea), [eight controls](https://github.com/nazeeh111/AutoResearch-X/commit/9e6c9531bc764d98b16bc76819cc22f10aac287e) | [120 slates and decision tables](https://github.com/nazeeh111/AutoResearch-X/commit/f57b949c74e5089434b58919733c9a739cc21a0f) | [Proxy and audit](boundary/results.json), [sequential selection](boundary/opponents.json.gz) |

Each follow-up was designed after examining the preceding results. We
used additional tasks and locked each new policy before assessment.
The source and receipt digests detect mismatches given a trusted commit.
The operator can access the public datasets. No technical mechanism can
prove a person never inspected them. The policies never receive final
evaluation feedback.

## Read one result at the right scale

* **Historical.** The 810 LCBench slates use test balanced accuracy at
  epoch 50. Qualification requires beating at least 72 of 80 reserved
  configurations. Per 375 epochs, exchange averaged 2.837 qualifying
  nominees against 2.007 for halving. The difference was +0.830 with
  simultaneous band [0.427, 1.232]. A fixed six-test tree control
  averaged 2.915. [Logged-time sensitivity](deadlines.json) is retrospective.
  At its reference deadline, the same three methods averaged 2.367,
  1.672 and 2.593. The 604 architecture slates have only validation
  endpoints. Neither archive supplies fresh, multi-seed confirmations.
* **Classification.** A recipe must win five fresh starts across two
  settings and lower mean loss by at least 1%. Exchange earned 1.87
  hits per 1,771 units. Halving earned 1.98. The difference was −0.11
  [−0.42, 0.20]. [The census](census.jsonl.gz) includes all 4,800
  candidates and the shared baselines. Of 112,800 within-slate pairs,
  28,807 reversed order. Of 408 candidates winning the original three
  comparisons, 97 lost at least one transfer comparison. The 13
  policies missed 41 of the 292 qualifiers. See the [definitions](../misses.py),
  [counts](reversals.json) and [decomposition](opportunity.csv).
* **Regression.** The [registered rule](../refill.md) uses ten paired
  comparisons at 48 units and three new starts at 96 units. Reassigning
  a failed candidate's unused comparisons yielded 0.296 replicated hits
  per 5,558 units versus 0.246 when completing every test. The estimate
  averages over 13 schedulers and 12 families. Pooling without weights
  gives 308 versus 260 hits, counting a recipe again under each policy
  that found it. Only 29 different recipes passed both stages out of 3,456.
  Of 237 qualifying at 96 units alone, 208 failed the shorter requirement.
  [Removing that requirement](../reservations.md) changes the goal.
* **Common long-run goal.** Each of 22 policies pays 2,608 units. Only
  success on six fresh long comparisons and the two mean thresholds
  qualifies. The [proxy experiment](../boundary.md) integrates over the
  reject lottery exactly. Its realized draws are also saved.
  Of 709 long-run qualifiers, 389 failed the cheap signal. The veto
  tests each affordable candidate only after a positive signal. The
  optional planner can also bypass a recipe or test directly. Their
  means were 0.775 and 1.100 per search, a **whole-policy** difference
  of +0.325 with simultaneous 95% band [0.083, 0.567]. Of 39 extra hits,
  32 came from time series. The [paired paths](../../demo/build.py)
  show 44 recoveries and five displacements. Of the 44, 38 failed
  the short test. **What did buying a signal add?** Disabling just that
  option in the same planner scored 1.092. Allowing it gained ten and
  lost nine, a difference of +0.008 per search [−0.250, 0.267].
  Halving scored 1.183. Delaying the audit changed expected hits by
  −0.006 [−0.247, 0.236] versus early auditing with the same reuse.
  The highest observed mean was 1.200 for tuned Parzen ranked on
  current loss. None of the 36 added contrasts excluded zero.
  The [sequential controls](../openers.md) isolate parent choice and
  reranking. No language model proposed edits in these panels.

Differences are first method minus comparator. The [protocol](../protocol.md)
specifies the different multiplicity adjustments. Intervals resample
whole tasks or families, never seeds as independent tasks. They describe
uncertainty across these purposively selected workloads. A discovery is
a distinct qualifying recipe within one search under its operational
criterion. It does not certify a new algorithm or a population effect.

## Check the records

The first [search archive](search.jsonl.gz) links through [the freeze](freeze.json)
and [barrier](barrier.json) to [outcomes](outcomes.jsonl.gz). The regression
directory binds the three stages with [seal](refill/seal.json),
[gate](refill/gate.json) and [completion](refill/complete.json) manifests.
The [final panel](boundary/) separates history, screening, selection
and examination. Files ending in `.jsonl.gz` contain one JSON record
per line after gzip decompression. Files ending in `.json.gz` contain
one JSON object. Read the [reproduction commands](../README.md#replay-or-retrain)
before comparing [repeat](repeat.json) or [final panel](boundary/repeat.json)
digests. Same-seed repeats add no independent evidence to the intervals.

**Costs.** [Historical charges](historical.json) are logged runtimes.
[Actual execution](resources.json), [method prices](methods.csv),
[replication](refill/results.json), [decoder work](decoders/summary.json)
and [proxy study](boundary/results.json) distinguish physical acquisition
from charging each policy its own full budget. Shared fits, censuses of
rejects, reference evaluations and independent repeats have their own
costs. Timers can overlap. End-to-end reproduction, data download,
verification and model-fitting overhead need separate accounting from
policy-specific training work. These CPU runs used no paid inference.
Local dollar rates are set to zero. Power, hardware and staff time still have costs. The
[earlier matched language-model study](../../evidence/results.md) has
separate [inference and resource charges](../../evidence/costs.csv)
and retains all four outages.

**Reconcile the clocks.** In [command costs](commands.csv), `wall_s`
measures elapsed time. The first two rows use internal phase meters
because the outer timer was unavailable. Later rows include command
startup. The `cpu_s` column records what each timer reported. In a
multi-process launch that number can omit child work. For example,
the first repeat of the earlier panels reported 654.55 CPU seconds at
the command level, while the [phase meters](repeat.json) recorded
1,220.09 including worker time. Use phase meters to estimate compute
and command elapsed time for turnaround. Never add the two.

The regression search measured 326.18 seconds inside a 377.18-second launch
that failed after sealing. Its recovery spent 39.17 seconds checking
that seal. Both launches together used 416.35 seconds and 142,268 units,
with no repeated training.

The first classifier, regression and decoder panels used 1,539,686,
2,851,772 and 19,976 training units including the classifier census
and 196 uninterrupted decoder checks. The same-seed repeat incurred
all three costs again. Separate 468-, 20- and 46-state checks added
31,104 units. Units mean different amounts of work across domains.
A zero in the work column can still cost CPU time. The packing example
counts stream batches. The ledger covers the recorded study, application
runs and listed checks. It excludes exploratory development, unmetered
setup, code review, software tests and publication. We have no machine
energy or rental bill.

**Buying history.** The final panel used 734,016 units to acquire the
bank, 107,040 for the screens and 1,728,000 for the census of long tests.
The [two executions](boundary/repeat.json) each cost 2,569,056 units.
The four commands took 3,300.52 and 2,711.53 elapsed seconds. With an
existing bank, the optional policy averaged 0.422 discoveries per thousand
training units. Charging the entire bank to that policy's 120 searches
cuts it to 0.126. Halving needed no bank and earned 0.454. The [forecast
diagnostic](boundary/brier.json) was added after the protocol and is
descriptive. Run `python3 -m study.reliability` in the locked statistical
environment. The error is the mean squared difference between predicted
hit probability and binary outcome, averaged over the full census.

## Application records

* [Packing](packing/) includes an offline-verifiable decision, exact
  diffs, all measured jobs and [adapter checks](connections.json).
  Run `python3 -m arx replay study/results/packing --trace 0`.
* The [byte search](byte/) and [circuit search](rtl/) are CLI checks on
  familiar domains. They use their own trial numbering, seed streams and
  reject draw. Each includes the header and complete frozen history, a
  second loss calculation per final checkpoint and qualifying patches.
  [The runner guide](../../docs/exchange.md) gives exact commands and the
  failed first resume attempt. Local optimizer and worker folders stay
  private. For an archived checkpoint pair use the separate
  [eight-policy application study](decoders/).
