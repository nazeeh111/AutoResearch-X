# What to do with a weak early result

Start with the rule that will qualify a discovery. **Would this observation
make success impossible under that rule?** A failed required comparison can
stop the test. A weak proxy only changes the odds. Mixing them up is how a
late winner can vanish from a study.

| Decision | Evidence the controller can use | Entry point |
| --- | --- | --- |
| Explore or extend | Purchased prefixes, historical retention and the number of complete tests still affordable | [`next_action`](../study/README.md) |
| Test another candidate after a failure | A failed **necessary** pair and a sealed list of backups | [`arx search --reclaim`](exchange.md) or [`confirmation_queue`](../arx/confirmation.py) |
| Pay for a fallible proxy | Historical joint frequencies of the signal and the first failed comparison | [`proxy_plan`](../arx/proxy.py) |
| Sample a reject and estimate what the shortlist missed | Frozen survival forecasts and a draw independent of the outcomes | [`deferred_audit`](../arx/deferred.py) |
| Deploy an edit | All required clean comparisons, successful replay and a matching Git blob | [`arx patch`](exchange.md#verify-a-handoff) |

The first two choices are available in the repository runner. The next
two are separate assessor APIs. The CLI's `--audit` flag makes its draw
at nomination time. A delayed draw can displace the last winner and
should be used only when estimating missed discoveries matters.

## A signal that points the wrong way

These examples run from a checkout with Python 3.12+. They use small
invented outcomes so that every branch can be checked by hand.

Suppose a full test costs four credits. A proxy costs one plus a single
setup charge. Two candidates each have a 50% chance of success. History
suggests that the first wins exactly when its proxy is **negative**.
A negative result should send it to the full test.

```python
from arx import follow_plan, proxy_plan

# For each trial the rows are negative and positive signals.
# Columns are joint probabilities of failing the test or passing it.
joint = [
    [[0.00, 0.50], [0.50, 0.00]],
    [[0.25, 0.25], [0.25, 0.25]],
]
plan = proxy_plan([0, 1], joint, 6, price=4, setup=1)
assert plan["forecast"] == 0.75


def probe(trial):
    assert trial == 0
    return False


def passes(trial, pair):
    assert (trial, pair) == (0, 0)
    return True


paid = follow_plan(plan, probe, passes)
assert paid["confirmed"] == [0] and paid["unspent"] == 0
assert proxy_plan([0, 1], joint, 6, price=4, setup=2)["forecast"] == 0.5
```

If the signal is positive, the assessor skips trial 0 and tries trial 1.
Increasing setup by one credit makes the informative signal unaffordable.
The forecast is an expectation under the fitted model. The cap holds
even if the model is wrong. A real proxy consumes resources, including
its baseline, and can crowd out a longer comparison.

For K required comparisons, give each row K+1 entries for first failure
at 1 through K or complete success. Fold an aggregate threshold into the
last comparison. The [study estimator](../study/boundary_policy.py) learns
these probabilities from disjoint historical development tasks. For the
earlier curve scheduler, `fit_exchange(budget, train, audit)` takes two
banks of [complete histories](../arx/calibration.py), with larger scores
meaning better. Include failed trials. A table of previous winners alone
cannot identify how often discarded trials would have recovered.

## Returning to a paused candidate

Six comparisons can fully test two recipes on three pairs each. Trial 0
fails immediately. Trial 1 wins twice. Three comparisons remain. Use a
precommitted draw to audit trial 3. When that challenge fails on its first
pair, there is still enough budget to finish trial 1.

```python
from arx import deferred_audit

# Each row gives the chance of winning at least one, two, then all three
# consecutive pairs from the start of a trial.
profiles = [[0.5, 0.3, 0.2], [0.6, 0.5, 0.4], [0.4, 0.3, 0.2], [0.8, 0.4, 0.2]]
receipt = deferred_audit(range(4), 2, profiles, 0.99, lambda trial, pair: trial == 1)
assert receipt["jobs"] == [(0, 0, False), (1, 0, True), (1, 1, True), (3, 0, False), (1, 2, True)]
assert receipt["confirmed"] == [1] and receipt["unspent"] == 1
```

Use an independent uniform draw for each real slate. The value 0.99
above selects one illustrative path. Average `estimate` across independent
audits without clipping. A single estimate can be outside [0, 1].
[Exhaustive tests](../tests/test_deferred.py) check all rejection depths
and all nonzero probability branches for small cases.

## Keep assessment separate

Before the first final measurement, commit the input identities, recipes,
policies, prices, comparison order, draws and seeds to a trusted store.
The assessor alone calls `probe` and `passes`. Those functions must
supply genuine Boolean observations at the stated cost. An error or
timeout is missing evidence and must end the attempt. Never convert it
to a failed pair to fund another trial. Keep assessment receipts private
until the entire campaign closes. Reserve baseline costs separately.

These library functions enforce an integer work budget. The operator
owns the worker isolation, elapsed-time limit and data access. Use the
[runner](exchange.md) for a bounded search or see the [full measurement
protocol](../study/boundary.md) for the study's stricter controls.
