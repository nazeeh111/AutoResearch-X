"""Integrate over both random permutations for the measured Boolean matrices."""

from collections import defaultdict
from math import comb
from statistics import fmean

from arx.sequential import SequentialAudit
from study.check import require
from study.rescue_metrics import HORIZON, MISSES, OPENING, K, N

BASE = OPENING + K * HORIZON
BUDGETS = (33, 36, 48, 54, 60)


def costs(row, shuffle):
    """PMF of checks through the first failure, or all checks on success."""
    n, f = len(row), row.count(False)
    if f == 0:
        return {n: 1}
    if not shuffle:
        return {row.index(False) + 1: 1}
    return {i: comb(n - i, f - 1) / comb(n, f) for i in range(1, n - f + 2)}


def extend(target, left, right):
    for i, p in left.items():
        for j, q in right.items():
            target[i + j] += p * q


def expected(rows, budget, h, shuffle):
    """Exact subset counts evaluated in floating point. h=n gives a fully ordered run.

    For each potential winner count the chance of paying for it by the cap.
    The time through the j-th tail winner depends on how many tail losers
    preceded it, and the sum of their costs. No candidate outcomes are sampled.
    """
    k = len(rows[0])
    hits = any_hit = gain = 0.0

    def credit(prices, offset, prob, first):
        nonlocal hits, any_hit, gain
        for spent, weight in prices.items():
            if spent + offset <= budget:
                q = prob * weight
                hits += q
                if first:
                    any_hit += q
                    gain += q * (budget - spent - offset)

    # Prefix may exceed affordable decisions for an unrestricted greedy policy.
    prefix = {0: 1}
    earlier = False
    for row in rows[:h]:
        if all(row):
            credit(prefix, k, 1, not earlier)
            earlier = True
        dest = defaultdict(float)
        extend(dest, prefix, costs(row, shuffle))
        prefix = dest
    tail = rows[h:]
    losers = [costs(row, shuffle) for row in tail if not all(row)]
    s, r = len(losers), len(tail)
    t = r - s
    if t:
        # Sums over all b-subsets of tail losers. Include the prefix bill once.
        table = [defaultdict(float) for _ in range(s + 1)]
        table[0].update(prefix)
        for i, pmf in enumerate(losers):
            for b in range(i + 1, 0, -1):
                extend(table[b], table[b - 1], pmf)
        for j in range(1, t + 1):
            for b in range(s + 1):
                ways = comb(j + b - 1, b) * comb(r - j - b, t - j)
                p = ways / (comb(r, t) * comb(s, b))
                credit(table[b], j * k, p, not earlier and j == 1)
    require(
        0 <= any_hit <= 1 + 1e-10 and any_hit <= hits + 1e-10 <= budget // k + 2e-10,
        "impossible count or detection probability",
    )
    return {"hits": hits, "any": any_hit, "first": budget - gain}


def policies(budget):
    h = SequentialAudit(N, K, MISSES, budget).protected
    return {
        "sequential": ("history", h, True),
        "uniform": ("history", 0, True),
        "current": ("current", h, True),
        "reverse": ("reverse", h, True),
        "greedy": ("history", N, True),
        "greedy-current": ("current", N, True),
        "fixed": ("history", h, False),
        "uniform-fixed": ("history", 0, False),
        "greedy-fixed": ("history", N, False),
    }


def aggregate(panels):
    def average(rows):
        return {
            m: {key: fmean(r[m][key] for r in rows) for key in row} for m, row in rows[0].items()
        }

    by_task = {k: average(v) for k, v in panels.items()}
    return dict(overall=average(list(by_task.values())), by_task=by_task)


def panel(cases, budget):
    tasks = defaultdict(list)
    policies_at_cap = policies(budget)
    for key, (orders, targets) in cases.items():
        row = {}
        for method, (rank, h, shuffle) in policies_at_cap.items():
            order = orders[rank]
            result = expected([targets[i] for i in order], budget, h, shuffle)
            first = result.pop("first")
            row[method] = dict(**result, target_units=BASE + HORIZON * first)
        tasks[key.split("/")[0]].append(row)
    return dict(
        design=SequentialAudit(N, K, MISSES, budget).describe(),
        bill=BASE + HORIZON * budget,
        **aggregate(tasks),
    )
