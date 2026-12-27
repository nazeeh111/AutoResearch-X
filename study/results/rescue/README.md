# Rejected-trial audit records

Run `./reproduce rescue` for a short trace, `./reproduce rescue --verify`
for all registered comparisons or `./reproduce rescue --train` to start
from the pinned public data. The short trace uses only the Python standard
library. It checks the saved draw and scores. The complete verification
also refits the priority model. The full repeat compares every proposal,
choice, curve, score and state digest.

## Which numbers should I use?

Use [comparisons.csv](comparisons.csv) for the 40 direction-aware
comparisons and [analysis.json](analysis.json) for per-task means and
raw signed differences. **Correction to the raw bootstrap output.**
The original helper counted positive differences as better for every
metric. Fewer training units to the first hit are better. Consequently
the original fields `better_tasks` and `worse_tasks` for `target_units`
are reversed. For example, compared with the fixed prefix, ranked took
less work on zero tables and more on nine. Eight tied. The corrected
table derives all counts from the per-task scores. All deltas remain
ranked minus control. The original scores, signed differences and
intervals are unchanged. The raw archives are retained for exact replay.

The registered primary estimate is +0.0691 initial qualifications per
group versus uniform sampling. Its paired percentile 95% interval is
[+0.0205, +0.1265]. The simultaneous band for this contrast across
**ten controls** is [−0.1386, +0.2767]. Use the `comparisons` family for
simultaneous bands. A `simultaneous` entry inside the raw `primary`
object uses only one contrast. After refill the difference was +0.0075
[−0.0058, +0.0240] before multiplicity adjustment. A simple slope
priority had higher point estimates at the same risk and assigned work.
These comparisons establish no general advantage for the historical model.

## Chain of evidence

