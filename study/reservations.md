# Does the earlier check have to pass?

This methodological check was added after the original orders and
ten-pair decisions were frozen. Longer measurements had already
started. Treat all comparisons here as retrospective sensitivity
analyses on the same observations. None changes a decision, earns a
release patch or refits an allocator.

## Same success criterion, fewer idle reservations

Fix the orders in the [registered follow-up](refill.md). After screening
and the baseline executions, each procedure has a budget B = 10r + 36
in multiples of 48 units. Here r is the original number of nominees.
The first battery needs K = 10 credits. The independent final test needs
L = 6. A comparison costs one credit in the first battery and two in the
last. Only the assessor sees results. It must be able to finish every
test it starts, even if all subsequent comparisons win.

Initially, make all B credits available. Start the next candidate only
if at least K + L are free. Stop on a disqualifying result, spending
only the observed prefix. For a survivor, put L credits aside for a
separate sealed evaluation. Finish the entire queue before checking any
reserved case. Charge unused credits to the reservation. Record occupied
capacity and total allocation separately.

**Prefix guarantee.** If nominal first-stage cost K is paid up to the
first disqualifying pair, let c_i be that prefix cost and g_i indicate
passage of the first battery including its aggregate rule. Recipe m starts
exactly when

    sum over i < m of (c_i + L g_i) + K + L <= B.

The expression on the left increases with m. It is sufficient by
construction and necessary under the requirements to process in order,
allow for a full win and protect every outstanding replication. At each
start funded by the registered queue with a fixed reserve of six, fewer
than six earlier recipes could have passed. The conditional reserve
therefore still covers every such start. It also works when a first
battery is more expensive than the second. The guarantee is about logical
work and the same deterministic outcomes. It does not justify censoring
a possible winner on an imperfect proxy.

Apply the rule in both orders. Reversing the order opens the three longer
measurements first and sets aside ten shorter paired starts per survivor.
It is a cost counterfactual using the census, with no new prospects.
Sequential testing and capping have extensive prior work, including
[sequential batch testing](https://optimization-online.org/wp-content/uploads/2024/06/sequential_batch_testing.pdf)
and [ParamILS](https://arxiv.org/abs/1401.3492). We make no claim to
invent stopping at a necessary failure.

## A different scientific objective

If only the 96-unit criterion defines success, the ten 48-unit outcomes
are proxies. Count how often the short qualification fails among all
long-only winners. Compute how many of the long winners screened out
would be recovered at exactly the same budget by testing directly at
96 units. Skip the initial ten baseline starts too, releasing ten more
credits. Keep the same frozen priorities. Test each candidate until its
first long failure or all three long starts finish. Compare to completing
all three for each candidate, and report the resulting number of
short-battery failures among the new winners.

Group exactly as in the regression study. Summarize counts as means
per slate, equally weighting 12 family blocks after averaging within
datasets. The contrasts compare conditional against fixed reservation,
reversed against ordinary test order, and direct against conditional early-gated
selection on the late-only outcome. For the last contrast, only the
protected second-stage requests of the conditional rule have a measured
long response. Unallocated census observations cannot earn it a hit. Use a common maximum-deviation band
across the three paired differences after equal averaging over all
schedulers, 20,000 whole-family draws with seed 99188. These intervals
describe sensitivity on this panel only. The late-only outcome rests on
three seeds and one test set. It has a different evidentiary standard.
