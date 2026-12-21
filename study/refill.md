# Reusing a failed confirmation

We designed this follow-up **after** the [primary results](https://github.com/nazeeh111/AutoResearch-X/commit/1b51dbd8fd5a501c560b298e93d49ceeca15bdb8)
showed weak evidence for adaptive timing on new tasks. It uses a separate
problem family and new data. It cannot revise the original test. The
procedure below is specified before any follow-up search or assessment.

## Collecting unused confirmations

If promotion requires every paired comparison to pass, a conclusive
failure makes the remaining comparisons unnecessary for that decision.
Use the balance to test the next rejected trial. This is a narrow
application of the capping principle in
[ParamILS](https://arxiv.org/abs/1401.3492) and
[irace](https://lopez-ibanez.eu/doc/PerLopHooStu2017lion.pdf).
Here all candidates, reserve sizes, replacement orders, comparison orders
and scoring rules are immutable before any label is opened. Only the
assessor runs the [queue](../arx/confirmation.py). It gets one Boolean per
comparison and can neither rerank nor send outcomes back to the proposer.

A policy has r nominations at price K comparisons each. A successful
candidate consumes K. If the first failed necessary comparison is at
position j, the consumed prefix is c = min(j, K). A candidate completing
every pair can still fail an additional aggregate rule. Continue until
fewer than K comparison credits remain or the list is exhausted. A
single early failure saves at most K−1 credits, so by itself it cannot
buy another complete attempt. Spend any remainder in the original
order on omitted measurements of already rejected candidates, solely as
diagnostics. Do not reuse those scores to promote anything.

**Guarantee.** Fix an arbitrary outcome matrix and both orders. Every one
of the first r candidates can start, since i−1 predecessors use at most
(i−1)K credits. Every original success therefore still completes. For
any later success at position m, the exact time in comparisons is the
sum of the prefix costs through m, provided that sum is at most rK.
Indeed the successful candidate needs all K comparisons, so if this sum
fits it also passes the reserve check. For an original success this time
is at most mK. The inequality holds on every outcome matrix, simultaneously
for every budget of this form. It requires a genuine disqualifying witness
and equal comparison costs. If a further sealed replication test is
required of every initial success, reserve enough to check them all. The
same set-inclusion property then holds for replicated successes. The
claim says nothing about an average-only gate,
elapsed seconds or a latent optimum. Failure of a cheap proxy is never
a disqualifying witness.

## Population and unseen checks

Use [18 PMLB regression files](regression.json) with 200 to 40,768 rows.
We chose this purposive sample after checking metadata and split sizes.
[Schema verification](regression.py) reconciles each source with the
[upstream LFS pointers and feature lists](https://github.com/EpistasisLab/pmlb/tree/7c1f4bdc00136dc2e55c87fa6b8ba6e8af6d1a68/datasets).
The earlier [eight development tasks](tasks.json) supplied validation
curves only. They share no dataset names with this panel. Use the [same
forecast bytes](https://github.com/nazeeh111/AutoResearch-X/blob/0ff589c7ca64c09e7d74ce8b7c58e82c86c9c24a/study/models/fresh.json).
Exclude duplicate CPU releases, close copies of synthetic and pollution
panels and two preliminary candidates. For Chatfield the origins of
possible lag features are unclear. For Geyser a public schema search
exposed example labels. Neither was trained on. Group the four ordinal
problems, the two CPU tasks and the three synthetic function benchmarks
respectively. Treat the simulated pollen example as a separate geometric
problem. The remaining tasks each form a separate block.

Take the supplied scalar target. Use only absorbances from Tecator.
The music header omits V100 and includes V117 and V118. Remove **both**
coordinates under the [source schema](https://archive.ics.uci.edu/dataset/315/geographical%2Boriginal%2Bof%2Bmusic).
We do not interpret this target as a location. No geolocation or other
domain-specific claim is intended. Public metadata is incomplete and does
not establish independence of related records. Exact retained inputs,
normalized for signed zero, determine groups by a fixed hash with cutoffs
at 50, 70, 80 and 90 percent. This estimates interpolation across groups.
Dates do not define a temporal forecasting task.

For each task take four Latin hypercube slates, with the same six recipe
dimensions as the classifier. Train an actual scalar-output network with
16 hidden units, a Huber gradient, momentum and four minibatches of 32
per unit. Standardize using only the current training rows. Optimize mean
absolute error. Every published standardized error can be converted to
original units by multiplying by the corresponding training target
standard deviation in `scales`. An independent NumPy reduction verifies
every assessment from the final parameters.

Use two development seeds on training group 0 and at most 256 validation
items from group 1. Reproduce the baseline twice on both seeds, with and
without a checkpoint interruption. Apply the 13 fixed primary fresh-panel
policies to the mean validation curves with no regression-specific fitting.
Each order starts with that policy's own nominees. Append its remaining
trials in descending order of last funded depth and then in recorded
ranking order within each depth. Freeze all 72 slates and orders together.

Confirmation uses ten clean 48-unit starts and the corresponding common
baseline. Alternate five starts trained on group 0 and assessed on group 2
with five trained on groups 0 and 1 and assessed on the untouched group 3.
The seeds are distinct and paired across recipes. All three assessment groups
are closed during search. A hit must strictly improve every pair and
reduce mean error by at least 1% **separately in each group**.

After sealing the first gate on all 72 slates, open group 4. Reproduce
each initial success from scratch on three new paired seeds with training
groups 0 and 1, twice the horizon (96 units) and a correspondingly
stretched optimizer schedule. Require three strict wins and at least 1%
lower mean error on group 4. **Only a recipe passing all three groups
counts as a discovery.** Use NumPy scores for decisions and stop for
review if the native implementation disagrees on any necessary sign
or aggregate threshold, or if baseline mean error is zero. A failed
slate keeps the original recipe with a relative improvement of zero.
Otherwise report the gain of the first confirmed recipe in queue order.

## Controlled comparisons

Run four variants for every original policy.

* **Complete** always checks the original nominees on all ten pairs.
* **Reclaim** uses the first failed pair as a witness.
* **Two** requires at least one run in each setting before returning credit.
* **Random** uses first-failure stopping and shuffles only the backup list.

Spend **5,558 training units** per variant and slate. With s search
units for one start, spend 8 on baseline reproduction, 2s screening,
480 on baseline confirmation and 480r on the first candidate gate.
Since s + 240r = 1,527, this always costs 3,542. Ring-fence an additional
7 × 3 × 96 = 2,016 units for the new baseline and six replication tests.
First check all initial successes in the frozen order. Fill unused
replication capacity in the predetermined order with diagnostics that
cannot be promoted. Report units until sufficient evidence first exists,
censored at the full bill, assuming serial execution in this order.
The operator sees results only after all decisions. Report measured
evaluation and search times plus physical stage costs. This matches
training work. Time in seconds can differ.

Shared work counts in full for every consumer. A census checks all
remaining alternatives separately. Physical totals are 72 × 49 × 10 =
35,280 initial fits and 72 × 49 × 3 = 10,584 replications. Account for
them separately from the common policy price. Every completed slate
settles one registered start. A lost slate costs its full authorization
of 3,080, 23,520 or 14,112 units by phase. Earlier interrupted wall and
CPU intervals are unknown when no timing receipt survives. Refit
the baseline and first exchange nominee on slate 0 of each task from
source as a separate verification cost (27,648 more units).

**Primary contrast.** Average the reclaim-minus-complete change in
discovery count over the 13 schedulers within each slate. Average slates
within task, tasks within the 12 registered families and families equally.
Use a paired percentile interval from 20,000 whole-family bootstrap draws,
seed 43971. Require a positive lower 95% endpoint for an average empirical
advantage. Report raw totals and counts for every policy. Repeated policies,
slates and seeds do not increase the number of independent families.

**Secondary family.** Compare reclaim against complete separately for
exchange and halving. Compare exchange with one required pair against
exchange with two, shuffled backups and every other scheduler given the
same first-failure option. Use the same draws with a 95% simultaneous
max-deviation band over the 16 differences. Require a positive lower
simultaneous bound for a named advantage in this family. The intervention
can help a competing schedule more than the proposed one. There is no
claim that conditional retention or adaptive timing is necessary for
reclaiming compute.

The primary contrast cannot be negative. Report all family contributions
and the pointwise percentile interval as a sensitivity analysis over
this sample. A positive interval does not imply a distribution-free
guarantee of additional discoveries or correct for multiplicity of
individual trial claims. The additional 96-unit evaluation is an
independent operational safeguard against selection from the first gate.