| Record | What it contains |
| --- | --- |
| [Protocol](https://github.com/nazeeh111/AutoResearch-X/commit/2c455f26eff918033d74ac0053e77137ffa1c603) | Fixed outcomes, 17 additional tables and one primary comparison |
| [Freeze](https://github.com/nazeeh111/AutoResearch-X/commit/ee89c501376a735a6fa5a3da3eb553920d1a80c4) | [Screen receipts](screen.json) and [136 groups](screen.jsonl.gz) committed before new long evaluations |
| [Long assessments](exam.jsonl.gz) | 20,400 fresh state digests, seeds, both scores and timing, with a [stage ledger](exam.json) |
| [Secondary analysis](diagnostics.json) | Single and multiple reject risks, ranking sensitivity, measured clocks, earlier costs and the [exploratory sequential comparison](../../sequential_protocol.md) |
| [Archive orders](archive-orders.json.gz) and [estimates](archives.json) | Two prior archives, ten methods and 2,828 groups. Each reverse control reverses the whole ordered list, including tied IDs. Quality remains on the scale of the individual architecture collection. |
| [Packing](packing/) | [Public freeze](https://github.com/nazeeh111/AutoResearch-X/commit/eb4c2ca4bbe726ee2d26ddc22b8bc591839c11c7), 32 paid candidate checks and two example patches on generated streams |
| [Single-winner follow-up](../../rare.md) | [New protocol](https://github.com/nazeeh111/AutoResearch-X/commit/323fd5cd857343dfdf5d43d8d76ea7893d55dc2e) and [80 frozen groups](https://github.com/nazeeh111/AutoResearch-X/commit/7eed0cdad8198499a516c07261ed978e28fced27) on ten further tables |

Three tables (boxing1, backache and hepatitis) account for 292 of the 380
qualifying rejects. Their final blocks have 15 and 15, 22 and 23, and 19
and 20 rows respectively. Six restarts share two assessment blocks.
The bootstrap uses tables as its units. On 84 of 136 groups there was
nothing to recover. A 5% limit for missing five winners need not protect
one winner. These benchmarks measure search behavior and cannot validate
medical, credit or other decisions about people.

For the live example run `python3 -m examples.packing.retest`. To check the
published draw, run `python3 -m examples.packing.retest --out study/results/rescue/packing --verify`.
The evaluator regenerates each score on verification or resume.
The two accepted recipes tied on bin counts across all 288 final streams.
Trial 12 implements ordinary best fit. Count qualifying recipes separately
from distinct algorithms. The patches are never applied to your checkout.

## Does the result extend to a solitary winner?

The [second protocol](../../rare.md) protects even a single qualifying
reject. Read [the ten corrected comparisons](rare/comparisons.csv) and
[the full analysis](rare/results.json). The same sign convention applies
here as in the first study. For a lower-is-better endpoint, use the CSV
counts instead of the raw bootstrap labels. History first took fewer
units on two tables, more on six and tied on two. The mean difference
was +16.3 units, paired 95% interval [−50.3, 71.7]. Restricting to the
first success charges the full authorized budget on a miss.

There were 726 qualifiers among 1,600 rejects. Five tables account for
721. Of 80 groups, 43 contained winners, only two had exactly one, and
in both of those every loser failed every check. This is an easy
single-winner case. The [proof](../../../output/pdf/rescue.pdf) also
covers the difficult case where each loser fails just once.

| Policy | Mean qualifying recipes | Expected paid units | Qualifications per million paid units |
| --- | ---: | ---: | ---: |
| History first | 5.661 | 10,599 | 534.1 |
| Uniform order | 5.668 | 10,600 | 534.7 |
| History first, fixed check order | 5.649 | 10,315 | 547.7 |
| Uniform, 12 whole tests | 5.445 | 15,184 | 358.6 |

All four methods have the same cap of 15,376 training units including
screening and long baseline fits. The first two meet the 5% miss limit
for a solitary winner. The last two lack this guarantee. Ratios use
unrounded means. The historical priority model also requires previous
experiments. These numbers cannot be read as discoveries per dollar.

The [screen archive](rare/screen.jsonl.gz) records the seed, decision and
state of each proposal. The [long archive](rare/exam.jsonl.gz) contains
12,000 independent restarts with paired original and transfer settings.
The [screen](rare/screen.json) and [assessment](rare/exam.json) manifests
record the charges. The paired reference is shared within each slate.
The two settings change both training volume and assessment block.

## How independent were the tables?

The ten-table study used new fits and splits. Two datasets match earlier
LCBench development tasks by name, row count and dimensions.
[Chess](../../rare_tasks.json) matches `kr-vs-kp` at 3,196 rows and
36 features. Segmentation matches `segment` at 2,310 rows and 19
features. See the [earlier crosswalk](../../protocol.md#locked-analysis-and-interpretation),
[development tasks](../../tasks.json) and
[OpenML task table](https://openreview.net/references/attachment?id=vN5rVptxOo&name=supplementary_material#page=17).
We treat these as familiar corpora. We cannot establish row-by-row
identity. The priority forest used only the preceding 17-table study.
No assessment label from the ten tables trained it.

Both sole-winner groups, chess/6 and segmentation/3, were on these
two tables. Removing both tables **after seeing the results** leaves
no solitary winners in the second study. The eight remaining tables
give +47.34 units for history first versus uniform [12.23, 93.26],
using 20,000 paired resamples and the same seed. Lower is better.
This is a sensitivity check. The registered ten-table comparison
remains primary. Removing the same tables from the scheduling study
leaves 21 of 25 faster with immediate FIFO and a median time ratio of 0.834.

We also applied the 73-check rule retrospectively to all 16 first-study
groups with a solitary winner. In backache/5, 17 of 19 losers failed
just one necessary check. In backache/7, 16 did. The exact detection
probabilities under the randomized audit were 97.21% and 97.84%.
Across the 16 groups detection averaged 99.69%. Uniform row order
with shuffled checks achieved 99.71%. The same prefix with fixed check
order reached 100% on these groups, although it has no such general
guarantee. Do not interpret this diagnostic as a prospective single-winner
test. [Recompute the analysis](../../rescue_sensitivity.py) or inspect
[all per-group values](sensitivity.json).

## Clean repeats and costs

Each panel was refitted in a separate clean checkout with the same
inputs. Inspect the [repeat receipts](repeat.json), which include the
checkout revisions, original and repeat clocks, distinct archive hashes
and matching scientific digests.

| Panel | Checkout | Training units per run | Long fits per run |
| --- | --- | ---: | ---: |
| First | [25c9e89](https://github.com/nazeeh111/AutoResearch-X/commit/25c9e89ece0128edd019a36e839a3fdcf3db5988) | 2,065,024 | 20,400 |
| Second | [859757a](https://github.com/nazeeh111/AutoResearch-X/commit/859757afeb27bbaf00d4f1d6ab73a904ab484cec) | 2,320,640 | 12,000 |

The first was a fresh GitHub clone. A network transfer failed before the
second checkout was usable. A local clone at the GitHub-verified revision
with independent Git objects supplied the second clean tree. A restart
before any paid training left no attempt files. All 432 original and
repeat groups finished with no extra paid attempts in the censuses.

Both repeats reproduced every fitted-state hash, baseline, proposal,
priority, native score, reference score and decision. The second report
digest excludes `candidate_cpu_s`, a counterfactual CPU charge derived
from each run’s observed timings. The comparison retains both timing
manifests. The repeat is a check of the same inputs. Do not add its rows
to a statistical sample. Running `./reproduce rescue --train` checks a
new pair of local runs against the original data.

[commands.csv](commands.csv) records timed research commands for this
study. Each row uses elapsed, user and system seconds from the outer
process timer. Elapsed times can overlap on this shared CPU host.
For the worker and training breakdown, use the stage meters in the
receipts. Training and scoring durations are included in the stage clocks.
Separate the 1,835,040 historical training units in [diagnostics.json](diagnostics.json)
from new acquisitions. The generator used a deterministic Latin hypercube.
No paid model calls or rental charges were incurred. Electricity, tooling
outside the timed stages and human effort have no dollar estimate here.

The rehearsals used earlier tasks only. A schema check rejected duplicate
column names. A rehearsal produced measurements but lacked a timer, so it
was charged and repeated. A checkpoint example initially failed on an
import before training, and an early accounting check used the wrong
seal format for the first panel. Corrected checks are recorded separately.
The missing clock for the interrupted pre-training command stays blank.
Both the screen and the assessment commands refit the historical
ranker. Each fit has a separate `fit` timer in the two stage manifests.
The ledger excludes software tests, packaging, drawing figures, hosting
and review. Historical logged archive seconds are separate from replay
CPU time.

## What parallel execution changed

[The timing plan](../../dispatch.md) separates the first 27 groups from
the other 189. The two censuses were already public. This tests how quickly
a lab can buy the same evidence on a shared arm64 CPU. It cannot count as
new quality evidence. The [pilot](workers.json.gz) tested three schedules.
Its results motivated adding synchronized FIFO to the [four-way repeat](worker-repeat.json.gz).
Local commit `3797c8a7ea3668b358d739bd0794524c89f00297`
bound the order, seeds, statistic and maximum spend before that run.
The remote was unavailable at the time.

Each of four schedules trained **6,542 identical paired candidate checks**
and confirmed **509 recipes** in 82 groups. The same checks were bought
for each rejection, too. Each arm spent 952,128 candidate units. All
shared 1,134 refitted references costing 149,184 units. The paired
comparison preserves exact purchases for each fixed draw. Compare
[the controller](../../../arx/funded.py) and the [independent reconstruction](../../../tests/test_worker_receipts.py).

| Four-worker schedule | Candidate wall seconds | CPU seconds | Mean seconds to first confirmation where successful |
| --- | ---: | ---: | ---: |
| FIFO, batches | 690.6 | 55.70 | 1.66 |
| FIFO, immediate | 591.1 | 55.94 | 1.52 |
| History, batches | 708.2 | 55.85 | 1.63 |
| History, immediate | 585.6 | 56.09 | 1.47 |

The primary comparison adds the seven elapsed times per table and
divides immediate FIFO by batched FIFO, then takes the median over 27
tables. Immediate dispatch took less time on 23 tables. The median
ratio was **0.848** [0.769, 0.903]. The analogous median process CPU
ratio was 1.007 [0.998, 1.018]. Both intervals use 20,000 paired
table resamples. These are different summaries from the ratio of the
pooled totals in the table.

Historical priority versus FIFO under immediate dispatch had median
time ratio 0.969 [0.906, 1.044]. The evidence favors taking the next
funded job as capacity opens. It does not favor paying for a forecast
purely for this dispatch choice. The clocks include thread startup,
training, scoring and reconciliation. They exclude the shared reference
and setup, both recorded separately. Overlapping workers can finish
sooner without using less total compute.

`./reproduce workers` checks the receipts. `./reproduce workers --train`
repeats the timings. Expect new times. A separate
[simulation](funded.json) replays 55,296 draws on measured outcomes,
assuming unit duration per check. Those step counts have no time unit
on real hardware.
