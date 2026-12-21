# What problem does this solve?

An experiment can improve a short validation run and still fail a longer,
independently restarted test. Two teams can agree on how to rank the
current candidates but disagree on whether to keep searching. Every extra
round takes money or training work away from the final comparisons.

The question in this release is **which cheap measurements are worth
giving up one complete confirmation?** The main experiment holds the
candidate list constant. This makes the proposed order, continuation rule
and cost of moving the cutoff independently testable.

## What to compare

| Earlier approach | What it contributes | Test in this project |
| --- | --- | --- |
| [Karpathy's autoresearch](https://github.com/karpathy/autoresearch/blob/228791fb499afffb54b46200aca536f79142f117/program.md) | Fixed five-minute single-device training and iterative keep or discard | [Verified upstream log](../docs/upstream.md) and a greedy proposal component in the earlier matched study |
| [OpenEvolve](https://github.com/algorithmicsuperintelligence/openevolve) and [ShinkaEvolve](https://arxiv.org/abs/2509.19349) | Diverse parents, program mutation and novelty selection | Earlier [population adapter](../arx/population.py) uses OpenEvolve. This release can also consume agent proposals in a fixed order. |
| [Successive halving](https://proceedings.mlr.press/v51/jamieson16.html) and [Hyperband](https://www.jmlr.org/papers/v18/16-558.html) | Prune many cheap starts to fund longer training | Equal-work halving schedules, a development-tuned schedule and every fixed stop using the same forecast |
| [Egele et al.](https://arxiv.org/abs/2404.04111) | Discarding after only one epoch can be competitive | A single-epoch screen on both archives, including its later training and terminal cost |
| [PASHA](https://arxiv.org/abs/2207.06940) and [FlexHB](https://arxiv.org/abs/2402.13641) | Use ranking stability to adjust resources, or bring back a stopped trial | Mask turnover, replace reopening with an extra early start and compare randomized challenges |
| [Freeze-thaw](https://arxiv.org/abs/1406.3896) and [DyHPO](https://arxiv.org/abs/2202.09774) | Choose which configuration to continue | Make the action set finite and measure each possible stopping depth on the same shortlist path |
| [Predictive halving](https://arxiv.org/abs/2508.14818) and [prior-data fitted networks](https://arxiv.org/abs/2310.20447) | Predict mature performance from incomplete curves | Current-score, extrapolation, logistic and tree controls separate the benefit of learned ordering from the stopping decision |
| [Multifidelity active search](https://proceedings.mlr.press/v139/nguyen21f.html) and [MICRO](https://arxiv.org/abs/2609.26025) | Count costly successes under a shared budget | Close all final feedback during search. The number of confirmations becomes a decision variable. |
| [Longstaff and Schwartz](https://doi.org/10.1093/rfs/14.1.113) | Estimate the value of continuing by working backward | Direct regression on future gains competes with a conditional retention estimate and a one-step rule |

These are relationships to prior work. The [implemented controls](policies.py)
and [registered comparison list](comparisons.json) delimit the empirical
claims. The project does not benchmark complete Hyperband, DyHPO, PASHA,
FlexHB, ShinkaEvolve or the large learned predictors. The upstream CUDA
trainer could not run on the measurement host. A published H100 trajectory
cannot supply its missing counterfactual confirmations.

## Where the design changed

The [counterexample](continuation.md) rules out an attractive shortcut.
Even an exact forecast of every fixed stopping depth can stop too soon.
We therefore tested a second policy that values the option to reconsider.

The [exhaustive audit](census.md) addresses a different blind spot.
Every policy may discard the same useful trial. For a lab that cannot afford
a census, the last test can both seek a discovery and sample the rejects.
[Active testing](https://proceedings.mlr.press/v139/kossen21a.html),
[optimize-and-estimate bandits](https://arxiv.org/abs/2204.11910),
[entropy regularization](https://arxiv.org/abs/2208.11747) and
[midpoint estimation](https://arxiv.org/abs/2605.20572) all have relevant
precedents. The report derives the exact constrained allocation for one
optional, equal-cost substitution and compares it to a temperature-tuned
softmax under the same variance bound.

This distinction affects what to build next. Better rankings can rescue
a candidate that the current schedule would drop. More aggressive search
may then lose a different discovery. Reporting both counts is essential
to decide whether the extra work pays for itself.

## A different use of the budget

[ParamILS](https://arxiv.org/abs/1401.3492) and
[adaptive capping in irace](https://doi.org/10.1007/978-3-319-69404-7_17)
use evidence that an evaluation cannot meet its goal to avoid further
expense. Our [follow-up](refill.md) applies that principle to an
all-pairs promotion rule. Every backup is precommitted. A failed required
pair can release capacity for another test. Even the replacements face a
separate, longer replication. The experiment asks how much this change
adds to multiple schedulers, including halving. Abandoning a trial after
a failed necessary test and abandoning it on a weak proxy have very
different consequences.

We also checked [equal logged time](deadlines.md) after the primary
analysis. These results are retrospective. They test how sensitive
the ordering is to configuration costs.
