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

## Which results should be allowed to end a test?

[Jiang, section 7.3](https://cse.washu.edu/documents/Shali-Jiang-Efficient-Nonmyopic-Sequuential-Experimental-Design.pdf#page=143)
describes nested screening stages. A failure in an outer set excludes
membership in the final set. That logic applies to our required pairs.
It can be disastrous when applied to a training proxy that excludes late
winners. [DuoDiscover](https://arxiv.org/abs/2610.17184) monitors proxy
rankings and [online surrogate repair](https://arxiv.org/abs/2609.07655)
updates the ranking model with high-fidelity observations. [Ma and Zhao](https://arxiv.org/abs/2608.01378)
study the distinction between using a surrogate to propose and using
one to certify.

Our [additional study](boundary.md) separates the two roles explicitly.
No outcome changes the learned forecast once assessment starts. A
candidate can deserve a long test precisely when its short signal is
negative. The [dynamic program](../arx/proxy.py) prices observing that
signal against the number of independent comparisons still affordable.
The [delayed audit](../arx/deferred.py) uses the cost of a quick rejection
to price returning to a paused candidate. It also estimates the yield
outside the original shortlist under a variance constraint.

The distinctive claim is this allocation and its testable consequences
under a fixed order. Active search, adaptive capping, importance
weighting and value of information all have precedents. The comparison
with [sequential proposal controls](openers.md) measures the same pool
and the same goal. It cannot determine which agent writes better code.

## Which parts can an agent learn?

[Recovering Wasted Compute in Autoresearch Agents](https://arxiv.org/abs/2608.10424)
studies shared debugging information and changes to how agents explore. [Janus](https://arxiv.org/abs/2608.08189)
also adapts the proxy evaluator as the program population changes.
Admission still requires a real measurement. [Saadi et al.](https://arxiv.org/abs/2611.34707)
use occasional paired observations of a proxy and target model to correct
data sampling decisions during training. These methods address errors
that can change as the search moves.

Our study freezes the candidates and required checks before drawing.
A learned order can use a previous experiment, and the rank-free
[`UniformAudit`](../docs/rescue.md#when-the-ranking-is-unreliable) control
can ignore it. Both pay for each necessary comparison until a failure.
A system that changes its proxy or proposals after seeing the assessment
results would require a new test of the entire process. We did not run
these three systems head to head.

## What if every ordering is wrong?

The [audit study](rescue_protocol.md) moves the question from forecasting
accuracy to the risk of losing every hidden winner. Finite-population
audits already appear in [screening for systematic reviews](https://doi.org/10.1186/s13643-020-01521-4),
[high-recall retrieval](https://arxiv.org/abs/2607.21480) and
[selective release](https://doi.org/10.3390/math14183427). Confidence
sequences [allow data-dependent stopping](https://proceedings.neurips.cc/paper/2020/hash/e96c7de8f6390b1e6c71556e4e0a4959-Abstract.html).
Our count bound applies at a fixed budget.

Finding a winner is an OR of ANDs when every comparison is necessary.
[Randomized Boolean evaluation](https://doi.org/10.1109/SFCS.1986.44),
[optimal depth-first search](https://doi.org/10.14495/jsiaml.14.21),
[certification under correlated inputs](https://arxiv.org/abs/2604.02611)
and [box search games](https://arxiv.org/abs/2502.10551) all inform this
formulation. Depth-first evaluation and adversarial placement have
precedents. The [result proved here](../manuscript/rescue/theorem.tex)
gives the complete minimax count distribution for equal prices and a
specified number of mandatory priorities. A single strategy hits all its
bounds under a fixed cap, even against policies that interleave queries.

[Time-critical testing](https://doi.org/10.1016/j.ejor.2021.03.038)
considers multiple testers and deadlines. [Replicable parallel search](https://doi.org/10.1016/j.jpdc.2017.10.010)
addresses execution order in branch and bound. The [worker study](dispatch.md)
asks which purchases can run concurrently under a serial audit, with exact
agreement on every trial, seed and bill in units of work. It distinguishes
the benefit of filling an idle slot from that of trusting a prediction.
