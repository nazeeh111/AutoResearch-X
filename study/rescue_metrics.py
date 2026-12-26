"""Exact replay of an audit with a random priority prefix and failure refunds."""

from math import comb, fsum

from arx.rescue import RescueDesign
from study.check import require

N, SLOTS, MISSES, K = 20, 10, 5, 6
HORIZON, OPENING = 96, 2 * 8 + 24 * 8
BUDGET = OPENING + (1 + SLOTS) * K * HORIZON


def fixed_prefix(cost, win, slots, checks, h):
    """Average over every equal-size tail sample, including the cost of failed starts.

    A winner outside the sample runs if the cost of ALL earlier ranks and
    SAMPLED later ranks leaves a full battery. Count the latter by subset size
    and cost. For first hit in the refill, exclude every winner from the sample.
    """
    n, b = len(cost), slots - h
    ways = comb(n - h, b)
    capacity = checks * slots
    seats = eligible = first = time = 0
    # Each dictionary counts subsets of ranks strictly after i.
    suffix = [dict() for _ in range(b + 1)]
    losers = [dict() for _ in range(b + 1)]
    suffix[0][0] = losers[0][0] = 1

    def insert(table, price):
        for j in range(b, 0, -1):
            for amount, count in table[j - 1].items():
                v = amount + price
                table[j][v] = table[j].get(v, 0) + count

    for i in reversed(range(n)):
        if win[i]:
            seats += ways if i < h else (comb(n - h - 1, b - 1) if b else 0)
            if i < h:
                if not any(win[:i]):
                    first += ways
                    time += ways * (sum(cost[:i]) + checks)
                continue

            # First win in the original sample. Earlier chosen ranks must all lose.
            if not any(win[:h]):
                prev = [cost[j] for j in range(h, i) if not win[j]]
                for q in range(min(b, len(prev) + 1)):
                    choices = comb(n - i - 1, b - q - 1)
                    count = choices * comb(len(prev), q)
                    first += count
                    time += count * (sum(cost[:h]) + checks)
                    if q:
                        time += choices * comb(len(prev) - 1, q - 1) * sum(prev)

            # Extra win after a completed audit. The refill runs in priority order.
            paid = sum(cost[:i]) + checks
            for j in range(b + 1):
                before = comb(i - h, b - j)
                if not before:
                    continue
                eligible += before * sum(v for a, v in suffix[j].items() if paid + a <= capacity)
                if not any(win[:i]):
                    for extra, count in losers[j].items():
                        if paid + extra <= capacity:
                            first += before * count
                            time += before * count * (paid + extra)
        if i >= h:
            insert(suffix, cost[i])
            if not win[i]:
                insert(losers, cost[i])
    require(0 <= first <= ways and time <= first * capacity, "invalid detection time")
    return {
        "sample": seats / ways,
        "hits": (seats + eligible) / ways,
        "any": first / ways,
        "restricted_checks": (time + (ways - first) * capacity) / ways,
    }


def policies(orders):
    """Each entry gives priority, paid slots and a single prefix lottery."""
    d = RescueDesign(N, SLOTS, MISSES)
    simpler = ((d.mixture[0][0], 1),)
    uniform = ((0, 1),)
    greedy = ((SLOTS, 1),)
    risk = comb(N - SLOTS, MISSES) / comb(N, MISSES)
    p = (float(d.risk) - risk) / (1 - risk)
    lottery = ((0, 1 - p), (SLOTS, p))
    result = {
        "ranked": ("history", SLOTS, d.mixture),
        "uniform": ("history", SLOTS, uniform),
        "fixed": ("history", SLOTS, simpler),
        "either": ("history", SLOTS, lottery),
        "greedy": ("history", SLOTS, greedy),
        "current": ("current", SLOTS, d.mixture),
        "slope": ("slope", SLOTS, d.mixture),
        "retest": ("retest", SLOTS - 1, RescueDesign(N, SLOTS - 1, MISSES).mixture),
        "greedy-current": ("current", SLOTS, greedy),
        "greedy-slope": ("slope", SLOTS, greedy),
        "greedy-retest": ("retest", SLOTS - 1, ((SLOTS - 1, 1),)),
    }
    return {m: (orders[k], t, mix) for m, (k, t, mix) in result.items()}


def measure(orders, outcomes):
    result = {}
    cache = {}
    for name, (order, t, mixture) in policies(orders).items():
        rows = [outcomes[i] for i in order]
        wins = [all(x) for x in rows]
        cost = [K if ok else r.index(False) + 1 for ok, r in zip(wins, rows, strict=True)]
        stats = []
        for h, p in mixture:
            key = tuple(order), t, h
            if key not in cache:
                cache[key] = fixed_prefix(cost, wins, t, K, h)
            stats.append((float(p), cache[key]))
        avg = {k: fsum(w * r[k] for w, r in stats) for k in stats[0][1]}
        first = avg.pop("restricted_checks")
        avg["target_units"] = BUDGET - (t * K - first) * HORIZON
        require(0 <= avg["sample"] <= avg["hits"] <= t + 1e-9, "infeasible hit count")
        result[name] = avg
    return result
