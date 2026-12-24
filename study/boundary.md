# When is a proxy worth paying for?

This follow-up tests two decisions on a new population. We designed it
after seeing the [failure of some early qualifiers](refill.md) and the
[change of objective](reservations.md) in the retrospective analysis.
The old results cannot count toward this experiment. The [roster](boundary.json),
algorithms, required evidence, totals and contrasts below are fixed before
running either the historical learning stage or any candidate on the new tasks.

## One outcome for all methods

A candidate must improve on the baseline at 96 units, on **each of six
new seeds**. Assess the first, third and fifth starts on one held-out group.
Add validation to training and assess the other three on another held-out
group. The mean cross-entropy must decrease by at least 1% within **each**
setting. Every comparison uses the same seed for both recipes. Count each
successful recipe once per campaign. The first success in the final execution
order is the selection for reporting quality. No success means baseline.
This rule is a fixed operational target. It cannot certify a population effect.

A development proxy never defines this outcome. An optional proxy costs
24 units. It compares a fresh 24-unit run against a common equal-length
baseline on the same validation subset as the opening search. The signal
is positive for strictly lower loss. It may be misleading in either direction.

### Inputs

* Use 13 more Penn Machine Learning Benchmark tables and seven UCR time
  series. The [source pins](boundary.json) list the files, schemas and
  revisions. We verified the table bytes against
  [upstream pointers](https://github.com/EpistasisLab/pmlb/tree/7c1f4bdc00136dc2e55c87fa6b8ba6e8af6d1a68/datasets).
  We preflighted metadata, shape, class coverage on the training side and
  input identity. We excluded mismatched mirror versions of banana,
  solar flare and Titanic, and several other tasks at design time. This is a
  purposive sample. Drop phone number in churn and index in the crabs task.
  Use the declared target column by name even when it is first.
* Group exact retained feature vectors, normalize signed zeros and hash
  groups into 60%, 15%, 12.5%, 12.5% blocks. During development parse
  only the first two blocks of targets. This measures generalization to
  other groups in the supplied table. It does not test forecasting in
  chronological order or justify real-world decisions about individuals.
* Use the [UCR archive](https://arxiv.org/abs/1810.07758) examples
  distributed with [sktime](https://github.com/sktime/sktime/tree/a1bf0ac3dfda95c0398ddb3d2a247527daa8185a/sktime/datasets/data)
  and [Fawaz et al.](https://github.com/hfawaz/cd-diagram/tree/1b48b4b2ff262de502757db357d1247d56fdc068).
  Reduce each series to the mean in 24 contiguous intervals using NumPy
  array splitting. Use only the TRAIN file for training and validation
  (80/20). After the freeze, read TEST, remove exact pooled inputs also in
  TRAIN and partition remaining groups equally for the two evaluations.
  We do not benchmark state-of-the-art time series classifiers.
* History is confined to the original training and validation rows of
  24 prior classification tasks. Omit vowel to avoid splitting speakers.
  Split the original training groups 80/20 and the validation groups 50/50.
  Refit everything on these portions. No earlier final labels train the model.
  There are two independent proposal slates per historical task and six
  per new task. Seeds and repeated slates do not constitute more tasks.
* Fit scalers on the training rows of the respective setting. Sample up
  to 256 development rows. Evaluate all held-out rows. Use the original
  16-unit classifier, six recipe variables and four minibatches per unit.
  Take the first 24 entries of a fresh 48-entry Latin hypercube for each
  slate. The base configuration is excluded. Reproduce an eight-unit
  baseline both uninterrupted and across a checkpoint. Endpoints and
  proxy signals use a new optimizer schedule ending at the assigned horizon.
  A separate NumPy pass on each final state must agree within 1e-9 and
  produce identical strict signs and aggregate decisions.

## Equal training work

Most methods inspect all 24 candidates for eight units. Including both
baseline runs and the six common baseline assessments, the price is

    16 + 24 × 8 + 6 × 96 + 19 × 96 = 2,608 units.

The random order omits the 192-unit screen and buys two more long starts.
Halving pays 24 × 2 + 12 × 4 + 6 × 16 = 192 units, sorting the deepest
cohort first and then the others in last observed order. A 24-unit proxy
uses one quarter of a long start. Its baseline costs one more quarter
on first use. Credits that cannot be used are still charged. No method
borrows unused credits from another. There is no paid inference, API
credit or language model. All assignments use the same CPU kernels and
proposals. The 14 × 120 full campaigns consume 4,381,440 logical units.

Measure the union separately. Every opening pays for 24 eight-unit
prefixes, six continuations to unit 22, the baseline runs and 25 proxy
fits. That is 892 units. The entire assessment including rejected
candidates uses 150 clean fits, or 14,400 more units per slate.
Count the full historical acquisition once as well. Meter every phase,
fit, independent reduction and the planning and replay work. Split out
the shared forest fit, process high-water memory and interruptions.
A lost slate still pays the full authorized amount. A lost process interval
without a time receipt is unknown. The policy-specific times reported
from shared jobs are estimates of serial execution. They exclude the
shared history, allocation, preparation and replay, which are metered
separately. The host is shared. Equal work does not imply equal seconds.

## Learning from previous failures

Fit one fixed 128-tree extremely randomized forest (leaf size 8, feature
fraction 0.7, seed 51239). Use the [existing curve features](../arx/exchange.py),
six within-slate recipe ranks and two gaps against the baseline at units
two and eight. Learn the joint outcome of the binary proxy and the
first failed comparison, with a separate class for a successful battery.
The last comparison also includes the two mean thresholds. Add 1e-5 to
each cell and renormalize. The forecast of a hit divided by the expected
number of required comparisons orders the queue. This is a heuristic.
It assumes disjoint development tasks are informative about the new ones.

Freeze all rankings, forecasts, seeds, orders, random numbers, action
tables, software and tested branches before opening either target group.
The sealed assessor alone can see an authorized Boolean answer or the
remaining budget. The search receives nothing. Trial identities and
recipes are immutable. The implementation measures the entire panel
once and replays the frozen programs through a checked interface. This
makes alternative decisions observable without treating an unmeasured
outcome as a failure. Each method pays for what it uses. The offline
census and other methods' outcomes do not inform a decision.

### Is it worth observing a proxy?

The [controller](../arx/proxy.py) works backward over the fixed order.
At each position choose to skip the candidate, test it directly, or pay
for a signal before choosing whether to test. Continue until the reserve
cannot cover another complete six-pair success. The state consists of the
position, remaining credits and whether the proxy baseline is paid.
The table optimizes predicted discovery count under independent trial
outcomes conditional on the opening data. This assumption does not
hold automatically when trials share seeds or data. The prices and
promotion rule hold for any outcomes.

Compare value with a mandatory positive proxy (veto), the same recursion
with no proxy allowed, the ranked queue, complete testing of the first
three, ordering by hit probability alone, ordering by unit-eight score,
halving and random order. All except complete return unneeded comparisons
to the queue at a failed necessary check.

### An audit at the last affordable test

Estimate the fraction of successes outside the first three positions of the
learned ranking. Early spends the third slot on a constrained randomized
challenge, as in the [earlier audit](census.md). Early-reuse makes exactly
that draw, then applies failure capping and tries replacements in ranked
order, skipping any trial already tested. If displaced, the original
third nominee is first among those replacements.

[Deferred](../arx/deferred.py) buys necessary comparisons in ranked order
until only six credits remain, counting each long pair as one. It can stop
partway through a candidate. Call this head h, with s of its six successful
comparisons paid. Let i be a remaining reject. If testing i reveals a
failure within s steps, the assessor can still finish h. Otherwise it cannot.
The possible final reward for a different challenge is exactly

    hit(i) + hit(h) × 1[first failure of i is at or before s].

There is at most one further success. Use the estimated conditional chance
that h succeeds given its s wins. For another candidate add its hit chance
to its early failure probability times that conditional chance. This prices
the option of resuming h. Feed these values to the existing constrained
lottery with inflation 2. If h is itself among the remaining rejects, pool
both probabilities for h. Unpriced ignores the chance to resume when
computing the draw. Uniform always draws a remaining reject uniformly.
The three rules execute identical fallback logic. The recorded random
number is fixed for the slate. It cannot depend on answers.

Add the exact number of successes among already resolved rejects to
the remaining population size times the midpoint importance estimator.
Divide by the original number of rejects. Conditional on the fixed
prefix this is unbiased for the original reject fraction. The conditional
variance is bounded by one half times the squared fraction still unresolved.
This guarantee concerns the lottery. Forecast errors can reduce yield.
Compare every feasible draw using the complete outcome table, integrate
over its own probability, and check the estimator identity and cap.
Report both expected and realized hit counts. Do not multiply sample
size by the number of branches.

## Inference and decisions

The two primary contrasts in expected hits per campaign are value minus
veto and deferred minus early-reuse. Average six slates per task and
weight the 20 tasks equally. With 20,000 paired whole-task bootstrap
draws (NumPy seed 240501), report percentile intervals and a simultaneous
95% band from the maximum absolute centered deviation across these two
contrasts. A strictly positive lower simultaneous bound supports a named
advantage on this sample. The second comparison requires the other method
to have the same ability to recover failed tests. A separate secondary
family covers each new rule against all remaining controls, counting
their mutual contrast once. Publish even the strongest contrary result.

Report the number of 24-unit positives lost on longer runs and conversely,
pairwise ranking reversals excluding ties, ordinary successes lost in
the expanded setting, first-success units censored at 2,608 on failure,
quality including baseline retention, assignment time, utilization and
audit variance. The comparison changes seeds, horizon, training data and
assessment examples. It cannot attribute reversals to any single change.
These are separate experiments from the two previous prospective panels.
