# How many discarded trials should we retest?

This plan fixes the decision and analysis before any of the new long
evaluations. It follows the earlier [proxy study](boundary.md). Its
twenty workloads now count as **historical training data only**.
We examined those outcomes, including alternative forecasts and rankings,
before choosing this design. These are sequential studies.

## Target

We want to find distinct recipes prematurely discarded by an eight-unit
validation screen. Every policy faces the same rejected pool and the same
six-pair criterion. A second goal is a design guarantee. If at least five
of the twenty rejected trials would pass, the probability of finding none
in the ten selected for a full decision should be at most 5%. This is a
per-pool guarantee over the draw, conditional on fixed potential outcomes.
It makes no promise of finding a solitary winner. Results are averaged
over the complete lottery. No outcome from a final check reaches the
proposer, ranking model or plan.

## Workloads and labels

Use the [17 additional PMLB tables](rescue_tasks.json) from the revision
pinned in [sources.py](sources.py). Verify compressed bytes against
SHA-256 values checked against the upstream Git LFS pointers. We inspected
schemas, group sizes and training class coverage. We chose a purposive
set with complete training classes, avoiding ambiguous target fields, tiny
splits and variants already used. Some are small or synthetic. Several
relate to health, credit or legal data. This is a benchmark of a search
procedure. It makes no claim about decisions concerning people.

Remove the ID in backache. Normalize signed zero in the inputs. Partition
groups of identical retained inputs by a salted hash into 60% training,
15% validation and two 12.5% final groups. Fractions are by group. Parse
targets for the first two partitions only in the screen stage. Standardize
on the fitting rows of the respective setting. Use the previous CPU MLP,
16 hidden units, 32 examples per update and four updates per work unit.
Start eight independent recipe slates per table. Each uses 24 recipes from
the first half of a seeded 48-point Latin hypercube. Repeat the baseline from scratch and from a
checkpoint at four units. Reject any mismatch. Rank all 24 by loss at
unit eight. Exclude the four leaders from the rescue pool.

For every recipe and its shared baseline, use six paired fresh starts of
96 units each. Alternate training on the first block and on the first two
blocks. Use separate assessment groups for those settings. Require strictly
more than 1% relative loss reduction in **every** pair. A separate NumPy
forward pass must agree with the training score to within 1e-9 and yield
the same Boolean comparisons. Report transfer failure after three wins
in the original setting. Separately count those original winners whose
mean loss in the other setting is worse than baseline. Count reversals between the eight-unit validation
score and mean long score on all 24 recipes, excluding ties. Complete the
entire census independently of which observations any policy can buy.

## Frozen choices and controls

Train one 96-tree ExtraTrees regression model on the 2,400 previous
rejects, using the first eight observations, recipe attributes and baseline
gaps. Use the earlier six long scores to define the new, stricter target.
Use 0.7 of features per split, minimum leaf size eight, one thread and
seed 87411. The forecast is a priority score. Its calibration has no
role in the coverage proof.

Each method pays 6,544 training units. Count 16 for the repeated baseline,
192 for the initial screen, 576 for the common long baseline and 5,760
for ten complete candidate batteries. Retest controls spend one battery
on a fresh 24-unit screen of all 24 candidates and can test nine rejects.
Keep an unspent balance on the bill if no candidate can use it. We count
each method's assigned work even when it can share a physical measurement.
Report model-fitting overhead, the historical price and physical census
cost separately. The proposals have no paid model or inference calls.

* **Ranked** protects three leaders in the learned reject order with
  probability 34/75 or four with probability 41/75. Fill the rest of
  ten seats uniformly without replacement, then assess in priority order.
* **Uniform** samples ten, then uses the same priority to order them.
  **Fixed** protects three. **Either** mixes the entirely greedy and
  uniform samples to reach the same 5% worst case as ranked.
* **Current**, **slope** and **retest** change the ranked policy's order
  to validation at eight, improvement from three to eight, or validation
  on the additional run. Use the same risk limit and the corresponding
  slot count. The fresh 24-unit run uses a 24-unit learning-rate schedule.
  At most 256 validation rows are used for either screen. **Greedy** controls use just the top ranks under each of
  these orders and the historical model, with no miss guarantee.

Seal the entire search archive, rankings and illustrative draws before
opening any new final targets. Every committee member is guaranteed a
decision. For the refill comparison, a failed required pair frees unused
checks for additional rejected trials in the same fixed order. Start a
trial only with all six checks available. No observation can restore a
failed recipe. The diagnostic draw uses a fixed seed for replay. For
the mathematical guarantee in a real audit, draw once independently of
the outcomes, with the ranking, stopping rule and threshold already fixed.

## Analysis

The sole primary contrast is the expected **number of qualifications
in the initial sample**, ranked minus uniform. Both can evaluate all
ten fully at the stated budget. Report a paired 95% percentile bootstrap
interval, resampling the 17 whole tables 20,000 times with seed 180261
after averaging their eight slates. The tables are the units of analysis,
regardless of the numbers of seeds or possible subsets.

Secondary outcomes are recovered count after reallocation, probability
of at least one recovery and restricted work to first recovery. Charge
the cap on failure. For each of these and the initial count, construct a
simultaneous band over the ten comparisons with ranked using the maximum
absolute centered difference in each resample. Keep each family separate.
Use [exact subset counting](rescue_metrics.py), including failure costs.
Also report the probability of missing every winner in the initial
sample on slates with one to four and at least five rejected winners.
Describe sensitivity to reversing the history order. Treat these and any
replays on the previously examined LCBench and architecture archives as
descriptive. Archive endpoints are not new independent confirmations.
Keep unfavorable results, interruptions and invalid inputs visible.
A complete repeat under the same seeds tests reproducibility only.
