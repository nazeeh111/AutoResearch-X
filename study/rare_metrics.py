"""Expected paid checks and compute from one fixed matrix and observed CPU prices."""

from collections import defaultdict
from math import comb, fsum
from statistics import fmean

import numpy as np

from arx.sequential import SequentialAudit
from study.check import require
from study.sequential_metrics import aggregate, costs, expected, extend
from study.statistics import paired

K, H, N = 6, 192, 20
ENTRY = 26 * 8 + K * H
DESIGN = SequentialAudit(N, K, 1)
CAP = DESIGN.minimum
P = DESIGN.protected
# order, protected prefix, shuffled checks, cap, always finish batteries
RULES = {
    "sequential": ("history", P, True, CAP, False),
    "uniform": ("history", 0, True, CAP, False),
    "current": ("current", P, True, CAP, False),
    "slope": ("slope", P, True, CAP, False),
    "reverse": ("reverse", P, True, CAP, False),
    "fixed": ("history", P, False, CAP, False),
    "greedy": ("history", N, True, CAP, False),
    "greedy-fixed": ("history", N, False, CAP, False),
    "greedy-slope": ("slope", N, True, CAP, False),
    "greedy-slope-fixed": ("slope", N, False, CAP, False),
    "full": ("history", 0, False, CAP, True),
    "full-19": ("history", 0, False, 19 * K, True),
}


def paid(rows, prices, cap, h, shuffle):
    """Average actual use, including paid failures. Prices may differ by cell.

    After a uniform preceding subset S, the next rank is uniform in its
    complement, independent of earlier costs. Track remaining mean charges
    alongside subset counts to avoid enumerating each possible next row.
    """
    k = len(rows[0])
    stop = cap - k
    prefix = {0: 1}
    spent = cpu = 0
    tail = []
    for i, (row, price) in enumerate(zip(rows, prices, strict=True)):
        dist = costs(row, shuffle)
        work = fsum(j * p for j, p in dist.items())
        if shuffle:
            # A failed cell is reached if first among failures, a pass if before them all.
            f = row.count(False)
            bill = fsum(t / (f + int(ok)) for t, ok in zip(price, row, strict=True))
        else:
            bill = sum(price[: int(work)])
        if i >= h:
            tail.append((dist, work, bill))
        else:
            prob = fsum(p for a, p in prefix.items() if a <= stop)
            spent += prob * work
            cpu += prob * bill
            nxt = defaultdict(float)
            extend(nxt, prefix, dist)
            prefix = nxt
    r = len(tail)
    if not r:
        return spent, cpu
    work = fsum(t[1] for t in tail)
    bill = fsum(t[2] for t in tail)
    # State stores mass, mass times remaining test count, mass times remaining CPU.
    table = [{} for _ in tail]
    table[0] = {a: (p, work * p, bill * p) for a, p in prefix.items() if a <= stop}
    for i, (dist, w, t) in enumerate(tail):
        for b in range(min(i + 1, r - 1), 0, -1):
            for a, (p, x, y) in table[b - 1].items():
                for c, q in dist.items():
                    if a + c <= stop:
                        v, remaining, s = table[b].get(a + c, (0, 0, 0))
                        table[b][a + c] = (
                            v + q * p,
                            remaining + q * (x - p * w),
                            s + q * (y - p * t),
                        )
    for b, states in enumerate(table):
        den = comb(r, b) * (r - b)
        spent += fsum(x for _, x, _ in states.values()) / den
        cpu += fsum(y for _, _, y in states.values()) / den
    return spent, cpu


def score(order, passed, prices):
    result = {}
    for name, (rank, h, shuffle, budget, full) in RULES.items():
        ids = order[rank]
        y = [passed[i] for i in ids]
        if full:
            # Make a failure cost all K checks, with its original verdict.
            y = [[True] * (K - 1) + [all(row)] for row in y]
        stats = expected(y, budget, h, shuffle)
        used, cpu = paid(y, [prices[i] for i in ids], budget, h, shuffle)
        first = stats.pop("first")
        require(0 <= used <= budget + 1e-9 and cpu >= 0, "cost exceeded cap")
        result[name] = dict(
            **stats,
            used=used,
            candidate_cpu_s=cpu / 1e9,
            target_units=ENTRY + H * first,
            cap_units=ENTRY + H * budget,
            paid_units=ENTRY + H * used,
        )
    return result


def summarize(cases):
    by_task = defaultdict(list)
    counts = defaultdict(int)
    conditional = defaultdict(list)
    for key, (orders, passed, prices) in cases.items():
        rows = score(orders, passed, prices)
        hits = sum(all(passed[i]) for i in orders["current"])
        if hits:
            require(rows["sequential"]["any"] >= 0.95 - 1e-10, "excess miss risk")
            conditional["nonempty"].append(rows)
            if hits == 1:
                conditional["single"].append(rows)
        counts["winners"] += hits
        counts["nonempty"] += int(hits > 0)
        counts["single"] += int(hits == 1)
        by_task[key.split("/")[0]].append(rows)
    stats = aggregate(by_task)
    grouped = list(stats["by_task"].values())

    def contrast(arms):
        y = np.array(
            [
                [x["sequential"]["target_units"] - x[m]["target_units"] for m in arms]
                for x in grouped
            ]
        )
        draws = np.random.default_rng(470127).integers(0, len(grouped), size=(20000, len(grouped)))
        return dict(zip(arms, paired(y, draws, 0.95), strict=True))

    arms = [m for m in RULES if m not in ("sequential", "full-19")]
    subgroups = {
        group: {
            m: dict(avg=fmean(x[m]["any"] for x in rows), worst=min(x[m]["any"] for x in rows))
            for m in RULES
        }
        for group, rows in conditional.items()
    }
    return dict(
        **stats,
        counts=dict(counts),
        detection=subgroups,
        primary=contrast(["uniform"])["uniform"],
        comparisons=contrast(arms),
        design=DESIGN.describe(),
    )
