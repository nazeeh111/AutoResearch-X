"""Use failure witnesses to defer an unbiased reject audit until the last test.

Only the assessor runs this procedure. Seal the priority order, budgets,
forecasts, variant and independent uniform draw BEFORE collecting outcomes.
No outcome is fed back to a proposer. A prefix must be enough to disprove
the stated goal. Never use a weak proxy as a failure witness.
"""

from math import fsum, isfinite

from .challenge import audit_weights, missed_fraction
from .common import check, digest


def _lottery(remaining, head, paid, profiles, inflation, variant):
    """Price the possible last success using only the sealed survival forecasts.

    A row holds the chances of passing the first 1, 2, ... K comparisons.
    Include any aggregate requirement in the last one. The model for two
    different trials is conditionally independent. The estimator is not.
    """
    n = len(remaining)
    if variant == "uniform":
        return (0.0, *((1.0 / n,) * n))

    p = profiles[head]
    survivor = p[paid - 1] if paid else 1.0
    incumbent = p[-1] / survivor if survivor else 0.0

    def value(i):
        if i == head:
            return incumbent
        q = profiles[i]
        failed = (1 - q[paid - 1]) if paid and variant == "deferred" else 0.0
        return min(1.0, q[-1] + failed * incumbent)

    # A head in the rejected population can be sampled directly. Any
    # additional mass assigned to that same action is merged for inference.
    scores = [value(i) for i in remaining]
    mass = list(audit_weights(incumbent, scores, inflation=inflation))
    if head in remaining:
        mass[1 + remaining.index(head)] += mass[0]
        mass[0] = 0.0
    return tuple(mass)


def deferred_audit(
    order, slots, profiles, draw, passes, *, extra=0, inflation=2.0, variant="deferred"
):
    """Run a blind queue and estimate the hit fraction outside the original slots.

    The budget is slots * K + extra, where 0 <= extra < K. Each comparison costs one credit. Profiles are
    indexed by trial identifier. passes(trial, index) returns a Boolean
    necessary comparison. Its last response must include the aggregate gate.
    The sealed draw must be uniform in [0, 1), independent of all measurements.

    variant='unpriced' removes the value of returning to the suspended head.
    variant='uniform' forces a uniformly sampled unresolved reject. Unspent
    credits stay billed. Only the completed successes may be promoted.
    """
    order = tuple(order)
    check(
        type(slots) is int and 0 < slots < len(order) == len(set(order)),
        "need distinct candidates and at least one reject",
    )
    check(
        variant in ("deferred", "unpriced", "uniform")
        and isfinite(inflation)
        and inflation >= 1
        and 0 <= draw < 1,
        "invalid audit design",
    )
    rows = {i: tuple(profiles[i]) for i in order}
    k = len(rows[order[0]])
    for p in rows.values():
        check(
            len(p) == k > 0 and all(0 <= y <= x <= 1 for x, y in zip((1.0, *p), p)),
            "invalid survival forecast",
        )
    check(type(extra) is int and 0 <= extra < k, "invalid extra credits")
    seal = digest([order, slots, list(rows.values()), draw, extra, inflation, variant])
    budget = slots * k + extra
    jobs, winners = [], []

    def test(i, start, end):
        for j in range(start, end):
            ok = passes(i, j)
            check(type(ok) is bool, "expected a Boolean witness")
            jobs.append((i, j, ok))
            if not ok:
                return False
        if end == k:
            winners.append(i)
        return True

    # Spend everything except one complete test. The next surviving
    # candidate is the only remaining possible success in the ranked queue.
    for index, head in enumerate(order):
        paid = min(k, budget - k - len(jobs))
        if test(head, 0, paid) and paid < k:
            break
    else:
        return {
            "seal": seal,
            "jobs": jobs,
            "confirmed": winners,
            "unspent": budget - len(jobs),
            "lottery": None,
            "estimate": len(set(winners).intersection(order[slots:])) / (len(order) - slots),
        }

    check(len(jobs) == budget - k and index >= slots - 1, "incorrect audit boundary")
    known = len(set(winners).intersection(order[slots:]))
    remaining = order[max(slots, index) :]
    weights = _lottery(remaining, head, paid, rows, inflation, variant)
    # A right-open interval prevents a zero-weight action at draw=0.
    choice = next(
        (j for j in range(len(weights)) if draw < fsum(weights[: j + 1])),
        len(weights) - 1,
    )
    probe = remaining[choice - 1] if choice else head
    if probe == head:
        hit = test(head, paid, k)
    else:
        hit = test(probe, 0, k)
        if budget - len(jobs) >= k - paid:
            test(head, paid, k)
    n = len(order) - slots
    estimate = (known + len(remaining) * missed_fraction(weights, choice, hit)) / n
    check(len(jobs) <= budget, "audit exceeded budget")
    return {
        "seal": seal,
        "jobs": jobs,
        "confirmed": winners,
        "unspent": budget - len(jobs),
        "lottery": {
            "head": head,
            "paid": paid,
            "remaining": list(remaining),
            "weights": list(weights),
            "choice": choice,
            "known": known,
        },
        "estimate": estimate,
    }
