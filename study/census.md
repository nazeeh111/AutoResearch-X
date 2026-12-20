# How many discarded trials would have passed?

This is a separate prospective diagnostic specified while primary search
was running, before any study outcome was opened. Its own search records
are committed before any final evaluation. It never changes a primary
nomination. The forecast, proposal order, cost, hit criterion and population
come from the [primary protocol](protocol.md).

## A last slot with two uses

Keep the first r−1 exchange nominations. The remaining slot can confirm
the last incumbent or challenge one of the n = 48−r original rejects.
All trials start from scratch at the same price of five times 48 units.
This rule applies to the fresh panel only. It would not be cost matched on
an archive with different remaining training times.

Use each trial's last available probability, rounded as in the published
decision trace. Earlier rejects have older predictions. Write p₀ for the
incumbent score, pᵢ for reject scores and w for the probability vector
including the incumbent at position zero. Freeze the order, weights and
one draw per slate. Use the same uniform random number for all methods.

* **Keep** uses the original roster. It cannot identify missed successes.
* **Uniform** keeps the last incumbent half the time and otherwise tests
  a uniformly random reject.
* **Entropy** applies softmax to the entire pool, choosing the coldest
  feasible temperature. This adapts the entropy idea of
  [Chugg et al.](https://arxiv.org/abs/2208.11747) to our single slot.
* **Constrained** maximizes predicted hits under the identical risk limit.

### Risk and reward

The target μ is the fraction of original rejects that would pass. All
their hit labels Yᵢ are fixed before the random draw I. Return 1/2 on
I = 0 and 1/2 + (Yᵢ − 1/2)/(n wᵢ) on a challenge. Average estimates
without clipping. Conditioning on the sealed information, its expectation
is μ. The variance is Σᵢ 1/wᵢ divided by 4n² minus (μ − 1/2)².
All sums here run over rejects only.

This centering is minimax among unbiased estimators using the one draw.
Unbiasedness under a flip of any one label forces the two possible outputs
on that reject to differ by 1/(n wᵢ). Thus any other such estimator adds
an index-dependent offset with weighted mean zero. The incumbent label
cannot affect this offset since it is unrestricted. Compare a most balanced
label vector and its complement. Their cross terms cancel on averaging
and the squared offsets can only increase their average risk. These
vectors attain the worst risk for the centered estimator. Additional
independent noise cannot help.

Set Σᵢ 1/wᵢ ≤ 2n². Uniform attains equality. For any ceiling d above all
scores, Cauchy–Schwarz bounds total predicted reward of the slot by

    d − (Σᵢ √(d − pᵢ))² / (2n²).

Use wᵢ proportional to 1/√(d − pᵢ), scaled to equality in the risk
constraint. If d = p₀ is feasible, give the incumbent all remaining mass.
Otherwise raise d above the largest score until reject mass equals one,
giving the incumbent zero. This achieves the bound in either case. With
equal reject scores the solution is uniform among rejects, testing them
half the time if the incumbent is at least as promising and always otherwise.
The estimator guarantee needs no calibration. The reward optimization
refers to predicted probabilities only.

## Evaluation under full information

Run all 48 recipes and the baseline on all five seeds on every fresh slate
in a separate scoring pass. Reuse no primary fits. Verify that checkpoint
hashes, independent scores and decisions match every common job. This
costs **24,500 new fits**, or 1,176,000 training units before any retries,
and is charged separately from the unchanged 1,771 units per policy.
Count any interrupted slate at its full 11,760-unit authorization.

Measure recovery of genuine hits, the total number missed by each original
policy, hits missed by all of them, harmful transfers and early-to-final
ranking reversals. For the new comparison compute exact expected hit
counts by summing over possible last-slot draws on each complete slate.
Report actual drawn outcomes separately. Average by task first. For
constrained minus uniform, entropy and keep use the same paired bootstrap
construction with seed 68001, 20,000 draws and a simultaneous 95% band
over these three contrasts. Require a positive lower bound for an advantage.
This secondary family is separate from the primary and stopping analyses.
Variance refers to the estimator over a randomized audit design, not
uncertainty about transfer to other tasks. We do not tune from these
measurements or promote additional edits using the census.

Related problems include [active testing](https://proceedings.mlr.press/v139/kossen21a.html)
and [joint reward maximization and population estimation](https://arxiv.org/abs/2204.11910).
The narrow question here is the exact reward frontier of one optional
audit when even the incumbent is allowed to go untested.

### Counting missed hits

[The diagnostic](misses.py) counts a missed hit whenever a recipe passes
all five pairs but the policy did not nominate it. A joint miss was absent
from the union of all 13 original policies. Report both the number of joint
misses and how many slates contain one. An early drop reached at most one
training unit. A harmful transfer wins all three original pairs and fails
to win at least one of the two augmented pairs. Also tabulate strict losses
and the reverse transition. These settings change seeds as well as data,
so the counts describe fragility and do not isolate a cause.

Count strict pair reversals of unit-one validation quality versus terminal
mean independent quality across all 48 prospective trials. Report ties on
either axis separately. Also compare each hit against each miss, excluding
unit-one ties. On the archives, the analogous comparison uses the original
32 LCBench trials or the 48 architecture trials against their logged endpoint.
Count pooled pairs descriptively. The uncertainty analysis resamples whole
tasks.

[The launcher](gate.py) locks search commitments and assessment against
one another. It refuses to create a new commitment if any previous
assessment marker, scratch projection or outcome is present. A single
receipt binds all three search records and precedes the scorer's first
dispatch record. Use the top-level reproduction command for the complete
study. The pinned primary engine alone predates the two extra experiments.

### Separate decoder validation

An independent protocol review requested an order check in the two
[decoder applications](decoder.md). Before scoring either terminal panel
we [retrain](decoder_check.py) every unique development trajectory through
its longest requested prefix without a checkpoint restart. Check every
model and optimizer digest and every loss at the original segment boundaries.
Reconstruct the paid prefixes and decisions with the eight policies in
reverse order. This verification is a separate expense and supplies no
new observations to the scheduler. Once the rosters are frozen, compare
inputs and targets from the training and independent loaders byte for byte
at all 20 task, setting and seed combinations. Record digests only.
